"""按批次读取 MoviePilot 的刮削选项；识别只返回有充分依据的 TMDB 身份。"""

import re
import unicodedata
from pathlib import Path


def local_libraries():
    """只展示容器内已配置的本地媒体库，不自动选中或监控下载目录。"""
    try:
        from app.helper.directory import DirectoryHelper

        return sorted(
            {
                str(d.library_path)
                for d in DirectoryHelper().get_local_library_dirs()
                if d.library_path
                and Path(d.library_path).is_absolute()
                and Path(d.library_path).parent != Path(d.library_path)
            }
        )
    except Exception:  # noqa: BLE001 - 可选选择器降级为手动路径
        return []


def native_busy():
    """兼容提供原生刮削锁的 MP 版本；只观察状态，不占用锁。"""
    try:
        from app.chain.media import scraping_lock
    except ImportError:
        return False
    return bool(getattr(scraping_lock, "locked", lambda: False)())


def _kind(value) -> str | None:
    """兼容 MediaType 枚举和整理历史中保存的中文类型。"""
    name = str(getattr(value, "value", value)).lower()
    return {"电影": "movie", "movie": "movie", "电视剧": "tv", "tv": "tv"}.get(name)


def _tmdb(value) -> int | None:
    """仅接受正整数 ID。"""
    if re.fullmatch("[0-9]{1,12}", str(value)):
        return int(value) or None
    return None


def _title(value) -> str:
    """统一大小写、空白和文件名分隔符，不做模糊匹配。"""
    return re.sub(r"[\s._]+", " ", unicodedata.normalize("NFKC", value or "").casefold()).strip()


class HostRules:
    """MP 接口隔离层：插件负责范围和独占创建，宿主只决定哪些项需要补。"""

    def __init__(self, logger, respect: bool, report=None):
        self._logger = logger
        self._report = report
        self._warned = set()
        self._policies = None
        self._roots = []
        self._failed = False
        if not respect:
            return
        try:
            from app.chain.media import ScrapingConfig

            self._policies = ScrapingConfig.from_system_config()
        except ImportError:
            pass  # 旧版宿主或离线工具缺少此接口，仍检查目录级设置
        except Exception as err:  # noqa: BLE001 - 隔离外部宿主异常，不输出原始请求信息
            self._failed = True
            self._warn("读取刮削策略失败，本批跳过", err)
        try:
            from app.helper.directory import DirectoryHelper

            for directory in DirectoryHelper().get_local_library_dirs():
                if not directory.library_path:
                    continue
                media = _kind(getattr(directory, "media_type", None))
                typed = getattr(directory, "library_type_folder", False)
                category = getattr(directory, "media_category", None)
                for scope in ("movie", "tv") if typed and not media else (media,):
                    root = Path(directory.library_path)
                    if typed:
                        root /= "电影" if scope == "movie" else "电视剧"
                    if getattr(directory, "library_category_folder", False) and category:
                        root /= category
                    self._roots.append((root, scope, bool(getattr(directory, "scraping", True))))
            self._roots.sort(key=lambda row: (-len(row[0].parts), row[1] is None, row[2]))
        except ImportError:
            pass
        except Exception as err:  # noqa: BLE001 - 隔离外部宿主异常，不输出原始请求信息
            self._failed = True
            self._warn("读取媒体库目录失败，本批跳过", err)

    def _warn(self, action, err):
        """每批每类错误只记一次，避免泄露请求及凭据。"""
        if action not in self._warned:
            self._warned.add(action)
            self._logger.warning(f"MP {action}：{type(err).__name__}")
            if self._report:
                self._report("策略", f"MP {action}：{type(err).__name__}", "warn")

    def allowed(self, video: Path, kind: str, field: str) -> bool:
        """遵循最具体的本地库目录及分项策略；覆盖策略仍只补缺失。"""
        if self._failed:
            return False
        media = "movie" if kind == "movie" else "tv"
        for root, scope, enabled in self._roots:
            if scope in (media, None) and video.is_relative_to(root):
                if not enabled:
                    return False
                break
        try:
            return self._policies is None or not self._policies.option(kind, field).is_skip
        except Exception as err:  # noqa: BLE001 - 隔离外部宿主异常，不输出原始请求信息
            self._warn("读取分项刮削策略失败，跳过相关项目", err)
            return False

    def history(self, video: Path) -> tuple[str, int, bool] | None:
        """仅信任同一本地目标路径的成功整理记录。"""
        try:
            from app.db.transferhistory_oper import TransferHistoryOper

            lookup = TransferHistoryOper().get_by_dest
            try:
                record = lookup(str(video), storage="local")
            except TypeError:  # 旧版只接受 dest 参数，仍校验返回记录的存储
                record = lookup(str(video))
            if not record or record.status not in (True, 1):
                return None
            if getattr(record, "dest_storage", "local") != "local":
                return None
            if str(getattr(record, "dest", video)) != str(video):
                return None
            size = (getattr(record, "dest_fileitem", None) or {}).get("size")
            if size and int(size) != video.stat().st_size:
                return None
            media = _kind(record.type)
            tmdb_id = _tmdb(record.tmdbid)
            if media and tmdb_id:
                return media, tmdb_id, bool(getattr(record, "episode_group", None))
        except ImportError:
            pass
        except Exception as err:  # noqa: BLE001 - 隔离外部宿主异常，不输出原始请求信息
            self._warn("读取整理记录失败", err)
        return None

    def recognize(self, video: Path) -> tuple[str, int, bool] | None:
        """无现成身份时，严格核对路径、解析元数据与识别结果，缺年份不猜。"""
        parts = [_title(p) for p in (video.stem, video.parent.name, video.parent.parent.name)]
        years = {y for part in parts for y in re.findall(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)", part)}
        if not years:
            return None
        try:
            from app.chain.media import MediaChain

            context = MediaChain().recognize_by_path(str(video))
            if not context or not context.media_info or not context.meta_info:
                return None
            info, meta = context.media_info, context.meta_info
            media, tmdb_id = _kind(info.type), _tmdb(info.tmdb_id)
            if not media or not tmdb_id or _kind(meta.type) not in (None, media):
                return None
            if getattr(meta, "tmdbid", None) and _tmdb(meta.tmdbid) != tmdb_id:
                return None
            episode = getattr(meta, "begin_episode", None) or re.search(r"s\d{1,3}e\d+", parts[0])
            if (media == "tv") != bool(episode) or (
                media == "movie" and getattr(meta, "begin_season", None) is not None
            ):
                return None
            if str(info.year) not in years or str(meta.year) != str(info.year):
                return None
            title = _title(meta.name)
            if not title or not any(re.search(rf"(?<!\w){re.escape(title)}(?!\w)", p) for p in parts):
                return None
            if title not in {
                _title(getattr(info, key, None)) for key in ("title", "original_title", "en_title")
            }:
                return None
            return (
                media,
                tmdb_id,
                bool(getattr(info, "episode_group", None) or getattr(meta, "episode_group", None)),
            )
        except ImportError:
            return None
        except Exception as err:  # noqa: BLE001 - 隔离外部宿主异常，不输出原始请求信息
            self._warn("按路径识别失败", err)
            return None
