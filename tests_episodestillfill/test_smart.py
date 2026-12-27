"""在真实临时目录验证缺项计划、去重、落盘和原生刮削竞争；不连接 MP 或 TMDB。"""

import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, call, patch
from xml.etree import ElementTree as ET

from PIL import Image

package = ModuleType("offline_smart")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill")]
with patch.dict(sys.modules, {"offline_smart": package}):
    from offline_smart.core import Episode, Skip
    from offline_smart.smart import MissingFiles


def detail(kind, media_id, season):
    if kind == "season":
        return {"id": 222, "show_id": media_id, "season_number": season, "name": "第一季"}
    return {"id": media_id, "title" if kind == "movie" else "name": f"作品 {media_id}"}


class SmartTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.show = self.root / "示例剧 (2023) {tmdb-101}"
        self.season = self.show / "Season 1"
        self.season.mkdir(parents=True)
        self.video = self.season / "示例剧 - S01E173.mkv"
        self.video.touch()
        self.cfg = SimpleNamespace(
            roots=(self.root,), extensions={".mkv", ".strm"}, scope="all", strict=False, preview=False
        )
        self.rules = Mock()
        self.rules.allowed.return_value = True
        self.rules.history.return_value = self.rules.recognize.return_value = None
        self.client = Mock()
        self.client.lookup.return_value = "/still.jpg"
        self.client.artwork.return_value = "/art.jpg"
        self.client.detail.side_effect = detail
        self.client.episode_detail.side_effect = lambda ep: {
            "id": 1000 + ep.number,
            "name": "示例集",
            "season_number": ep.season,
            "episode_number": ep.number,
        }
        buf = BytesIO()
        Image.new("RGB", (128, 72), "blue").save(buf, "JPEG")
        self.jpeg = self.client.download.return_value = buf.getvalue()
        self.writes = []
        self.batch = MissingFiles(self.cfg, self.client, self.rules, Mock())

    def process(self, video=None, media_id=None):
        return list(
            self.batch.process(
                video or self.video, None, media_id, False, lambda: False, self.writes.append
            )
        )

    def test_two_episodes_share_five_targets_and_complete_rescan_is_local(self):
        other = self.season / "示例剧 - S01E174.strm"
        other.touch()
        results = self.process() + self.process(other)
        expected = [self.show / name for name in ("tvshow.nfo", "poster.jpg", "backdrop.jpg")]
        expected += [self.season / name for name in ("season.nfo", "poster.jpg")]
        for video in (self.video, other):
            expected.extend([video.with_suffix(".jpg"), video.with_suffix(".nfo")])
        self.assertCountEqual(self.writes, expected)
        self.assertEqual([status for status, _ in results], ["saved"] * len(expected))
        self.assertEqual(self.client.artwork.call_count, 3)
        self.assertEqual(self.client.detail.call_count, 2)
        self.assertEqual(self.video.with_suffix(".jpg").read_bytes(), self.jpeg)
        self.assertEqual(ET.parse(self.show / "tvshow.nfo").findtext("tmdbid"), "101")
        self.assertEqual(ET.parse(other.with_suffix(".nfo")).findtext("tmdbid"), "1174")

        self.batch = MissingFiles(self.cfg, self.client, self.rules, Mock())
        self.client.reset_mock()
        self.assertEqual(self.process() + self.process(other), [])
        self.assertFalse(self.client.mock_calls)
        self.rules.history.assert_not_called()
        self.rules.recognize.assert_not_called()

    def test_flat_movie_folder_uses_individual_ids_and_filenames(self):
        films = [self.root / f"电影 {i}.mkv" for i in (31, 32)]
        for film in films:
            film.touch()
        shared = self.root / "poster.jpg"
        shared.write_bytes(b"unrelated")
        (self.root / "movie.nfo").write_text("<movie><tmdbid>999</tmdbid></movie>")
        for film, mid in zip(films, (31, 32), strict=True):
            self.process(film, mid)
            self.assertEqual(ET.parse(film.with_suffix(".nfo")).findtext("tmdbid"), str(mid))
            for field in ("poster", "backdrop"):
                self.assertIn(call("movie", mid, field, None), self.client.artwork.call_args_list)
                self.assertEqual(film.with_name(f"{film.stem}-{field}.jpg").read_bytes(), self.jpeg)
        self.assertEqual(shared.read_bytes(), b"unrelated")
        self.assertFalse((self.root / "backdrop.jpg").exists())

    def test_season_scope_reads_parent_without_writing_there(self):
        self.cfg.roots = (self.season,)
        self.process()
        self.assertEqual(set(self.show.iterdir()), {self.season})
        self.assertCountEqual(
            self.writes,
            [
                self.video.with_suffix(".jpg"),
                self.video.with_suffix(".nfo"),
                self.season / "season.nfo",
                self.season / "poster.jpg",
            ],
        )
        self.client.lookup.assert_called_once_with(Episode(101, 1, 173))

    def test_single_video_missing_still_does_not_block_nfo(self):
        self.cfg.roots = (self.video,)
        self.client.lookup.return_value = None
        self.assertCountEqual([s for s, _ in self.process()], ["saved", "missing"])
        self.assertEqual(self.writes, [self.video.with_suffix(".nfo")])
        self.client.download.assert_not_called()
        self.client.artwork.assert_not_called()

    def test_image_aliases_require_no_calls(self):
        self.cfg.scope = "images"
        metadata = self.season / "metadata"
        metadata.mkdir()
        for file in (
            self.show / "FANART.WebP",
            self.show / "folder.jpeg",
            self.show / "season01-poster.png",
            metadata / (self.video.stem + "-thumb.JPG"),
        ):
            file.write_bytes(self.jpeg)
        self.assertEqual(self.process(), [])
        self.assertFalse(self.client.mock_calls)
        self.assertEqual(self.writes, [])

    def test_preview_validates_all_missing_items_but_changes_nothing(self):
        self.cfg.preview = True
        self.assertEqual([s for s, _ in self.process()], ["preview"] * 7)
        self.client.download.assert_not_called()
        self.assertEqual(self.writes, [])
        self.assertEqual(set(self.show.rglob("*")), {self.season, self.video})

    def test_only_enabled_fields_are_fetched(self):
        self.rules.allowed.side_effect = lambda _, kind, field: (kind, field) == ("tv", "backdrop")
        self.process()
        self.assertEqual(self.writes, [self.show / "backdrop.jpg"])
        self.client.artwork.assert_called_once_with("tv", 101, "backdrop", None)
        self.client.lookup.assert_not_called()
        self.client.detail.assert_not_called()
        self.client.episode_detail.assert_not_called()

    def test_conflicting_event_or_nfo_never_queries_tmdb(self):
        with self.assertRaises(Skip):
            self.process(media_id=999)
        (self.show / "tvshow.nfo").write_text("<tvshow><tmdbid>888</tmdbid></tvshow>")
        with self.assertRaises(Skip):
            self.process()
        self.assertFalse(self.client.mock_calls)
        self.assertEqual(self.writes, [])

    def test_concurrent_native_creation_does_not_overwrite_or_notify(self):
        self.cfg.roots = (self.video,)
        self.cfg.scope = "images"
        native = self.video.with_suffix(".jpg")

        def download(_):
            native.write_bytes(b"native")
            return self.jpeg

        self.client.download.side_effect = download
        self.assertEqual([s for s, _ in self.process()], ["exists"])
        self.assertEqual(native.read_bytes(), b"native")
        self.assertEqual(self.writes, [])

    def test_first_movie_at_library_root_does_not_claim_folder(self):
        movie = self.root / "示例电影.mkv"
        movie.touch()
        self.process(movie, 51)
        self.assertTrue((self.root / "示例电影-poster.jpg").is_file())
        self.assertFalse((self.root / "poster.jpg").exists())

    def test_unidentified_shared_folder_does_not_get_global_series_files(self):
        video = self.root / self.video.name
        video.touch()
        self.process(video, 101)
        self.assertCountEqual(self.writes, [video.with_suffix(".jpg"), video.with_suffix(".nfo")])

    def test_conflicting_derived_episode_id_stops_related_writes(self):
        self.video.with_suffix(".nfo").write_text("<episodedetails><tmdbid>200</tmdbid></episodedetails>")
        self.client.episode_detail.side_effect = Skip("集 ID 冲突")
        with self.assertRaises(Skip):
            self.process()
        self.assertFalse(self.writes)

    def test_mixed_seasons_in_quality_folder_have_no_shared_season_file(self):
        (self.show / "tvshow.nfo").write_text("<tvshow><tmdbid>101</tmdbid></tvshow>")
        folder = self.show / "1080p"
        folder.mkdir()
        video = folder / self.video.name
        video.touch()
        self.process(video)
        self.assertNotIn(folder / "season.nfo", self.writes)
        self.assertNotIn(folder / "poster.jpg", self.writes)
        self.assertIn(self.show / "season01-poster.jpg", self.writes)
