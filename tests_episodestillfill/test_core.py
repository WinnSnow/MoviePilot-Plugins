"""单集补图的离线文件测试；剧 ID 与集 ID 均为虚构值。"""

import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill"))
from core import Episode, Skip, identify, repair


class EpisodeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name) / "示例剧 (2023)" / "Season 1"
        folder.mkdir(parents=True)
        self.video = folder / "示例剧 - S01E173 - 第 173 集.mkv"
        self.video.write_bytes(b"video")
        self.target = self.video.with_suffix(".jpg")
        self.show = folder.parent / "tvshow.nfo"
        self.show.write_text('<tvshow><uniqueid type="tmdb">101</uniqueid></tvshow>')
        self.nfo = self.video.with_suffix(".nfo")
        self.nfo.write_text(
            "<episodedetails><season>1</season><episode>173</episode><tmdbid>202</tmdbid></episodedetails>"
        )
        image = BytesIO()
        Image.new("RGB", (640, 360), "blue").save(image, "JPEG")
        self.client = Mock(spec=["lookup", "download"])
        self.client.lookup.return_value = "/img.jpg"
        self.client.download.return_value = image.getvalue()

    def test_distinct_show_and_episode_ids(self):
        self.assertEqual(identify(self.video), Episode(101, 1, 173, 202))
        self.show.write_text("<tvshow><actor><tmdbid>303</tmdbid></actor></tvshow>")
        with self.assertRaises(Skip):
            identify(self.video)

    def test_placeholder_and_filename_fallback(self):
        self.show.write_text("<tvshow><tmdbid>101</tmdbid></tvshow>")
        self.nfo.write_text(self.nfo.read_text().replace("202", "None"))
        self.assertEqual(identify(self.video), Episode(101, 1, 173))
        self.nfo.unlink()
        self.assertEqual(identify(self.video), Episode(101, 1, 173))

    def test_mismatched_number(self):
        self.nfo.write_text(self.nfo.read_text().replace("173", "172"))
        with self.assertRaises(Skip):
            repair(self.video, self.client, preview=False)
        self.client.lookup.assert_not_called()

    def test_multi_episode_files_are_ambiguous(self):
        for marker in ("S01E173E174", "S01E173-E174"):
            with self.subTest(marker=marker):
                video = self.video.with_name(f"示例剧 - {marker}.mkv")
                video.touch()
                with self.assertRaises(Skip):
                    identify(video)

    def test_season_zero_special(self):
        video = self.show.parent / "Specials" / "示例剧 - S00E01.mkv"
        video.parent.mkdir()
        video.touch()
        self.assertEqual(identify(video), Episode(101, 0, 1))

    def test_missing_and_preview_never_download(self):
        self.client.lookup.side_effect = [None, "/img.jpg"]
        self.assertEqual(repair(self.video, self.client, preview=False), "missing")
        self.assertEqual(repair(self.video, self.client, preview=True), "preview")
        self.client.download.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_existing_image_skips_lookup(self):
        for name in (self.target.name, self.video.stem + "-thumb.jpg"):
            with self.subTest(name=name):
                path = self.video.with_name(name)
                path.write_bytes(self.client.download.return_value)
                self.assertEqual(repair(self.video, self.client, preview=False), "exists")
                self.client.lookup.assert_not_called()
                path.unlink()

    def test_existing_png_and_webp_skip_lookup(self):
        for suffix in (".png", "-thumb.webp"):
            with self.subTest(suffix=suffix):
                path = self.video.with_name(self.video.stem + suffix)
                Image.new("RGB", (640, 360), "blue").save(path)
                self.assertEqual(repair(self.video, self.client, preview=False), "exists")
                self.client.lookup.assert_not_called()
                path.unlink()

    def test_jellyfin_metadata_subfolder(self):
        folder = self.video.parent / "metadata"
        folder.mkdir()
        (folder / (self.video.stem + "-thumb.JPG")).write_bytes(self.client.download.return_value)
        self.assertEqual(repair(self.video, self.client, preview=False), "exists")
        self.client.lookup.assert_not_called()

    def test_fill_only_missing_image(self):
        before = {p: p.read_bytes() for p in (self.video, self.show, self.nfo)}
        self.assertEqual(repair(self.video, self.client, preview=False), "saved")
        self.client.lookup.assert_called_once_with(Episode(101, 1, 173, 202))
        self.client.download.assert_called_once_with("/img.jpg")
        self.assertEqual(self.target.read_bytes(), self.client.download.return_value)
        for path, data in before.items():
            self.assertEqual(path.read_bytes(), data)

    def test_invalid_response_leaves_no_file(self):
        self.client.download.return_value = b"<html>bad gateway</html>"
        with self.assertRaises(Skip):
            repair(self.video, self.client, preview=False)
        self.assertEqual(set(self.video.parent.iterdir()), {self.video, self.nfo})

    def test_native_scraper_wins_race(self):
        def download(_):
            self.target.write_bytes(b"native")
            return self.client.download.return_value

        self.client.download.side_effect = download
        self.assertEqual(repair(self.video, self.client, preview=False), "exists")
        self.assertEqual(self.target.read_bytes(), b"native")
