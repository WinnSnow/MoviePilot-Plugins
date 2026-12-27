"""模拟 MP 服务和事件，真实读写隔离目录，无需运行 MP 或连接外部服务。"""

import json
import sys
import unittest
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread, current_thread
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from PIL import Image


class PluginBase:
    def __init__(self):
        self.data = {}

    def save_data(self, key, value):
        self.data[key] = value

    def get_data(self, key):
        return self.data.get(key)


class PluginTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "示例剧 (2023)"
        self.video = self.root / "Season 1" / "示例剧 - S01E173.mkv"
        self.video.parent.mkdir(parents=True)
        self.video.touch()
        (self.root / "tvshow.nfo").write_text("<tvshow><tmdbid>101</tmdbid></tvshow>")
        self.jpg = self.video.with_suffix(".jpg")
        self.config = {
            "enabled": True,
            "paths": str(self.root),
            "preview": False,
            "auto": True,
            "server": "家庭",
            "mapping": f"{self.root} => /tv",
            "hours": 12,
        }

        self.jf = Mock()
        self.jf.post_data.return_value = NS(status_code=204, content=b"")
        helper = Mock()
        helper.return_value.get_services.return_value = {"家庭": NS(instance=self.jf)}
        settings = NS(
            RMT_MEDIAEXT=[".mkv", ".strm"],
            TMDB_API_DOMAIN="api.invalid",
            TMDB_API_KEY="test",
            TMDB_IMAGE_URL=lambda p: "https://img.invalid" + p,
            PROXY=None,
            NORMAL_USER_AGENT="test",
        )
        self.events = NS(TransferComplete="transfer.complete", MetadataScrape="metadata.scrape")
        self.media = NS(TV="电视剧", MOVIE="电影")
        modules = {
            "app.core.config": NS(settings=settings),
            "app.core.event": NS(Event=NS, eventmanager=NS(register=lambda event: lambda fn: fn)),
            "app.helper.mediaserver": NS(MediaServerHelper=helper),
            "app.log": NS(logger=Mock()),
            "app.plugins": NS(_PluginBase=PluginBase),
            "app.schemas.types": NS(EventType=self.events, MediaType=self.media),
        }
        self.enterContext(patch.dict("sys.modules", modules))
        root = Path(__file__).resolve().parents[1]
        with patch.object(sys, "path", [str(root / "plugins.v2"), *sys.path]):
            import episodestillfill as plugin

        buf = BytesIO()
        Image.new("RGB", (640, 360), "blue").save(buf, "JPEG")
        self.lookup = self.enterContext(patch.object(plugin.TmdbClient, "lookup", return_value="/i.jpg"))
        self.download = self.enterContext(
            patch.object(plugin.TmdbClient, "download", return_value=buf.getvalue())
        )
        self.plugin = plugin.EpisodeStillFill()
        self.addCleanup(self.plugin.stop_service)
        self.plugin.init_plugin(self.config)

    def test_services_and_form(self):
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / "package.v2.json").read_text())[type(self.plugin).__name__]
        self.assertEqual(manifest["version"], self.plugin.plugin_version)
        self.assertEqual(manifest["name"], self.plugin.plugin_name)
        services = self.plugin.get_service()
        self.assertIn(self.plugin.scan, [s["func"] for s in services])
        self.assertIn(self.plugin.process_pending, [s["func"] for s in services])
        _, defaults = self.plugin.get_form()
        self.assertTrue(self.config.keys() <= defaults.keys())
        self.assertTrue(defaults["preview"])
        self.assertFalse(defaults["enabled"])
        self.assertEqual(defaults["server"], "家庭")

    def test_unsafe_root_or_invalid_mapping_disables_plugin(self):
        for data in ({"paths": ""}, {"paths": "/"}, {"paths": "relative"}, {"mapping": "/x => ../y"}):
            with self.subTest(data=data):
                self.plugin.init_plugin(self.config | data)
                self.assertFalse(self.plugin.get_state())
                self.assertEqual(self.plugin.get_service(), [])
                self.plugin.scan()
                self.lookup.assert_not_called()

    def test_single_file_and_optional_jellyfin(self):
        other = self.video.with_name("示例剧 - S01E174.mkv")
        other.touch()
        self.plugin.init_plugin(self.config | {"paths": str(self.video), "server": ""})
        self.plugin.scan()
        self.assertTrue(self.jpg.exists())
        self.assertFalse(other.with_suffix(".jpg").exists())
        self.jf.post_data.assert_not_called()

    def test_ignore_stale_failures_after_scope_change(self):
        self.jf.post_data.return_value = NS(status_code=500)
        self.plugin.scan()
        self.plugin.init_plugin(self.config | {"paths": str(self.root / "Season 2")})
        self.plugin.scan()
        self.jf.post_data.assert_called_once()

    def test_batch_only_successfully_filled_episodes(self):
        other = self.video.with_name("示例剧 - S01E174.mkv")
        other.touch()
        self.video.with_name("示例剧 - S01E175.mkv").touch()
        self.lookup.side_effect = lambda ep: "/i.jpg" if ep.number != 175 else None
        self.plugin.scan()
        self.jf.post_data.assert_called_once()
        updates = json.loads(self.jf.post_data.call_args.kwargs["data"])["Updates"]
        self.assertCountEqual(
            [entry["Path"] for entry in updates],
            ["/tv/Season 1/示例剧 - S01E173.mkv", "/tv/Season 1/示例剧 - S01E174.mkv"],
        )

    @patch("episodestillfill.time.monotonic", return_value=1000)
    def test_known_group_needs_episode_id_even_in_later_scans(self, clock):
        event = NS(
            event_type=self.events.MetadataScrape,
            event_data={
                "mediainfo": NS(type=self.media.TV, tmdb_id=101, episode_group="example"),
                "fileitem": NS(type="dir", path=str(self.root), storage="local"),
                "file_list": [str(self.video)],
            },
        )
        self.plugin.on_transfer(event)
        self.plugin.scan()
        clock.return_value = 1200
        self.plugin.process_pending()
        self.plugin.init_plugin(self.config)
        self.plugin.scan()
        self.lookup.assert_not_called()
        self.assertFalse(self.jpg.exists())

    def test_preview_then_scan_twice(self):
        self.plugin.init_plugin(dict(self.config, preview=True))
        self.plugin.scan()
        self.lookup.assert_called_once()
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()
        self.assertFalse(self.jpg.exists())
        self.plugin.init_plugin(self.config)
        self.plugin.scan()
        self.plugin.scan()
        self.assertTrue(self.jpg.is_file())
        self.download.assert_called_once()
        self.jf.post_data.assert_called_once()
        self.assertEqual(
            json.loads(self.jf.post_data.call_args.kwargs["data"]),
            {"Updates": [{"Path": "/tv/Season 1/示例剧 - S01E173.mkv", "UpdateType": "Modified"}]},
        )

    def test_failed_notification_retries_without_download(self):
        self.jf.post_data.side_effect = [NS(status_code=503), NS(status_code=204, content=b"")]
        self.plugin.scan()
        self.assertTrue(self.jpg.exists())
        self.plugin.scan()
        self.plugin.scan()
        self.download.assert_called_once()
        self.assertEqual(self.jf.post_data.call_count, 2)
        self.assertEqual(*self.jf.post_data.call_args_list)

    @patch("episodestillfill.time.monotonic", return_value=1000)
    def test_delayed_transfer_confined_to_configured_paths(self, clock):
        other = self.root.with_name(self.root.name + "2") / self.video.name
        other.parent.mkdir()
        other.touch()
        for video in (other, self.video):
            transfer = NS(
                success=True,
                file_list_new=[str(video)],
                need_scrape=True,
                target_item=NS(storage="local", type="file", path=str(video)),
                target_diritem=NS(storage="local", type="dir", path=str(video.parent)),
            )
            self.plugin.on_transfer(
                NS(
                    event_type=self.events.TransferComplete,
                    event_data={
                        "mediainfo": NS(type=self.media.TV, tmdb_id=101, episode_group=None),
                        "transferinfo": transfer,
                    },
                )
            )
        clock.return_value = 1119
        self.plugin.process_pending()
        self.lookup.assert_not_called()
        clock.return_value = 1121
        self.plugin.process_pending()
        self.lookup.assert_called_once()
        self.assertTrue(self.jpg.exists())
        self.assertFalse(other.with_suffix(".jpg").exists())

    def test_legacy_and_new_install_defaults(self):
        self.assertEqual(self.plugin.get_form()[1]["scope"], "episode")
        self.assertEqual(self.plugin.get_form()[1]["watch"], "off")
        self.plugin.init_plugin(None)
        _, defaults = self.plugin.get_form()
        self.assertEqual(defaults["scope"], "all")
        self.assertEqual(defaults["watch"], "auto")
        self.assertTrue(defaults["preview"])
        self.assertTrue(defaults["respect"])

    def test_reenable_disabled_legacy_config_keeps_old_scope(self):
        old = self.config | {"enabled": False}
        self.plugin.init_plugin(old)
        self.assertFalse(self.plugin.get_state())
        _, defaults = self.plugin.get_form()
        self.plugin.init_plugin(defaults | old | {"enabled": True})
        self.assertEqual(self.plugin._options.scope, "episode")
        self.assertEqual(self.plugin._options.watch, "off")
        self.assertFalse(self.plugin._options.respect)
        self.assertFalse(self.plugin._options.preview)
        self.assertEqual(self.plugin._options.server, "家庭")

    def _mp_event(self, path, movie=False, identity=101):
        self.plugin.on_transfer(
            NS(
                event_type=self.events.MetadataScrape,
                event_data={
                    "mediainfo": NS(
                        type=self.media.MOVIE if movie else self.media.TV,
                        tmdb_id=identity,
                        episode_group=None,
                    ),
                    "fileitem": NS(type="dir", path=str(path.parent), storage="local"),
                    "file_list": [str(path)],
                },
            )
        )

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_movie_events_smart_scan_and_refresh(self, clock):
        movie = self.root / "电影 (2026)" / "电影 (2026).mkv"
        movie.parent.mkdir()
        movie.touch()
        self.plugin.init_plugin(self.config | {"scope": "all", "watch": "off", "delay": 30})
        self._mp_event(movie, movie=True, identity=77)
        clock.return_value = 534
        with patch(
            "episodestillfill.TmdbClient._get",
            return_value={
                "id": 77,
                "title": "电影",
                "poster_path": "/poster.jpg",
                "backdrop_path": "/bg.jpg",
            },
        ) as get:
            self.plugin.process_pending()
            get.assert_called_once_with("https://api.invalid/3/movie/77", api=True)
        self.assertTrue((movie.parent / "poster.jpg").exists())
        self.assertTrue((movie.parent / "backdrop.jpg").exists())
        self.assertIn("<tmdbid>77</tmdbid>", movie.with_suffix(".nfo").read_text())
        self.assertEqual(self.download.call_count, 2)
        self.jf.post_data.assert_called_once()
        updates = json.loads(self.jf.post_data.call_args.kwargs["data"])["Updates"]
        self.assertEqual([u["Path"] for u in updates], ["/tv/电影 (2026)/电影 (2026).mkv"])

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_debounce_watch_merge_and_inflight_guard(self, clock):
        with patch("episodestillfill.DirectoryWatcher") as watcher:
            self.plugin.init_plugin(
                self.config | {"scope": "images", "watch": "auto", "delay": 30, "paths": str(self.video)}
            )
            changed = watcher.call_args.args[3]
            changed(self.video)
            self._mp_event(self.video)
            clock.return_value = 524
            changed(self.video)
            self.assertEqual(self.plugin._queue[self.video].media_id, 101)
            self.assertEqual(len(self.plugin._queue), 1)
            clock.return_value = 531
            self.plugin.process_pending()
            self.plugin.scan()
            self.lookup.assert_not_called()
            self.video.write_bytes(b"still copying")
            clock.return_value = 555
            self.plugin.process_pending()
            self.lookup.assert_not_called()
            clock.return_value = 586
            self.plugin.process_pending()
            self.assertTrue(self.jpg.exists())
            self.jf.post_data.assert_called_once()
            self.plugin.stop_service()
            watcher.return_value.stop.assert_called_once()
            changed(self.video)
            self.assertFalse(self.plugin._queue)

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_replace_pending_movie_does_not_inherit_media_id(self, clock):
        with patch("episodestillfill.DirectoryWatcher") as watcher:
            self.plugin.init_plugin(self.config | {"scope": "all", "watch": "auto"})
            changed = watcher.call_args.args[3]
            changed(self.video)
            self._mp_event(self.video)
            self.video.rename(self.video.with_suffix(".old"))
            self.video.touch()
            changed(self.video)
            self.assertIsNone(self.plugin._queue[self.video].media_id)

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_retry_no_image_then_available(self, clock):
        self.plugin.init_plugin(self.config | {"scope": "images", "paths": str(self.video), "delay": 30})
        self.lookup.side_effect = [None, "/now.jpg"]
        self._mp_event(self.video)
        clock.return_value = 530
        self.plugin.process_pending()
        self.jf.post_data.assert_not_called()
        clock.return_value = 1429
        self.plugin.process_pending()
        self.lookup.assert_called_once()
        clock.return_value = 1430
        self.plugin.process_pending()
        self.assertTrue(self.jpg.exists())
        self.jf.post_data.assert_called_once()
        self.assertFalse(self.plugin._queue)

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_native_finishes_during_wait_no_requests_or_refresh(self, clock):
        self.plugin.init_plugin(self.config | {"scope": "all", "paths": str(self.video)})
        self._mp_event(self.video)
        self.video.with_suffix(".nfo").write_text("<episodedetails><tmdbid>202</tmdbid></episodedetails>")
        self.jpg.write_bytes(b"native")
        clock.return_value = 622
        with patch("episodestillfill.TmdbClient._get") as get:
            self.plugin.process_pending()
            get.assert_not_called()
        self.lookup.assert_not_called()
        self.jf.post_data.assert_not_called()
        self.assertEqual(self.jpg.read_bytes(), b"native")

    def test_full_tv_fallback_remembers_nfo_and_refreshes_changed_paths(self):
        with (
            patch("episodestillfill.DirectoryWatcher") as watcher,
            patch("episodestillfill.TmdbClient._get") as get,
        ):
            self.plugin.init_plugin(self.config | {"scope": "all", "watch": "auto"})
            get.side_effect = [
                {"id": 202, "name": "单集", "season_number": 1, "episode_number": 173},
                {"id": 303, "name": "季", "season_number": 1, "poster_path": "/season.jpg"},
                {"id": 101, "name": "剧", "poster_path": "/tv.jpg", "backdrop_path": "/background.jpg"},
            ]
            self.plugin.scan()
            self.plugin.scan()
            self.assertEqual(get.call_count, 3)
            self.jf.post_data.assert_called_once()
            updates = json.loads(self.jf.post_data.call_args.kwargs["data"])["Updates"]
            self.assertCountEqual(
                [u["Path"] for u in updates], ["/tv", "/tv/Season 1", "/tv/Season 1/示例剧 - S01E173.mkv"]
            )
            own = self.video.with_suffix(".nfo")
            ignored = watcher.call_args.kwargs["ignore"]
            self.assertTrue(ignored(own))
            own.write_text("<episodedetails/>")
            self.assertFalse(ignored(own))

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_selected_roots_merge_and_wait_for_mp(self, clock):
        self.plugin.init_plugin(
            self.config
            | {"scope": "images", "libraries": [str(self.root)], "paths": str(self.video), "delay": 30}
        )
        self.assertEqual(self.plugin._options.roots, (self.root,))
        self._mp_event(self.video)
        clock.return_value = 600
        with patch("episodestillfill.native_busy", return_value=True):
            self.plugin.process_pending()
            self.assertIn(self.video, self.plugin._queue)
            self.lookup.assert_not_called()
        self.jpg.write_bytes(b"mp")
        with (
            patch("episodestillfill.native_busy", return_value=False),
            patch("episodestillfill.TmdbClient.artwork", return_value=None),
        ):
            self.plugin.process_pending()
        self.lookup.assert_not_called()
        self.assertEqual(self.jpg.read_bytes(), b"mp")

    def test_monitor_only_real_file_ends_in_one_notification(self):
        import importlib.util
        import time

        if not importlib.util.find_spec("watchfiles"):
            self.skipTest("缺少宿主依赖 watchfiles")
        with patch("episodestillfill.watcher._network", return_value=False):
            self.plugin.init_plugin(
                self.config
                | {"scope": "all", "watch": "auto", "auto": False, "paths": str(self.video), "delay": 30}
            )
            end = time.monotonic() + 5
            while time.monotonic() < end and "监听中" not in self.plugin._watcher.status:
                time.sleep(0.05)
            self.assertIn("监听中", self.plugin._watcher.status)
            self.assertIn(self.plugin.process_pending, [j["func"] for j in self.plugin.get_service()])
            self.video.write_bytes(b"copy")
            end = time.monotonic() + 5
            while time.monotonic() < end and not self.plugin._queue:
                time.sleep(0.05)
            self.assertIn(self.video, self.plugin._queue)
            due = self.plugin._queue[self.video].due
            with (
                patch("episodestillfill.time.monotonic", return_value=due + 1),
                patch(
                    "episodestillfill.TmdbClient.episode_detail",
                    return_value={"id": 202, "season_number": 1, "episode_number": 173, "name": "新一集"},
                ),
            ):
                self.plugin.process_pending()
            self.assertTrue(self.jpg.is_file())
            self.assertTrue(self.video.with_suffix(".nfo").is_file())
            time.sleep(0.65)
            self.assertFalse(self.plugin._queue)
            self.jf.post_data.assert_called_once()

    @contextmanager
    def _paused_scan(self, operation):
        """以后台目录任务运行，暂停首个 TMDB 操作，在任务未完成时读取状态。"""
        entered, release = Event(), Event()
        worker = None

        def wait_for_panel(*args, **kwargs):
            nonlocal worker
            worker = current_thread()
            entered.set()
            if not release.wait(5):
                raise TimeoutError("面板未及时读取状态")
            return operation.return_value

        operation.side_effect = wait_for_panel
        try:
            Thread(target=self.plugin.scan, daemon=True).start()
            self.assertTrue(entered.wait(3))
            yield self.plugin.status()["batch"]
        finally:
            release.set()
            if worker:
                worker.join(5)
                self.assertFalse(worker.is_alive())
            operation.side_effect = None

    def test_panel_current_smart_target_and_separate_item_counts(self):
        folder = self.root.with_name("示例电影 (2026) {tmdb-77}")
        folder.mkdir()
        movie = folder / "示例电影.mkv"
        movie.touch()
        self.plugin.init_plugin(self.config | {"scope": "all", "paths": str(folder)})
        detail = {"id": 77, "title": "示例电影", "poster_path": "/p.jpg", "backdrop_path": "/b.jpg"}
        with (
            patch("episodestillfill.TmdbClient._get", return_value=detail),
            self._paused_scan(self.download) as live,
        ):
            self.assertEqual(live["phase"], "scrape")
            self.assertEqual(live["current"], movie.name)
            self.assertIn("电影海报", live["action"])
            self.assertEqual((live["processed"], live["total"]), (0, 1))
            self.assertEqual(live["counts"]["saved"], 1)
            self.assertTrue(movie.with_suffix(".nfo").is_file())
        final = self.plugin.status()["batch"]
        self.assertEqual(final["phase"], "done")
        self.assertEqual((final["processed"], final["total"]), (1, 1))
        self.assertEqual(final["counts"]["saved"], 3)
        self.assertEqual(final["notified"], 1)
        self.assertEqual(final["current"], "")
        self.assertEqual(live["counts"]["saved"], 1, "旧快照不应被后续写入修改")

    def test_panel_scan_serializes_with_scheduler(self):
        with self._paused_scan(self.lookup) as live:
            self.assertEqual(live["current"], self.video.name)
            self.assertEqual(live["action"], "单集剧照")
            self.assertFalse(self.plugin.request_scan()["success"])
            self.plugin.scan()
            self.lookup.assert_called_once()
        self.assertTrue(self.jpg.is_file())
        self.jf.post_data.assert_called_once()
        self.plugin.init_plugin(None)
        self.assertFalse(self.plugin.request_scan()["success"])

    def test_panel_reload_while_scraping_drops_old_result(self):
        with self._paused_scan(self.lookup):
            self.plugin.init_plugin(self.config | {"preview": True})
            self.assertIsNone(self.plugin.status()["batch"])
        self.assertIsNone(self.plugin.status()["batch"])
        self.assertIsNone(self.plugin.get_data("panel_v1"))
        self.assertFalse(self.jpg.exists())
        self.jf.post_data.assert_not_called()
        self.plugin.scan()
        self.assertEqual(self.plugin.status()["batch"]["counts"], {"preview": 1})

    @patch("episodestillfill.time.monotonic", return_value=1000)
    def test_panel_stop_batch_keeps_partial_progress_and_retries(self, clock):
        from episodestillfill import StopBatch

        other = self.video.with_name("示例剧 - S01E174.mkv")
        other.touch()
        self._mp_event(self.video)
        self._mp_event(other)
        self.lookup.side_effect = ["/i.jpg", StopBatch("TMDB 接口 HTTP 429")]
        clock.return_value = 1120
        self.plugin.process_pending()
        status = self.plugin.status()
        batch = status["batch"]
        self.assertEqual(batch["phase"], "error")
        self.assertEqual((batch["processed"], batch["total"]), (1, 2))
        self.assertEqual(batch["counts"], {"saved": 1, "error": 1})
        self.assertEqual(batch["current"], "")
        self.assertIn("429", batch["error"])
        self.assertEqual((status["queued"], status["retries"]), (1, 1))
        self.assertEqual(status["next"], other.name)
        self.assertEqual(status["wait"], 900)
        self.assertEqual(status["logs"][-1]["level"], "error")

    def test_panel_preview_persists_completed_batch_without_replaying_task(self):
        self.plugin.init_plugin(self.config | {"preview": True})
        self.plugin.scan()
        before = self.plugin.status()
        self.assertTrue(before["batch"]["preview"])
        self.assertEqual(before["batch"]["counts"], {"preview": 1})
        self.assertFalse(self.jpg.exists())
        self.jf.post_data.assert_not_called()
        self.plugin.init_plugin(self.config)
        after = self.plugin.status()
        self.assertFalse(after["preview"])
        self.assertEqual(after["batch"], before["batch"])
        self.assertIn(before["logs"][-1], after["logs"])
        self.assertGreater(after["logs"][-1]["id"], before["logs"][-1]["id"])
        self.assertEqual(self.plugin.status(logs=False)["logs"], [])
        self.lookup.assert_called_once()

    def test_panel_empty_library_and_invalid_settings(self):
        empty = self.root / "空目录"
        empty.mkdir()
        self.plugin.init_plugin(self.config | {"paths": str(empty)})
        self.plugin.scan()
        batch = self.plugin.status()["batch"]
        self.assertEqual((batch["phase"], batch["processed"], batch["total"]), ("done", 0, 0))
        self.assertIsNotNone(batch["finished"])
        self.lookup.assert_not_called()
        self.plugin.init_plugin(self.config | {"paths": "/"})
        status = self.plugin.status()
        self.assertFalse(status["enabled"])
        self.assertTrue(status["error"])
        self.assertEqual(status["logs"][-1]["level"], "error")

    def test_panel_discovery_precedes_processing_and_reads_memory_only(self):
        other = self.video.with_name("示例剧 - S01E174.mkv")
        other.touch()
        snapshots = []
        walk = self.plugin._videos

        def discovering(cfg, activity):
            for path in walk(cfg, activity):
                yield path
                snapshots.append(self.plugin.status(logs=False)["batch"])

        with patch.object(self.plugin, "_videos", side_effect=discovering) as scan:
            self.plugin.scan()
            with patch.object(self.plugin, "get_data", side_effect=AssertionError("轮询访问数据库")):
                final = self.plugin.status()["batch"]
            scan.assert_called_once()
        self.assertEqual([s["total"] for s in snapshots], [1, 2])
        self.assertTrue(all(s["phase"] == "discover" and not s["processed"] for s in snapshots))
        self.assertEqual((final["processed"], final["total"]), (2, 2))

    def test_panel_bounded_logs_strip_sensitive_data_before_persistence(self):
        from episodestillfill.activity import LIMIT

        for index in range(LIMIT + 1):
            self._mp_event(self.video.with_name(f"待处理-{index}.mkv"))
        private = self.video.with_name("剧集 token=secret-file.mkv")
        self._mp_event(private)
        self.lookup.side_effect = RuntimeError("https://private.invalid/?apikey=secret-key")
        self.plugin.scan()
        status = self.plugin.status()
        self.assertEqual(status["batch"]["phase"], "error")
        self.assertEqual(len(status["logs"]), LIMIT)
        self.assertIn("已隐藏", json.dumps(status["logs"], ensure_ascii=False))
        for snapshot in (status, self.plugin.get_data("panel_v1")):
            raw = json.dumps(snapshot, ensure_ascii=False)
            for value in ("private.invalid", "secret-key", "secret-file", str(self.root)):
                self.assertNotIn(value, raw)

    @patch("episodestillfill.time.monotonic", return_value=500)
    def test_panel_monitor_queue_merge_and_next_due(self, clock):
        self._mp_event(self.video)
        other = self.video.with_name("示例剧 - S01E174.mkv")
        clock.return_value = 510
        self._mp_event(other)
        clock.return_value = 520
        self._mp_event(self.video)
        status = self.plugin.status()
        self.assertEqual((status["queued"], status["retries"]), (2, 0))
        self.assertEqual((status["next"], status["wait"]), (other.name, 110))
        self.assertEqual(sum(log["kind"] == "入队" for log in status["logs"]), 2)
        self.plugin.process_pending()
        self.assertIsNone(self.plugin.status()["batch"])
        self.plugin.scan()
        self.assertEqual(self.plugin.status()["batch"]["counts"]["deferred"], 1)
        self.lookup.assert_not_called()

    def test_panel_jellyfin_refresh_phase_and_retry_totals(self):
        snapshots = []

        def post(*args, **kwargs):
            snapshots.append(self.plugin.status()["batch"])
            return NS(status_code=503 if len(snapshots) == 1 else 204, content=b"")

        self.jf.post_data.side_effect = post
        self.plugin.scan()
        self.assertEqual(snapshots[0]["phase"], "refresh")
        self.assertEqual(snapshots[0]["current"], "")
        failed = self.plugin.status()["batch"]
        self.assertEqual((failed["pending"], failed["notified"]), (1, 0))
        self.plugin.scan()
        recovered = self.plugin.status()["batch"]
        self.assertEqual((recovered["pending"], recovered["notified"]), (0, 1))
        self.assertEqual(len(snapshots), 2)
        self.download.assert_called_once()

    def test_panel_admin_routes_no_store_and_scan_confirmation(self):
        class Denied(Exception):
            def __init__(self, status_code, detail):
                super().__init__(detail)
                self.status_code = status_code

        admin = Mock()
        modules = {
            "app.db.user_oper": NS(get_current_active_superuser=admin),
            "fastapi": NS(Depends=lambda fn: NS(dependency=fn), HTTPException=Denied, Response=NS),
        }
        with patch.dict("sys.modules", modules):
            routes = {route["path"]: route for route in self.plugin.get_api()}
        self.assertEqual(set(routes), {"/status", "/defaults", "/scan", "/results", "/fill"})
        for path, route in routes.items():
            self.assertEqual(route["auth"], "bear")
            self.assertFalse(route.get("allow_anonymous"))
            self.assertEqual(route["methods"], ["POST" if path in ("/scan", "/fill") else "GET"])
            guard = route["dependencies"][0].dependency
            self.assertIs(guard.__defaults__[0].dependency, admin)
            for active, superuser in ((True, False), (False, True)):
                with self.assertRaises(Denied) as exc:
                    guard(NS(is_active=active, is_superuser=superuser))
                self.assertEqual(exc.exception.status_code, 403)
            guard(NS(is_active=True, is_superuser=True))
        for path in ("/status", "/defaults"):
            response = NS(headers={})
            result = routes[path]["endpoint"](response)
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertIn("preview", result)
        scan = routes["/scan"]["endpoint"]
        self.assertFalse(scan({"paths": "/override"})["success"])
        with patch.object(self.plugin, "request_scan") as request:
            scan({"preview": False})
            request.assert_called_once_with()
        response = NS(headers={})
        self.assertIsNone(routes["/results"]["endpoint"](response)["summary"])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertFalse(routes["/fill"]["endpoint"]({"all": True})["success"])

    def test_panel_incomplete_persistence_never_locks_new_run(self):
        for value in (
            {"batch": {"phase": "done"}, "logs": [{"id": "old"}]},
            {"batch": {"phase": "scrape"}, "logs": None},
        ):
            self.plugin.save_data("panel_v1", value)
            self.plugin.init_plugin(self.config)
            self.assertTrue(self.plugin.get_state())
            self.assertIsNone(self.plugin.status()["batch"])
        self.plugin.scan()
        self.assertEqual(self.plugin.status()["batch"]["phase"], "done")

    def test_panel_released_components_and_dashboard(self):
        import re

        plugin = self.plugin
        mode, relative = plugin.get_render_mode()
        self.assertEqual(mode, "vue")
        self.assertIsNone(plugin.get_page())
        self.assertIsNone(plugin.get_form()[0])
        self.assertIn("家庭", plugin.get_form()[1]["_servers"])
        self.assertIsNone(plugin.get_dashboard(key="")[2])
        assets = Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill" / relative
        entry = (assets / "remoteEntry.js").read_text()
        for key in ("Page", "Config", "Dashboard"):
            self.assertIn(f'"./{key}"', entry)
        files = re.findall(r"""["'](?:\./)?([\w.-]+\.(?:js|css))["']""", entry)
        self.assertGreaterEqual(len(files), 5)
        for name in files:
            self.assertTrue((assets / name).is_file(), name)
