"""MoviePilot V3 plugin entry point for 企微可信IP守护."""

from threading import Lock, RLock
from weakref import ref

from app.api.dependencies.auth import get_current_active_superuser
from app.schemas.types import EventType
from app.sdk.config import settings
from app.sdk.events import Event, eventmanager
from fastapi import Depends, HTTPException, Response

from .api_models import ActionResult, DiagnosticResult, StatusResult
from .commands import registration
from .cookiecloud import CookieCloud
from .delivery import WeComSender, channel_names
from .guard import Guard
from .ip_manager import diagnose
from .models import (
    EVENTS,
    IP_SOURCES,
    IP_SOURCES_VERSION,
    Config,
    ConfigError,
    GuardError,
    migrate_ip_sources,
)
from .pushplus import Notifications, PushPlus, resolve_token
from .storage import Store, log_event

try:
    from app.sdk.plugin import _PluginBase
except ModuleNotFoundError as exc:
    # The first 3.0 releases still expose the base class through app.plugins.
    if exc.name != "app.sdk.plugin":
        raise
    from app.plugins import _PluginBase


def require_admin(user=Depends(get_current_active_superuser)):  # noqa: B008
    if not user.is_active or not user.is_superuser:
        raise HTTPException(status_code=403, detail="需要已启用的超级管理员账号")


class _HttpRoutes:
    """MP can keep a route longer than a plugin. Never bind it to a particular worker."""

    def __init__(self, plugin):
        self._instance_id = type(plugin).__name__
        self._identity = self._key(plugin)
        try:
            from app.sdk.plugin import PluginManager

            self._manager = PluginManager.get_existing_instance
        except (ImportError, AttributeError):
            # Early V3 has no registry API. Do not keep even that instance alive.
            self._manager = None
            self._legacy = ref(plugin)

    @staticmethod
    def _key(plugin):
        # Reloading changes class identity. Another market plugin also uses our ID.
        return (
            type(plugin).__name__,
            getattr(plugin, "_http_contract", None),
            getattr(plugin, "plugin_author", None),
            getattr(plugin, "is_clone", False),
            getattr(plugin, "plugin_instance_id", None),
            getattr(plugin, "plugin_source_id", None),
        )

    def _current(self):
        try:
            if self._manager is None:
                current = self._legacy()
            else:
                manager = self._manager()
                current = manager.running_plugins.get(self._instance_id) if manager is not None else None
            if current is None or self._key(current) != self._identity:
                return None
            # MP publishes before init and removes after close. Preserve real init errors.
            guard = current._guard
            if guard is None:
                return current if current._error else None
            return None if guard.scheduler.stopping.is_set() else current
        except Exception:
            # During shutdown, never fall back to a previous instance or create a manager.
            return None

    def status(self, response: Response):
        current = self._current()
        if current is not None:
            return current.status(response)
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        return {"enabled": False, "events": EVENTS, "error": "插件已停止"}

    @staticmethod
    def _unavailable(response=None):
        if response is not None:
            response.headers["Cache-Control"] = "no-store"
        return {"success": False, "message": "插件已停止"}

    def test_ip(self, payload: dict, response: Response):
        current = self._current()
        return current.test_ip(payload, response) if current is not None else self._unavailable(response)

    def action(self, payload: dict):
        current = self._current()
        return current.action(payload) if current is not None else self._unavailable()

    def verify(self, payload: dict, response: Response):
        current = self._current()
        return current.verify(payload, response) if current is not None else self._unavailable(response)


class WeComIPGuard(_PluginBase):
    plugin_name = "企微可信IP守护"
    plugin_desc = (
        "自动维护多应用的企业微信可信 IPv4，支持 CookieCloud 恢复、扫码登录、PushPlus 提醒和企微指令。"
    )
    plugin_icon = "Wecom_A.png"
    plugin_version = "2.0.3"
    plugin_label = "消息通知"
    plugin_author = "WinnSnow"
    author_url = "https://github.com/WinnSnow/MoviePilot-Plugins"
    plugin_config_prefix = "wecomipguard_"
    plugin_order = 26
    auth_level = 1
    _http_contract = "WinnSnow/WeComIPGuard:1"

    def __init__(self):
        super().__init__()
        self._lock = RLock()
        self._probe_lock = Lock()
        self._migration_pending = False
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

    def init_plugin(self, config: dict = None):
        with self._lock:
            self.stop_service()
            self._error = ""
            self._migration_pending = False
            try:
                upgraded = migrate_ip_sources(config)
                conf = Config.load(upgraded)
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
                    WeComSender(conf),
                )
                self._guard = Guard(conf, store, cloud, notify)
                if upgraded is not config:
                    try:
                        self._migration_pending = not self.update_config(upgraded)
                    except Exception:
                        self._migration_pending = True
                    if self._migration_pending:
                        self._site(self.plugin_name, "本次已使用国内 IP 查询源，请在高级设置中重新保存配置")
                if conf.enabled:
                    log_event(
                        "插件启动",
                        f"v{self.plugin_version} · {len(conf.agent_ids)} 个应用，"
                        f"{len(conf.ip_sources)} 个 IP 查询源，每 {conf.ip_minutes} 分钟检测一次",
                    )
                else:
                    log_event("插件停用", "自动维护未运行")
                self._guard.start()
            except Exception as exc:
                self.stop_service()
                self._error = (
                    str(exc) if isinstance(exc, GuardError) else "初始化异常，请检查数据目录和插件依赖"
                )
                log_event("初始化失败", self._error, "error")
                self._site(self.plugin_name, self._error)

    def get_state(self):
        guard = self._guard
        return bool(guard and guard.config.enabled and not guard.scheduler.stopping.is_set())

    def stop_service(self):
        with self._lock:
            guard, self._guard = self._guard, None
            try:
                if guard:
                    guard.stop()
                    if guard.config.enabled:
                        log_event("插件停止", "已停止自动维护")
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
        return None, {
            **Config().model(),
            "ip_sources_version": IP_SOURCES_VERSION,
            "_ip_defaults": list(IP_SOURCES),
            "_ip_pending": self._migration_pending,
            "_wechat_sources": channel_names(),
        }

    def get_page(self):
        return None

    def get_service(self):
        return []

    @classmethod
    def get_command(cls):
        # The command namespace and PluginAction bus are shared by all instances.
        return [] if getattr(cls, "is_clone", False) else registration(EventType.PluginAction)

    @eventmanager.register(EventType.PluginAction)
    def command_action(self, event: Event):
        if getattr(self, "is_clone", False):
            return
        guard = self._guard
        if event and guard and guard.config.enabled:
            guard.command(event.event_data)
        elif (
            event
            and isinstance(event.event_data, dict)
            and event.event_data.get("action") == "wecomipguard"
        ):
            log_event("企微指令", "插件未启用或初始化失败，未执行", "warning")

    def get_api(self):
        routes = _HttpRoutes(self)
        return [
            {
                "path": path,
                "endpoint": endpoint,
                "methods": [method],
                "auth": "bear",
                "dependencies": [Depends(require_admin)],
                "response_model": model,
                "response_model_exclude_unset": True,
                "summary": title,
            }
            for path, method, endpoint, title, model in (
                ("/status", "GET", routes.status, "企微守护运行概览", StatusResult),
                ("/test_ip", "POST", routes.test_ip, "仅检测公网 IPv4 出口", DiagnosticResult),
                ("/action", "POST", routes.action, "执行企微守护操作", ActionResult),
                ("/verify", "POST", routes.verify, "提交当前企微登录验证", ActionResult),
            )
        ]

    def status(self, response: Response):
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        guard = self._guard
        if not guard:
            return {"enabled": False, "events": EVENTS, "error": self._error or "插件已停止"}
        return guard.status()

    def test_ip(self, payload: dict, response: Response):
        response.headers["Cache-Control"] = "no-store, private"
        try:
            conf = Config.load(
                {"ip_sources": payload.get("ip_sources"), "timeout": payload.get("timeout", Config.timeout)}
            )
        except ConfigError as exc:
            return {"success": False, "message": str(exc)}
        if not self._probe_lock.acquire(blocking=False):
            return {"success": False, "message": "正在检测公网 IP，请稍后再试"}
        try:
            return diagnose(conf.ip_sources, conf.timeout)
        finally:
            self._probe_lock.release()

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
