"""MoviePilot V2 plugin entry point for 企微可信IP守护."""

from threading import RLock

from app.core.config import settings
from app.core.event import Event, eventmanager
from app.db.user_oper import get_current_active_superuser
from app.plugins import _PluginBase
from app.schemas.types import EventType, MessageChannel
from fastapi import Depends, HTTPException, Response

from .commands import registration
from .cookiecloud import CookieCloud
from .guard import Guard
from .models import EVENTS, Config, ConfigError, GuardError
from .pushplus import Notifications, PushPlus, resolve_token
from .storage import Store


def require_admin(user=Depends(get_current_active_superuser)):  # noqa: B008
    if not user.is_active or not user.is_superuser:
        raise HTTPException(status_code=403, detail="需要已启用的超级管理员账号")


class WeComIPGuard(_PluginBase):
    plugin_name = "企微可信IP守护"
    plugin_desc = "维护多应用可信 IPv4，支持 CookieCloud 恢复、扫码登录、PushPlus 和企微指令。"
    plugin_icon = "Wecom_A.png"
    plugin_version = "1.0.0"
    plugin_author = "WinnSnow"
    author_url = "https://github.com/WinnSnow/MoviePilot-Plugins"
    plugin_config_prefix = "wecomipguard_"
    plugin_order = 26
    auth_level = 1

    def __init__(self):
        super().__init__()
        self._lock = RLock()
        self._guard = None
        self._error = ""
        self._lease = None

    def _acquire(self, root):
        try:
            import fcntl
        except ImportError:  # non-POSIX MP hosts still serialize init/stop within this process
            return
        lease = (root / ".worker.lock").open("a")
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lease.close()
            raise ConfigError("已有同一数据目录的插件实例运行") from None
        self._lease = lease

    def _site(self, title, text):
        self.systemmessage.put(title=title, message=text, role="plugin")

    def _wechat(self, source, user, title, text):
        self.post_message(channel=MessageChannel.Wechat, source=source, userid=user, title=title, text=text)

    def init_plugin(self, config: dict = None):
        with self._lock:
            self.stop_service()
            self._error = ""
            try:
                conf = Config.load(config)
                root = self.get_data_path()
                if conf.enabled:
                    self._acquire(root)
                store = Store(root, conf.history_limit)
                if conf.enabled and conf.corp_id and store.get("corp_id") not in ("", conf.corp_id):
                    raise ConfigError("企业 ID 与已绑定企业不一致，请核对配置及数据目录")
                cloud = CookieCloud.from_config(conf, settings)
                token = resolve_token(conf, self.get_config) if conf.push_enabled else ""
                notify = Notifications(
                    conf,
                    store,
                    PushPlus(token, conf.timeout),
                    self._site,
                    lambda user, title, text: self._wechat(conf.wechat_source, user, title, text),
                )
                self._guard = Guard(conf, store, cloud, notify)
                self._guard.start()
            except Exception as exc:
                self.stop_service()
                self._error = (
                    str(exc) if isinstance(exc, GuardError) else "初始化异常，请检查数据目录和插件依赖"
                )
                self._site(self.plugin_name, self._error)

    def get_state(self):
        return bool(
            self._guard and self._guard.config.enabled and not self._guard.scheduler.stopping.is_set()
        )

    def stop_service(self):
        with self._lock:
            guard, self._guard = self._guard, None
            try:
                if guard:
                    guard.stop()
            finally:
                if self._lease:
                    self._lease.close()
                    self._lease = None

    def close(self):
        self.stop_service()

    @staticmethod
    def get_render_mode():
        return "vue", "dist/assets"

    def get_form(self):
        return None, Config().model()

    def get_page(self):
        return None

    def get_service(self):
        return []

    @staticmethod
    def get_command():
        return registration(EventType.PluginAction)

    @eventmanager.register(EventType.PluginAction)
    def command_action(self, event: Event):
        guard = self._guard
        if event and guard and guard.config.enabled:
            guard.command(event.event_data)

    def get_api(self):
        return [
            {
                "path": path,
                "endpoint": endpoint,
                "methods": [method],
                "auth": "bear",
                "dependencies": [Depends(require_admin)],
                "summary": title,
            }
            for path, method, endpoint, title in (
                ("/status", "GET", self.status, "企微守护运行概览"),
                ("/action", "POST", self.action, "执行企微守护操作"),
                ("/verify", "POST", self.verify, "提交当前企微登录验证"),
            )
        ]

    def status(self, response: Response):
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        guard = self._guard
        if not guard:
            return {"enabled": False, "events": EVENTS, "error": self._error or "插件已停止"}
        return guard.status()

    def action(self, payload: dict):
        name = payload.get("action")
        app_id = payload.get("app_id", "")
        if not isinstance(name, str) or not isinstance(app_id, str) or name == "verify":
            return {"success": False, "message": "操作参数无效"}
        return self._submit(name, app_id=app_id)

    def verify(self, payload: dict, response: Response):
        response.headers["Cache-Control"] = "no-store"
        code, nonce = payload.get("code"), payload.get("nonce")
        if not isinstance(code, str) or not isinstance(nonce, str) or len(code) != 6 or len(nonce) > 64:
            return {"success": False, "message": "请核对验证信息"}
        return self._submit("verify", code=code, nonce=nonce)

    def _submit(self, name, **kwargs):
        guard = self._guard
        if not guard:
            return {"success": False, "message": self._error or "插件已停止"}
        try:
            job_id = guard.submit(name, **kwargs)
        except GuardError as exc:
            return {"success": False, "message": str(exc)}
        return {
            "success": bool(job_id),
            "id": job_id,
            "message": "已加入任务队列" if job_id else "任务已在执行",
        }
