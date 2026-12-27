"""以模拟 TMDB 详情验证 NFO 格式和各层 ID，无需 MP 主程序。"""

import sys
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
from xml.etree import ElementTree as ET

package = ModuleType("offline")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill")]
with patch.dict(sys.modules, {"offline": package}):
    from offline.core import Skip
    from offline.nfo import render


class NfoTests(unittest.TestCase):
    def test_movie_credits_identifiers_and_safe_xml(self):
        payload = {
            "id": 10,
            "title": "示例 & <电影>",
            "original_title": "Example",
            "overview": "剧情\x00</plot><tmdbid>123</tmdbid>]]>\udffe",
            "release_date": "2025-06-01",
            "runtime": 102,
            "external_ids": {"imdb_id": "tt12345"},
            "genres": [{"name": "动画"}],
            "credits": {
                "cast": [{"name": "演员", "character": "角色", "id": 88, "profile_path": "/face.jpg"}],
                "crew": [{"name": "导演", "job": "Director", "id": 99}],
            },
        }
        data = render("movie", payload)
        self.assertIsInstance(data, bytes)
        root = ET.fromstring(data)
        self.assertEqual(root.tag, "movie")
        self.assertEqual(root.findtext("title"), payload["title"])
        self.assertEqual(root.findtext("plot"), "剧情</plot><tmdbid>123</tmdbid>]]>")
        self.assertEqual(len(root.findall("tmdbid")), 1)
        self.assertEqual(root.findtext("tmdbid"), "10")
        self.assertEqual(root.findtext("uniqueid[@type='tmdb']"), "10")
        self.assertEqual(root.findtext("uniqueid[@type='imdb']"), "tt12345")
        self.assertEqual(root.findtext("actor/role"), "角色")
        self.assertEqual(root.findtext("actor/tmdbid"), "88")
        self.assertEqual(root.find("director").get("tmdbid"), "99")
        self.assertEqual(root.findtext("genre"), "动画")
        self.assertEqual(root.findtext("year"), "2025")
        self.assertEqual(root.findtext("runtime"), "102")

    def test_series_and_special_season(self):
        show = ET.fromstring(render("tv", {"id": 12, "name": "剧名", "first_air_date": "2020-01-02"}))
        self.assertEqual(show.tag, "tvshow")
        self.assertEqual(show.findtext("tmdbid"), "12")
        self.assertEqual(show.findtext("premiered"), "2020-01-02")
        self.assertEqual(show.findtext("season"), "-1")
        season = ET.fromstring(
            render("season", {"id": 123, "name": "特别篇", "season_number": 0, "air_date": "2025-05-11"})
        )
        self.assertEqual(season.tag, "season")
        self.assertEqual(season.findtext("seasonnumber"), "0")
        self.assertEqual(season.findtext("releasedate"), "2025-05-11")
        self.assertEqual(season.findtext("tmdbid"), "123")

    def test_episode_id_is_not_the_show_id(self):
        payload = {
            "id": 202,
            "show_id": 101,
            "season_number": 1,
            "episode_number": 173,
            "name": "新一集",
            "air_date": "2026-12-27",
            "guest_stars": [{"name": "客串", "id": 5, "profile_path": "bad://not-tmdb"}],
            "crew": [{"name": "导演", "job": "Director"}],
        }
        root = ET.fromstring(render("episode", payload))
        self.assertEqual(root.tag, "episodedetails")
        self.assertEqual(root.findtext("tmdbid"), "202")
        self.assertEqual(root.findtext("uniqueid[@type='tmdb']"), "202")
        self.assertEqual(root.findtext("season"), "1")
        self.assertEqual(root.findtext("episode"), "173")
        self.assertEqual(root.findtext("aired"), "2026-12-27")
        self.assertEqual(root.findtext("actor/name"), "客串")
        self.assertIsNone(root.find("actor/thumb"))
        self.assertEqual(root.findtext("director"), "导演")

    def test_incomplete_payload_never_creates_placeholder(self):
        for kind, bad in (
            ("tv", {"id": 1, "name": " \x00 "}),
            ("tv", {"id": None, "name": "剧"}),
            ("movie", {"id": -2, "title": "电影"}),
            ("movie", {"id": 222, "name": "剧"}),
            ("season", {"id": 1, "name": "第一季"}),
            ("episode", {"id": 2, "name": "单集", "season_number": 1, "episode_number": 0}),
            ("other", {}),
        ):
            with self.subTest(kind=kind, bad=bad), self.assertRaises(Skip):
                render(kind, bad)
