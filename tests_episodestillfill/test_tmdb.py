"""以模拟的 TMDB 响应验证请求、单集校验、回退和错误处理，不需要 API Key。"""

import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import requests

# 作为普通 Python 包加载取图模块，不导入依赖 MP 的插件入口。
package = ModuleType("offline")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill")]
with patch.dict(sys.modules, {"offline": package}):
    from offline.core import Episode, Skip
    from offline.tmdb import StopBatch, TmdbClient


def reply(data, code=200):
    response = MagicMock(status_code=code)
    response.__enter__.return_value = response
    response.json.return_value = data
    return response


class TmdbTests(unittest.TestCase):
    def setUp(self):
        self.session = MagicMock()
        self.client = TmdbClient(
            self.session,
            SimpleNamespace(
                TMDB_API_KEY="fake-secret",
                TMDB_API_DOMAIN="api.invalid",
                TMDB_IMAGE_URL=lambda path: "https://image.invalid/t/p/original" + path,
                PROXY={"https": "http://proxy.invalid"},
                NORMAL_USER_AGENT="MP",
            ),
            MagicMock(),
        )
        self.episode = Episode(101, 1, 173, 202)
        self.detail = {
            "show_id": 101,
            "season_number": 1,
            "episode_number": 173,
            "id": 202,
            "still_path": None,
        }
        self.url = "https://api.invalid/3/tv/101/season/1/episode/173"
        self.enterContext(patch("time.sleep"))

    def test_prefer_detail_and_reuse_image_domain(self):
        image = reply(None)
        image.iter_content.return_value = [b"one", b"two"]
        self.session.get.side_effect = [reply(dict(self.detail, still_path="/a.jpg")), image]
        self.assertEqual(self.client.download(self.client.lookup(self.episode)), b"onetwo")
        detail, download = self.session.get.call_args_list
        self.assertEqual(detail.args[0], self.url)
        self.assertEqual(detail.kwargs["params"], {"api_key": "fake-secret", "language": "zh-CN"})
        self.assertEqual(download.args[0], "https://image.invalid/t/p/original/a.jpg")
        self.assertIsNone(download.kwargs["params"])
        self.assertEqual(download.kwargs["proxies"]["https"], "http://proxy.invalid")

    def test_unfiltered_images_fallback(self):
        stills = [
            {"file_path": "/small.jpg", "width": 320},
            {"file_path": "/best.jpg", "width": 1920, "iso_639_1": None},
            {"file_path": "https://unexpected.invalid/bad.jpg", "width": 4096},
        ]
        self.session.get.side_effect = [reply(self.detail), reply({"id": 202, "stills": stills})]
        self.assertEqual(self.client.lookup(self.episode), "/best.jpg")
        call = self.session.get.call_args
        self.assertEqual(call.args[0], self.url + "/images")
        self.assertEqual(call.kwargs["params"], {"api_key": "fake-secret"})

    def test_no_stills(self):
        self.session.get.side_effect = [reply(self.detail), reply({"stills": []})]
        self.assertIsNone(self.client.lookup(self.episode))

    def test_id_mismatches_never_fall_through(self):
        for field in ("show_id", "season_number", "episode_number", "id"):
            with self.subTest(field=field):
                self.session.get.reset_mock()
                self.session.get.return_value = reply({**self.detail, field: 999})
                with self.assertRaises(Skip):
                    self.client.lookup(self.episode)
                self.session.get.assert_called_once()

    def test_images_identity_must_match_detail(self):
        self.session.get.side_effect = [reply(self.detail), reply({"id": 999, "stills": []})]
        with self.assertRaises(Skip):
            self.client.lookup(self.episode)

    def test_episode_nfo_shares_detail_with_art_but_still_checks_id(self):
        self.session.get.return_value = reply(dict(self.detail, still_path="/scene.jpg"))
        self.assertEqual(self.client.episode_detail(self.episode)["id"], 202)
        self.assertEqual(self.client.lookup(self.episode), "/scene.jpg")
        with self.assertRaises(Skip):
            self.client.episode_detail(Episode(101, 1, 173, 777))
        self.session.get.assert_called_once()

    def test_movie_and_tv_same_id_do_not_share_art(self):
        self.client.settings.TMDB_LOCALE = "zh-TW"
        self.session.get.side_effect = [
            reply({"id": 101, "title": "電影", "poster_path": "/film.jpg"}),
            reply({"id": 101, "name": "劇", "poster_path": "/show.jpg"}),
        ]
        self.assertEqual(self.client.artwork("movie", 101, "poster"), "/film.jpg")
        self.assertEqual(self.client.detail("movie", 101)["title"], "電影")
        self.assertEqual(self.client.artwork("tv", 101, "poster"), "/show.jpg")
        movie, tv = self.session.get.call_args_list
        self.assertTrue(movie.args[0].endswith("/movie/101"))
        self.assertTrue(tv.args[0].endswith("/tv/101"))
        self.assertEqual(movie.kwargs["params"]["language"], "zh-TW")
        self.assertIn("credits", movie.kwargs["params"]["append_to_response"])

    def test_tv_poster_and_backdrop_share_unfiltered_image_list(self):
        self.session.get.side_effect = [
            reply({"id": 101, "poster_path": None, "backdrop_path": None}),
            reply(
                {
                    "id": 101,
                    "posters": [
                        {"file_path": "/bad.jpg", "vote_average": 3},
                        {"file_path": "/../invalid.jpg", "vote_average": 9},
                        {"file_path": "/best.jpg", "vote_average": 8},
                    ],
                    "backdrops": [{"file_path": "/bg.png"}],
                }
            ),
        ]
        self.assertEqual(self.client.artwork("tv", 101, "poster"), "/best.jpg")
        self.assertEqual(self.client.artwork("tv", 101, "backdrop"), "/bg.png")
        self.assertEqual(self.session.get.call_count, 2)
        call = self.session.get.call_args
        self.assertTrue(call.args[0].endswith("/tv/101/images"))
        self.assertEqual(call.kwargs["params"], {"api_key": "fake-secret"})

    def test_special_season_validates_season_id_not_show_id(self):
        self.session.get.side_effect = [
            reply({"id": 222, "season_number": 0}),
            reply({"id": 222, "posters": [{"file_path": "/special.jpg"}]}),
        ]
        self.assertEqual(self.client.artwork("season", 101, "poster", 0), "/special.jpg")
        self.assertEqual(self.client.detail("season", 101, season=0)["id"], 222)
        self.assertTrue(self.session.get.call_args.args[0].endswith("/tv/101/season/0/images"))
        self.assertIsNone(self.client.artwork("season", 101, "backdrop", 0))
        self.assertEqual(self.session.get.call_count, 2)

    def test_movie_and_season_conflicts_do_not_download(self):
        self.session.get.side_effect = [reply({"id": 9}), reply({"id": 10, "season_number": 7})]
        with self.assertRaises(Skip):
            self.client.artwork("movie", 101, "poster")
        with self.assertRaises(Skip):
            self.client.artwork("season", 101, "poster", 1)
        self.assertEqual(self.session.get.call_count, 2)

    def test_throttle_and_scrub_errors(self):
        self.session.get.side_effect = [reply(None, 429), requests.Timeout("URL?api_key=fake-secret")]
        with self.assertRaises(StopBatch):
            self.client.lookup(self.episode)
        with self.assertRaises(Skip) as exc:
            self.client.lookup(self.episode)
        self.assertNotIn("fake-secret", str(exc.exception))
