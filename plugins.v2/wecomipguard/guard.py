"""Orchestrate login, periodic checks and manual work on one scheduler."""

import time
from dataclasses import asdict
from functools import partial
from threading import Lock

from .commands import HELP, CommandGate
from .ip_manager import IPManager, detect
from .login import LOGIN_PAGE, Login
from .models import (
    EVENTS,
    LABELS,
    Cancelled,
    ConfigError,
    GuardError,
    IdentityError,
    LoginExpired,
    NetworkError,
    ProtocolError,
    mask,
)
from .scheduler import Scheduler

ACTIONS = {
    "check",
    "sync",
    "test_cloud",
    "test",
    "login",
    "qr",
    "cancel",
    "logout",
    "ip",
    "discover",
    "preview",
    "retry",
    "verify",
    "status",
    "help",
    "code",
}
IP_TASKS = {"ip", "resume", "periodic_ip", "integrity", "retry"}
RETRYABLE = IP_TASKS | {"check", "sync", "login", "periodic_cloud"}


class AppNetworkError(NetworkError):
    """An application failure already reported in the per-application summary."""


def task_key(name, app_id=""):
    if name == "retry":
        return "app_" + app_id
    if name in IP_TASKS:
        return "ip"
    if name == "periodic_cloud":
        return "sync"
    return name


class Guard:
    def __init__(
        self,
        config,
        store,
        cloud,
        notify,
        *,
        detector=detect,
        clock=time.time,
        monotonic=time.monotonic,
        **login_options,
    ):
        self.config = config
        self.store = store
        self.notify = notify
        self.cloud = cloud
        self.clock = clock
        self.monotonic = monotonic
        self.detector = detector
        self.scheduler = Scheduler(self._unexpected, monotonic, clock)
        self.ip = IPManager(store, self.scheduler.stopping.is_set)
        self.login = Login(
            config, store, cloud, notify, self.scheduler, self._resume, clock=clock, **login_options
        )
        self.gate = CommandGate(config, monotonic)
        self.last_action = {}
        self.serial = 0
        self.lock = Lock()
        self.next_due = {}

    def start(self, threaded=True):
        if not self.config.enabled or self.next_due:
            return
        periods = {
            "check": self.config.keepalive_minutes,
            "periodic_ip": self.config.ip_minutes,
            "integrity": self.config.integrity_minutes,
        }
        if self.config.cc_enabled:
            periods["periodic_cloud"] = self.config.cc_minutes
        self.periods = {k: t * 60 for k, t in periods.items()}
        self.next_due = {k: self.monotonic() + v for k, v in self.periods.items()}
        self.scheduler.schedule("startup", self._startup)
        self._schedule_tick()
        if threaded:
            self.scheduler.start()

    def _startup(self):
        self._execute("check", startup=True)
        self.scheduler.cancel("resume")
        self._execute("integrity")

    def _schedule_tick(self):
        self.scheduler.schedule(
            "maintenance",
            self._tick,
            delay=max(0, min(self.next_due.values()) - self.monotonic()),
            replace=True,
        )

    def _tick(self):
        now = self.monotonic()
        due = {key for key, at in self.next_due.items() if at <= now}
        for key in due:
            step = self.periods[key]
            self.next_due[key] += (int((now - self.next_due[key]) / step) + 1) * step
        try:
            if "check" in due:
                self._execute("check")
            if "periodic_cloud" in due and ("check" not in due or self.login.valid):
                if not self.login.active and self.cloud.configured:
                    self._execute("periodic_cloud")
            if "integrity" in due or "periodic_ip" in due:
                self.scheduler.cancel("resume")
                self._execute("integrity" if "integrity" in due else "periodic_ip")
        finally:
            self._schedule_tick()

    def _resume(self):
        self.scheduler.schedule("resume", partial(self._execute, "resume"), replace=True)

    def stop(self):
        self.scheduler.stop()
        self.login.close()

    def status(self):
        snapshot = self.store.snapshot()
        snapshot.pop("incidents")
        snapshot.pop("auto_scan_used")
        selected = self.config.agent_ids
        snapshot["apps"] = {x: snapshot["apps"].get(x, {"pending": True}) for x in selected}
        snapshot.update(
            {
                "login": self.login.public(),
                "server_time": self.clock(),
                "agent_ids": list(selected),
                "pending": [k for k, v in snapshot["apps"].items() if v.get("pending", True)],
                "ip_masked": mask(snapshot["ip"]),
                "scheduler": self.scheduler.status(),
                "enabled": self.config.enabled and not self.scheduler.stopping.is_set(),
                "cloud_configured": self.cloud.configured,
                "cloud_enabled": self.config.cc_enabled,
                "push_enabled": self.config.push_enabled,
                "events": EVENTS,
                "poll_seconds": self.config.poll_seconds,
                "last_action": self.last_action,
            }
        )
        return snapshot

    def _brief(self):
        pending = self.ip.pending(self.config.agent_ids)
        return (
            f"登录 · {LABELS[self.login.state]}\n公网 IP · {mask(self.store.get('ip'))}\n"
            f"管理应用 · {len(self.config.agent_ids)} 个，待同步 {len(pending)} 个\n"
            f"CookieCloud · {self.store.get('health').get('cloud', '未检查')}"
        )

    def command(self, data):
        accepted = self.gate.accept(data)
        if accepted:
            name, user = accepted
            return self.submit(name, user=user)
        return False

    def submit(self, name, *, user="", app_id="", nonce="", code=""):
        if not self.config.enabled or self.scheduler.stopping.is_set():
            raise ConfigError("插件未启用")
        if name not in ACTIONS:
            raise ConfigError("未知操作")
        if name == "retry" and app_id not in self.config.agent_ids:
            raise ConfigError("请选择已配置的应用")
        if name == "verify" and not self.login.public().get("verification"):
            raise ConfigError("当前没有待验证的登录")
        with self.lock:
            self.serial += 1
            serial = self.serial
        callback = partial(
            self._execute, name, user=user, app_id=app_id, nonce=nonce, code=code, serial=serial
        )
        if not self.scheduler.schedule("manual_" + name, callback):
            return 0
        return serial

    def _unexpected(self, name, exc):
        if isinstance(exc, Cancelled) or self.scheduler.stopping.is_set():
            return
        message = str(exc) if isinstance(exc, GuardError) else "内部处理异常，请检查配置、文件权限和依赖"
        self.notify.notify("fault", "企微守护任务异常", message, level="error", incident="task:" + name)

    def _retry(self, name, attempt, app_id):
        if attempt < self.config.retries and name in RETRYABLE:
            delays = self.config.retry_delays
            delay = delays[min(attempt, len(delays) - 1)]
            self.scheduler.schedule(
                "retry_" + task_key(name, app_id),
                partial(self._execute, name, attempt=attempt + 1, app_id=app_id),
                delay=delay,
                replace=True,
            )

    def _execute(self, name, *, attempt=0, startup=False, app_id="", nonce="", code="", user="", serial=0):
        if self.scheduler.stopping.is_set():
            return
        group = task_key(name, app_id)
        success = True
        try:
            text = self._dispatch(name, startup, app_id, nonce, code)
            if name in IP_TASKS:
                selected = (app_id,) if name == "retry" else self.config.agent_ids
                success = bool(selected) and not self.ip.pending(selected)
            elif name == "verify":
                success = self.login.valid and not self.login.active
            self.store.recovered("task:" + group)
            self.scheduler.cancel("retry_" + group)
        except Cancelled:
            return
        except Exception as exc:
            success = False
            if isinstance(exc, NetworkError):
                self._retry(name, attempt, app_id)
            text = str(exc) if isinstance(exc, GuardError) else "任务执行异常，请查看运行记录"
            if name not in ("periodic_cloud", "verify", "test_cloud", "sync") and not isinstance(
                exc, AppNetworkError
            ):
                self._unexpected(group, exc)
        if serial:
            self.last_action = {
                "id": serial,
                "name": name,
                "success": success,
                "message": text,
                "at": int(self.clock()),
            }
        if user:
            self.notify.reply(
                user, text, not self.login.valid or bool(self.ip.pending(self.config.agent_ids))
            )

    def _dispatch(self, name, startup, app_id, nonce, code):
        if name == "help":
            return HELP
        if name == "status":
            return self._brief()
        if name == "code":
            return f"{LABELS[self.login.state]}。{LOGIN_PAGE}。验证码只在管理页提交。"
        if name == "test":
            return self.notify.test()
        if name in ("login", "qr"):
            return self.login.start(refresh=name == "qr")
        if name == "cancel":
            self.scheduler.cancel("retry_login")
            return self.login.cancel()
        if name == "logout":
            self.scheduler.cancel("retry_login")
            self.scheduler.cancel("resume")
            return self.login.logout()
        if name == "verify":
            return self.login.verify(nonce, code)
        if name == "check":
            return self.login.check(startup)
        if name in ("sync", "test_cloud", "periodic_cloud"):
            return self.login.sync(test=name == "test_cloud", automatic=name == "periodic_cloud")
        if name == "discover":
            if not self.login.valid or self.login.active:
                raise ConfigError("请先完成登录")
            identity = self._identity(discover=True)
            self.login.remember()
            return f"已获取 {len(identity.apps)} 个应用"
        if name == "preview":
            return self._update(preview=True)
        if name in IP_TASKS:
            return self._update(force=name != "periodic_ip", single=app_id if name == "retry" else "")
        raise ConfigError("未知操作")

    def _identity(self, discover=False):
        client = self.login.client
        identity = client.check()
        if identity.corp_id != self.store.get("corp_id"):
            raise IdentityError("登录企业已改变，暂停写入")
        identity = client.map_agents(identity, self.config.agent_ids, discover=discover)
        self.login.identity = identity
        self.store.set(catalog=[asdict(x) for x in identity.apps])
        return identity

    def _public_ip(self, preview):
        try:
            current = self.detector(
                self.config.ip_sources, self.config.timeout, stopped=self.scheduler.stopping.is_set
            )
        except (NetworkError, ProtocolError) as exc:
            self.store.status("ip", str(exc))
            raise
        if preview:
            return current, False
        previous = self.store.get("ip")
        changed = previous != current
        if changed:
            self.ip.mark_pending(self.config.agent_ids)
            self.store.set(ip=current, previous_ip=previous)
            self.notify.notify("ip_change", "公网 IPv4 已变化", f"{mask(previous)} → {mask(current)}")
        else:
            self.notify.notify("unchanged", "公网 IPv4 未变化", mask(current))
        self.store.status("ip", "正常")
        return current, changed

    def _update(self, *, force=True, single="", preview=False):
        current, changed = self._public_ip(preview)
        selected = self.config.agent_ids
        if not selected:
            return "尚未选择应用，请在应用管理页配置"
        if single:
            selected = (single,)
        elif not (changed or force):
            selected = self.ip.pending(selected)
        if not selected:
            return "公网 IPv4 未变化"
        if not self.login.valid or self.login.active:
            if not preview:
                self.ip.mark_pending(selected)
            return "请先完成企业微信登录" if preview else "等待登录，已记录待同步应用"
        try:
            identity = self._identity()
            result = self.ip.reconcile(self.login.client, identity, selected, current, preview)
            if not result.expired:
                self.login.remember()
        except LoginExpired:
            if not preview:
                self.ip.mark_pending(selected)
            self.login.check()
            return "企微登录已失效，已触发恢复检查"
        except GuardError:
            if not preview:
                self.ip.mark_pending(selected)
            raise
        if preview:
            return f"预览完成 · 读取 {len(result.ok)}/{result.total}，预计修改 {len(result.changed)} 个应用"
        summary = f"{len(result.ok)}/{result.total} 成功"
        self.store.status("integrity", summary)
        apps = self.store.get("apps")
        items = [f"{apps[k].get('name', k)} · {'成功' if k in result.ok else '失败'}" for k in selected]
        text = "\n".join(
            [
                f"企业 · {identity.name or identity.corp_id}",
                f"公网 IP · {mask(self.store.get('previous_ip'))} → {mask(current)}",
                *items,
                f"更新结果 · {summary}",
                f"登录状态 · {'失效' if result.expired else '正常'}",
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock())),
            ]
        )
        for item in result.ok:
            self.scheduler.cancel("retry_app_" + item)
        if result.failed:
            self.notify.notify(
                "partial" if result.ok else "failure",
                "企微可信 IP 同步异常",
                text,
                incident="update",
                level="error",
            )
        else:
            resolved = "update" in self.store.get("incidents")
            if not self.ip.pending(self.config.agent_ids):
                self.store.recovered("update")
            if result.changed or resolved:
                self.notify.notify("success", "企业微信可信 IP 更新成功", text)
        if result.expired:
            self.login.check()
        elif result.network:
            raise AppNetworkError("应用更新遇到网络异常，已保留待同步记录")
        return f"可信 IP 同步 · {summary}"
