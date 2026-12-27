"""通过 MoviePilot 的 Jellyfin 客户端报告已补图的视频路径。"""

import json
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath


def parse_mappings(raw: str) -> list[tuple[Path, PurePath]]:
    """每行一条 MP 目录 => Jellyfin 目录，优先匹配更具体的目录。"""
    mappings = {}
    for number, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        if line.count("=>") != 1 or "\0" in line:
            raise ValueError(f"第 {number} 行路径映射格式应为：MP 目录 => Jellyfin 目录")
        left, right = (part.strip() for part in line.split("=>"))
        source = Path(left)
        target = PurePosixPath(right) if right.startswith("/") else PureWindowsPath(right)
        if any(not p.is_absolute() or ".." in p.parts for p in (source, target)):
            raise ValueError(f"第 {number} 行路径映射需使用绝对目录且不得包含 ..")
        if source in mappings:
            raise ValueError(f"第 {number} 行路径映射与已有 MP 目录重复")
        mappings[source] = target
    return sorted(mappings.items(), key=lambda pair: len(pair[0].parts), reverse=True)


def mapped_path(video: Path, mappings: list[tuple[Path, PurePath]]) -> str:
    """将 MP 视频路径转换为 Jellyfin 容器内的路径。"""
    # 保留媒体库中的链接路径，而不是链接所指向的下载路径。
    for source, target in mappings:
        if video.is_relative_to(source):
            return str(target / video.relative_to(source))
    return str(video)


def notify(client, paths: list[str], api_key: str | None = None) -> None:
    """通知 Jellyfin 处理视频变更；不执行整库刷新。"""
    updates = [
        {"Path": path, "UpdateType": "Modified"} for path in dict.fromkeys(paths) if path and path.strip()
    ]
    if not updates:
        return
    headers = {"Content-Type": "application/json"}
    if api_key:  # 旧版 MP 的 post_data 不自动添加认证头
        headers["Authorization"] = f'MediaBrowser Token="{api_key}"'
    try:
        response = client.post_data(
            "[HOST]Library/Media/Updated",
            data=json.dumps({"Updates": updates}),
            headers=headers,
        )
    except Exception:  # noqa: BLE001 - 屏蔽 MP 客户端异常中可能出现的鉴权信息
        # 原始异常可能包含服务器地址和鉴权参数。
        raise RuntimeError("Jellyfin 刷新通知请求失败") from None
    status = getattr(response, "status_code", None)
    if not isinstance(status, int) or not 200 <= status < 300:
        reason = f"HTTP {status}" if isinstance(status, int) else "未收到有效响应"
        raise RuntimeError(f"Jellyfin 刷新通知失败：{reason}")
    # 此接口正常返回 204，无响应正文。反代登录页也可能返回 200。
    body = getattr(response, "content", b"")
    if isinstance(body, (bytes, str)) and body.strip():
        raise RuntimeError("Jellyfin 刷新通知返回了非预期内容，请检查服务地址和反向代理")
