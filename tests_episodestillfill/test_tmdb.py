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
        self.assertEqual(detail.kwargs["params"], {"api_key": "fake-secret"})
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
        self.session.get.side_effect = [reply(self.detail), reply({"id": 999, "stills": []})]
        with self.assertRaises(Skip):
            self.client.lookup(self.episode)

    def test_throttle_and_scrub_errors(self):
        self.session.get.side_effect = [reply(None, 429), requests.Timeout("URL?api_key=fake-secret")]
        with self.assertRaises(StopBatch):
            self.client.lookup(self.episode)
        with self.assertRaises(Skip) as exc:
            self.client.lookup(self.episode)
        self.assertNotIn("fake-secret", str(exc.exception))
