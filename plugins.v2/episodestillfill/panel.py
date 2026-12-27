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
        # 旧版页面即使带 preview=false 也只允许触发只读扫描。
        if set(payload) - {"preview"}:
            return {"success": False, "message": "扫描只使用已配置的媒体目录"}
        return plugin.request_scan()

    def results(response: Response, page: int = 1, size: int = 30, state: str = "", q: str = ""):
        response.headers["Cache-Control"] = "no-store, private"
        return plugin.results(page, size, state, q)

    def fill(payload: dict):
        return plugin.request_fill(payload)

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
            ("/scan", "POST", scan, "只读扫描缺失项"),
            ("/results", "GET", results, "分页查询手动扫描结果"),
            ("/fill", "POST", fill, "按扫描结果补刮指定文件"),
        )
    ]
