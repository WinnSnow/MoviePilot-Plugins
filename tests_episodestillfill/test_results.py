"""手动扫描、按清单补刮与后台任务相互隔离；使用隔离目录和模拟外部服务。"""

import json
import unittest
from threading import Event
from unittest.mock import patch

import test_plugin


class ResultTests(unittest.TestCase):
    setUp = test_plugin.PluginTests.setUp

    def _wait(self):
        self.assertTrue(self.plugin._run_lock.acquire(timeout=6), "补刮线程未及时退出")
        self.plugin._run_lock.release()

    def _scan(self):
        response = self.plugin.request_scan()
        self.assertTrue(response["success"], response)
        self._wait()
        result = self.plugin.results()
        summary = result["summary"]
        self.assertEqual(summary["scan_id"], response["scan_id"])
        self.assertTrue(summary["complete"])
        self.assertFalse(summary["error"], summary["error"])
        self.assertEqual(self.plugin.status()["results"], summary)
        self.scan_id = summary["scan_id"]
        return result

    def _fill(self, *ids):
        payload = {"ids": list(ids)} if ids else {"all": True}
        response = self.plugin.request_fill({"scan_id": self.scan_id, **payload})
        self.assertTrue(response["success"], response)
        self._wait()
        self.assertFalse(self.plugin.status()["batch"]["error"])
        return self.plugin.results()

    def _smart(self, **options):
        self.plugin.init_plugin(self.config | {"scope": "all", "watch": "off", **options})
        self.enterContext(patch("episodestillfill.TmdbClient.artwork", return_value="/art.jpg"))
        self.enterContext(
            patch(
                "episodestillfill.TmdbClient.episode_detail",
                side_effect=lambda ep: {
                    "id": 1000 + ep.number,
                    "name": "单集",
                    "season_number": ep.season,
                    "episode_number": ep.number,
                },
            )
        )
        self.enterContext(
            patch(
                "episodestillfill.TmdbClient.detail",
                side_effect=lambda kind, mid, season: {
                    "id": mid,
                    "name": "剧或季",
                    "title": "电影",
                    "season_number": season,
                },
            )
        )

    def test_manual_scan_is_read_only_even_in_write_mode(self):
        self._smart()
        before = set(self.root.rglob("*"))
        result = self._scan()
        self.assertEqual(result["summary"]["ready"], 6)
        self.assertEqual(result["summary"]["saved"], 0)
        self.assertEqual(set(self.root.rglob("*")), before)
        self.assertTrue(self.plugin.status()["batch"]["preview"])
        self.assertFalse(self.plugin.status()["preview"])
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_select_same_movie_files_separately_when_auto_write_disabled(self):
        folder = self.root.with_name("示例电影 (2026) {tmdb-77}")
        folder.mkdir()
        movie = folder / "示例电影.mkv"
        movie.touch()
        self._smart(paths=str(folder), preview=True)
        rows = self._scan()["rows"]
        selected = {row["file"]: row["id"] for row in rows}
        self.assertEqual(len(selected), 3)
        first = self._fill(selected["poster.jpg"])
        self.assertTrue((folder / "poster.jpg").is_file())
        self.assertFalse(movie.with_suffix(".nfo").exists())
        self.assertFalse((folder / "backdrop.jpg").exists())
        self.assertEqual((first["summary"]["saved"], first["summary"]["ready"]), (1, 2))
        second = self._fill(selected["backdrop.jpg"], selected[movie.with_suffix(".nfo").name])
        self.assertEqual(second["summary"]["saved"], 3)
        self.assertEqual(self.plugin.status()["batch"]["total"], 1)
        self.assertTrue(self.plugin.status()["preview"])
        self.assertTrue((folder / "backdrop.jpg").is_file())
        self.assertIn("<tmdbid>77</tmdbid>", movie.with_suffix(".nfo").read_text())
        self.assertEqual(self.download.call_count, 2)
        self.assertEqual(self.jf.post_data.call_count, 2)
        for sent in self.jf.post_data.call_args_list:
            self.assertEqual([u["Path"] for u in json.loads(sent.kwargs["data"])["Updates"]], [str(movie)])

    def test_select_episode_nfo_then_photo_without_filling_shared_items(self):
        self._smart()
        rows = self._scan()["rows"]
        by_file = {row["file"]: row["id"] for row in rows}
        nfo = self.video.with_suffix(".nfo")
        self._fill(by_file[nfo.name])
        self.assertTrue(nfo.is_file())
        self.assertFalse(self.jpg.exists())
        self.download.assert_not_called()
        self._fill(by_file[self.jpg.name])
        self.assertTrue(self.jpg.is_file())
        self.assertFalse((self.video.parent / "season.nfo").exists())
        self.assertFalse((self.root / "poster.jpg").exists())
        self.assertEqual(self.plugin.results()["summary"]["ready"], 4)

    def test_all_uses_only_scanned_items_and_deduplicates_shared_targets(self):
        other = self.video.with_name("示例剧 - S01E174.mkv")
        other.touch()
        self._smart()
        scanned = self._scan()
        self.assertEqual(scanned["summary"]["ready"], 8)
        added = self.video.with_name("示例剧 - S01E175.mkv")
        added.touch()
        final = self._fill()
        self.assertFalse(added.with_suffix(".nfo").exists())
        self.assertFalse(added.with_suffix(".jpg").exists())
        self.assertEqual(final["summary"]["saved"], 8)
        self.assertEqual(final["summary"]["ready"], 0)
        self.assertGreater(final["summary"]["revision"], scanned["summary"]["revision"])
        self.assertEqual(self.download.call_count, 5)
        self.jf.post_data.assert_called_once()
        updates = json.loads(self.jf.post_data.call_args.kwargs["data"])["Updates"]
        self.assertCountEqual(
            [u["Path"] for u in updates],
            ["/tv", "/tv/Season 1", f"/tv/Season 1/{self.video.name}", f"/tv/Season 1/{other.name}"],
        )

    def test_source_missing_and_unselected_items_are_not_retried_by_fill_all(self):
        other = self.video.with_name("示例剧 - S01E174.mkv")
        other.touch()
        self.lookup.side_effect = lambda ep: None if ep.number == 174 else "/ok.jpg"
        scanned = self._scan()
        self.assertEqual(scanned["summary"]["ready"], 1)
        blocked = self.plugin.results(state="missing")["rows"]
        self.assertEqual([r["video"] for r in blocked], [other.name])
        self.assertFalse(
            self.plugin.request_fill({"scan_id": self.scan_id, "ids": [blocked[0]["id"]]})["success"]
        )
        self.lookup.reset_mock(side_effect=True)
        final = self._fill()
        self.lookup.assert_called_once()
        self.assertTrue(self.jpg.is_file())
        self.assertFalse(other.with_suffix(".jpg").exists())
        self.assertCountEqual([row["state"] for row in final["rows"]], ["saved", "missing"])

    def test_result_pages_are_not_limited_to_recent_logs(self):
        for number in range(1, 126):
            self.video.with_name(f"示例剧 - S01E{number:03d}.mkv").touch()
        scanned = self._scan()
        self.assertEqual(scanned["summary"]["total"], 126)
        self.assertEqual(scanned["pages"], 5)
        self.assertEqual(len(scanned["rows"]), 30)
        last_page = self.plugin.results(page=5, size=30, state="ready")
        self.assertEqual(last_page["matched"], 126)
        self.assertEqual(len(last_page["rows"]), 6)
        self.assertEqual(self.plugin.results(q="s01e173")["matched"], 1)
        self.assertEqual(self.plugin.results(q="无匹配项")["rows"], [])
        self.assertEqual(self.plugin.results(q="' OR 1=1 --")["rows"], [])
        self.assertNotIn(str(self.root), json.dumps(scanned["rows"], ensure_ascii=False))
        first, last = scanned["rows"][0], last_page["rows"][-1]
        self._fill(first["id"], last["id"])
        filled = self.plugin.results(state="saved")
        self.assertEqual(filled["matched"], 2)
        self.assertCountEqual([r["video"] for r in filled["rows"]], [first["video"], last["video"]])
        self.assertEqual(self.plugin.results(state="ready")["matched"], 124)
        self.assertEqual(self.download.call_count, 2)

    def test_reject_stale_or_malformed_selection_and_client_paths(self):
        self.video.with_name("示例剧 - S01E174.mkv").touch()
        scanned = self._scan()
        row_id = scanned["rows"][0]["id"]
        invalid = [
            {},
            {"all": False},
            {"all": 1},
            {"ids": []},
            {"ids": [True]},
            {"ids": [str(row_id)]},
            {"ids": [row_id, row_id]},
            {"ids": [row_id, row_id + 100]},
            {"ids": [row_id], "all": True},
            {"ids": [row_id], "path": "/outside/file.jpg"},
            {"scan_id": "other", "all": True},
        ]
        for data in invalid:
            with self.subTest(data=data):
                self.assertFalse(self.plugin.request_fill({"scan_id": self.scan_id, **data})["success"])
        self.assertEqual(self.plugin.results()["summary"], scanned["summary"])
        self.assertFalse(self.jpg.exists())
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_mixed_directory_does_not_redirect_a_selected_movie_poster(self):
        folder = self.root.with_name("示例电影 (2026) {tmdb-77}")
        folder.mkdir()
        movie = folder / "示例电影.mkv"
        movie.touch()
        self._smart(paths=str(folder), scope="images")
        rows = self._scan()["rows"]
        poster = next(row for row in rows if row["file"] == "poster.jpg")
        (folder / "第二部电影.mkv").touch()
        self._fill(poster["id"])
        self.assertEqual(list(folder.glob("*.jpg")), [])
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_scan_excludes_existing_and_currently_unavailable_targets(self):
        self.jpg.write_bytes(b"native")
        result = self._scan()
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["summary"]["total"], 0)
        self.assertFalse(self.plugin.request_fill({"scan_id": self.scan_id, "all": True})["success"])
        self.assertEqual(self.jpg.read_bytes(), b"native")
        self.lookup.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_old_results_expire_after_rescan_or_config_change(self):
        self._scan()
        previous = self.scan_id
        self._scan()
        self.assertNotEqual(self.scan_id, previous)
        self.assertFalse(self.plugin.request_fill({"scan_id": previous, "all": True})["success"])
        self.plugin.init_plugin(self.config | {"paths": str(self.video)})
        self.assertFalse(self.plugin.request_fill({"scan_id": self.scan_id, "all": True})["success"])
        self.download.assert_not_called()

    def test_scheduler_does_not_replace_manual_result(self):
        self._scan()
        self.plugin.scan()
        self.assertTrue(self.jpg.is_file())
        self.assertEqual(self.plugin.results()["summary"]["scan_id"], self.scan_id)
        self.assertEqual(self._fill()["rows"][0]["state"], "exists")
        self.download.assert_called_once()
        self.jf.post_data.assert_called_once()

    def test_new_alias_prevents_download_and_jellyfin_refresh(self):
        self._smart(paths=str(self.video), scope="images")
        self._scan()
        alias = self.video.with_name(self.video.stem + "-thumb.PNG")
        alias.write_bytes(b"MoviePilot")
        self.assertEqual(self._fill()["rows"][0]["state"], "exists")
        self.assertEqual(alias.read_bytes(), b"MoviePilot")
        self.assertFalse(self.jpg.exists())
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_changed_video_or_tmdb_identity_is_not_filled(self):
        for scope in ("episode", "images"):
            with self.subTest(scope=scope):
                self._smart(scope=scope, paths=str(self.video))
                self._scan()
                self.video.rename(self.video.with_suffix(f".old-{scope}"))
                self.video.touch()
                self.assertNotEqual(self._fill()["rows"][0]["state"], "saved")
                self._scan()
                show = self.root / "tvshow.nfo"
                show.write_text("<tvshow><tmdbid>999</tmdbid></tvshow>")
                self.assertNotEqual(self._fill()["rows"][0]["state"], "saved")
                show.write_text("<tvshow><tmdbid>101</tmdbid></tvshow>")
                self.assertFalse(self.jpg.exists())
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_scan_and_fill_share_scheduler_lock(self):
        entered, release = Event(), Event()

        def pause(_):
            entered.set()
            if not release.wait(5):
                raise TimeoutError
            return "/ready.jpg"

        self.lookup.side_effect = pause
        response = self.plugin.request_scan()
        try:
            self.assertTrue(response["success"])
            self.assertTrue(entered.wait(3))
            self.assertFalse(
                self.plugin.request_fill({"scan_id": response["scan_id"], "all": True})["success"]
            )
            self.assertFalse(self.plugin.request_scan()["success"])
            self.plugin.scan()
            self.lookup.assert_called_once()
        finally:
            release.set()
            self._wait()
        self.assertEqual(self.plugin.results()["summary"]["ready"], 1)
        self.download.assert_not_called()

    def test_rate_limit_retains_only_verified_items_and_never_rescans_on_fill(self):
        from episodestillfill import StopBatch

        self.video.with_name("示例剧 - S01E174.mkv").touch()
        self.lookup.side_effect = ["/ok.jpg", StopBatch("TMDB HTTP 429")]
        response = self.plugin.request_scan()
        self._wait()
        summary = self.plugin.results()["summary"]
        self.assertTrue(summary["complete"])
        self.assertIn("429", summary["error"])
        self.assertEqual(summary["ready"], 1)
        self.scan_id = response["scan_id"]
        self.lookup.side_effect = None
        with patch.object(self.plugin, "_videos", side_effect=AssertionError("不应重新扫描目录")):
            self.assertEqual(self._fill()["summary"]["saved"], 1)
        self.download.assert_called_once()

    def test_recheck_mp_policy_when_applying_selection(self):
        self._smart(paths=str(self.video))
        self._scan()
        with patch("episodestillfill.HostRules.allowed", return_value=False):
            result = self._fill()
        self.assertEqual([row["state"] for row in result["rows"]], ["skip", "skip"])
        self.assertFalse(self.video.with_suffix(".nfo").exists())
        self.assertFalse(self.jpg.exists())
        self.download.assert_not_called()
        self.jf.post_data.assert_not_called()

    def test_failed_item_reports_reason_and_does_not_affect_other_choices(self):
        self._smart(paths=str(self.video))
        self._scan()
        self.download.return_value = b"not an image"
        result = self._fill()
        self.assertEqual(result["summary"]["saved"], 1)
        self.assertTrue(self.video.with_suffix(".nfo").exists())
        self.assertFalse(self.jpg.exists())
        self.assertIn("图片", self.plugin.results(state="failed")["rows"][0]["message"])
        self.jf.post_data.assert_called_once()

    def test_reload_during_selected_download_cancels_write(self):
        self._scan()
        entered, release = Event(), Event()
        original = self.download.return_value

        def wait(_):
            entered.set()
            release.wait(4)
            return original

        self.download.side_effect = wait
        try:
            self.assertTrue(self.plugin.request_fill({"scan_id": self.scan_id, "all": True})["success"])
            self.assertTrue(entered.wait(3))
            self.plugin.init_plugin(self.config)
        finally:
            release.set()
            self._wait()
        self.assertFalse(self.jpg.exists())
        self.assertIsNone(self.plugin.status()["results"])
        self.jf.post_data.assert_not_called()
