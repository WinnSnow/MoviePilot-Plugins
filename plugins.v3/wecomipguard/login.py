"""Login lifecycle. Only the scheduler mutates sessions. UI reads an immutable projection."""

import time
from dataclasses import asdict
from threading import RLock

from .browser import inspect_page
from .models import (
    ACTIVE_STATES,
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
)
from .verification import WXCODE_USAGE, InvalidVerification, Verification
from .wecom import VerifyRejected, WeCom

LOGIN_PAGE = "打开 MoviePilot → 插件 → 企微可信IP守护 → 登录管理"
# Build-time host policy. V3 still validates the remote session on each sync.
LOCAL_FIRST = False
CLOUD_EXPIRED = "CookieCloud 服务器的 Cookie 已失效"


class Login:
    def __init__(
        self,
        config,
        store,
        cloud,
        notify,
        scheduler,
        on_recovered,
        factory=WeCom,
        browser=inspect_page,
        clock=time.time,
    ):
        self.config = config
        self.store = store
        self.cloud = cloud
        self.notify = notify
        self.scheduler = scheduler
        self.recovered = on_recovered
        self.factory = factory
        self.browser = browser
        self.clock = clock
        self.lock = RLock()
        self.state = LoginState.IDLE
        self.valid = False
        self.client = None
        self.identity = None
        self.candidate = None
        self.qr = None
        self.scan_user = ""
        self.verification = None
        self.confirmed = False
        self.batch = 0
        self.started = self.deadline = 0
        self.message = ""

    @property
    def active(self):
        return self.state in ACTIVE_STATES

    @property
    def stopped(self):
        return self.scheduler.stopping.is_set()

    def _new(self, cookies=()):
        return self.factory(self.config, cookies, self.scheduler.stopping.is_set)

    def _state(self, state, message=""):
        with self.lock:
            self.state = state
            self.message = message

    def public(self):
        with self.lock:
            data = {
                "state": self.state.value,
                "label": LABELS[self.state],
                "valid": self.valid,
                "message": self.message,
                "active": self.active,
            }
            if self.active:
                data.update(batch=self.batch, created=int(self.started), expires=int(self.deadline))
            if self.state == LoginState.WAIT_SCAN and self.qr and self.clock() < self.deadline:
                data["image"] = self.qr.as_data()
            if self.state == LoginState.WAIT_VERIFY and self.verification:
                data["verification"] = self.verification.public()
            return data

    def command_nonce(self, user):
        """Bind the received command to this attempt before the worker can switch logins."""
        with self.lock:
            if self.state != LoginState.WAIT_VERIFY or not self.verification:
                raise InvalidVerification(f"当前没有待验证的登录（{LABELS[self.state]}）。")
            if self.verification.expired(self.clock()):
                raise InvalidVerification("短信验证已结束，请发送 /wxlogin 重新扫码。")
            if self.scan_user and user != self.scan_user:
                raise InvalidVerification("请由本轮登录的发起人提交验证码。")
            return self.verification.nonce

    def _check_identity(self, identity):
        if not identity.corp_id or any(
            value and value != identity.corp_id
            for value in (self.config.corp_id, self.store.get("corp_id"))
        ):
            raise IdentityError("企业与绑定记录不一致，已保留本地会话")

    def remember(self):
        if self.valid and self.identity and self.client:
            self.store.save_session(self.client.cookies, self.identity.corp_id)

    def _adopt(self, client, identity, source, *, restored):
        self._check_identity(identity)
        if self.stopped:
            raise Cancelled()
        if not client.cookies:
            raise ProtocolError("企微未返回有效会话")
        self.store.save_session(client.cookies, identity.corp_id)
        self.store.set(
            corp_id=identity.corp_id,
            corp_name=identity.name or self.store.get("corp_name"),
            catalog=[asdict(app) for app in identity.apps],
            cookie_source=source,
            paused=False,
            auto_scan_used=False,
        )
        old = self.client
        self.client, self.identity = client, identity
        with self.lock:
            self.valid = True
            self._state(LoginState.LOGGED_IN)
        if old is not None and old is not client:
            old.close()
        self.store.status("keepalive", "正常")
        self.store.recovered("expired", "login_error", "keepalive", "qr_error")
        if restored:
            event = "restored" if source == "CookieCloud" else "login"
            self.notify.notify(
                event,
                "企业微信登录已恢复",
                f"会话来源 · {source}",
                recipient=self.scan_user if source == "扫码登录" else "",
            )
            if self.config.auto_sync:
                self.recovered()

    def _validate(self, client, source, restored, preserve=False):
        try:
            identity = client.check()
            self._check_identity(identity)
            if preserve:
                return False
            self._adopt(client, identity, source, restored=restored)
            return True
        finally:
            if self.client is not client:
                client.close()

    def _local_cookies(self):
        if self.valid and self.client:
            return self.client.cookies
        return self.store.read_session()

    def _check_failed(self, exc):
        self.store.status("keepalive", str(exc))
        if self.valid:
            self._state(LoginState.LOGGED_IN, "上次检查异常，保留有效会话")
        else:
            self._state(LoginState.IDLE, str(exc))

    def _validate_local(self, cookies, *, startup=False):
        """Only a missing or explicitly rejected session permits cloud recovery."""
        self._state(LoginState.CHECKING)
        if cookies:
            try:
                return self._validate(
                    self._new(cookies),
                    self.store.get("cookie_source") or "本地",
                    restored=not self.valid and not startup,
                )
            except LoginExpired:
                pass
            except Cancelled:
                raise
            except GuardError as exc:
                self._check_failed(exc)
                raise
        self.valid = False
        if self.client:
            self.client.close()
            self.client = None
        self.identity = None
        self._state(LoginState.EXPIRED)
        return False

    def cloud_expiry_message(self):
        if not self.valid:
            return f"{CLOUD_EXPIRED}。请扫码登录，或更新 CookieCloud 中的企微 Cookie。"
        if self.store.get("health").get("keepalive") != "正常":
            return f"{CLOUD_EXPIRED}。已保留本地会话，请检查最近一次保活结果。"
        source = "本地扫码登录" if self.store.get("cookie_source") == "扫码登录" else "本地登录"
        return f"{CLOUD_EXPIRED}。{source}有效，不影响功能使用。"

    def cloud_status(self):
        if not self.config.cc_enabled:
            return "未启用"
        if self.store.get("paused"):
            return "已退出，暂停自动同步"
        if not self.cloud.configured:
            return "未配置"
        health = self.store.get("health")
        if LOCAL_FIRST and self.valid:
            if health.get("keepalive") != "正常":
                return "待命，本地会话待复核"
            return "待命，本地会话有效"
        if health.get("cloud") == CLOUD_EXPIRED:
            return self.cloud_expiry_message()
        return health.get("cloud", "待检查")

    def sync(self, test=False, automatic=False):
        if self.active:
            return "登录进行中，已暂停 CookieCloud 同步"
        if not self.config.cc_enabled:
            return "CookieCloud 未开启"
        if automatic and self.store.get("paused"):
            return "已退出登录，暂停自动同步"
        if LOCAL_FIRST and not test and not self.store.get("paused"):
            cookies = self._local_cookies()
            if self._validate_local(cookies):
                result = "本地会话验证通过，未读取 CookieCloud"
                if not automatic:
                    self.store.record("CookieCloud", result)
                return result
            if cookies:
                self.store.status("keepalive", "登录失效")
        return self._pull_cloud(test=test, automatic=automatic)

    def _pull_cloud(self, *, test=False, automatic=False):
        previous = self.state
        self._state(LoginState.SYNCING)
        key = "cloud_test" if test else "cloud"
        try:
            cookies = self.cloud.download()
            if test:
                result = f"连接与解密成功，匹配 {len(cookies)} 条企微 Cookie"
            else:
                if not cookies:
                    raise ConfigError("未找到企微管理后台 Cookie")
                adopted = self._validate(self._new(cookies), "CookieCloud", True, preserve=self.valid)
                result = "CookieCloud 已恢复登录" if adopted else "云端会话验证通过，保留本地有效登录"
                if not adopted and automatic:
                    self.notify.notify("cc_ok", "CookieCloud 正常", result)
            self.store.status(key, result if test else "正常")
            self.store.recovered(key)
            if test or not automatic:
                self.store.record("CookieCloud", result)
            return result
        except Cancelled:
            raise
        except GuardError as exc:
            expired = isinstance(exc, LoginExpired)
            self.store.status(key, CLOUD_EXPIRED if expired else str(exc))
            message = self.cloud_expiry_message() if expired else str(exc)
            if self.store.incident(key, self.config.remind_minutes * 60):
                self.store.record("CookieCloud 连接测试" if test else "CookieCloud", message, "warning")
            if expired:
                raise LoginExpired(message) from None
            raise
        finally:
            if self.state == LoginState.SYNCING:
                self._state(previous)

    def check(self, startup=False):
        if self.active:
            return "登录进行中，保留当前登录上下文"
        if self.store.get("paused"):
            return "已退出登录，请手动扫码或同步 CookieCloud"
        cookies = self._local_cookies()
        if self._validate_local(cookies, startup=startup):
            self.notify.notify("keepalive", "企微保活正常", "企业身份已核对")
            if (
                not LOCAL_FIRST
                and startup
                and self.config.cc_startup
                and self.config.cc_enabled
                and self.cloud.configured
            ):
                self._try_cloud()
            return "登录正常"
        try:
            if self.config.cc_enabled and (self.config.cc_startup if startup else self.config.cc_on_expiry):
                if self._try_cloud():
                    return "CookieCloud 已恢复登录"
            if cookies and self.config.browser_check:
                try:
                    refreshed = self.browser(self.config, cookies, self.scheduler.stopping.is_set)
                    self._validate(self._new(refreshed), "浏览器复核", True)
                    return "浏览器复核登录正常"
                except LoginExpired:
                    pass
                except ConfigError as exc:
                    if self.store.incident("browser", self.config.remind_minutes * 60):
                        self.store.record("浏览器复核", str(exc), "warning")
            return self.expired()
        except Cancelled:
            raise
        except GuardError as exc:
            self._check_failed(exc)
            raise

    def _try_cloud(self):
        try:
            # check() already decided whether local login permits this download.
            self._pull_cloud(automatic=True)
        except Cancelled:
            raise
        except GuardError:
            return False
        return self.valid

    def expired(self):
        self.valid = False
        self._state(LoginState.EXPIRED)
        self.store.status("keepalive", "登录失效")
        initial = "expired" not in self.store.get("incidents")
        start_scan = self.config.auto_login and not self.store.get("auto_scan_used")
        if start_scan and self.notify.login_user and "qr" in self.config.events:
            # Combine expiry and QR into one actionable notification.
            self.store.record("企业微信需要登录", "管理后台登录失效，准备推送扫码通知", "warning")
            try:
                result = self.start()
            except Cancelled:
                raise
            except GuardError:
                self.notify.notify(
                    "expired",
                    "企业微信需要登录",
                    LOGIN_PAGE,
                    level="warning",
                    recipient=self.notify.login_user,
                    login_invalid=True,
                    incident="expired",
                )
                raise
            self.store.incident("expired", self.config.remind_minutes * 60)
            return result
        self.notify.notify(
            "expired" if initial else "reminder",
            "企业微信需要登录",
            LOGIN_PAGE,
            level="warning",
            incident="expired",
            recipient=self.notify.login_user,
            login_invalid=True,
        )
        if start_scan:
            return self.start()
        return "登录失效，请使用 /wxlogin 或在管理页扫码"

    def _dispose_scan(self):
        self.scheduler.cancel("poll")
        with self.lock:
            if self.candidate and self.candidate is not self.client:
                self.candidate.close()
            self.candidate = self.qr = self.verification = None
            self.confirmed = False

    def _finish(self, state, text):
        self._dispose_scan()
        self._state(LoginState.LOGGED_IN if self.valid else state, text)
        self.store.record("扫码登录", text, "warning" if state == LoginState.FAILED else "info")
        return text

    def _poll_later(self):
        self.scheduler.schedule("poll", self.poll, delay=self.config.poll_seconds, replace=True)

    def start(self, refresh=False):
        if self.active:
            if not refresh or self.state != LoginState.WAIT_SCAN:
                return LABELS[self.state] + "，沿用本次登录"
            # A scan may have occurred since the last poll. Check before rotating.
            current_qr = self.qr
            self.poll()
            if self.qr is not None and self.qr is not current_qr:
                return "已自动换码，" + LOGIN_PAGE
            if self.state == LoginState.WAIT_SCAN and self.message:
                return "正在确认扫码状态，请稍后再试"
            if self.state != LoginState.WAIT_SCAN:
                return LABELS[self.state]
        self.store.set(paused=False)
        return self._new_round(1, refresh=refresh)

    def _new_round(self, batch, refresh=False):
        self._dispose_scan()
        if batch == 1:
            self.scan_user = self.notify.login_user
        self._state(LoginState.CHECKING, "正在生成二维码")
        candidate = self._new()
        try:
            qr = candidate.create_qr()
        except Exception:
            candidate.close()
            self._state(LoginState.LOGGED_IN if self.valid else LoginState.FAILED, "获取二维码失败")
            raise
        with self.lock:
            self.candidate, self.qr, self.batch = candidate, qr, batch
            self.started = self.clock()
            self.deadline = self.started + self.config.scan_seconds
            self._state(LoginState.WAIT_SCAN)
        self.store.set(auto_scan_used=True)
        self._poll_later()
        text = f"{self.qr_description()}\n{LOGIN_PAGE}"
        if self.notify.requester:
            # The directed command reply carries the QR even when routine alerts are disabled.
            self.store.record("企业微信扫码登录", text)
        else:
            self.notify.notify(
                "qr" if batch == 1 and not refresh else "qr_refresh",
                "企业微信扫码登录",
                text,
                qr=qr,
                deadline=self.deadline,
                recipient=self.scan_user,
                login_invalid=not self.valid,
            )
        return "已生成登录二维码，" + LOGIN_PAGE

    def qr_description(self):
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.started))
        return f"第 {self.batch} 批 · {stamp}\n请使用企业微信扫码并在手机确认。"

    def _expired_qr(self):
        if self.state == LoginState.WAIT_SCAN and self.batch <= self.config.qr_retries:
            self._new_round(self.batch + 1)
        else:
            self._finish(LoginState.FAILED, "本轮登录已结束，请手动发起新一轮扫码")

    def poll(self):
        if not self.active or not self.candidate:
            return
        if self.state == LoginState.WAIT_VERIFY:
            if self.clock() >= self.deadline:
                self._finish(LoginState.FAILED, "短信验证已超时")
            else:
                self._poll_later()
            return
        try:
            status = "complete" if self.confirmed else self.candidate.poll(self.qr)
            self.message = ""
            if status == "complete":
                self.confirmed = True
                self._state(LoginState.VERIFYING)
                self._complete()
                return
            if status == "verify":
                with self.lock:
                    self.deadline = self.clock() + 300
                    self.verification = Verification(self.deadline)
                    self._state(LoginState.WAIT_VERIFY)
                instructions = LOGIN_PAGE + "，输入手机收到的 6 位验证码。"
                if self.config.wechat_source and self.config.admins:
                    instructions = WXCODE_USAGE + "\n也可" + instructions
                self.notify.notify(
                    "verify",
                    "企业微信需要短信验证",
                    "请在 5 分钟内完成短信验证。\n" + instructions,
                    recipient=self.scan_user,
                )
            elif status == "cancelled":
                self._finish(LoginState.CANCELLED, "手机已取消登录")
                return
            elif status == "expired":
                self._expired_qr()
                return
            elif status == "scanned" and self.state == LoginState.WAIT_SCAN:
                self.deadline = self.clock() + self.config.scan_seconds
                self._state(LoginState.WAIT_CONFIRM)
            elif self.clock() >= self.deadline:
                self._expired_qr()
                return
        except Cancelled:
            raise
        except (NetworkError, ProtocolError) as exc:
            if self.clock() >= self.deadline or not self.active:
                self._finish(LoginState.FAILED, str(exc))
                return
            self.message = str(exc)
        except GuardError as exc:
            self._finish(LoginState.FAILED, str(exc))
            return
        self._poll_later()

    def _complete(self):
        identity = self.candidate.check()
        self._adopt(self.candidate, identity, "扫码登录", restored=True)
        self._dispose_scan()

    def verify(self, nonce, code):
        if self.state != LoginState.WAIT_VERIFY or not self.verification:
            raise InvalidVerification("当前没有待验证的登录")
        with self.lock:
            self.verification.consume(nonce, code, self.clock())
            self._state(LoginState.VERIFYING)
        try:
            self.candidate.verify(code)
            self.confirmed = True
            self._complete()
            return TaskReport("验证成功，企业微信登录已恢复。")
        except Cancelled:
            raise
        except (VerifyRejected, NetworkError, ProtocolError) as exc:
            if self.confirmed:
                self._poll_later()
                return TaskReport("正在复核登录状态", "warning")
            if not self.verification.expired(self.clock()):
                self._state(LoginState.WAIT_VERIFY, str(exc))
                remaining = self.verification.limit - self.verification.attempts
                return TaskReport(f"{exc}，还可尝试 {remaining} 次", "warning")
            return TaskReport(self._finish(LoginState.FAILED, "验证已结束，请重新扫码"), "warning")
        except GuardError as exc:
            return TaskReport(self._finish(LoginState.FAILED, str(exc)), "error")

    def cancel(self):
        if not self.active:
            return "当前没有登录任务"
        return self._finish(LoginState.CANCELLED, "本轮登录已取消")

    def logout(self):
        # A delayed retry of a manual sync must not sign the user back in.
        self.scheduler.cancel("retry_sync")
        self.close()
        self.store.forget_session()
        self.store.set(paused=True, auto_scan_used=True)
        self._state(LoginState.IDLE, "已退出，自动登录已暂停")
        self.store.status("keepalive", "已退出")
        self.store.record("登录管理", self.message)
        return self.message

    def close(self):
        self._dispose_scan()
        if self.client:
            self.client.close()
        self.valid = False
        self.client = self.identity = None
