"""MP v2：入库事件与媒体目录监控共用延迟队列，实际缺项才补刮。"""

import os
import sqlite3
import time
from collections import OrderedDict
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock, Thread

import requests
from app.core.config import settings
from app.core.event import Event, eventmanager
from app.helper.mediaserver import MediaServerHelper
from app.log import logger
from app.plugins import _PluginBase
from app.schemas.types import EventType, MediaType

from . import form
from .activity import Activity, clean, item_name, reason
from .core import Skip, repair
from .host import HostRules, local_libraries, native_busy
from .jellyfin import mapped_path, notify, parse_mappings
from .results import Report, ScanResults, empty_page
from .smart import MissingFiles, episode_art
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
    choices: dict | None = None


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
    plugin_desc = "扫描媒体库，按结果单项、批量或全部补刮缺失图片与 NFO，支持自动兜底、进度日志和 Jellyfin 刷新。"
    plugin_icon = "scraper.png"
    plugin_version = "1.3.0"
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
        self._activity = Activity()
        self._results = None

    def init_plugin(self, config: dict | None = None):
        """先停止上一轮监控，旧配置不自动扩大写入范围。"""
        self.stop_service()
        self._error = ""
        try:
            activity = Activity(self.get_data("panel_v1"))
        except Exception:  # noqa: BLE001 - 面板历史读取失败不能影响原有刮削功能
            activity = Activity()
            logger.warning("读取补刮记录失败，从空面板开始")
        self._activity = activity
        # MP 会把已存配置覆盖到表单默认值上。即使旧插件处于停用状态，
        # 重新启用时也不能为缺失的新字段自动选中整个媒体库补刮。
        self._legacy_config = bool(config) and "scope" not in config
        if not config or not config.get("enabled"):
            activity.log("插件", "插件未启用，请在配置中选择媒体目录并启用")
            return
        try:
            cfg = Options.load(config)
        except ValueError as err:
            self._error = str(err)
            activity.log("配置", self._error, "error")
            logger.error(f"智能补刮未启用：{err}")
            return
        self._options = cfg
        note = f"已启用 · {len(cfg.roots)} 个监控目标 · {'仅扫描' if cfg.preview else '仅补缺失'}"
        activity.log("插件", note)
        logger.info(f"智能补刮：{note}")
        if cfg.watch != "off":
            self._watcher = DirectoryWatcher(
                cfg.roots,
                cfg.extensions,
                cfg.watch,
                lambda path: self._enqueue(cfg, Work(path, stamp=_stamp(path))),
                logger,
                ignore=self._ignore_nfo,
                report=activity.log,
            )
            self._watcher.start()

    def get_state(self):
        """返回启用状态。"""
        return self._options is not None

    def stop_service(self):
        """锁外停止监控，避免等待中的监控回调和重载互锁。"""
        with self._queue_lock:
            self._options = None
            self._results = None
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
                "name": "智能补刮 · 定时检查",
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
            activity = self._activity
        if not old:
            activity.log("入队", f"{job.video.name} · 稳定 {cfg.delay} 秒后复查")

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

    def _videos(self, cfg, activity):
        """不跟随子目录链接；等待原生刮削的文件不提前处理。"""

        def failed(err):
            activity.log(
                "目录", f"{Path(err.filename).name if err.filename else '媒体目录'}：{reason(err)}", "warn"
            )
            logger.warning(f"目录访问失败：{err}")

        for root in cfg.roots:
            if cfg is not self._options:
                return
            activity.update(current=clean(root.name))
            if root.is_file() and cfg.includes(root):
                yield root
            elif root.is_dir():
                for base, dirs, files in os.walk(root, onerror=failed):
                    if cfg is not self._options:
                        return
                    dirs[:] = [d for d in dirs if not d.startswith((".", "#", "@", "~", "$RECYCLE.BIN"))]
                    for name in sorted(files, key=str.casefold):
                        video = Path(base, name)
                        if cfg.includes(video):
                            yield video
            else:
                activity.log("目录", f"{root.name} · 请检查 MP 内的目录或视频路径", "warn")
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
            if cfg is not self._options or job.video in self._queue:
                return
            self._queue[job.video] = replace(job, stamp=stamp, due=due, attempt=job.attempt + 1)
            activity = self._activity
        activity.log(
            "重试", f"{job.video.name} · {delays[job.attempt] // 60} 分钟后第 {job.attempt + 1} 次重试"
        )

    def _process(self, cfg, job, batch, groups, saved, report=None):
        """一次只补某个视频缺少的项目，文件变化或重载后立即放弃本轮写入。"""
        video = job.video
        activity = batch.activity
        with self._queue_lock:
            pending = self._queue.get(video)
        if pending and not pending.attempt:
            activity.count("deferred")
            if report:
                report.skip("等待入库文件稳定，请稍后重新扫描")
            return False
        if not cfg.includes(video) or not video.is_file() or not cfg.allows_parent(video):
            if report:
                report.skip("文件已移走或目录超出范围")
            activity.count("skip")
            activity.log("跳过", f"{video.name} · 文件已移走或目录超出范围", "warn")
            return False
        initial = _stamp(video)
        if report:
            report.stamp = initial
            if not initial or (job.choices is not None and job.stamp != initial):
                raise Skip("视频已变更，请重新扫描")
        if job.stamp and job.stamp != initial:
            activity.count("deferred")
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
                activity.count("deferred")
                return False
            target = episode_art(video)
            if report and not report.accepts(target):
                raise Skip("单集图目标已变化，请重新扫描")
            activity.target(target)
            identity = None

            def check(episode):
                nonlocal identity
                identity = episode
                if report:
                    report.verify(target, episode.show_id, episode)

            result = repair(
                video, batch.client, batch.cfg.preview, job.media_id, grouped or cfg.strict, cancelled, check
            )
            if report:
                report.record(target, result, identity.show_id if identity else None, identity)
            results = [(result, target)]
        else:
            results = batch.process(
                video, job.kind, job.media_id, grouped, cancelled, self._record_write, report
            )
        retry = False
        count = 0
        for result, target in results:
            count += 1
            activity.count(result)
            description = f"{video.name} · {item_name(target)}"
            path = target.path if target else video.with_suffix(".jpg")
            notify_path = path.parent if target and target.kind in ("season", "tv") else video
            if result == "saved":
                saved.add(notify_path)
                activity.log("已补", description, "success")
                logger.info(f"已补刮：{path}")
            elif result == "preview":
                activity.log("可补", description)
                logger.info(f"扫描可补：{path}（Jellyfin：{mapped_path(notify_path, cfg.mappings)}）")
            elif result in ("missing", "skip"):
                if result == "missing":
                    activity.log("暂缺", f"{description} · TMDB 暂无可用图片", "warn")
                retry = True
        if not count and not job.choices:
            activity.count("complete")
        return retry

    def _run(self, incoming):
        """定时任务保留同步语义，与面板手动任务共用同一把运行锁。"""
        cfg, activity = self._options, self._activity
        if cfg and self._run_lock.acquire(blocking=False):
            self._execute(cfg, activity, incoming)

    def results(self, page=1, size=30, state="", q=""):
        results = self._results
        return results.page(page, size, state, q) if results else empty_page()

    def request_scan(self):
        """所有手动扫描均只读，不受后台自动补刮开关影响。"""
        return self._start_panel()

    def request_fill(self, payload):
        if not isinstance(payload, dict):
            return {"success": False, "message": "请从扫描结果选择可补项"}
        return self._start_panel(payload)

    def _start_panel(self, payload=None):
        if not self._run_lock.acquire(blocking=False):
            return {"success": False, "message": "已有任务正在运行"}
        launched = False
        try:
            with self._queue_lock:
                cfg, activity = self._options, self._activity
                results = self._results if payload is not None else None
            if not cfg:
                return {"success": False, "message": self._error or "请先启用插件"}
            count = 0
            if payload is None:
                results = ScanResults()
                with self._queue_lock:
                    if cfg is not self._options:
                        return {"success": False, "message": "配置已变化，请刷新后重试"}
                    self._results = results
            elif results:
                count = results.select(payload)
            else:
                return {"success": False, "message": "扫描结果已失效，请重新扫描"}
            thread = Thread(
                target=self._execute,
                args=(cfg, activity, False, results, count),
                daemon=True,
                name="EpisodeStillScan",
            )
            thread.start()
            launched = True
            return {
                "success": True,
                "message": "补刮已启动" if count else "扫描已启动",
                "scan_id": results.summary()["scan_id"],
            }
        except ValueError as err:
            return {"success": False, "message": str(err)}
        except (sqlite3.Error, RuntimeError, OSError):
            if results and payload is None:
                results.finish("启动扫描失败，请重试")
            return {"success": False, "message": "后台任务启动失败，请检查临时存储空间"}
        finally:
            if not launched:
                self._run_lock.release()

    def _execute(self, cfg, activity, incoming, results=None, fill_count=0):
        """进度按视频计数；结果按缺失项目计数，一部剧可能对应多个文件。"""
        started = False
        error = ""
        scanning = results is not None and not fill_count
        # cfg 始终保留原配置对象，用于重载取消检测；任务模式只传递给补刮器。
        readonly = scanning if results is not None else cfg.preview
        try:
            if cfg is not self._options:
                return
            jobs = self._ready(cfg) if incoming else None
            if incoming and not jobs:
                return
            source = "变动复查" if incoming else "定时检查"
            if results:
                source = "按结果补刮" if fill_count else "手动扫描"
            activity.begin(source, readonly)
            started = True
            logger.info(f"开始{source}，模式：{'仅扫描' if readonly else cfg.scope}")
            if fill_count:
                jobs = (
                    Work(video, stamp=stamp, choices=choices) for video, stamp, choices in results.groups()
                )
                total = fill_count
            elif incoming:
                total = len(jobs)
            else:
                # 只遍历一次目录。按结果补刮不走这里，也不加入扫描后出现的新目标。
                videos = []
                for video in self._videos(cfg, activity):
                    videos.append(str(video))
                    activity.update(total=len(videos))
                jobs = (Work(Path(path)) for path in videos)
                total = len(videos)
            activity.update(phase="scrape", current="", action="检查缺失项", total=total)
            if cfg is not self._options:
                return
            groups = set(self.get_data("group_dirs") or [])
            if incoming:
                observed = {str(job.video.parent) for job in jobs if job.grouped}
                if observed - groups:
                    groups.update(observed)
                    self.save_data("group_dirs", sorted(groups))
            saved = set()
            with requests.Session() as session:
                batch = MissingFiles(
                    replace(cfg, preview=readonly),
                    TmdbClient(session, settings, logger),
                    HostRules(logger, cfg.respect, activity.log),
                    logger,
                    activity,
                )
                for index, job in enumerate(jobs):
                    if cfg is not self._options:
                        return
                    activity.focus(job.video)
                    report = Report(results, job.video, job.choices) if results else None
                    try:
                        retry = self._process(cfg, job, batch, groups, saved, report)
                        if job.choices:
                            raise Skip("文件、刮削策略或目录结构已变更，请重新扫描")
                    except StopBatch as err:
                        error = f"本次补刮提前终止：{err}"
                        logger.error(error)
                        activity.count("error")
                        if incoming:
                            for waiting in jobs[index:]:
                                self._retry(cfg, waiting)
                        break
                    except (Skip, OSError) as err:
                        if report:
                            report.skip(reason(err))
                        activity.count("skip")
                        activity.log("跳过", f"{job.video.name} · {reason(err)}", "warn")
                        logger.warning(f"跳过 {job.video.name}：{err}")
                        retry = True
                    if incoming and retry:
                        self._retry(cfg, job)
                    activity.update(processed=index + 1)
            if cfg is self._options and cfg.server and not readonly:
                self._refresh(cfg, sorted(saved), activity)
        except Exception as err:  # noqa: BLE001 - 后台线程异常也需结束进度并隔离异常详情
            # 不把请求异常内容、令牌或文件绝对路径传回浏览器。
            error = reason(err)
            logger.error(f"补刮中断：{error}")
            if started:
                activity.count("error")
        finally:
            try:
                if started and cfg is self._options:
                    if scanning:
                        results.finish(error)
                    logger.info(activity.finish(error))
                    try:
                        self.save_data("panel_v1", activity.snapshot())
                    except Exception:  # noqa: BLE001 - 宿主数据库故障时保留内存记录
                        logger.warning("面板近期记录持久化失败，仍可查看当前运行记录")
            finally:
                self._run_lock.release()

    def _refresh(self, cfg, saved, activity):
        """失败路径持久化，下次补漏无需重新下载。"""
        key = f"pending:{cfg.server}"
        previous = self.get_data(key) or []
        retry = [v for v in previous if cfg.contains(Path(v))]
        paths = list(dict.fromkeys([*retry, *(str(v) for v in saved)]))
        if not paths:
            if previous:
                self.save_data(key, [])
            return
        activity.update(phase="refresh", current="", action="通知 Jellyfin", pending=len(paths))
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
                activity.update(notified=sent, pending=len(paths) - sent)
        except RuntimeError as err:
            activity.log("Jellyfin", f"刷新通知失败 · {len(paths) - sent} 条路径待重试", "warn")
            logger.warning(f"{err}，下次补漏时重试")
        finally:
            if previous != paths[sent:]:
                self.save_data(key, paths[sent:])
        if sent:
            activity.log("Jellyfin", f"已受理 {sent} 条变更路径", "success")
        logger.info(f"Jellyfin {cfg.server} 已受理 {sent}，待重试 {len(paths) - sent}")

    def status(self, logs=True):
        """纯内存读，不在轮询期间扫描磁盘、访问媒体服务器或读取数据库。"""
        with self._queue_lock:
            cfg, watcher, activity = self._options, self._watcher, self._activity
            results = self._results
            queued = len(self._queue)
            first = min(self._queue.values(), key=lambda job: job.due, default=None)
            retries = sum(job.attempt > 0 for job in self._queue.values())
        return {
            **activity.snapshot(logs=logs),
            "results": results.summary() if results else None,
            "version": self.plugin_version,
            "time": int(time.time()),
            "enabled": bool(cfg),
            "error": self._error,
            "preview": cfg.preview if cfg else True,
            "scope": cfg.scope if cfg else "",
            "watcher": watcher.status if watcher else "关闭",
            "roots": len(cfg.roots) if cfg else 0,
            "auto": bool(cfg and cfg.auto),
            "hours": cfg.hours if cfg else 0,
            "delay": cfg.delay if cfg else 0,
            "server": clean(cfg.server) if cfg else "",
            "queued": queued,
            "retries": retries,
            "next": clean(first.video.name) if first else "",
            "wait": max(0, int(first.due - time.monotonic())) if first else 0,
        }

    @staticmethod
    def get_render_mode():
        return "vue", "dist/assets"

    def get_form(self):
        return form.build(list(_servers()), local_libraries(), self._legacy_config)

    def get_page(self):
        """由 Vue 联邦组件 Page 提供实时面板。"""
        return None  # noqa: RET501 - MP Vue 接口约定

    def get_dashboard(self, key="", **kwargs):
        """首页可选的精简进度卡片，不显示日志或启动任务。"""
        return {"cols": 12, "md": 6}, {"title": self.plugin_name, "border": False}, None

    @staticmethod
    def get_command():
        """无需远程指令。"""
        return []

    def get_api(self):
        from .panel import routes

        return routes(self)
