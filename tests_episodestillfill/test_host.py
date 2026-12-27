"""模拟 MP 接口，验证策略、精确历史查询和保守的路径识别。"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "plugins.v2" / "episodestillfill"), *sys.path]
):
    from host import HostRules


class HostTests(unittest.TestCase):
    def setUp(self):
        self.video = Path("/library/电视剧/示例剧 (2023)/Season 1/示例剧 - S01E173.mkv")
        self.logger = Mock()
        self.option = Mock(return_value=NS(is_skip=False))
        self.policy = Mock(return_value=NS(option=self.option))
        self.libraries = Mock(return_value=[])
        self.lookup, self.recognize = Mock(), Mock()
        modules = {
            "app.chain.media": NS(
                ScrapingConfig=NS(from_system_config=self.policy),
                MediaChain=lambda: NS(recognize_by_path=self.recognize),
            ),
            "app.helper.directory": NS(DirectoryHelper=lambda: NS(get_local_library_dirs=self.libraries)),
            "app.db.transferhistory_oper": NS(TransferHistoryOper=lambda: NS(get_by_dest=self.lookup)),
        }
        self.enterContext(patch.dict(sys.modules, modules))

    def test_per_field_and_directory_rules(self):
        self.libraries.return_value = [
            NS(library_path="/library", scraping=True),
            NS(library_path="/library/电视剧", media_type="电视剧", scraping=False),
            NS(library_path="/library/电视剧/单独开启", scraping=True),
        ]
        self.option.side_effect = lambda kind, field: NS(is_skip=(kind, field) == ("episode", "thumb"))
        rules = HostRules(self.logger, respect=True)
        self.assertFalse(rules.allowed(self.video, "episode", "nfo"))
        self.assertFalse(rules.allowed(self.video, "season", "poster"))
        child = Path("/library/电视剧/单独开启/video.mkv")
        self.assertTrue(rules.allowed(child, "episode", "nfo"))
        self.assertFalse(rules.allowed(child, "episode", "thumb"))
        self.assertTrue(rules.allowed(Path("/library/电视剧2/x.mkv"), "tv", "backdrop"))
        self.assertTrue(rules.allowed(Path("/other/x.mkv"), "movie", "poster"))
        self.libraries.assert_called_once()
        self.policy.assert_called_once()

    def test_shared_and_categorized_directory(self):
        self.libraries.return_value = [
            NS(library_path="/library", media_type="电影", scraping=False),
            NS(
                library_path="/library",
                media_category="国漫",
                library_type_folder=True,
                library_category_folder=True,
                scraping=False,
            ),
        ]
        rules = HostRules(self.logger, respect=True)
        self.assertTrue(rules.allowed(self.video, "tv", "poster"))
        self.assertFalse(rules.allowed(Path("/library/电视剧/国漫/a.mkv"), "season", "poster"))
        self.assertFalse(rules.allowed(Path("/library/电影/a.mkv"), "movie", "poster"))

    def test_optional_or_unavailable_host(self):
        self.assertTrue(HostRules(self.logger, respect=False).allowed(self.video, "episode", "thumb"))
        self.policy.assert_not_called()
        self.libraries.assert_not_called()
        with patch.dict(
            sys.modules,
            {"app.chain.media": None, "app.helper.directory": None, "app.db.transferhistory_oper": None},
        ):
            rules = HostRules(self.logger, respect=True)
            self.assertTrue(rules.allowed(self.video, "episode", "thumb"))
            self.assertIsNone(rules.history(self.video))
            self.assertIsNone(rules.recognize(self.video))

    def test_history_only_local_exact_success(self):
        rules = HostRules(self.logger, respect=False)
        record = {
            "dest": str(self.video),
            "dest_storage": "local",
            "status": True,
            "type": "电视剧",
            "tmdbid": "101",
            "episode_group": "group",
        }
        self.lookup.return_value = NS(**record)
        self.assertEqual(rules.history(self.video), ("tv", 101, True))
        self.lookup.assert_called_once_with(str(self.video), storage="local")
        for change in (
            {"dest": "/other.mkv"},
            {"dest_storage": "smb"},
            {"status": False},
            {"type": "未知"},
            {"tmdbid": 0},
            {"tmdbid": "abc"},
        ):
            self.lookup.return_value = NS(**(record | change))
            self.assertIsNone(rules.history(self.video))

    def test_strict_tv_recognition(self):
        rules = HostRules(self.logger, respect=True)
        info = NS(title="示例剧", year=2023, type=NS(value="电视剧"), tmdb_id=101)
        meta = {
            "name": "示例剧",
            "year": "2023",
            "type": "tv",
            "begin_episode": 173,
            "episode_group": "group",
        }
        self.recognize.return_value = NS(meta_info=NS(**meta), media_info=info)
        self.assertEqual(rules.recognize(self.video), ("tv", 101, True))
        self.assertIsNone(rules.recognize(Path("/library/其他剧 (2023)/其他剧 S01E173.mkv")))
        self.assertIsNone(rules.recognize(Path("/library/示例剧 (2024)/示例剧 S01E173.mkv")))
        for change in ({"name": "示例"}, {"year": None}, {"year": 2020}, {"type": "电影"}, {"tmdbid": 999}):
            self.recognize.return_value = NS(meta_info=NS(**(meta | change)), media_info=info)
            self.assertIsNone(rules.recognize(self.video))

    def test_movie_requires_year_and_no_episode(self):
        rules = HostRules(self.logger, respect=True)
        self.assertIsNone(rules.recognize(Path("/movies/Movie.Title.mkv")))
        self.recognize.assert_not_called()
        self.recognize.return_value = NS(
            meta_info=NS(name="Movie Title", type="未知", year=2020),
            media_info=NS(title="电影", original_title="Movie Title", year="2020", type="电影", tmdb_id=5),
        )
        self.assertEqual(rules.recognize(Path("/movies/Movie.Title.2020.mkv")), ("movie", 5, False))
        self.assertIsNone(rules.recognize(Path("/movies/Movie.Title.2020.S01E01.mkv")))

    def test_host_errors_redacted_and_bounded(self):
        self.policy.side_effect = self.lookup.side_effect = self.recognize.side_effect = RuntimeError(
            "secret"
        )
        rules = HostRules(self.logger, respect=True)
        self.assertFalse(rules.allowed(self.video, "episode", "thumb"))
        self.assertIsNone(rules.history(self.video))
        self.assertIsNone(rules.recognize(self.video))
        self.assertIsNone(rules.recognize(self.video))
        self.assertEqual(self.logger.warning.call_count, 3)
        self.assertNotIn("secret", str(self.logger.mock_calls))
