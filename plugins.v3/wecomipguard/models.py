"""Typed boundaries between the host, scheduler and WeCom adapters."""

import re
from dataclasses import asdict, dataclass, field, fields
from enum import StrEnum
from urllib.parse import urlsplit


class LoginState(StrEnum):
    IDLE = "IDLE"
    CHECKING = "CHECKING"
    SYNCING = "SYNCING"
    WAIT_SCAN = "WAIT_SCAN"
    WAIT_CONFIRM = "WAIT_CONFIRM"
    WAIT_VERIFY = "WAIT_VERIFY"
    VERIFYING = "VERIFYING"
    LOGGED_IN = "LOGGED_IN"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ACTIVE_STATES = {
    LoginState.WAIT_SCAN,
    LoginState.WAIT_CONFIRM,
    LoginState.WAIT_VERIFY,
    LoginState.VERIFYING,
}
LABELS = dict(
    zip(
        LoginState,
        (
            "空闲",
            "检查中",
            "同步中",
            "等待扫码",
            "等待手机确认",
            "等待短信验证",
            "正在验证",
            "登录正常",
            "登录失效",
            "登录失败",
            "已取消",
        ),
        strict=True,
    )
)
EVENTS = {
    "expired": "登录首次失效",
    "restored": "CookieCloud 恢复",
    "qr": "生成二维码",
    "qr_refresh": "重新生成二维码",
    "verify": "需要短信验证",
    "login": "登录成功",
    "ip_change": "公网 IP 变化",
    "success": "可信 IP 更新成功",
    "partial": "部分应用失败",
    "failure": "全部应用失败",
    "fault": "运行异常",
    "reminder": "持续失效提醒",
    "keepalive": "保活成功",
    "unchanged": "IP 未变化",
    "cc_ok": "定期同步正常",
}
DEFAULT_EVENTS = tuple(k for k in EVENTS if k not in {"keepalive", "unchanged", "cc_ok"})
# Keep the query endpoints on the same side of a domestic/overseas split as WeCom.
IP_SOURCES = ("https://ipv4.ddnspod.com", "https://v4.ipip.net", "https://ip.3322.net")
LEGACY_IP_SOURCES = ("https://api.ipify.org", "https://ipv4.icanhazip.com", "https://checkip.amazonaws.com")
IP_SOURCES_VERSION = 2
APP_ID = re.compile(r"[1-9][0-9]{0,19}")
ADMIN_ID = re.compile(r"[A-Za-z0-9._@+-]{1,64}")
LIMITS = {
    "ip_minutes": (1, 1440),
    "keepalive_minutes": (1, 1440),
    "cc_minutes": (1, 1440),
    "integrity_minutes": (1, 1440),
    "remind_minutes": (1, 10080),
    "poll_seconds": (1, 15),
    "scan_seconds": (30, 300),
    "qr_retries": (0, 5),
    "timeout": (2, 60),
    "retries": (0, 5),
    "history_limit": (10, 1000),
}


@dataclass(frozen=True)
class TaskReport:
    text: str
    level: str = "info"


class GuardError(Exception):
    """Only raise with a fixed, user-facing message. Never include upstream content."""

    kind = "运行异常"


class NetworkError(GuardError):
    kind = "网络异常"


class ProtocolError(GuardError):
    kind = "接口异常"


class PermissionDenied(GuardError):
    kind = "权限不足"


class LoginExpired(GuardError):
    kind = "登录失效"


class IdentityError(GuardError):
    kind = "企业身份异常"


class ConfigError(GuardError):
    kind = "配置异常"


class Cancelled(GuardError):
    kind = "任务已取消"


def unique(items):
    return tuple(dict.fromkeys(items))


def split_list(value):
    if isinstance(value, str):
        value = re.split(r"[\s,，;；]+", value)
    if not isinstance(value, (list, tuple)):
        raise ConfigError("请检查列表配置")
    return unique(str(v).strip() for v in value if str(v).strip())


def migrate_ip_sources(raw):
    """Only migrate the untouched 1.0.0 preset. Explicit choices in newer forms win."""
    if not raw or "ip_sources_version" in raw or "ip_sources" not in raw:
        return raw
    if split_list(raw["ip_sources"]) != LEGACY_IP_SOURCES:
        return raw
    return {**raw, "ip_sources": list(IP_SOURCES), "ip_sources_version": IP_SOURCES_VERSION}


def valid_url(value: str, https_only=False) -> bool:
    try:
        url = urlsplit(value)
        return bool(
            url.scheme in ({"https"} if https_only else {"http", "https"})
            and url.hostname
            and not url.username
            and url.password is None
            and not url.fragment
            and (url.port is None or url.port > 0)
            and not re.search(r"[\s\\]", value)
        )
    except ValueError:
        return False


@dataclass(frozen=True)
class Config:
    enabled: bool = False
    corp_id: str = ""
    agent_ids: tuple[str, ...] = ()
    ip_sources: tuple[str, ...] = IP_SOURCES
    cc_enabled: bool = True
    cc_global: bool = True
    cc_host: str = ""
    cc_key: str = field(default="", repr=False)
    cc_password: str = field(default="", repr=False)
    cc_startup: bool = True
    cc_on_expiry: bool = True
    auto_login: bool = True
    auto_sync: bool = True
    browser_check: bool = True
    browser_path: str = ""
    push_enabled: bool = True
    push_reuse: bool = True
    push_token: str = field(default="", repr=False)
    wechat_source: str = ""
    admins: tuple[str, ...] = ()
    wechat_notify: bool = False
    site_notify: bool = True
    events: tuple[str, ...] = DEFAULT_EVENTS
    ip_minutes: int = 5
    keepalive_minutes: int = 10
    cc_minutes: int = 30
    integrity_minutes: int = 30
    remind_minutes: int = 60
    poll_seconds: int = 2
    scan_seconds: int = 120
    qr_retries: int = 2
    timeout: int = 10
    retries: int = 3
    retry_delays: tuple[int, ...] = (30, 60, 120)
    history_limit: int = 100

    def model(self) -> dict:
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}

    @classmethod
    def load(cls, raw: dict | None):
        values = {}
        for f in fields(cls):
            v = (raw or {}).get(f.name, f.default)
            try:
                if f.name in LIMITS:
                    lo, hi = LIMITS[f.name]
                    v = int(v)
                    if not lo <= v <= hi:
                        raise ValueError
                elif f.name == "retry_delays":
                    seq = re.split(r"[\s,，;；]+", v.strip()) if isinstance(v, str) else v
                    v = tuple(int(x) for x in seq)
                    if not v or len(v) > 5 or any(x < 1 or x > 3600 for x in v):
                        raise ValueError
                elif isinstance(f.default, tuple):
                    v = split_list(v)
                elif isinstance(f.default, bool):
                    if not isinstance(v, bool):
                        raise ValueError
                else:
                    v = str(v or "")
                    if f.name != "cc_password":
                        v = v.strip()
            except (ValueError, TypeError, OverflowError):
                raise ConfigError(f"请检查参数 {f.name}") from None
            values[f.name] = v
        conf = cls(**values)
        if any(not APP_ID.fullmatch(x) for x in conf.agent_ids) or len(conf.agent_ids) > 100:
            raise ConfigError("应用 ID 应为正整数，最多 100 个")
        if any(not ADMIN_ID.fullmatch(x) or x.startswith("@") for x in conf.admins):
            raise ConfigError("请填写个人管理员 UserID")
        if not 1 <= len(conf.ip_sources) <= 8 or not all(valid_url(x, True) for x in conf.ip_sources):
            raise ConfigError("请配置 1 到 8 个 HTTPS 公网 IPv4 查询地址")
        if conf.corp_id and not re.fullmatch(r"[\w.-]{1,128}", conf.corp_id):
            raise ConfigError("企业 ID 格式错误")
        if conf.cc_enabled and not conf.cc_global and conf.cc_host and not valid_url(conf.cc_host):
            raise ConfigError("请检查 CookieCloud 服务地址")
        return conf


@dataclass(frozen=True)
class Application:
    app_id: str
    name: str
    agent_id: str = ""

    def matches(self, value: str) -> bool:
        return value == self.app_id or value == self.agent_id


@dataclass(frozen=True)
class Identity:
    corp_id: str
    name: str
    apps: tuple[Application, ...]

    def resolve(self, selected: str) -> Application:
        found = [x for x in self.apps if x.matches(selected)]
        if len(found) != 1:
            raise ProtocolError("应用 ID 未匹配或不唯一，请刷新列表并确认 AgentID 或管理 ID")
        return found[0]


def mask(ip: str) -> str:
    if not ip:
        return "—"
    parts = ip.split(".")
    return f"{parts[0]}.***.***.{parts[-1]}" if len(parts) == 4 else "—"
