"""目录监控的路径归并、挂载模式和真实本地监控测试。"""

import importlib.util
import sys
import time
import unittest
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill"))
from watcher import DirectoryWatcher


class WatcherTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "library"
        self.show = self.root / "示例剧"
        self.season = self.show / "Season 1"
        self.season.mkdir(parents=True)
        self.video = self.season / "S01E01.mkv"
        self.second = self.season / "S01E02.STRM"
        self.video.touch()
        self.second.touch()
        self.found = []
        self.monitor = self.build((self.root,))

    def build(self, roots, mode="auto", callback=None, ignore=None):
        watcher = DirectoryWatcher(
            roots, frozenset({".mkv", ".strm"}), mode, callback or self.found.append, Mock(), ignore=ignore
        )
        self.addCleanup(watcher.stop)
        return watcher

    def test_deduplicates_and_ignores_outputs(self):
        self.monitor._dispatch(
            self.root,
            set(),
            [
                ("added", self.video),
                ("modified", self.video),
                ("added", self.video.with_suffix(".nfo")),
                ("deleted", self.season / "S01E01-thumb.jpg"),
                ("added", self.second.with_suffix(".jpg")),
                ("modified", self.season / "poster.png"),
                ("deleted", self.second),
                ("added", self.season / "S01E02.srt"),
            ],
        )
        self.assertEqual(self.found, [self.video])

    def test_related_sidecars(self):
        for change in ["added", "modified", "deleted"]:
            self.found.clear()
            self.monitor._dispatch(self.root, set(), [(change, self.video.with_suffix(".nfo"))])
            self.assertEqual(self.found, [self.video])
        for path in (
            self.show / "tvshow.nfo",
            self.show / "poster.jpg",
            self.season / "season.nfo",
            self.show / "season01-poster.jpg",
            self.season / "fanart.webp",
        ):
            with self.subTest(path=path):
                self.found.clear()
                self.monitor._dispatch(self.root, set(), [("deleted", path)])
                self.assertCountEqual(self.found, [self.video, self.second])

    def test_own_nfo_ignored_but_deletion_handled(self):
        ignore = Mock(return_value=True)
        watcher = self.build((self.root,), ignore=ignore)
        path = self.show / "tvshow.nfo"
        watcher._dispatch(self.root, set(), [("modified", path)])
        self.assertFalse(self.found)
        ignore.assert_called_once_with(path)
        watcher._dispatch(self.root, set(), [("deleted", path)])
        self.assertCountEqual(self.found, [self.video, self.second])

    def test_moved_directory_and_ignored_paths(self):
        other = self.root.parent / "other"
        other.mkdir()
        (other / "outside.mkv").touch()
        link = self.season / "link"
        link.symlink_to(other, target_is_directory=True)
        hidden = self.season / ".temp"
        hidden.mkdir()
        (hidden / "hidden.mkv").touch()
        (self.season / "unready.part.mkv").touch()
        self.monitor._dispatch(
            self.root,
            set(),
            [
                ("added", self.show),
                ("added", self.season),
                ("added", hidden / "hidden.mkv"),
                ("added", link / "outside.mkv"),
                ("modified", link / "movie.nfo"),
                ("modified", other / "outside.mkv"),
                ("added", link),
            ],
        )
        self.assertCountEqual(self.found, [self.video, self.second])

    def test_overlap_and_single_file(self):
        watcher = self.build((self.root, self.show, self.video))
        self.assertEqual(watcher._scopes, {self.root: set()})
        single = self.build((self.video,))
        self.assertEqual(single._scopes, {self.season: {self.video}})
        single._dispatch(
            self.season,
            {self.video},
            [
                ("added", self.second),
                ("deleted", self.season / "backdrop.jpg"),
            ],
        )
        self.assertEqual(self.found, [self.video])

    def test_missing_dependency(self):
        with patch.dict(sys.modules, {"watchfiles": None}):
            self.monitor._run(self.root, set())
        self.assertIn("缺少 watchfiles", self.monitor.status)

    def test_poll_and_auto_network(self):
        for mode in ("poll", "auto"):
            watcher = self.build((self.video,), mode=mode)
            watch = Mock(return_value=[set()])
            with (
                patch.dict(sys.modules, {"watchfiles": SimpleNamespace(watch=watch)}),
                patch("watcher._network", return_value=True),
            ):
                watcher._run(self.season, {self.video})
            self.assertTrue(watch.call_args.kwargs["force_polling"])
            self.assertFalse(watch.call_args.kwargs["recursive"])
            self.assertEqual(watch.call_args.kwargs["poll_delay_ms"], 30000)
            self.assertIn("轮询中", watcher.status)

    @unittest.skipUnless(importlib.util.find_spec("watchfiles"), "未安装宿主依赖 watchfiles")
    def test_real_directory_and_shutdown(self):
        results = Queue()
        watcher = self.build((self.root,), callback=results.put)
        with (
            patch.dict("os.environ", {"WATCHFILES_FORCE_POLLING": "false"}),
            patch("watcher._network", return_value=False),
        ):
            watcher.start()
            watcher.start()
            self.assertEqual(len(watcher._threads), 1)
            worker = watcher._threads[0]
            deadline = time.monotonic() + 5
            while "监听中" not in watcher.status and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertIn("监听中", watcher.status)
            added = self.season / "新增.mkv"
            added.write_bytes(b"dummy")
            self.assertEqual(results.get(timeout=5), added)
            watcher.stop()
            self.assertFalse(worker.is_alive())
            self.assertEqual(watcher.status, "已停止")
