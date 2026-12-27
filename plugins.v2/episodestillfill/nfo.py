"""用同一次 TMDB 详情生成 MP/Jellyfin 兼容的单份 NFO，不读写媒体文件。"""

import re
from xml.etree import ElementTree as ET

from .core import Skip

_ROOTS = {"movie": "movie", "tv": "tvshow", "season": "season", "episode": "episodedetails"}
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _text(value):
    """剔除 XML 1.0 非法字符，标签与实体的转义由 ElementTree 处理。"""
    return _INVALID_XML.sub("", value).strip() if isinstance(value, str) else ""


def _add(parent, tag, value, **attrs):
    """跳过空字段，保留季号 0 等有意义的数值。"""
    text = str(value) if isinstance(value, (int, float)) else _text(value)
    if text:
        ET.SubElement(parent, tag, attrs).text = text


def _records(data, key):
    """过滤 TMDB 可选对象列表中的空值。"""
    items = data.get(key)
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _people(root, data):
    """提取导演、常规演员和单集客串演员。"""
    credits = data.get("credits")
    if not isinstance(credits, dict):
        credits = {}
    for item in _records(credits, "crew") or _records(data, "crew"):
        if item.get("job") == "Director" or (
            not item.get("job") and item.get("known_for_department") == "Directing"
        ):
            attrs = {"tmdbid": str(item["id"])} if isinstance(item.get("id"), int) else {}
            _add(root, "director", item.get("name"), **attrs)
    for item in _records(credits, "cast") + _records(data, "guest_stars"):
        if not _text(item.get("name")):
            continue
        actor = ET.SubElement(root, "actor")
        _add(actor, "name", item["name"])
        _add(actor, "type", "Actor")
        _add(actor, "role", item.get("character") or item.get("role"))
        if isinstance(item.get("id"), int):
            _add(actor, "tmdbid", item["id"])
            _add(actor, "profile", f"https://www.themoviedb.org/person/{item['id']}")
        path = _text(item.get("profile_path"))
        if re.fullmatch(r"/[\w-]+\.(?:jpe?g|png|webp)", path, re.IGNORECASE):
            _add(actor, "thumb", "https://image.tmdb.org/t/p/original" + path)


def render(kind: str, data: dict) -> bytes:
    """只生成身份完整的电影、剧、季或集 NFO；拒绝仅有占位信息的响应。"""
    if kind not in _ROOTS or not isinstance(data, dict):
        raise Skip("NFO 类型或详情无效")
    title = _text(data.get("title" if kind == "movie" else "name"))
    ident = data.get("id")
    if not title or not isinstance(ident, int) or isinstance(ident, bool) or ident <= 0:
        raise Skip("缺少有效的 TMDB ID 或标题，跳过 NFO")
    root = ET.Element(_ROOTS[kind])
    _add(root, "title", title)
    _add(root, "originaltitle", data.get("original_title" if kind == "movie" else "original_name"))
    _add(root, "tmdbid", ident)
    _add(root, "uniqueid", ident, type="tmdb", default="true")
    external = data.get("external_ids")
    if isinstance(external, dict):
        for provider in ("imdb", "tvdb"):
            value = external.get(provider + "_id")
            _add(root, provider + "id", value)
            _add(root, "uniqueid", value, type=provider)

    if kind == "tv":
        _add(root, "season", -1)
        _add(root, "episode", -1)
    if kind in ("season", "episode"):
        season = data.get("season_number")
        if not isinstance(season, int) or isinstance(season, bool) or season < 0:
            raise Skip("NFO 缺少有效季号")
        _add(root, "seasonnumber" if kind == "season" else "season", season)
    if kind == "episode":
        number = data.get("episode_number")
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise Skip("NFO 缺少有效集号")
        _add(root, "episode", number)

    date_key = {"movie": "release_date", "tv": "first_air_date"}.get(kind, "air_date")
    aired = _text(data.get(date_key))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", aired):
        _add(root, "year", aired[:4])
        _add(root, "aired" if kind == "episode" else "premiered", aired)
        if kind == "season":
            _add(root, "releasedate", aired)
    _add(root, "plot", data.get("overview"))
    _add(root, "outline", data.get("overview"))
    _add(root, "rating", data.get("vote_average"))
    _add(root, "runtime", data.get("runtime"))
    _add(root, "tagline", data.get("tagline"))
    for key, tag in (
        ("genres", "genre"),
        ("production_companies", "studio"),
        ("production_countries", "country"),
    ):
        for item in _records(data, key):
            _add(root, tag, item.get("name"))
    _people(root, data)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
