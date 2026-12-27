"""MP v2：入库事件与媒体目录监控共用延迟队列，实际缺项才补刮。"""

import os
import time
from collections import Counter, OrderedDict
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

import requests
from app.core.config import settings
from app.core.event import Event, eventmanager
from app.helper.mediaserver import MediaServerHelper
from app.log import logger
from app.plugins import _PluginBase
from app.schemas.types import EventType, MediaType

from . import form
from .core import Skip, repair
from .host import HostRules, local_libraries, native_busy
from .jellyfin import mapped_path, notify, parse_mappings
from .smart import MissingFiles
from .tmdb import StopBatch, TmdbClient
from .watcher import DirectoryWatcher


@dataclass(frozen=True)
class Options:
    """重载配置时使旧的任务和监控回调失效。"""

    roots: tuple[Path, ...]
    extensions: frozenset[str]
    preview: bool
    auto: bool
    strict: bool
    hours: int
    server: str
    mappings: list
    scope: str
    watch: str
    delay: int
    respect: bool

    @classmethod
    def load(cls, config):
        """v1.0 配置缺少新增选项，保持其原有补图范围和触发方式。"""
        lines = (config.get("paths") or "").splitlines()
        libraries = config.get("libraries") or []
        if not isinstance(libraries, list) or not all(isinstance(p, str) for p in libraries):
            raise ValueError("请重新选择 MP 本地媒体库目录")
        roots = tuple(dict.fromkeys(Path(s.strip()) for s in [*libraries, *lines] if s.strip()))
        if not roots or any(
            not p.is_absolute() or p.parent == p or ".." in p.parts or "\0" in str(p) for p in roots
        ):
            raise ValueError("请填写 MP 容器内的绝对路径，不能使用根目录或 ..")
        hours, delay = str(config.get("hours", 12)), str(config.get("delay", 120))
        if not hours.isdecimal() or not 1 <= int(hours) <= 720:
            raise ValueError("目录补漏间隔需为 1～720 小时的整数")
        if not delay.isdecimal() or not 30 <= int(delay) <= 3600:
            raise ValueError("静默等待需为 30～3600 秒的整数")
        scope, watch = config.get("scope", "episode"), config.get("watch", "off")
        if scope not in ("episode", "images", "all") or watch not in ("off", "auto", "poll"):
            raise ValueError("请选择有效的补刮和监控模式")
        roots = tuple(r for r in roots if not any(parent in roots for parent in r.parents))
        return cls(
            roots,
            frozenset(ext.lower() for ext in settings.RMT_MEDIAEXT),
            bool(config.get("preview", True)),
            bool(config.get("auto", True)),
            bool(config.get("strict", False)),
            int(hours),
            config.get("server") or "",
            parse_mappings(config.get("mapping") or ""),
            scope,
            watch,
            int(delay),
            bool(config.get("respect", "scope" in config)),
        )

    def contains(self, path: Path) -> bool:
        """按目录边界匹配，不能把 /tv2 当作 /tv。"""
        return ".." not in path.parts and any(path.is_relative_to(r) for r in self.roots)

    def includes(self, video: Path) -> bool:
        """只接受可能的正式视频，排除临时下载和隐藏文件。"""
        return (
            video.suffix.lower() in self.extensions
            and self.contains(video)
            and not video.name.startswith((".", "#", "@", "~"))
            and not video.stem.casefold().endswith((".part", ".tmp", ".partial", ".download"))
        )

    def allows_parent(self, video: Path) -> bool:
        """目录链接不得越界；视频软链接仍在链接旁补图。"""
        return any(
            video == root
            or (video.is_relative_to(root) and video.parent.resolve().is_relative_to(root.resolve()))
            for root in self.roots
        )


@dataclass(frozen=True)
class Work:
    """按视频路径合并重复变动，保留 MP 提供的精确身份。"""

    video: Path
    due: float = 0
    kind: str = ""
    media_id: int | None = None
    grouped: bool = False
    stamp: tuple | None = None
    attempt: int = 0


def _stamp(path):
    """用文件身份、大小和修改时间识别仍在复制或被替换的文件。"""
    try:
        stat = path.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
    except OSError:
        return None


def _servers():
    """读取已启用的 Jellyfin 实例，不另存凭据。"""
    return MediaServerHelper().get_services(type_filter="jellyfin")


class EpisodeStillFill(_PluginBase):
    """沿用原插件 ID，升级不需要重新安装。"""

    plugin_name = "TMDB 智能补刮"
    plugin_desc = "监控媒体库，等 MP 刮削后只补缺失的电影和电视剧海报、背景图、季海报、单集图及 NFO，按路径通知 Jellyfin。"
    plugin_icon = "scraper.png"
    plugin_version = "1.1.0"
    plugin_label = "刮削,媒体库"
    plugin_author = "WinnSnow"
    author_url = "https://github.com/WinnSnow/MoviePilot-Plugins"
    plugin_config_prefix = "episodestillfill_"
    plugin_order = 50
    auth_level = 1

    def __init__(self):
        super().__init__()
        self._queue_lock = Lock()
        self._run_lock = Lock()
        self._queue = {}
        self._written = OrderedDict()
        self._watcher = None
        self._options = None
        self._legacy_config = False
        self._error = ""
        self._summary = ""

    def init_plugin(self, config: dict | None = None):
        """先停止上一轮监控，旧配置不自动扩大写入范围。"""
        self.stop_service()
        self._error = self._summary = ""
        # MP 会把已存配置覆盖到表单默认值上。即使旧插件处于停用状态，
        # 重新启用时也不能为缺失的新字段自动选中整个媒体库补刮。
        self._legacy_config = bool(config) and "scope" not in config
        if not config or not config.get("enabled"):
            return
        try:
            cfg = Options.load(config)
        except ValueError as err:
            self._error = str(err)
            logger.error(f"智能补刮未启用：{err}")
            return
        self._options = cfg
        if cfg.watch != "off":
            self._watcher = DirectoryWatcher(
                cfg.roots,
                cfg.extensions,
                cfg.watch,
                lambda path: self._enqueue(cfg, Work(path, stamp=_stamp(path))),
                logger,
                ignore=self._ignore_nfo,
            )
            self._watcher.start()

    def get_state(self):
        """返回启用状态。"""
        return self._options is not None

    def stop_service(self):
        """锁外停止监控，避免等待中的监控回调和重载互锁。"""
        with self._queue_lock:
            self._options = None
            watcher, self._watcher = self._watcher, None
            self._queue.clear()
            self._written.clear()
        if watcher:
            watcher.stop()

    def get_service(self):
        """复用 MP 定时任务，支持手动扫描。"""
        cfg = self._options
        if not cfg:
            return []
        jobs = [
            {
                "id": "scan",
                "name": "智能补刮 · 目录补漏",
                "trigger": "interval",
                "func": self.scan,
                "kwargs": {"hours": cfg.hours},
            }
        ]
        if cfg.auto or cfg.watch != "off":
            jobs.append(
                {
                    "id": "pending",
                    "name": "智能补刮 · 变动复查",
                    "trigger": "interval",
                    "func": self.process_pending,
                    "kwargs": {"minutes": 1},
                }
            )
        return jobs

    def _record_write(self, path):
        """只忽略本插件刚写入的同一份 NFO，外部修改仍会触发。"""
        if path.suffix == ".nfo" and self._watcher:
            stamp = _stamp(path)
            with self._queue_lock:
                self._written[path] = stamp
                if len(self._written) > 2048:
                    self._written.popitem(last=False)

    def _ignore_nfo(self, path):
        with self._queue_lock:
            stamp = self._written.get(path)
        return stamp is not None and stamp == _stamp(path)

    def _enqueue(self, cfg, job):
        if not cfg.includes(job.video):
            return
        with self._queue_lock:
            if cfg is not self._options:
                return
            old = self._queue.get(job.video)
            if old and old.stamp and job.stamp and old.stamp[:2] != job.stamp[:2]:
                # 同路径换片时不得沿用旧片的 TMDB 身份或剧集组。
                old = None
            if old:
                job = replace(
                    job,
                    kind=job.kind or old.kind,
                    media_id=job.media_id or old.media_id,
                    grouped=job.grouped or old.grouped,
                    stamp=job.stamp or old.stamp,
                )
            self._queue[job.video] = replace(job, due=time.monotonic() + cfg.delay)

    @eventmanager.register([EventType.TransferComplete, EventType.MetadataScrape])
    def on_transfer(self, event: Event):
        """MP 事件并非刮削结束标志，只登记本地目标，绝不阻塞整理线程。"""
        cfg = self._options
        if not cfg or not cfg.auto or not event:
            return
        data = event.event_data or {}
        media = data.get("mediainfo")
        kind = {MediaType.TV: "tv", MediaType.MOVIE: "movie"}.get(getattr(media, "type", None))
        if not kind or (kind == "movie" and cfg.scope == "episode"):
            return
        if event.event_type == EventType.TransferComplete:
            transfer = data.get("transferinfo")
            if (
                not transfer
                or not transfer.success
                or (cfg.respect and getattr(transfer, "need_scrape", None) is False)
            ):
                return
            item = getattr(transfer, "target_item", None) or getattr(transfer, "target_diritem", None)
            paths = getattr(transfer, "file_list_new", None)
        else:
            item = data.get("fileitem")
            paths = data.get("file_list")
        if not item or item.storage != "local":
            return
        if item.type == "file":
            paths = [item.path]
        raw_id = str(getattr(media, "tmdb_id", ""))
        media_id = int(raw_id) if raw_id.isdecimal() and len(raw_id) <= 12 else None
        grouped = bool(getattr(media, "episode_group", None))
        for raw in paths or []:
            if raw:
                self._enqueue(cfg, Work(Path(raw), kind=kind, media_id=media_id, grouped=grouped))

    def process_pending(self):
        """每分钟处理静默期已过的文件，空队列不访问 TMDB。"""
        if self._queue and not native_busy():
            self._run(incoming=True)

    def scan(self):
        """手动或定期补漏，包括监听启动前和离线期间的变化。"""
        self._run(incoming=False)

    def _videos(self, cfg):
        """不跟随子目录链接；等待原生刮削的文件不提前处理。"""
        for root in cfg.roots:
            if cfg is not self._options:
                return
            if root.is_file() and cfg.includes(root):
                yield Work(root)
            elif root.is_dir():
                for base, dirs, files in os.walk(
                    root, onerror=lambda e: logger.warning(f"目录访问失败：{e}")
                ):
                    if cfg is not self._options:
                        return
                    dirs[:] = [d for d in dirs if not d.startswith((".", "#", "@", "~", "$RECYCLE.BIN"))]
                    for name in files:
                        video = Path(base, name)
                        if cfg.includes(video):
                            yield Work(video)
            else:
                logger.warning(f"请检查 MP 内的目录或视频路径：{root}")

    def _ready(self, cfg):
        """仅取一批到期任务，避免大量文件同时入库长期占用调度线程。"""
        jobs = []
        now = time.monotonic()
        with self._queue_lock:
            if cfg is self._options:
                for job in self._queue.values():
                    if job.due <= now:
                        jobs.append(job)
                        if len(jobs) == 150:
                            break
                for job in jobs:
                    del self._queue[job.video]
        return jobs

    def _retry(self, cfg, job):
        """短时间未配图或网络失败先延时重查，之后退回常规定时补漏。"""
        delays = (900, 3600, 14400)
        if job.attempt >= len(delays) or cfg.preview:
            return
        due = time.monotonic() + delays[job.attempt]
        stamp = job.stamp or _stamp(job.video)
        with self._queue_lock:
            if cfg is self._options:
                self._queue.setdefault(
                    job.video, replace(job, stamp=stamp, due=due, attempt=job.attempt + 1)
                )

    def _process(self, cfg, job, batch, groups, stats, saved):
        """一次只补某个视频缺少的项目，文件变化或重载后立即放弃本轮写入。"""
        video = job.video
        with self._queue_lock:
            pending = self._queue.get(video)
            if pending and not pending.attempt:
                return False
        if not video.is_file() or not cfg.allows_parent(video):
            return False
        initial = _stamp(video)
        if job.stamp and job.stamp != initial:
            if not initial:
                return False
            if job.stamp[:2] != initial[:2]:
                job = Work(video)
            self._enqueue(cfg, replace(job, stamp=initial, attempt=0))
            return False

        def cancelled():
            with self._queue_lock:
                changed = self._queue.get(video)
            return (
                cfg is not self._options
                or (changed and not changed.attempt)
                or not initial
                or initial != _stamp(video)
                or not cfg.allows_parent(video)
            )

        grouped = job.grouped or str(video.parent) in groups
        if cfg.scope == "episode":
            if not batch.rules.allowed(video, "episode", "thumb"):
                return False
            result = repair(
                video, batch.client, cfg.preview, job.media_id, grouped or cfg.strict, cancelled
            )
            results = [(result, None)]
        else:
            results = batch.process(video, job.kind, job.media_id, grouped, cancelled, self._record_write)
        retry = False
        count = 0
        for result, target in results:
            count += 1
            stats[result] += 1
            path = target.path if target else video.with_suffix(".jpg")
            notify_path = path.parent if target and target.kind in ("season", "tv") else video
            if result == "saved":
                saved.add(notify_path)
                logger.info(f"已补刮：{path}")
            elif result == "preview":
                logger.info(f"预览可补：{path}（Jellyfin：{mapped_path(notify_path, cfg.mappings)}）")
            elif result in ("missing", "skip"):
                retry = True
        if not count:
            stats["complete"] += 1
        return retry

    def _run(self, incoming):
        """目录扫描与变动队列互斥；忙时入库任务仍留在队列中。"""
        cfg = self._options
        if not cfg or not self._run_lock.acquire(blocking=False):
            return
        try:
            jobs = self._ready(cfg) if incoming else self._videos(cfg)
            if not jobs:
                return
            groups = set(self.get_data("group_dirs") or [])
            if incoming:
                observed = {str(job.video.parent) for job in jobs if job.grouped}
                if observed - groups:
                    groups.update(observed)
                    self.save_data("group_dirs", sorted(groups))
            stats, saved = Counter(), set()
            logger.info(
                f"开始{'变动复查' if incoming else '目录补漏'}，模式：{'预览' if cfg.preview else cfg.scope}"
            )
            with requests.Session() as session:
                batch = MissingFiles(
                    cfg, TmdbClient(session, settings, logger), HostRules(logger, cfg.respect), logger
                )
                for index, job in enumerate(jobs):
                    if cfg is not self._options:
                        break
                    try:
                        retry = self._process(cfg, job, batch, groups, stats, saved)
                    except StopBatch as err:
                        logger.error(f"本次补刮提前终止：{err}")
                        stats["error"] += 1
                        if incoming:
                            for waiting in jobs[index:]:
                                self._retry(cfg, waiting)
                        break
                    except (Skip, OSError) as err:
                        stats["skip"] += 1
                        logger.warning(f"跳过 {job.video.name}：{err}")
                        retry = True
                    if incoming and retry:
                        self._retry(cfg, job)
            summary = (
                f"无需补刮 {stats['complete'] + stats['exists']}，可补 {stats['preview']}，"
                f"已补 {stats['saved']}，源端暂缺 {stats['missing']}，跳过或失败 {stats['skip'] + stats['error']}"
            )
            if cfg.server and not cfg.preview:
                summary += self._refresh(cfg, sorted(saved))
            if cfg is self._options:
                self._summary = f"{time.strftime('%Y-%m-%d %H:%M:%S')} · {summary}"
                logger.info(self._summary)
        finally:
            self._run_lock.release()

    def _refresh(self, cfg, saved):
        """失败路径持久化，下次补漏无需重新下载。"""
        key = f"pending:{cfg.server}"
        previous = self.get_data(key) or []
        retry = [v for v in previous if cfg.contains(Path(v))]
        paths = list(dict.fromkeys([*retry, *(str(v) for v in saved)]))
        if not paths:
            if previous:
                self.save_data(key, [])
            return ""
        sent = 0
        try:
            service = _servers().get(cfg.server)
            if not service:
                raise RuntimeError(f"未找到已启用的 Jellyfin 服务：{cfg.server}")
            params = getattr(getattr(service, "config", None), "config", None) or {}
            for start in range(0, len(paths), 50):
                if cfg is not self._options:
                    break
                batch = paths[start : start + 50]
                notify(
                    service.instance,
                    [mapped_path(Path(v), cfg.mappings) for v in batch],
                    params.get("apikey"),
                )
                sent += len(batch)
        except RuntimeError as err:
            logger.warning(f"{err}，下次补漏时重试")
        finally:
            if previous != paths[sent:]:
                self.save_data(key, paths[sent:])
        return f"；Jellyfin {cfg.server} 已受理 {sent}，待重试 {len(paths) - sent}"

    def get_form(self):
        """使用 MP 原生 Vuetify 配置页。"""
        return form.build(list(_servers()), local_libraries(), self._legacy_config)

    def get_page(self):
        """显示目录监控、待处理数和最近一批的补刮统计。"""
        watcher = self._watcher
        cfg = self._options
        status = watcher.status if watcher else "关闭"
        mode = {"episode": "仅单集补图", "images": "仅图片", "all": "图片与 NFO"}
        info = "插件未启用"
        if cfg:
            info = (
                f"{mode[cfg.scope]} · {'预览' if cfg.preview else '写入'} · 目录监控：{status} · "
                f"等待复查 {len(self._queue)} 个视频"
            )
        return [
            {
                "component": "VAlert",
                "props": {
                    "type": "error" if self._error else "info",
                    "text": self._error or info + ("。" + self._summary if self._summary else ""),
                },
            }
        ]

    @staticmethod
    def get_command():
        """无需远程指令。"""
        return []

    def get_api(self):
        """不额外暴露 HTTP 接口。"""
        return []
