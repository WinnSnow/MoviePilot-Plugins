"""Receipt-checked, single-recipient WeCom application messages."""

import time

import requests

from .models import ADMIN_ID, APP_ID, GuardError
from .wecom import qr_mime

API = "https://qyapi.weixin.qq.com/cgi-bin/"


class DeliveryError(GuardError):
    def __init__(self, message, code=None):
        self.code = code
        super().__init__(message)


def _enabled_channels():
    from app.sdk.services import ServiceConfigHelper

    channels = {}
    for row in ServiceConfigHelper.get_notification_configs():
        if row.enabled and row.type == "wechat" and isinstance(row.name, str) and row.name.strip():
            # Keep duplicate names ambiguous, including notification-only connections.
            interactive = getattr(row, "interaction_enabled", None) is not False
            channels.setdefault(row.name.strip(), []).append(row.config if interactive else None)
    return channels


def channel_names():
    """Expose names only. Duplicate and bot channels are not valid command destinations."""
    try:
        return [
            name
            for name, entries in _enabled_channels().items()
            if len(entries) == 1
            and isinstance(entries[0], dict)
            and (entries[0].get("WECHAT_MODE") or "app") == "app"
        ]
    except Exception:
        return None


def channel_config(source):
    # Never select the first available channel.
    matches = _enabled_channels().get(source, [])
    if len(matches) != 1 or not isinstance(matches[0], dict):
        raise DeliveryError("请核对 MP 企微渠道名称及启用状态")
    return matches[0]


def check_receipt(data):
    if not isinstance(data, dict) or type(data.get("errcode")) is not int:
        raise DeliveryError("企微接口未返回明确回执")
    code = data["errcode"]
    if code == 60020:
        raise DeliveryError("可信 IP 失效（60020）", code)
    if code in (60011, 60021, 60111, 81013) or data.get("invaliduser") or data.get("unlicenseduser"):
        raise DeliveryError("企微接收人无效，请核对 UserID、应用可见范围和许可", code)
    if code:
        raise DeliveryError(f"企微接口拒绝请求（{code}）", code)
    return data


class WeComSender:
    """Used on the serialized plugin worker. Tokens and QR media IDs stay in memory."""

    def __init__(self, config, resolve=channel_config, clock=time.time, monotonic=time.monotonic):
        self.config = config
        self.resolve = resolve
        self.clock = clock
        self.monotonic = monotonic
        self._token = ""
        self._until = 0
        self._account = None
        self.agent_id = ""

    def _credentials(self, user):
        if not self.config.wechat_source or user not in self.config.admins:
            raise DeliveryError("请配置企微来源和个人管理员")
        if not ADMIN_ID.fullmatch(user) or user.startswith("@"):
            raise DeliveryError("仅允许发送给个人管理员")
        channel = self.resolve(self.config.wechat_source)
        if (channel.get("WECHAT_MODE") or "app") != "app":
            raise DeliveryError("企微渠道需使用自建应用模式")
        admins = {x.strip() for x in str(channel.get("WECHAT_ADMINS") or "").split(",") if x.strip()}
        if admins and user not in admins:
            raise DeliveryError("管理员未匹配 MP 企微渠道设置")
        corp = str(channel.get("WECHAT_CORPID") or "").strip()
        agent = str(channel.get("WECHAT_APP_ID") or "").strip()
        secret = str(channel.get("WECHAT_APP_SECRET") or "").strip()
        if not corp or not APP_ID.fullmatch(agent) or not secret:
            raise DeliveryError("MP 企微应用配置不完整")
        if (corp, agent, secret) != self._account:
            self._account = (corp, agent, secret)
            self._token = ""
        self.agent_id = agent
        return corp, secret

    def _request(self, session, path, params, deadline, **kwargs):
        timeout = min(self.config.timeout, 10)
        if deadline:
            timeout = min(timeout, deadline - self.clock())
            if timeout <= 0:
                raise DeliveryError("二维码已超出发送时限")
        method = "GET" if path == "gettoken" else "POST"
        with session.request(
            method, API + path, params=params, timeout=timeout, allow_redirects=False, **kwargs
        ) as response:
            if response.status_code != 200:
                raise DeliveryError(f"企微接口 HTTP {response.status_code}")
            return check_receipt(response.json())

    def _api(self, session, path, deadline, **kwargs):
        corp, _, secret = self._account
        for attempt in range(2):
            if not self._token or self.monotonic() >= self._until:
                data = self._request(session, "gettoken", {"corpid": corp, "corpsecret": secret}, deadline)
                token = data.get("access_token")
                if not isinstance(token, str) or not token.strip():
                    raise DeliveryError("未取得企微应用凭证")
                self._until = self.monotonic() + max(0, int(data.get("expires_in", 7200)) - 120)
                self._token = token
            params = {"access_token": self._token}
            if path == "media/upload":
                params["type"] = "image"
            try:
                return self._request(session, path, params, deadline, **kwargs)
            except DeliveryError as exc:
                # Retry only explicit token rejection, never an ambiguous message POST.
                if exc.code not in (40014, 42001):
                    raise
                self._token = ""
                if attempt:
                    raise

    def __call__(self, user, title, text, qr=None, deadline=None):
        try:
            self._credentials(user)
            if qr and (not deadline or self.clock() >= deadline):
                raise DeliveryError("二维码已超出发送时限")
            base = {"touser": user, "agentid": int(self.agent_id)}
            content = f"{title}\n{text}".strip()
            if len(content.encode()) > 2048:
                content = content.encode()[:1980].decode(errors="ignore") + "\n详情请查看 MP 运行记录"
            with requests.Session() as session:
                session.trust_env = False
                self._api(
                    session,
                    "message/send",
                    deadline,
                    json={**base, "msgtype": "text", "text": {"content": content}},
                )
                if qr:
                    mime = qr_mime(qr.raw)
                    if mime not in ("image/png", "image/jpeg"):
                        raise DeliveryError("二维码图片格式异常")
                    filename = "login.png" if mime == "image/png" else "login.jpg"
                    data = self._api(
                        session, "media/upload", deadline, files={"media": (filename, qr.raw, mime)}
                    )
                    media = data.get("media_id")
                    if not isinstance(media, str) or not media.strip() or data.get("type") != "image":
                        raise DeliveryError("企微未确认二维码图片上传")
                    self._api(
                        session,
                        "message/send",
                        deadline,
                        json={**base, "msgtype": "image", "image": {"media_id": media}},
                    )
            return True
        except DeliveryError:
            raise
        except requests.RequestException:
            raise DeliveryError("企微请求异常，未确认接收") from None
        except Exception:
            raise DeliveryError("请检查 MP 企微应用配置和接口回执") from None
