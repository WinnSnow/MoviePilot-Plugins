"""沿用 MP 的 TMDB 配置；单集独立查详情，缓存仅在本轮补漏中有效。"""

import re
import time
from collections import OrderedDict

import requests

from .core import Episode, Skip


class StopBatch(Exception):
    """限流、未授权等公共错误应终止本批，避免对每集重复发请求。"""


def _valid_path(value) -> bool:
    """只接受 TMDB 文件相对路径，下载域名始终由 MP 提供。"""
    return isinstance(value, str) and bool(
        re.fullmatch(r"/[\w-]+\.(?:jpe?g|png|webp)", value, re.IGNORECASE)
    )


class TmdbClient:
    """获取电影、剧、季、集的详情和图片。"""

    def __init__(self, session, settings, logger):
        self.session = session
        self.settings = settings
        self.logger = logger
        self.next_call = 0.0
        self._cache = OrderedDict()

    def _get(self, url: str, *, api: bool):
        """限制请求频率；不将含 API Key 的请求异常或 URL 传给日志。"""
        params = None
        if api:
            if not self.settings.TMDB_API_KEY:
                raise StopBatch("请先配置 MP 的 TMDB API Key")
            params = {"api_key": self.settings.TMDB_API_KEY}
            if not url.endswith("/images"):
                params["language"] = getattr(self.settings, "TMDB_LOCALE", None) or "zh-CN"
                # 单集详情已有 guest_stars、crew；不为缺图检查额外下载整部剧的演员表。
                if "/season/" not in url:
                    params["append_to_response"] = "credits,external_ids"
            delay = self.next_call - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.next_call = time.monotonic() + 0.25
        label = "TMDB 接口" if api else "TMDB 图片"
        try:
            with self.session.get(
                url,
                params=params,
                proxies=self.settings.PROXY,
                timeout=(5, 15),
                headers={"User-Agent": self.settings.NORMAL_USER_AGENT},
                stream=True,
                allow_redirects=not api,
            ) as response:
                code = response.status_code
                if code in (401, 403, 429):
                    raise StopBatch(f"{label} HTTP {code}，请检查授权、代理或限流状态")
                if code != 200:
                    raise Skip(f"{label} HTTP {code}")
                if api:
                    result = response.json()
                    if not isinstance(result, dict) or result.get("success") is False:
                        raise Skip("TMDB 返回异常数据")
                    return result
                data = bytearray()
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 16 * 1024 * 1024:
                        raise Skip("图片超过 16 MiB")
                return bytes(data)
        except (requests.RequestException, ValueError) as err:
            raise Skip(f"{label} 请求或解析失败：{type(err).__name__}") from None

    def _url(self, kind, tmdb_id, season, number):
        """每层使用明确的 TMDB 端点，剧 ID 和单集 ID 不混用。"""
        if kind not in ("movie", "tv", "season", "episode") or not isinstance(tmdb_id, int) or tmdb_id <= 0:
            raise Skip("TMDB 媒体类型或 ID 无效")
        path = f"movie/{tmdb_id}" if kind == "movie" else f"tv/{tmdb_id}"
        if kind in ("season", "episode"):
            if not isinstance(season, int) or season < 0:
                raise Skip("TMDB 季号无效")
            path += f"/season/{season}"
        if kind == "episode":
            if not isinstance(number, int) or number < 1:
                raise Skip("TMDB 集号无效")
            path += f"/episode/{number}"
        return f"https://{self.settings.TMDB_API_DOMAIN}/3/{path}"

    def _api(self, url: str) -> dict:
        """小型批内缓存，复用同一层级的图片和 NFO 数据，不缓存请求异常。"""
        if url in self._cache:
            self._cache.move_to_end(url)
        else:
            self._cache[url] = self._get(url, api=True)
            if len(self._cache) > 16:
                self._cache.popitem(last=False)
        return self._cache[url]

    def detail(self, kind: str, tmdb_id: int, season: int | None = None, number: int | None = None) -> dict:
        """校验各层级身份，季和集的返回 id 属于该季/集，而非整剧。"""
        url = self._url(kind, tmdb_id, season, number)
        data = self._api(url)
        if (
            not isinstance(data.get("id"), int)
            or data["id"] <= 0
            or (kind in ("movie", "tv") and data["id"] != tmdb_id)
            or (
                kind in ("season", "episode")
                and (data.get("show_id", tmdb_id) != tmdb_id or data.get("season_number") != season)
            )
            or (kind == "episode" and data.get("episode_number") != number)
        ):
            self._cache.pop(url, None)
            raise Skip(f"TMDB {kind} {tmdb_id} 详情与目标 ID 或季集号不一致")
        return data

    def episode_detail(self, episode: Episode) -> dict:
        """如已有单集 ID，连同季集号一起核对，避免剧集组误配。"""
        detail = self.detail("episode", episode.show_id, episode.season, episode.number)
        if episode.episode_id and detail.get("id") != episode.episode_id:
            raise Skip(f"TMDB {episode.show_id} 与 NFO 单集 ID 不同，请检查剧集组或编号")
        return detail

    def _image(self, url: str, detail: dict, field: str) -> str | None:
        """主图缺失时查不限语言的图片列表，剧照选宽图，海报、背景优先按评分选。"""
        primary = detail.get(field + "_path")
        if _valid_path(primary):
            return primary
        images = self._api(url + "/images")
        if images.get("id") is not None and images["id"] != detail["id"]:
            raise Skip("TMDB 图片列表与详情 ID 不一致")
        items = images.get(field + "s")
        if not isinstance(items, list):
            raise Skip(f"TMDB {field} 图片列表结构异常")
        valid = [s for s in items if isinstance(s, dict) and _valid_path(s.get("file_path"))]
        if not valid:
            return None
        order = ("width",) if field == "still" else ("vote_average", "vote_count", "width")

        def score(item):
            return tuple(item[k] if isinstance(item.get(k), (int, float)) else 0 for k in order)

        return max(valid, key=score)["file_path"]

    def artwork(self, kind: str, tmdb_id: int, field: str, season: int | None = None) -> str | None:
        """电影、剧取海报或背景；季没有独立背景图，不拿整剧背景代替。"""
        if kind not in ("movie", "tv", "season") or field not in ("poster", "backdrop"):
            raise Skip("不支持的 TMDB 图片类型")
        if kind == "season" and field == "backdrop":
            return None
        detail = self.detail(kind, tmdb_id, season)
        return self._image(self._url(kind, tmdb_id, season, None), detail, field)

    def lookup(self, episode: Episode) -> str | None:
        """单集主图为空时，仍查询该集全部剧照。"""
        detail = self.episode_detail(episode)
        url = self._url("episode", episode.show_id, episode.season, episode.number)
        label = f"TMDB {episode.show_id} S{episode.season:02}E{episode.number:02}"
        still = self._image(url, detail, "still")
        if not still:
            self.logger.info(f"{label}：单集主图为空，图片列表也没有可用剧照")
        elif still == detail.get("still_path"):
            self.logger.info(f"{label}：命中单集详情 still_path")
        else:
            self.logger.info(f"{label}：主图为空，命中图片列表")
        return still

    def download(self, path: str) -> bytes:
        """沿用 MP 的 TMDB 图片域名。"""
        if not _valid_path(path):
            raise Skip("TMDB 图片路径无效")
        return self._get(self.settings.TMDB_IMAGE_URL(path), api=False)
