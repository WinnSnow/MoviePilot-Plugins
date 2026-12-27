"""先检查本地缺口，再确认身份并逐项补齐；整剧、季级目标一批只处理一次。"""

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import nfo
from .activity import item_name, reason
from .core import Episode, Skip, episode_numbers, jpeg, publish, read_nfo, tmdb_id

_ART = {".jpg", ".jpeg", ".png", ".webp", ".avif"}
_ID = re.compile(r"(?i)[\[{]tmdb(?:id)?[=-](\d{1,12})[\]}]")
_SEASON = re.compile(r"(?i)(?:season[ ._-]*|S|第\s*)(\d{1,3})\s*季?")
_SPECIALS = {"specials", "special", "特别篇", "花絮"}
_EXTRAS = {"extras", "trailers", "featurettes", "samples", "behind the scenes", "deleted scenes"}


@dataclass(frozen=True)
class Target:
    """一个目标及与它等价的现有文件；图片别名忽略大小写和后缀。"""

    kind: str
    field: str
    path: Path
    aliases: tuple[Path, ...] = ()

    def exists(self, listing) -> bool:
        for path in (self.path, *self.aliases):
            names, stems = listing(path.parent)
            if self.field == "nfo":
                if path.name.casefold() in names:
                    return True
            elif path.stem.casefold() in stems:
                return True
        return False


def _listing(folder):
    """在大目录中每批复用文件名集合，提交前另行读取，避免覆盖并发写入。"""
    try:
        names = {s.casefold(): s for s in os.listdir(folder)}
    except FileNotFoundError:
        names = {}
    stems = {stem for name in names for stem, ext in [os.path.splitext(name)] if ext in _ART}
    return names, stems


def _resolve_id(*ids):
    values = {x for x in ids if x}
    if len(values) > 1:
        raise Skip("TMDB ID 冲突，检查事件、NFO 和目录标签")
    return next(iter(values), None)


def _tag(path):
    return _resolve_id(*(int(value) for value in _ID.findall(path.name)))


def _read_version(path, tag, inode, size, modified):
    """按真实文件版本缓存解析结果，MP 新增或替换同路径 NFO 后需重新校验。"""
    return read_nfo(path, tag)


def _main_images(kind, folder, prefix=""):
    """兼容 Jellyfin/Kodi 的海报、背景图常见别名。"""
    for field, names in (
        ("poster", ("poster", "folder", "cover")),
        ("backdrop", ("backdrop", "fanart", "background")),
    ):
        paths = [folder / f"{prefix}{name}.jpg" for name in names]
        yield Target(kind, field, paths[0], tuple(paths[1:]))


def _movie_targets(video, mixed, single):
    folder = video.parent
    nfo_path = video.with_suffix(".nfo")
    yield Target("movie", "nfo", nfo_path, () if mixed else (folder / "movie.nfo",))
    # 合集平铺目录只写带文件名前缀的图，不把一部电影的海报应用到所有电影。
    for shared, own in zip(
        _main_images("movie", folder), _main_images("movie", folder, video.stem + "-"), strict=True
    ):
        alternatives = own.aliases + ((video.with_suffix(".jpg"),) if own.field == "poster" else ())
        if mixed:
            yield Target("movie", own.field, own.path, alternatives)
        elif single:
            yield Target("movie", own.field, own.path, (*alternatives, shared.path, *shared.aliases))
        else:
            yield Target("movie", shared.field, shared.path, (*shared.aliases, own.path, *alternatives))


def episode_art(video):
    folder = video.parent
    thumb = video.with_name(video.stem + "-thumb.jpg")
    photo = video.with_suffix(".jpg")
    return Target(
        "episode",
        "thumb",
        photo,
        (thumb, folder / "metadata" / photo.name, folder / "metadata" / thumb.name),
    )


def _tv_targets(video, root, season, shared, separate_season):
    folder = video.parent
    yield episode_art(video)
    yield Target("episode", "nfo", video.with_suffix(".nfo"))
    if not shared:
        return
    if separate_season:
        yield Target("season", "nfo", folder / "season.nfo")
    suffix = f"{season:02d}" if season else "-specials"
    poster = root / f"season{suffix}-poster.jpg"
    if separate_season:
        yield Target("season", "poster", folder / "poster.jpg", (poster, folder / "folder.jpg"))
    else:
        yield Target("season", "poster", poster)
    yield Target("tv", "nfo", root / "tvshow.nfo")
    yield from _main_images("tv", root)


class MissingFiles:
    """一批文件的本地目录快照、共享目标去重和 TMDB 单项补漏。"""

    def __init__(self, cfg, client, rules, logger, activity=None):
        self.cfg = cfg
        self.client = client
        self.rules = rules
        self.logger = logger
        self.activity = activity
        self.listing = lru_cache(maxsize=24)(_listing)
        self.shared_nfo = lru_cache(maxsize=24)(_read_version)
        self.done = set()

    def _sidecar(self, path, tag=None):
        """在区分大小写的盘上也读取 TVSHOW.NFO 等别名，不反复解析同一份季或剧 NFO。"""
        names, _ = self.listing(path.parent)
        name = names.get(path.name.casefold(), path.name)
        path = path.with_name(name)
        if tag is None:
            return read_nfo(path)
        try:
            stat = path.stat()
        except FileNotFoundError:
            return None
        return self.shared_nfo(path, tag, stat.st_ino, stat.st_size, stat.st_mtime_ns)

    def _plan(self, video, hint, media_id, grouped, report=None):
        folder = video.parent
        if folder.name.casefold() in _EXTRAS or re.search(
            r"(?i)(?:^|[-. ])(?:trailer|sample|extras?)$", video.stem
        ):
            return
        own = self._sidecar(video.with_suffix(".nfo"))
        files = self.listing(folder)[0]
        if own is not None and own.tag not in {"movie", "episodedetails"}:
            raise Skip("视频同名 NFO 不是电影或单集")
        match = _SEASON.fullmatch(folder.name)
        season_dir = int(match[1]) if match else (0 if folder.name.casefold() in _SPECIALS else None)
        series = (
            season_dir is not None
            or "tvshow.nfo" in files
            or re.search(r"(?i)S\d{1,3}E\d+", video.stem)
            or (own is not None and own.tag == "episodedetails")
            or hint == "tv"
        )
        kind = "tv" if series else "movie"
        if (hint and hint != kind) or (series and own is not None and own.tag == "movie"):
            raise Skip("影片类型与目录、事件或 NFO 不一致")
        single = video in self.cfg.roots
        if series:
            season, number = episode_numbers(video, own)
            if season_dir is not None and season_dir != season:
                raise Skip("季目录编号与视频季号不一致")
            if season_dir is not None:
                season_nfo = self._sidecar(folder / "season.nfo", "season")
                declared = season_nfo.findtext("seasonnumber") if season_nfo is not None else None
                if declared and declared.strip().lstrip("0") != str(season).lstrip("0"):
                    raise Skip("season.nfo 与目录季号不一致")
            root = folder.parent if season_dir is not None else folder
            if season_dir is None and "tvshow.nfo" not in files and (folder.parent / "tvshow.nfo").is_file():
                root = folder.parent
            # 只配置季目录时，读取上层剧信息但不向上写入。单视频只补本集。
            # 多剧平铺时，仅凭一集的历史记录不足以判定整个上级目录属于该剧。
            shared = root != folder or "tvshow.nfo" in files or _tag(root)
            targets = _tv_targets(video, root, season, not single and shared, season_dir is not None)
        else:
            mixed = sum(os.path.splitext(f)[1] in self.cfg.extensions for f in files) > 1
            # 直接投放到监控根目录的第一部电影也可能只是平铺库的第一项。
            flat = folder in self.cfg.roots and not _tag(folder) and "movie.nfo" not in files
            targets = _movie_targets(video, mixed, single or flat)

        missing = []
        for target in targets:
            if report and not report.accepts(target):
                continue
            if target.path in self.done or (self.cfg.scope == "images" and target.field == "nfo"):
                continue
            if not single and not any(target.path.is_relative_to(base) for base in self.cfg.roots):
                continue
            if not self.rules.allowed(video, target.kind, target.field):
                continue
            if not target.exists(self.listing):
                missing.append(target)
            elif report:
                report.record(target, "exists")
        if not missing:
            return

        if series:
            media_id = _resolve_id(
                media_id, tmdb_id(self._sidecar(root / "tvshow.nfo", "tvshow")), _tag(root)
            )
        else:
            common = self._sidecar(folder / "movie.nfo", "movie") if not mixed else None
            media_id = _resolve_id(
                media_id, tmdb_id(own), tmdb_id(common), _tag(video), _tag(folder) if not mixed else None
            )
        inferred = not media_id
        if inferred:
            if self.activity:
                self.activity.update(action="查询整理记录与 MP 识别结果")
            resolved = self.rules.history(video) or self.rules.recognize(video)
            if not resolved or resolved[0] != kind:
                raise Skip("未确认 TMDB 身份，请检查 NFO、整理记录或目录的 {tmdb-数字} 标签")
            media_id = resolved[1]
            grouped = grouped or resolved[2]

        episode = None
        if series:
            episode = Episode(media_id, season, number, tmdb_id(own))
            if (grouped or self.cfg.strict) and not episode.episode_id:
                raise Skip("严格核对需要单集 TMDB ID，跳过以免串集")
            if episode.episode_id and (
                grouped or inferred or self.cfg.strict or any(t.kind == "episode" for t in missing)
            ):
                # 在写入共享文件前验证，不能仅跳过串集的缩略图却继续创建错误的剧/季元数据。
                if self.activity:
                    self.activity.update(action="核对 TMDB 单集 ID")
                self.client.episode_detail(episode)
            if grouped:
                # 非标准组的季号即使碰巧相同也未必对应同一季。
                missing = [t for t in missing if t.kind != "season"]
        if report:
            for target in missing:
                report.verify(target, media_id, episode)
        for target in missing:
            yield target, media_id, episode

    def _fetch(self, target, media_id, episode):
        """扫描校验元数据及图片路径，但不下载图片。"""
        kind = target.kind
        season = episode.season if kind == "season" else None
        if target.field == "nfo":
            detail = (
                self.client.episode_detail(episode)
                if kind == "episode"
                else self.client.detail(kind, media_id, season)
            )
            return nfo.render(kind, detail)
        path = (
            self.client.lookup(episode)
            if kind == "episode"
            else self.client.artwork(kind, media_id, target.field, season)
        )
        if not path:
            return None
        if self.activity and not self.cfg.preview:
            self.activity.update(action=f"下载{item_name(target)}")
        return b"" if self.cfg.preview else jpeg(self.client.download(path))

    def process(self, video, hint, media_id, grouped, cancelled, on_write, report=None):
        """逐项报告结果。某种图片暂缺不妨碍其他文件落盘。"""
        for target, identity, episode in self._plan(video, hint, media_id, grouped, report):
            if cancelled():
                return
            if self.activity:
                self.activity.target(target)
            message = ""
            try:
                data = self._fetch(target, identity, episode)
                if data is None:
                    result = "missing"
                elif self.cfg.preview:
                    result = "preview"
                elif cancelled() or not video.is_file():
                    return
                elif target.exists(_listing):
                    result = "exists"
                else:
                    publish(target.path, data)
                    on_write(target.path)
                    result = "saved"
            except FileExistsError:
                result = "exists"
            except (Skip, OSError) as err:
                message = reason(err)
                self.logger.warning(f"跳过 {target.path}：{err}")
                if self.activity:
                    self.activity.log("跳过", f"{video.name} · {item_name(target)}：{reason(err)}", "warn")
                result = "skip"
            self.done.add(target.path)
            if report:
                report.record(target, result, identity, episode, message)
            yield result, target
