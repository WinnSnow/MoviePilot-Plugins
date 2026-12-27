"""通过 MP 配置查询独立的 TMDB 单集接口，不复用整季响应缓存。"""

import re
import time

import requests

from .core import Episode, Skip


class StopBatch(Exception):
    """限流、未授权等公共错误应终止本批，避免对每集重复发请求。"""


def _valid_path(value) -> bool:
    """只接受 TMDB 文件相对路径，下载域名始终由 MP 提供。"""
    return isinstance(value, str) and bool(re.fullmatch(r"/[\w-]+\.(?:jpe?g|png|webp)", value, re.IGNORECASE))


class TmdbClient:
    """按单集查图，区分未配图、季集映射错误和网络异常。"""

    def __init__(self, session, settings, logger):
        self.session = session
        self.settings = settings
        self.logger = logger
        self.next_call = 0.0

    def _get(self, url: str, *, api: bool):
        """限制请求频率；不将含 API Key 的请求异常或 URL 传给日志。"""
        params = None
        if api:
            if not self.settings.TMDB_API_KEY:
                raise StopBatch("请先配置 MP 的 TMDB API Key")
            params = {"api_key": self.settings.TMDB_API_KEY}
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

    def lookup(self, episode: Episode) -> str | None:
        """首选单集主图，主图为空时不限制图片语言，从 stills 中取最宽一张。"""
        url = (
            f"https://{self.settings.TMDB_API_DOMAIN}/3/tv/{episode.show_id}"
            f"/season/{episode.season}/episode/{episode.number}"
        )
        label = f"TMDB {episode.show_id} S{episode.season:02}E{episode.number:02}"
        detail = self._get(url, api=True)
        if (
            detail.get("season_number") != episode.season
            or detail.get("episode_number") != episode.number
            or detail.get("show_id", episode.show_id) != episode.show_id
        ):
            raise Skip(f"{label} 单集详情与目标剧或季集号不一致")
        if episode.episode_id and detail.get("id") != episode.episode_id:
            raise Skip(f"{label} 与 NFO 单集 ID 不同，请检查剧集组或编号")
        still = detail.get("still_path")
        if _valid_path(still):
            self.logger.info(f"{label}：命中单集详情 still_path")
            return still
        images = self._get(url + "/images", api=True)
        if images.get("id") and images["id"] != detail.get("id"):
            raise Skip(f"{label} 图片列表与详情 ID 不一致")
        stills = images.get("stills")
        if not isinstance(stills, list):
            raise Skip(f"{label} 图片列表结构异常")
        candidates = [s for s in stills if isinstance(s, dict) and _valid_path(s.get("file_path"))]
        if not candidates:
            self.logger.info(f"{label}：单集主图为空，图片列表也没有可用剧照")
            return None
        self.logger.info(f"{label}：主图为空，图片列表命中 {len(candidates)} 张剧照")
        return max(candidates, key=lambda s: s["width"] if isinstance(s.get("width"), int) else 0)[
            "file_path"
        ]

    def download(self, path: str) -> bytes:
        """沿用 MP 的 TMDB 图片域名。"""
        return self._get(self.settings.TMDB_IMAGE_URL(path), api=False)
