"""解析 MP 媒体库中的单集身份，只发布已验证、原来不存在的缩略图。"""

import errno
import os
import re
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image


class Skip(Exception):
    """当前文件没有足够信息，或取回的图片无效。"""


@dataclass(frozen=True)
class Episode:
    """TMDB 剧 ID、季集号，以及可用于防止串集的单集 ID。"""

    show_id: int
    season: int
    number: int
    episode_id: int | None = None


def read_nfo(path: Path, tag: str | None = None):
    """只读小型、无 DTD 的本地 NFO，不解析外部实体。"""
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024 or b"<!DOCTYPE" in raw.upper() or b"\0" in raw:
        raise Skip(f"{path.name} 超长或不是常规 NFO")
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, ValueError, LookupError) as err:
        raise Skip(f"{path.name} XML 解析失败") from err
    if tag and root.tag != tag:
        raise Skip(f"{path.name} 不是 {tag}")
    return root


def tmdb_id(root) -> int | None:
    """只读取顶层 ID，避免误用演员、导演的 tmdbid。"""
    if root is None:
        return None
    values = [node.text for node in root.findall("tmdbid")]
    values.extend(n.text for n in root.findall("uniqueid") if n.get("type", "").lower() == "tmdb")
    ids = {int(v) for v in values if v and re.fullmatch(r"\s*[0-9]{1,12}\s*", v)} - {0}
    if len(ids) > 1:
        raise Skip("同一 NFO 中的 TMDB ID 冲突")
    return next(iter(ids), None)


def episode_numbers(video: Path, nfo) -> tuple[int, int]:
    """用文件名和单集 NFO 交叉核对季集号。"""
    markers = list(re.finditer(r"(?i)S(\d{1,3})E(\d{1,5})(?!\d)", video.stem))
    if len(markers) > 1 or (
        markers
        and re.match(r"(?i)^(?:E\d|\s*[-+~&]\s*E?\d{1,5}(?!\d|[pi]))", video.stem[markers[0].end() :])
    ):
        raise Skip("合并集或多个季集号")
    numbers = tuple(map(int, markers[0].groups())) if markers else None
    if nfo is not None:
        season, episode = nfo.findtext("season"), nfo.findtext("episode")
        if len(nfo.findall("episode")) > 1:
            raise Skip("单集 NFO 含多个集号")
        if season is not None or episode is not None:
            try:
                pair = int(season), int(episode)
            except (TypeError, ValueError) as err:
                raise Skip("单集 NFO 的季集号无效") from err
            if numbers and numbers != pair:
                raise Skip("文件名与 NFO 季集号不一致")
            numbers = pair
    if not numbers or not (0 <= numbers[0] <= 999 and 1 <= numbers[1] <= 99999):
        raise Skip("缺少有效的季集号")
    return numbers


def identify(video: Path, show_id: int | None = None, grouped: bool = False) -> Episode:
    """剧 ID 只从剧级信息取得，集 ID 只用于检查是否串集。"""
    nfo = read_nfo(video.with_suffix(".nfo"), "episodedetails")
    numbers = episode_numbers(video, nfo)
    episode_id = tmdb_id(nfo)
    if grouped and not episode_id:
        raise Skip("严格核对需要单集 TMDB ID，跳过以免串集")

    for folder in (video.parent, video.parent.parent):
        show = read_nfo(folder / "tvshow.nfo", "tvshow")
        if show is not None:
            local_id = tmdb_id(show)
            if local_id and show_id and local_id != show_id:
                raise Skip("入库事件与 tvshow.nfo 剧 ID 不一致")
            show_id = local_id or show_id
            break
    if not show_id:
        raise Skip("缺少剧 TMDB ID，请检查 tvshow.nfo")
    return Episode(show_id, *numbers, episode_id)


def _has_art(video: Path) -> bool:
    """已有图（含软链接）不覆盖，同时兼容 Jellyfin 的 -thumb 命名。"""
    if os.path.lexists(video.with_suffix(".jpg")):
        return True
    stems = {video.stem.casefold(), video.stem.casefold() + "-thumb"}
    for folder in (video.parent, video.parent / "metadata"):
        if not folder.is_dir():
            continue
        with os.scandir(folder) as entries:
            for entry in entries:
                name, ext = os.path.splitext(entry.name.casefold())
                if name in stems and ext in {".jpg", ".jpeg", ".png", ".webp", ".avif"}:
                    return True
    return False


def jpeg(data: bytes) -> bytes:
    """验证完整图片，JPEG 保留原始字节，其他支持的格式转 JPEG。"""
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 25_000_000:
                raise Skip("图片尺寸超限")
            image.load()
            if image.format == "JPEG":
                return data
            output = BytesIO()
            image.convert("RGB").save(output, "JPEG", quality=95)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as err:
        raise Skip("下载内容不是有效图片") from err


def publish(target: Path, data: bytes) -> None:
    """优先同目录原子发布；不支持硬链接的挂载使用独占创建。"""
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=".still-")
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        try:
            temp.chmod(0o644)
            os.link(temp, target)
        except OSError as err:
            if err.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EXDEV):
                raise
            with target.open("xb") as out:
                try:
                    out.write(data)
                    out.flush()
                except OSError:
                    target.unlink(missing_ok=True)
                    raise
    finally:
        temp.unlink(missing_ok=True)


def repair(video: Path, client, preview: bool, show_id=None, grouped=False, cancelled=None, check=None) -> str:
    """一次仅处理一个缺图文件；提交前再次检查是否已被原生刮削补齐。"""
    if _has_art(video):
        return "exists"
    episode = identify(video, show_id, grouped)
    if check:
        check(episode)
    path = client.lookup(episode)
    if not path:
        return "missing"
    if preview:
        return "preview"
    data = jpeg(client.download(path))
    if (cancelled and cancelled()) or not video.is_file():
        raise Skip("任务已停止或视频已移走")
    if _has_art(video):
        return "exists"
    try:
        publish(video.with_suffix(".jpg"), data)
    except FileExistsError:
        return "exists"
    return "saved"
