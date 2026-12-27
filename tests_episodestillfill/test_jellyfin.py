import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill"))
from jellyfin import mapped_path, notify, parse_mappings


class JellyfinTests(unittest.TestCase):
    def test_longest_directory_and_passthrough(self):
        rules = parse_mappings(" /library/ => /media \n\n/library/电视剧 => /shows/")
        video = Path("/library/电视剧/示例剧 (2023)/Season 1/示例剧 - S01E173.mkv")
        self.assertEqual(mapped_path(video, rules), "/shows/示例剧 (2023)/Season 1/示例剧 - S01E173.mkv")
        other = Path("/library2/video.mkv")
        self.assertEqual(mapped_path(other, rules), str(other))
        self.assertEqual(mapped_path(video, parse_mappings("")), str(video))
        self.assertEqual(
            mapped_path(Path("/mp/剧集/video.mkv"), parse_mappings("/mp => D:/TV")), r"D:\TV\剧集\video.mkv"
        )

    def test_invalid_mapping(self):
        for invalid in (
            "mp => /jf",
            "/mp => jf",
            "/mp",
            "/mp => /jf => /other",
            "/mp => /jf/../other",
            "/mp => /jf\n/mp/ => /other",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_mappings(invalid)

    def test_only_notify_unique_video_paths_once(self):
        client = Mock()
        client.post_data.return_value = Mock(status_code=204, content=b"")
        notify(client, [])
        client.post_data.assert_not_called()
        paths = ["/媒体/示例剧 E173.mkv", "/媒体/示例剧 E174.mkv"]
        notify(client, paths * 2)
        client.post_data.assert_called_once()
        args, kwargs = client.post_data.call_args
        self.assertEqual(args, ("[HOST]Library/Media/Updated",))
        self.assertEqual(kwargs["headers"]["Content-Type"], "application/json")
        self.assertEqual(
            json.loads(kwargs["data"]),
            {"Updates": [{"Path": path, "UpdateType": "Modified"} for path in paths]},
        )

    def test_unsuccessful_notify_does_not_expose_credentials_or_rescan(self):
        for result in (
            None,
            Mock(status_code=401, content=b"secret"),
            Mock(status_code=200, content=b"<html>secret</html>"),
            OSError("secret"),
        ):
            client = Mock()
            client.post_data.side_effect = [result]
            with self.subTest(result=result), self.assertRaises(RuntimeError) as caught:
                notify(client, ["/tv/episode.mkv"])
            self.assertNotIn("secret", str(caught.exception))
            client.post_data.assert_called_once()
            client.refresh_root_library.assert_not_called()
