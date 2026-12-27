"""MoviePilot Vue 配置模型。"""


def build(servers, libraries, legacy):
    """全新安装使用只读扫描，1.0 配置缺少的字段沿用旧版行为。"""
    defaults = {
        "_libraries": libraries,
        "_servers": servers,
        "enabled": False,
        "preview": True,
        "auto": True,
        "strict": False,
        "respect": not legacy,
        "scope": "episode" if legacy else "all",
        "watch": "off" if legacy else "auto",
        "delay": 120,
        "hours": 12,
        "libraries": [],
        "paths": "",
        "server": servers[0] if len(servers) == 1 else "",
        "mapping": "",
    }
    return None, defaults
