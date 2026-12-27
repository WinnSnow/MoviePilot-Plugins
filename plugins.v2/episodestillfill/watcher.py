"""只把媒体库变动映射为视频路径；等待、复查和刮削均由插件队列处理。"""

import os
import re
import threading
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

_IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".avif"}
_ART = re.compile(r"(?:season(?:\d+|-?specials)-)?(?:poster|backdrop|fanart|folder|cover|background)")
_HIDDEN = (".", "@", "#", "~", "$RECYCLE.BIN")


def _network(root):
    """兼容不同版本的 MP；手动轮询模式不需要探测挂载。"""
    try:
        from app.utils.system import SystemUtils

        return SystemUtils.is_network_filesystem(root)
    except (ImportError, AttributeError, OSError):
        return False


class DirectoryWatcher:
    """每个独立目录一个监听器，重叠目录合并，同目录单文件共用非递归监听。"""

    def __init__(
        self,
        roots: tuple[Path, ...],
        extensions: frozenset[str],
        mode: str,
        callback,
        logger,
        *,
        ignore=None,
        report=None,
    ):
        self._extensions = extensions
        self._mode = mode
        self._callback = callback
        self._logger = logger
        self._ignore = ignore
        self._report = report
        self._stop = threading.Event()
        self._threads = []
        self._scopes = {}
        for path in sorted(roots, key=lambda p: len(p.parts)):
            if any(not files and path.is_relative_to(base) for base, files in self._scopes.items()):
                continue
            if path.suffix.lower() in extensions:
                self._scopes.setdefault(path.parent, set()).add(path)
            else:
                self._scopes[path] = set()
        self._states = dict.fromkeys(self._scopes, "待启动")

    @property
    def status(self) -> str:
        """聚合监控状态，便于在插件详情中显示实际运行模式。"""
        if self._stop.is_set():
            return "已停止"
        return "，".join(f"{k} {v}" for k, v in Counter(self._states.values()).items())

    def start(self):
        """异步启动，避免在保存配置时同步遍历大型媒体库。"""
        if self._threads or self._stop.is_set():
            return
        for root, files in self._scopes.items():
            worker = threading.Thread(
                target=self._run, args=(root, files), name="EpisodeStillWatch", daemon=True
            )
            worker.start()
            self._threads.append(worker)

    def stop(self):
        """统一通知所有线程停止，总等待时间不超过两秒。"""
        self._stop.set()
        deadline = time.monotonic() + 2
        for worker in self._threads:
            if worker is not threading.current_thread():
                worker.join(timeout=max(0, deadline - time.monotonic()))
        self._threads.clear()

    def _state(self, root, state, level="info"):
        if self._states[root] == state:
            return
        self._states[root] = state
        if self._report:
            self._report("监控", f"{root.name} · {state}", level)

    def _run(self, root, files):
        """监听失效时降级轮询，挂载暂不可用时等待重试。"""
        try:
            from watchfiles import watch
        except (ImportError, OSError):
            self._state(root, "缺少 watchfiles，仅定时补漏", "warn")
            self._logger.warning("未加载 watchfiles，保留定时补漏和 MP 入库事件")
            return
        poll = self._mode == "poll" or _network(root)
        while not self._stop.is_set():
            try:
                if not root.is_dir():
                    raise FileNotFoundError(root)
                for changes in watch(
                    root,
                    recursive=not files,
                    stop_event=self._stop,
                    force_polling=True if poll else None,
                    poll_delay_ms=30000,
                    debounce=1500,
                    step=150,
                    rust_timeout=1000,
                    yield_on_timeout=True,
                    ignore_permission_denied=True,
                ):
                    if self._stop.is_set():
                        return
                    self._state(root, "轮询中" if poll else "监听中")
                    if changes:
                        self._dispatch(root, files, ((change.name, Path(path)) for change, path in changes))
                return
            except (OSError, RuntimeError, ValueError) as err:
                if not poll and not isinstance(err, FileNotFoundError):
                    self._logger.warning(f"目录监听失败，切换轮询：{root}，{err}")
                    self._state(root, "监听失败，切换轮询", "warn")
                    poll = True
                    continue
                self._state(root, "目录不可用，等待重试", "warn")
                self._logger.warning(f"目录监听异常，60 秒后重试：{root}，{err}")
                self._stop.wait(60)

    def _dispatch(self, root, files, changes):
        """先归并同批事件；同目录多个边车变动仅列举一次视频。"""
        real_root = root.resolve()

        @lru_cache(maxsize=256)
        def inside(folder):
            """同一批目录只解析一次，并跳过链接环等不可达路径。"""
            try:
                return folder.resolve().is_relative_to(real_root)
            except (OSError, RuntimeError):
                return False

        videos = set()
        names = defaultdict(set)
        shared = set()
        moved = set()
        for kind, path in changes:
            if self._stop.is_set():
                return
            if not path.is_relative_to(root) or any(
                s.startswith(_HIDDEN) for s in path.relative_to(root).parts
            ):
                continue
            if path == root and kind == "deleted":
                raise FileNotFoundError(root)
            suffix = path.suffix.lower()
            if suffix in self._extensions and kind != "deleted":
                videos.add(path)
            elif suffix == ".nfo" or (suffix in _IMAGES and kind == "deleted"):
                if not inside(path.parent):
                    continue
                if suffix == ".nfo" and kind != "deleted" and self._ignore and self._ignore(path):
                    continue
                stem = path.stem.casefold()
                folder = path.parent
                if suffix in _IMAGES and folder.name == "metadata" and folder != root:
                    folder = folder.parent
                if stem in {"tvshow", "season", "movie"} or _ART.fullmatch(stem):
                    shared.add(folder)
                else:
                    names[folder].add(stem)
                    if suffix in _IMAGES:
                        names[folder].add(
                            re.sub("-(thumb|poster|fanart|backdrop|folder|cover|background)$", "", stem)
                        )
            elif (
                kind == "added"
                and suffix not in _IMAGES
                and not files
                and path.is_dir()
                and not path.is_symlink()
                and inside(path)
            ):
                moved.add(path)

        for directory in moved | shared:
            if any(parent in moved for parent in directory.parents):
                continue
            # 整目录移入要展开；剧级海报、NFO 只关联本级和下一层季目录。
            for base, dirs, entries in os.walk(directory):
                if self._stop.is_set():
                    return
                folder = Path(base)
                if files or (directory not in moved and folder != directory):
                    dirs.clear()
                else:
                    dirs[:] = [d for d in dirs if not d.startswith(_HIDDEN)]
                videos.update(
                    folder / name for name in entries if Path(name).suffix.lower() in self._extensions
                )
        for folder, stems in names.items():
            if folder.is_dir():
                videos.update(p for p in folder.iterdir() if p.stem.casefold() in stems)

        for video in sorted(videos):
            if self._stop.is_set():
                return
            if files and video not in files:
                continue
            if (
                video.name.startswith(_HIDDEN)
                or video.suffix.lower() not in self._extensions
                or video.stem.casefold().endswith((".part", ".tmp", ".partial", ".download"))
            ):
                continue
            if inside(video.parent) and video.is_file():
                self._callback(video)
