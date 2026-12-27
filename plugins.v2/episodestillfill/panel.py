"""MoviePilot 联邦组件接口，权限与「我的插件」管理页一致。"""

from app.db.user_oper import get_current_active_superuser
from fastapi import Depends, HTTPException, Response


def require_admin(user=Depends(get_current_active_superuser)):  # noqa: B008
    if not user.is_active or not user.is_superuser:
        raise HTTPException(status_code=403, detail="需要已启用的管理员账号")


def routes(plugin):
    def status(response: Response, logs: bool = True):
        response.headers["Cache-Control"] = "no-store, private"
        return plugin.status(logs=logs)

    def defaults(response: Response):
        # MP 2.12 可能只返回已保存的旧配置，需额外合并新字段和动态选项。
        response.headers["Cache-Control"] = "no-store, private"
        return plugin.get_form()[1]

    def scan(payload: dict):
        return plugin.request_scan(payload.get("preview"))

    return [
        {
            "path": path,
            "methods": [method],
            "endpoint": endpoint,
            "summary": name,
            "auth": "bear",
            "dependencies": [Depends(require_admin)],
        }
        for path, method, endpoint, name in (
            ("/status", "GET", status, "智能补刮运行状态与近期日志"),
            ("/defaults", "GET", defaults, "智能补刮配置选项"),
            ("/scan", "POST", scan, "按当前已保存配置执行目录补漏"),
        )
    ]
