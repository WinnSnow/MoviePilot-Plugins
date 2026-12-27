"""MoviePilot 原生配置表单。"""


def build(servers, libraries, legacy):
    """全新安装使用智能预览，1.0 配置缺少的字段沿用旧版行为。"""
    defaults = {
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

    def field(component, model, label, **props):
        return {"component": component, "props": {"model": model, "label": label, **props}}

    def select(model, label, options):
        return field("VSelect", model, label, items=[{"title": k, "value": v} for k, v in options])

    def row(*items):
        return {
            "component": "VRow",
            "content": [
                {"component": "VCol", "props": {"cols": 12, "md": 6}, "content": [item]} for item in items
            ],
        }

    def switch(model, label):
        return field("VSwitch", model, label, color="primary", hideDetails=True)

    content = [
        row(switch("enabled", "启用插件"), switch("preview", "仅预览，不写文件、不通知")),
        field(
            "VSelect",
            "libraries",
            "选择 MP 本地媒体库（可多选，也可在下方手填）",
            items=libraries,
            multiple=True,
            chips=True,
            clearable=True,
        ),
        field(
            "VTextarea",
            "paths",
            "手填目录或视频（与上方合并，MP 内绝对路径，每行一个）",
            placeholder="/library/电视剧\n/library/电影",
            rows=3,
        ),
        row(
            select(
                "scope",
                "补刮范围",
                [
                    ("电影和电视剧 · 图片与 NFO", "all"),
                    ("电影和电视剧 · 仅图片", "images"),
                    ("仅单集补图（旧版）", "episode"),
                ],
            ),
            select(
                "watch",
                "目录监控",
                [
                    ("自动（本地监听、网络挂载轮询）", "auto"),
                    ("兼容轮询（30 秒）", "poll"),
                    ("关闭目录监控", "off"),
                ],
            ),
        ),
        row(switch("auto", "接收 MP 入库与刮削事件"), switch("respect", "遵循 MP 目录和分项刮削开关")),
        row(
            field("VTextField", "delay", "变更稳定后等待（秒）", type="number", min=30, max=3600),
            field("VTextField", "hours", "全目录补漏间隔（小时）", type="number", min=1, max=720),
        ),
        switch("strict", "电视剧必须核对单集 ID（历史剧集组推荐，缺单集 NFO 时跳过）"),
        select("server", "补刮成功后通知 Jellyfin", [("不通知", ""), *((name, name) for name in servers)]),
        field(
            "VTextarea",
            "mapping",
            "路径映射：MP 目录 => Jellyfin 目录，每行一条，相同留空",
            placeholder="/library => /media",
            rows=2,
        ),
        {
            "component": "VAlert",
            "props": {
                "type": "info",
                "variant": "tonal",
                "text": "已有文件一律保留。先在「定时任务」执行「智能补刮 · 目录补漏」检查预览，确认后关闭预览并保存。"
                "目录监控与 MP 事件独立启用，短时间内的重复变化会合并。",
            },
        },
    ]
    return [{"component": "VForm", "content": content}], defaults
