"""MoviePilot v2 单集补图：原生刮削优先，独立检查最终落盘结果。"""

import os
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import requests
from app.core.config import settings
from app.core.event import Event, eventmanager
from app.helper.mediaserver import MediaServerHelper
from app.log import logger
from app.plugins import _PluginBase
from app.schemas.types import EventType, MediaType

from .core import Skip, repair
from .jellyfin import mapped_path, notify, parse_mappings
from .tmdb import StopBatch, TmdbClient


@dataclass(frozen=True)
class Options:
    """每次运行只使用同一份配置；重载时旧任务停止写入。"""

    roots: tuple[Path, ...]
    extensions: frozenset[str]
    preview: bool
    auto: bool
    strict: bool
    hours: int
    server: str
    mappings: list

    @classmethod
    def load(cls, config):
        """只接受明确指定的本地绝对路径，不在路径缺失时扩大扫描范围。"""
        lines = (config.get("paths") or "").splitlines()
        roots = tuple(dict.fromkeys(Path(s.strip()) for s in lines if s.strip()))
        if not roots or any(
            not p.is_absolute() or p.parent == p or ".." in p.parts or "\0" in str(p) for p in roots
        ):
            raise ValueError("请填写 MP 容器内的绝对路径，不能使用根目录或 ..")
        hours = str(config.get("hours", 12))
        if not hours.isdecimal() or not 1 <= int(hours) <= 720:
            raise ValueError("目录补漏间隔需为 1～720 小时的整数")
        return cls(
            roots,
            frozenset(ext.lower() for ext in settings.RMT_MEDIAEXT),
            bool(config.get("preview", True)),
            bool(config.get("auto", True)),
            bool(config.get("strict", False)),
            int(hours),
            config.get("server") or "",
            parse_mappings(config.get("mapping") or ""),
        )

    def includes(self, video: Path) -> bool:
        """先按路径分段检查事件范围，事件线程不访问文件系统。"""
        return (
            video.suffix.lower() in self.extensions
            and ".." not in video.parts
            and any(video.is_relative_to(root) for root in self.roots)
        )

    def allows_parent(self, video: Path) -> bool:
        """拒绝经目录链接越界的事件，允许视频本身是指向下载源的软链接。"""
        return any(
            video == root
            or (video.is_relative_to(root) and video.parent.resolve().is_relative_to(root.resolve()))
            for root in self.roots
        )


def _servers():
    """读取已启用的 Jellyfin 实例，不在插件配置内另存凭据。"""
    return MediaServerHelper().get_services(type_filter="jellyfin")


class EpisodeStillFill(_PluginBase):
    """TMDB 单集补图插件。"""

    plugin_name = "TMDB 单集补图"
    plugin_desc = "入库后延迟检查、指定目录补漏，只补缺失的单集剧照，可按路径通知 Jellyfin 刷新。"
    plugin_icon = "scraper.png"
    plugin_version = "1.0.0"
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
        self._options = None
        self._error = ""
        self._summary = ""

    def init_plugin(self, config: dict | None = None):
        """校验配置，任务全部交给 MP 调度器。"""
        self.stop_service()
        self._error = ""
        self._summary = ""
        if config and config.get("enabled"):
            try:
                self._options = Options.load(config)
            except ValueError as err:
                self._error = str(err)
                logger.error(f"单集补图未启用：{err}")

    def get_state(self):
        """返回启用状态。"""
        return self._options is not None

    def stop_service(self):
        """使当前批次失效，清除等待中的入库事件。"""
        with self._queue_lock:
            self._options = None
            self._queue.clear()

    def get_service(self):
        """这两项计划任务也可以直接在 MP 中手动执行。"""
        cfg = self._options
        if not cfg:
            return []
        jobs = [
            {
                "id": "scan",
                "name": "单集补图 · 目录补漏",
                "trigger": "interval",
                "func": self.scan,
                "kwargs": {"hours": cfg.hours},
            }
        ]
        if cfg.auto:
            jobs.append(
                {
                    "id": "pending",
                    "name": "单集补图 · 入库复查",
                    "trigger": "interval",
                    "func": self.process_pending,
                    "kwargs": {"minutes": 1},
                }
            )
        return jobs

    @eventmanager.register([EventType.TransferComplete, EventType.MetadataScrape])
    def on_transfer(self, event: Event):
        """两个事件都可能早于原生刮削结束，合并相同目标后再延迟复查。"""
        cfg = self._options
        if not cfg or not cfg.auto or not event:
            return
        data = event.event_data or {}
        media = data.get("mediainfo")
        if not media or media.type != MediaType.TV:
            return
        if event.event_type == EventType.TransferComplete:
            transfer = data.get("transferinfo")
            if not transfer or not transfer.success:
                return
            item = transfer.target_item or transfer.target_diritem
            paths = transfer.file_list_new
        else:
            item = data.get("fileitem")
            paths = data.get("file_list")
        if not item or item.storage != "local":
            return
        if item.type == "file":
            paths = [item.path]
        raw_id = str(getattr(media, "tmdb_id", ""))
        show_id = int(raw_id) if raw_id.isdecimal() and len(raw_id) <= 12 else None
        grouped = bool(getattr(media, "episode_group", None))
        due = time.monotonic() + 120
        with self._queue_lock:
            if cfg is not self._options:
                return
            for raw in paths or []:
                if raw and cfg.includes(video := Path(raw)):
                    _, old_id, old_group = self._queue.get(video, (0, None, False))
                    self._queue[video] = (due, show_id or old_id, grouped or old_group)

    def process_pending(self):
        """由 MP 每分钟检查到期任务，空队列不访问 TMDB 和 Jellyfin。"""
        self._run(incoming=True)

    def scan(self):
        """递归检查配置路径，包括历史缺图和上次没有可用剧照的剧集。"""
        self._run(incoming=False)

    def _videos(self, cfg):
        """按照视频扩展名筛选，不跟随子目录链接，不打开视频内容。"""
        for root in cfg.roots:
            if cfg is not self._options:
                return
            if root.is_file() and root.suffix.lower() in cfg.extensions:
                yield root, None, False
            elif root.is_dir():
                for base, dirs, files in os.walk(
                    root, onerror=lambda e: logger.warning(f"目录访问失败：{e}")
                ):
                    if cfg is not self._options:
                        return
                    dirs[:] = [d for d in dirs if not d.startswith((".", "#", "@"))]
                    for name in files:
                        video = Path(base, name)
                        if not name.startswith(".") and video.suffix.lower() in cfg.extensions:
                            yield video, None, False
            else:
                logger.warning(f"请检查 MP 内的目录或视频路径：{root}")

    def _run(self, incoming):
        """扫描与事件互斥；忙时入库任务仍留在队列中。"""
        cfg = self._options
        if not cfg or not self._run_lock.acquire(blocking=False):
            return
        try:
            if incoming:
                now = time.monotonic()
                with self._queue_lock:
                    if cfg is not self._options:
                        return
                    jobs = [(p, sid, group) for p, (due, sid, group) in self._queue.items() if due <= now]
                    for path, _, _ in jobs:
                        del self._queue[path]
                if not jobs:
                    return
            else:
                jobs = self._videos(cfg)
            # 目录补漏没有入库事件的剧集组信息，记住曾使用剧集组的季目录。
            group_dirs = set(self.get_data("group_dirs") or [])
            if incoming:
                observed = {str(video.parent) for video, _, grouped in jobs if grouped}
                if observed - group_dirs:
                    group_dirs.update(observed)
                    self.save_data("group_dirs", sorted(group_dirs))
            stats = Counter()
            saved = []
            logger.info(
                f"开始{'入库复查' if incoming else '目录补漏'}，模式：{'预览' if cfg.preview else '补图'}"
            )
            with requests.Session() as session:
                client = TmdbClient(session, settings, logger)
                for video, show_id, grouped in jobs:
                    if cfg is not self._options:
                        break
                    try:
                        if incoming and not cfg.allows_parent(video):
                            continue
                        if not incoming:
                            with self._queue_lock:
                                if video in self._queue:
                                    continue
                        if not video.is_file():
                            continue
                        strict = grouped or cfg.strict or str(video.parent) in group_dirs
                        result = repair(
                            video,
                            client,
                            cfg.preview,
                            show_id,
                            strict,
                            cancelled=lambda: cfg is not self._options,
                        )
                        stats[result] += 1
                        if result == "saved":
                            saved.append(video)
                            logger.info(f"已补图：{video.with_suffix('.jpg')}")
                        elif result == "preview":
                            logger.info(f"预览可补：{video.name} → {mapped_path(video, cfg.mappings)}")
                    except StopBatch as err:
                        logger.error(f"本次补图提前终止：{err}")
                        stats["error"] += 1
                        break
                    except (Skip, OSError) as err:
                        stats["skip"] += 1
                        logger.warning(f"跳过 {video.name}：{err}")

            summary = (
                f"已有图 {stats['exists']}，可补 {stats['preview']}，已补 {stats['saved']}，"
                f"暂时无图 {stats['missing']}，跳过或失败 {stats['skip'] + stats['error']}"
            )
            if cfg.server and not cfg.preview:
                summary += self._refresh(cfg, saved)
            self._summary = f"{time.strftime('%Y-%m-%d %H:%M:%S')} · {summary}"
            logger.info(self._summary)
        finally:
            self._run_lock.release()

    def _refresh(self, cfg, saved):
        """失败路径单独持久化，再次运行无需重新下载图片。"""
        key = f"pending:{cfg.server}"
        previous = self.get_data(key) or []
        retry = [v for v in previous if cfg.includes(Path(v))]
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
        servers = list(_servers())
        defaults = {
            "enabled": False,
            "preview": True,
            "auto": True,
            "strict": False,
            "hours": 12,
            "paths": "",
            "server": servers[0] if len(servers) == 1 else "",
            "mapping": "",
        }
        switches = [
            ("enabled", "启用插件"),
            ("preview", "仅预览，不写图、不通知"),
            ("auto", "入库后延迟复查"),
            ("strict", "必须核对单集 ID（剧集组推荐）"),
        ]
        return [
            {
                "component": "VForm",
                "content": [
                    {
                        "component": "VRow",
                        "content": [
                            {
                                "component": "VCol",
                                "props": {"cols": 12, "md": 6},
                                "content": [
                                    {
                                        "component": "VSwitch",
                                        "props": {"model": key, "label": label, "color": "primary"},
                                    }
                                ],
                            }
                            for key, label in switches
                        ],
                    },
                    {
                        "component": "VTextarea",
                        "props": {
                            "model": "paths",
                            "label": "补图范围：MP 容器内的剧集目录或单个视频，每行一个绝对路径",
                            "placeholder": "/library/电视剧/示例剧 (2023)/Season 1",
                            "rows": 3,
                        },
                    },
                    {
                        "component": "VTextField",
                        "props": {
                            "model": "hours",
                            "label": "目录补漏间隔（小时）",
                            "type": "number",
                            "min": 1,
                            "max": 720,
                        },
                    },
                    {
                        "component": "VSelect",
                        "props": {
                            "model": "server",
                            "label": "补图成功后通知 Jellyfin",
                            "items": [{"title": "不通知", "value": ""}]
                            + [{"title": v, "value": v} for v in servers],
                        },
                    },
                    {
                        "component": "VTextarea",
                        "props": {
                            "model": "mapping",
                            "label": "路径映射：MP 目录 => Jellyfin 目录，每行一条，相同留空",
                            "placeholder": "/library => /media",
                            "rows": 2,
                        },
                    },
                    {
                        "component": "VAlert",
                        "props": {
                            "type": "info",
                            "variant": "tonal",
                            "text": "保存后可在「定时任务」运行「单集补图 · 目录补漏」。预览只查图；确认后关闭预览再运行。"
                            "已有图片、视频和 NFO 均不改写。服务器列表来自 MP 已启用的 Jellyfin。",
                        },
                    },
                ],
            }
        ], defaults

    def get_page(self):
        """显示最近一批的补图和通知结果。"""
        return [
            {
                "component": "VAlert",
                "props": {
                    "type": "error" if self._error else "info",
                    "text": self._error
                    or self._summary
                    or "尚无本次启动后的运行记录，请查看插件日志或运行目录补漏。",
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
