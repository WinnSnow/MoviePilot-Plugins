"""插件自己的运行快照与有界日志。不读取 MP 系统日志或请求参数。"""

import re
import time
from collections import deque
from threading import Lock

from .core import Skip

LIMIT = 120
_SECRET = re.compile(r"(?i)https?://\S+|(?:api[_-]?key|access[_-]?token|token|authorization)\s*[:=].*")


def clean(text):
    """文件名按纯文本显示，过滤控制字符、URL 和可能的鉴权字段。"""
    return _SECRET.sub("[已隐藏]", " ".join(str(text).split()))[:320]


def reason(err):
    """仅显示插件生成的 Skip 原因，不回传请求、系统路径或第三方异常正文。"""
    if isinstance(err, Skip):
        return clean(err)
    if isinstance(err, OSError):
        return f"文件访问失败（{type(err).__name__}）"
    return f"任务异常（{type(err).__name__}）"


def item_name(target):
    if not target:
        return "单集剧照"
    kind = {"movie": "电影", "tv": "剧集", "season": "季", "episode": "单集"}[target.kind]
    field = {"poster": "海报", "backdrop": "背景图", "thumb": "剧照", "nfo": " NFO"}[target.field]
    return kind + field


class Activity:
    """锁仅保护内存更新。每轮配置用独立对象，旧线程不会更新新面板。"""

    def __init__(self, previous=None):
        self._lock = Lock()
        previous = previous if isinstance(previous, dict) else {}
        self._events = deque(maxlen=LIMIT)
        logs = previous.get("logs")
        for row in logs[-LIMIT:] if isinstance(logs, list) else []:
            if (
                isinstance(row, dict)
                and isinstance(row.get("id"), int)
                and isinstance(row.get("at"), int)
                and all(isinstance(row.get(k), str) for k in ("message", "level", "kind"))
            ):
                self._events.append(row)
        # 状态只恢复已结束的批次，残缺记录不能让面板卡在「运行中」。
        self._batch = None
        batch = previous.get("batch")
        if (
            isinstance(batch, dict)
            and batch.get("phase") in ("done", "error")
            and isinstance(batch.get("counts"), dict)
            and batch.get("finished")
            and all(isinstance(batch.get(k), int) for k in ("started", "finished", "processed", "total"))
            and isinstance(batch.get("source"), str)
            and isinstance(batch.get("preview"), bool)
        ):
            self._batch = batch
        self._seq = self._events[-1]["id"] if self._events else 0

    def log(self, kind, text, level="info"):
        message = clean(text)
        with self._lock:
            self._seq += 1
            self._events.append(
                {"id": self._seq, "at": int(time.time()), "kind": kind, "message": message, "level": level}
            )

    def begin(self, source, preview):
        with self._lock:
            self._batch = {
                "source": source,
                "preview": preview,
                "started": int(time.time()),
                "finished": None,
                "phase": "discover",
                "current": "",
                "action": "枚举媒体文件",
                "processed": 0,
                "total": 0,
                "counts": {},
                "notified": 0,
                "pending": 0,
                "error": "",
            }
        self.log("任务", f"开始{source} · {'仅扫描' if preview else '仅补缺失'}")

    def update(self, **values):
        with self._lock:
            self._batch.update(values)

    def count(self, key):
        with self._lock:
            counts = self._batch["counts"]
            counts[key] = counts.get(key, 0) + 1

    def focus(self, video):
        self.update(current=clean(video.name), action="核对媒体身份和本地文件")

    def target(self, target):
        self.update(action=item_name(target))

    def finish(self, error=""):
        self.update(
            finished=int(time.time()),
            phase="error" if error else "done",
            current="",
            action="",
            error=clean(error),
        )
        batch = self.snapshot(logs=False)["batch"]
        stats = batch["counts"]
        summary = (
            f"{batch['source']}：已检查 {batch['processed']}/{batch['total']} 个视频，"
            f"无需补刮 {stats.get('complete', 0) + stats.get('exists', 0)}，"
            f"可补 {stats.get('preview', 0)}，已补 {stats.get('saved', 0)}，"
            f"源端暂缺 {stats.get('missing', 0)}，跳过或失败 {stats.get('skip', 0) + stats.get('error', 0)}"
        )
        if error:
            summary = f"{error}；{summary}"
        self.log("中断" if error else "完成", summary, "error" if error else "info")
        return summary

    def snapshot(self, logs=True):
        with self._lock:
            batch = self._batch
            return {
                "batch": dict(batch, counts=batch["counts"].copy()) if batch else None,
                "logs": list(self._events) if logs else [],
            }
