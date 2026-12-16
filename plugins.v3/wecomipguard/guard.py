"""Orchestrate login, periodic checks and manual work on one scheduler."""

import time
from dataclasses import asdict
from functools import partial
from threading import Lock

from .commands import COMMAND_NAMES, HELP, Command, CommandGate
from .ip_manager import IPManager, detect
from .login import LOCAL_FIRST, LOGIN_PAGE, Login
from .models import (
    EVENTS,
    LABELS,
    Cancelled,
    ConfigError,
    GuardError,
    IdentityError,
    LoginExpired,
    LoginState,
    NetworkError,
    ProtocolError,
    TaskReport,
    mask,
)
from .scheduler import Scheduler
from .storage import log_event
from .verification import WXCODE_USAGE, InvalidVerification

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
IP_TITLES = {
    "ip": "手动同步 IP",
    "resume": "登录恢复后同步 IP",
    "periodic_ip": "定时检测 IP",
    "integrity": "可信 IP 巡检",
    "retry": "重试同步 IP",
    "preview": "可信 IP 预览",
}
IP_TASKS = IP_TITLES.keys() - {"preview"}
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
        self.ip_progress = ""
        self.checked_agents = set()
        self.ip = IPManager(store, self.scheduler.stopping.is_set, self._progress)
        self.login = Login(
            config, store, cloud, notify, self.scheduler, self._resume, clock=clock, **login_options
        )
        self.gate = CommandGate(config, monotonic, verification_nonce=self.login.command_nonce)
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
            # V2's keepalive already checks local login and its recovery path.
            overlap = "check" in due and (LOCAL_FIRST or not self.login.valid)
            if "periodic_cloud" in due and not overlap:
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
        progress = self.ip_progress
        if not progress and self.scheduler.queued("manual_ip", "manual_retry", "manual_preview"):
            progress = "IP 任务已排队，等待前一项任务完成"
        snapshot = self.store.snapshot()
        # Keep the last actual cloud check and its timestamp separate from the live status.
        snapshot["health"]["cloud_status"] = self.login.cloud_status()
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
                "ip_progress": progress,
                "scheduler": self.scheduler.status(),
                "enabled": self.config.enabled and not self.scheduler.stopping.is_set(),
                "cloud_configured": self.cloud.configured,
                "cloud_enabled": self.config.cc_enabled,
                "push_enabled": self.config.push_enabled,
                "wechat_configured": bool(self.config.wechat_source and self.config.admins),
                "wechat_issue": self.gate.last_issue,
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
            f"CookieCloud · {self.login.cloud_status()}"
        )

    def command(self, data):
        accepted = self.gate.accept(data)
        if not accepted:
            return False
        log_event("企微指令", f"收到 {COMMAND_NAMES[accepted.name]}，来源和管理员已核对")
        return self._enqueue(accepted)

    def submit(self, name, *, user="", app_id="", nonce="", code=""):
        return self._enqueue(Command(name, user, code=code, nonce=nonce), app_id)

    def _enqueue(self, command, app_id=""):
        name, user = command.name, command.user
        if not self.config.enabled or self.scheduler.stopping.is_set():
            raise ConfigError("插件未启用")
        if name not in ACTIONS:
            raise ConfigError("未知操作")
        if name == "retry" and app_id not in self.config.agent_ids:
            raise ConfigError("请选择已配置的应用")
        if name == "verify" and not user and not self.login.public().get("verification"):
            raise ConfigError("当前没有待验证的登录")
        with self.lock:
            self.serial += 1
            serial = self.serial
        callback = partial(self._execute, command, app_id=app_id, serial=serial)
        # The command gate handles replay. Distinct users must each receive their own answer.
        key = f"command_{serial}" if user else "manual_" + name
        if not self.scheduler.schedule(key, callback):
            return 0
        return serial

    def _unexpected(self, name, exc, *, record=True):
        if isinstance(exc, Cancelled) or self.scheduler.stopping.is_set():
            return
        message = str(exc) if isinstance(exc, GuardError) else "内部处理异常，请检查配置、文件权限和依赖"
        self.notify.notify(
            "fault", "企微守护任务异常", message, level="error", incident="task:" + name, record=record
        )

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

    def _execute(self, task: str | Command, *, attempt=0, **kwargs):
        if self.scheduler.stopping.is_set():
            return
        command = Command(task, "") if isinstance(task, str) else task
        name = command.name
        self.checked_agents.clear()
        title = IP_TITLES.get(name)
        if title:
            if attempt:
                title += f"（第 {attempt} 次重试）"
            self._progress(f"{title}，正在查询公网 IPv4")
        self.notify.requester = command.user
        try:
            self._perform(command, title, attempt, **kwargs)
        finally:
            self.notify.requester = ""
            if title:
                self.ip_progress = ""

    def _progress(self, message):
        self.ip_progress = message
        log_event("IP 任务", message)

    def _perform(self, command, title, attempt, *, startup=False, app_id="", serial=0):
        name, user = command.name, command.user
        group = task_key(name, app_id)
        prior_qr = self.login.qr
        success = True
        level = "info"
        try:
            if command.problem:
                raise InvalidVerification(command.problem)
            text = self._dispatch(command, startup, app_id)
            if isinstance(text, TaskReport):
                text, level = text.text, text.level
                success = level == "info"
            self.store.recovered("task:" + group)
            self.scheduler.cancel("retry_" + group)
        except Cancelled:
            return
        except Exception as exc:
            success = False
            level = "error"
            if isinstance(exc, NetworkError):
                self._retry(name, attempt, app_id)
            text = str(exc) if isinstance(exc, GuardError) else "任务执行异常，请查看运行记录"
            if (
                not user
                and name not in ("periodic_cloud", "verify", "test_cloud", "sync")
                and not isinstance(exc, AppNetworkError)
            ):
                self._unexpected(group, exc, record=not title)
        reply = text
        if title:
            self.store.record(title, text, level, ip_result=True)
            text = text.partition("\n")[0]
        if serial:
            self.last_action = {
                "id": serial,
                "name": name,
                "success": success,
                "message": text,
                "at": int(self.clock()),
            }
        if user:
            self._reply(name, user, reply, prior_qr, level)

    def _reply(self, name, user, text, prior_qr, level):
        command = COMMAND_NAMES[name]
        title = f"企微可信IP守护 · {command}"
        self.store.record("企微指令", f"{command} 执行结果\n{text}", level)
        waiting = self.login.state == LoginState.WAIT_SCAN and self.clock() < self.login.deadline
        include_qr = name in ("login", "qr") or self.login.qr is not prior_qr
        qr = self.login.qr if waiting and include_qr else None
        if qr:
            text += f"\n{self.login.qr_description()}"
        elif self.login.state == LoginState.WAIT_SCAN and not waiting:
            text += "\n二维码已过期，请用 /wxqr 刷新。"
        error = self.notify.send_app(user, title, text, qr, self.login.deadline if qr else None)
        if not error:
            self.store.record(
                "企微回复", f"{command} · 企微应用已接受" + ("文字和二维码" if qr else "文字")
            )
            return

        guidance = ""
        if error.code == 60020 and name == "verify" and level != "info":
            # A rejected code must never start a new login or schedule an IP write.
            guidance = "请核对当前登录状态。"
        elif error.code == 60020:
            if not self.login.valid:
                guidance = self._login_guidance(name)
                if (
                    not qr
                    and self.login.state == LoginState.WAIT_SCAN
                    and self.clock() < self.login.deadline
                ):
                    qr = self.login.qr
                    text += f"\n{self.login.qr_description()}"
                if LOGIN_PAGE not in text:
                    text += f"\n{LOGIN_PAGE}"
            elif name != "ip" and self.config.auto_sync and self.config.agent_ids:
                self._resume()
                text += "\n已安排重新核对选中应用的可信 IP。"
            elif name == "ip":
                self._schedule_recheck()
        sent = self.notify.fallback(
            title,
            f"{command}\n{text}",
            error,
            login_invalid=not self.login.valid,
            guidance=guidance,
            qr=qr,
            deadline=self.login.deadline if qr else None,
        )
        self.store.record(
            "企微回复",
            f"{command} · " + ("PushPlus 已接受备用通知" if sent else "备用推送未成功，请查看 MP 站内提醒"),
            "warning" if sent else "error",
        )

    def _login_guidance(self, name):
        if self.login.state == LoginState.WAIT_CONFIRM:
            return "已扫码，请在手机上确认登录。"
        if self.login.state == LoginState.WAIT_VERIFY:
            return "正在等待短信验证。" + WXCODE_USAGE
        if self.login.state == LoginState.VERIFYING:
            return "已提交验证，正在确认登录。"
        if name == "cancel" or self.store.get("paused"):
            return "已暂停本轮登录。需要时请发送 /wxlogin 重新登录。"
        if (
            name not in ("login", "qr", "check")
            and self.config.auto_login
            and not self.login.active
            and not self.store.get("auto_scan_used")
        ):
            try:
                self.login.start()
            except Cancelled:
                raise
            except Exception:
                self.store.record("扫码登录", "获取二维码失败，请手动重试", "warning")
        if self.login.state == LoginState.WAIT_SCAN and self.clock() < self.login.deadline:
            return "请扫码登录后恢复同步。"
        return "请发送 /wxlogin 或在 MP 登录管理页扫码登录。"

    def _schedule_recheck(self):
        if not self.notify.blocked_users:
            return
        if getattr(self.notify.wechat, "agent_id", "") not in self.checked_agents:
            return
        if self.scheduler.schedule("wechat_recheck", self._recheck, delay=60):
            self.store.record("企微回复", "可信 IP 已核对，60 秒后确认应用发送能力")

    def _recheck(self):
        for user in tuple(self.notify.blocked_users):
            error = self.notify.send_app(user, "企微可信IP守护", "可信 IP 已核对，企微应用消息发送已恢复。")
            self.notify.blocked_users.discard(user)
            if error:
                self.store.record(
                    "企微回复", "恢复确认失败，请核对企微渠道与实际出口，本轮不再重试", "warning"
                )
            else:
                self.store.record("企微回复", "企微应用已接受恢复确认消息")

    def _dispatch(self, command, startup, app_id):
        name = command.name
        if name == "help":
            return HELP
        if name == "status":
            return self._brief()
        if name == "code":
            state = LABELS[self.login.state]
            if self.login.state == LoginState.WAIT_VERIFY and self.login.verification:
                if self.login.scan_user and command.user != self.login.scan_user:
                    return f"{state}。请由本轮登录的发起人提交验证码。"
                remaining = self.login.verification.public()["remaining"]
                return f"{state}，还可尝试 {remaining} 次。\n{WXCODE_USAGE}\n也可{LOGIN_PAGE}。"
            return f"{state}。等待短信验证时，{WXCODE_USAGE}\n也可{LOGIN_PAGE}。"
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
            return self.login.verify(command.nonce, command.code)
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
        self._progress(f"已查到公网 IPv4 {mask(current)}，正在核对同步条件")
        if preview:
            return current, False
        previous = self.store.get("ip")
        changed = previous != current
        if changed:
            self.ip.mark_pending(self.config.agent_ids)
            self.store.set(ip=current, previous_ip=previous)
            self.notify.notify("ip_change", "公网 IPv4 已变化", f"{mask(previous)} → {mask(current)}")
        else:
            self.notify.notify("unchanged", "公网 IPv4 未变化", mask(current), record=False)
        self.store.status("ip", "正常")
        return current, changed

    def _update(self, *, force=True, single="", preview=False):
        current, changed = self._public_ip(preview)
        address = f"公网 IP {mask(current)}"
        selected = self.config.agent_ids
        if not selected:
            return TaskReport(f"{address} · 尚未选择应用，请先在插件配置中选择应用", "warning")
        if single:
            selected = (single,)
        elif not (changed or force):
            selected = self.ip.pending(selected)
        if not selected:
            return TaskReport(f"{address} · 出口未变，无待同步应用，本轮未写入")
        if not self.login.valid or self.login.active:
            if not preview:
                self.ip.mark_pending(selected)
            reason = "请先完成企业微信登录" if preview else "等待登录，已记录待同步应用"
            return TaskReport(f"{address} · {reason}", "warning")
        try:
            self._progress(f"{address} · 正在核对企业身份和 {len(selected)} 个应用")
            identity = self._identity()
            result = self.ip.reconcile(self.login.client, identity, selected, current, preview)
            if not result.expired:
                self.login.remember()
        except LoginExpired:
            if not preview:
                self.ip.mark_pending(selected)
            self.login.check()
            return TaskReport(f"{address} · 企微登录已失效，已触发恢复检查", "warning")
        except GuardError:
            if not preview:
                self.ip.mark_pending(selected)
            raise
        return self._report(result, identity, selected, address, changed, preview)

    def _report(self, result, identity, selected, address, changed, preview):
        apps = self.store.get("apps")
        items = []
        for key in selected:
            app = apps[key]
            if key in result.failed:
                decision = app["preview_error" if preview else "error"]
            elif preview:
                decision = "缺少当前 IP，预计更新" if key in result.changed else "可信 IP 已一致，无需更新"
            else:
                decision = app["decision"]
            items.append(f"应用 {key} · {decision}")
        same = len(result.ok) - len(result.changed)
        counts = f"{len(result.ok)}/{result.total}"
        if preview:
            summary = f"预览完成 · 读取 {counts}，预计更新 {len(result.changed)} 个，未写入"
        elif not result.failed and not result.changed:
            summary = f"{counts} 个应用可信 IP 已一致，无需更新"
        else:
            summary = f"{counts} 成功 · 已更新 {len(result.changed)} 个，无需更新 {same} 个，失败 {len(result.failed)} 个"
        headline = f"{address} · {summary}"
        report = TaskReport("\n".join([headline, *items]), "error" if result.failed else "info")
        if preview:
            return report
        self.store.status("integrity", summary)
        self._progress(f"{headline}，正在完成同步")
        text = "\n".join(
            [
                f"企业 · {identity.name or identity.corp_id}",
                f"公网 IP · {mask(self.store.get('previous_ip'))} → {mask(self.store.get('ip'))}"
                if changed
                else address,
                *[f"{apps[k].get('name', k)} · {line}" for k, line in zip(selected, items, strict=True)],
                f"更新结果 · {summary}",
                f"登录状态 · {'失效' if result.expired else '正常'}",
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock())),
            ]
        )
        for item in result.ok:
            self.scheduler.cancel("retry_app_" + item)
            agent = identity.resolve(item).agent_id
            if agent:
                self.checked_agents.add(agent)
        if result.failed:
            self.notify.notify(
                "partial" if result.ok else "failure",
                "企微可信 IP 同步异常",
                text,
                incident="update",
                level="error",
                record=False,
            )
        else:
            resolved = "update" in self.store.get("incidents")
            if not self.ip.pending(self.config.agent_ids):
                self.store.recovered("update")
            if result.changed or resolved:
                title = "企业微信可信 IP 更新成功" if result.changed else "企业微信可信 IP 已恢复一致"
                self.notify.notify("success", title, text, record=False)
        self._schedule_recheck()
        if result.expired:
            self.login.check()
        elif result.network:
            raise AppNetworkError(report.text)
        return report
