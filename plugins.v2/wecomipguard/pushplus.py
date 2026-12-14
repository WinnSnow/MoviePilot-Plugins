"""个人 PushPlus 通知、站内回退和定向企微回复。"""

import hashlib
import html
import time
from urllib.parse import parse_qs, urlsplit

import requests

from .delivery import DeliveryError
from .models import Config, ConfigError, GuardError, NetworkError, ProtocolError
from .wecom import QR, QR_KEY, QR_PATH, qr_mime

SEND = "https://www.pushplus.plus/send"


def resolve_token(config: Config, get_config):
    if config.push_reuse:
        for plugin in ("PushPlusMsgs", "PushPlus"):
            try:
                settings = get_config(plugin) or {}
                token = str(settings.get("token") or "").strip()
                if token:
                    return token
            except Exception:
                continue
    return config.push_token


class PushPlus:
    def __init__(self, token, timeout=10, clock=time.time):
        self.token = token
        self.timeout = timeout
        self.clock = clock

    def _public(self, qr: QR, deadline):
        """Probe the exact WeCom image from a separate, cookie-free session."""
        parsed = urlsplit(qr.url)
        if (
            qr.url.split("?", 1)[0] != QR_PATH
            or not QR_KEY.fullmatch(qr.key)
            or parse_qs(parsed.query).get("qrcode_key") != [qr.key]
        ):
            return False
        try:
            with requests.Session() as session:
                session.trust_env = False
                with session.get(
                    qr.url,
                    timeout=min(self.timeout, max(1, deadline - self.clock())),
                    allow_redirects=False,
                    stream=True,
                ) as response:
                    if response.status_code != 200:
                        return False
                    buf = bytearray()
                    for part in response.iter_content(8192):
                        buf.extend(part)
                        if len(buf) > 512 * 1024:
                            return False
                    return bool(
                        qr_mime(buf) and hashlib.sha256(buf).digest() == hashlib.sha256(qr.raw).digest()
                    )
        except requests.RequestException:
            return False

    def send(self, title, text, qr=None, deadline=None):
        if not self.token:
            raise ConfigError("未配置 PushPlus 个人 Token")
        if (qr and not deadline) or (deadline and deadline <= self.clock()):
            raise ProtocolError("二维码已超出发送时限")
        use_image = bool(qr and self._public(qr, deadline))
        if qr and not use_image:
            text += "\n图片外链校验失败，请打开 MoviePilot 插件登录管理页扫码。"
        if use_image:
            content = html.escape(text).replace("\n", "<br>") + (
                f'<br><img src="{html.escape(qr.url, quote=True)}" alt="企微登录二维码" width="260">'
            )
        else:
            content = text
        # Do not pass a group/topic from any reused notification configuration.
        payload = {
            "token": self.token,
            "title": title,
            "content": content,
            "channel": "wechat",
            "template": "html" if use_image else "txt",
        }
        if deadline:
            if deadline <= self.clock():
                raise ProtocolError("二维码已超出发送时限")
            payload["timestamp"] = str(int(deadline * 1000))
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(SEND, json=payload, timeout=self.timeout, allow_redirects=False)
                if response.status_code != 200 or str(response.json().get("code")) != "200":
                    if use_image:
                        return self.send(
                            title, text + "\n图片发送失败，请在插件页面扫码。", deadline=deadline
                        )
                    raise ProtocolError("PushPlus 未接受消息，请检查个人 Token 和额度")
        except requests.RequestException:
            raise NetworkError("PushPlus 网络异常") from None
        except (ValueError, AttributeError):
            raise ProtocolError("PushPlus 响应格式异常") from None
        return "图片" if use_image else "文字"


class Notifications:
    def __init__(self, config, store, push, site, wechat):
        self.conf = config
        self.store = store
        self.push = push
        self.site = site
        self.wechat = wechat
        self.requester = ""
        self.blocked_users = set()

    @property
    def login_user(self):
        if self.requester:
            return self.requester
        if self.conf.wechat_source and len(self.conf.admins) == 1:
            return self.conf.admins[0]
        return ""

    def _post(self, title, text, qr=None, deadline=None):
        if not self.conf.push_enabled:
            return False
        try:
            kind = self.push.send(title, text, qr, deadline)
            self.store.status("push", "正常" if not qr or kind == "图片" else "已转文字")
            self.store.recovered("push")
            return True
        except Exception as exc:
            message = str(exc) if isinstance(exc, GuardError) else "PushPlus 未确认接收，请检查配置"
            self.store.status("push", message)
            if self.store.incident("push", self.conf.remind_minutes * 60):
                self.store.record("PushPlus", message, "error")
            return False

    def _local(self, title, text):
        try:
            self.site(title, text)
        except Exception:
            self.store.record("站内通知", "消息投递失败", "error")

    def send_app(self, user, title, text, qr=None, deadline=None):
        """Return None only for positive API acknowledgement of every message."""
        try:
            if not self.conf.wechat_source or user not in self.conf.admins:
                raise DeliveryError("未匹配企微渠道和管理员")
            if self.wechat(user, title, text, qr, deadline) is not True:
                raise DeliveryError("企微未确认接收消息")
        except DeliveryError as exc:
            problem = exc
        except Exception:
            problem = DeliveryError("企微发送异常，未确认接收")
        else:
            self.blocked_users.discard(user)
            self.store.status("wechat", "正常")
            return None
        if problem.code == 60020:
            self.blocked_users.add(user)
        self.store.status("wechat", str(problem))
        self.store.record("企微发送失败", f"{title} · {problem}", "warning")
        return problem

    def fallback(self, title, text, problem, *, login_invalid=False, guidance="", qr=None, deadline=None):
        if problem.code == 60020 and login_invalid:
            title = "可信 IP 失效 · 更新可信 IP 失败"
            guidance = guidance or "请扫码登录后恢复同步。"
            self.store.record("企微告警", f"{title}（60020）· {guidance}", "warning")
            text = f"企微拒绝当前出口（60020），管理后台登录不可用。\n{guidance}\n{text}"
        else:
            text = f"企微发送失败 · {problem}\n{text}"
        if qr and (not deadline or deadline <= self.store.clock()):
            qr, deadline = None, None
            text += "\n二维码已过期，请在 MP 登录管理页刷新。"
        sent = self._post(title, text, qr, deadline)
        if not sent and qr:
            if "登录管理" not in text:
                text += "\n请打开 MP 插件登录管理页扫码。"
            # A slow image probe may have used up the entire QR lifetime.
            # Explicit image rejection already has one text retry inside PushPlus.send.
            if deadline <= self.store.clock():
                sent = self._post(title, text)
        if not sent or self.conf.site_notify:
            self._local(title, text)
        return sent

    def notify(
        self,
        event,
        title,
        text,
        *,
        qr=None,
        deadline=None,
        incident="",
        level="info",
        record=True,
        recipient="",
        login_invalid=False,
    ):
        if incident and not self.store.incident(incident, self.conf.remind_minutes * 60):
            return
        if record and (event not in ("unchanged", "keepalive", "cc_ok") or event in self.conf.events):
            self.store.record(title, text, level)
        if event not in self.conf.events:
            return
        # Synchronous command results are delivered by Guard._reply, including their QR.
        if self.requester and event in (
            "expired",
            "reminder",
            "login",
            "ip_change",
            "unchanged",
            "keepalive",
            "success",
            "partial",
            "failure",
            "restored",
        ):
            return
        if recipient:
            problem = self.send_app(recipient, title, text, qr, deadline)
            if problem:
                sent = self.fallback(
                    title, text, problem, login_invalid=login_invalid, qr=qr, deadline=deadline
                )
                self.store.record(
                    "登录通知",
                    "PushPlus 已接受备用通知" if sent else "已转站内提醒",
                    "warning" if sent else "error",
                )
            else:
                self.store.record("登录通知", f"{title} · 企微应用已接受")
                if self.conf.site_notify:
                    self._local(title, text)
            return
        sent = self._post(title, text, qr, deadline)
        if self.conf.site_notify or (self.conf.push_enabled and not sent):
            self._local(title, text)
        if self.conf.wechat_notify and not qr:
            for user in self.conf.admins:
                self.send_app(user, title, text)

    def test(self):
        ok = self._post("企微可信IP守护", "PushPlus 个人通知测试")
        result = "PushPlus 已接受测试消息" if ok else "PushPlus 测试失败，请检查配置和运行记录"
        if not ok or self.conf.site_notify:
            self._local("通知测试", result)
        self.store.record("通知测试", result, "info" if ok else "error")
        return result
