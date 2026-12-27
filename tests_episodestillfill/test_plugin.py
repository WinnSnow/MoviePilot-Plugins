"""模拟 MP 服务和事件，真实读写隔离目录，无需运行 MP 或连接外部服务。"""

import json
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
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
