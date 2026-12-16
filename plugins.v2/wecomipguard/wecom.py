"""企业微信管理后台适配。所有带登录态的请求只访问固定 HTTPS 来源。"""

import base64
import json
import re
import time
from dataclasses import dataclass, field, replace
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import requests

from .cookie_manager import ADMIN, HOST, ORIGIN, export_jar, new_session
from .ip_manager import UnknownWhitelist, whitelist
from .models import (
    APP_ID,
    Application,
    Cancelled,
    Config,
    GuardError,
    Identity,
    IdentityError,
    LoginExpired,
    NetworkError,
    PermissionDenied,
    ProtocolError,
)
from .storage import log_event

AJAX = {"lang": "zh_CN", "f": "json", "ajax": "1"}
QR_PATH = ADMIN + "/wwqrlogin/mng/qrcode"
QR_KEY = re.compile(r"[\w.=-]{1,512}", re.ASCII)
CORP_KEYS = ("corp_id", "corpId", "corpid", "corp_open_id")
ID_KEYS = ("app_id", "appId", "appid")
OPEN_KEYS = ("app_open_id", "open_app_id")
AGENT_KEYS = ("agent_id", "agentid", "agentId", "agentIdStr")


def clean(value, limit=128):
    return " ".join(str(value or "").split())[:limit]


def first(obj, fields, pattern=None):
    for key in fields:
        value = obj.get(key)
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            value = clean(value)
            if value and (not pattern or pattern.fullmatch(value)):
                return value
    return ""


def application_ids(row):
    """Return the administrative ID for /apps requests and the AgentID for sending."""
    internal = first(row, ID_KEYS, APP_ID)
    opened = first(row, OPEN_KEYS, APP_ID)
    agent = first(row, AGENT_KEYS, APP_ID)
    if internal and opened and internal != opened:
        # A numeric app_id can be the long management ID, while app_open_id
        # identifies the short AgentID. Other responses use an opaque app_id.
        if agent == opened:
            return internal, agent
        if agent == internal:
            return opened, agent
        if not agent and len(internal) >= 8 and len(opened) < 8:
            return internal, opened
        if not agent and len(opened) >= 8 and len(internal) < 8:
            return opened, internal
        raise IdentityError("管理 ID 与 AgentID 关系不明确，请在企微后台核对应用")
    return internal or opened, agent


class AdminRejected(ProtocolError):
    """A nonzero response code, never the remote message or response body."""


class LoginRejected(LoginExpired):
    """The management API explicitly rejected the session in a JSON response."""


class EndpointUnavailable(ProtocolError):
    """This route or HTTP method is unavailable (404/405)."""


def envelope(payload: dict) -> bool:
    """Find explicit error signals before using data-only replies."""
    positive = False
    for root in (payload, payload.get("data")):
        if not isinstance(root, dict):
            continue
        for obj in [root] + [root[k] for k in ("result", "base_resp", "baseResponse") if k in root]:
            if not isinstance(obj, dict):
                raise ProtocolError("企微应答结构异常")
            for key in ("errcode", "errCode", "ret", "retCode", "retcode"):
                if key not in obj:
                    continue
                code = str(obj[key]).strip()
                numeric = bool(re.fullmatch(r"-?[0-9]{1,10}", code))
                detail = f"（{key}={code}）" if numeric else ""
                if code in {"-3", "401", "42001", "40014", "NOT_LOGIN", "LOGIN_REQUIRED"}:
                    raise LoginRejected(f"管理后台登录已过期{detail}")
                if code in {"403", "48002", "60011", "60020", "NO_PERMISSION"}:
                    if code == "60020":
                        raise PermissionDenied("企微拒绝当前出口（60020）")
                    raise PermissionDenied(f"请检查企微应用管理权限{detail}")
                if code == "-4":
                    raise ProtocolError(f"企微拒绝请求{detail}，请检查登录状态与管理权限")
                if code != "0":
                    if not numeric:
                        raise ProtocolError("企微应答错误码格式异常")
                    raise AdminRejected(f"企微拒绝请求{detail}")
                positive = True
            if "success" in obj:
                if obj["success"] is not True:
                    raise ProtocolError("企微返回操作失败")
                positive = True
            if "reject_subadmin_ids" in obj:
                if obj["reject_subadmin_ids"] != []:
                    raise PermissionDenied("企微拒绝了部分管理员的配置")
                positive = True
    return positive


def parse_json(response) -> dict:
    text = response.content.decode("utf-8-sig", errors="replace").strip()
    match = re.fullmatch(r"[\w.$]+\s*\((.*)\)\s*;?", text, re.DOTALL)
    if "login_stage_title_text" in text[:8000] and text.startswith("<"):
        raise LoginExpired("企微要求重新登录")
    try:
        value = json.loads(match[1] if match else text)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, RecursionError):
        raise ProtocolError("企微响应格式有变，未确认登录失效") from None


def catalog(payload):
    ok = envelope(payload)
    data = payload.get("data")
    root = data if isinstance(data, dict) else {}
    collections = []
    if isinstance(data, list) and ok:
        collections.append(data)
    for key in ("custom_app", "openapi_app", "app_list", "apps", "appList", "corp_app_list"):
        if key in root:
            if not isinstance(root[key], list):
                raise ProtocolError("企微应用列表格式异常")
            collections.append(root[key])
    if not collections or (not ok and not any(collections) and "testUser" not in root):
        raise ProtocolError("企微未返回可核对的应用列表")
    apps = {}
    corp = first(root, CORP_KEYS) or first(payload, CORP_KEYS)
    corps = set()
    for entries in collections:
        for row in entries:
            if not isinstance(row, dict):
                raise ProtocolError("企微应用信息格式异常")
            app_id, agent = application_ids(row)
            if not app_id:
                continue
            name = first(row, ("name", "app_name", "appName", "title")) or app_id
            current = first(row, CORP_KEYS)
            if current:
                corps.add(current)
            app = Application(app_id, name, agent)
            if app_id in apps and apps[app_id].agent_id:
                if agent and agent != apps[app_id].agent_id:
                    raise IdentityError("同一管理 ID 对应多个 AgentID，暂停写入")
                if not agent:
                    continue
            apps[app_id] = app
    if len(corps) > 1 or (corp and corps and corp not in corps):
        raise IdentityError("企微返回多个企业身份，已停止操作")
    if not corp and corps:
        corp = next(iter(corps))
    return Identity(corp, first(root, ("corp_name", "corpName")), tuple(apps.values()))


class MissingWhitelist(UnknownWhitelist):
    """Only absent fields on a known app are eligible for a read-only browser probe."""


def extract_ips(data, app_id: str):
    if not isinstance(data, dict):
        raise UnknownWhitelist("企微未返回应用详情")
    app = data.get("app", data)
    if not isinstance(app, dict):
        raise UnknownWhitelist("应用详情格式异常")
    returned_id, _ = application_ids(app)
    if returned_id and returned_id != app_id:
        raise IdentityError("后台响应的应用与请求不匹配")
    choices = []
    for obj in [app, data] if app is not data else [app]:
        for key in ("white_ip_list", "whiteIpList", "ipList", "ip_list", "trusted_ip_list"):
            if key in obj:
                value = obj[key]
                if isinstance(value, dict):
                    value = value.get("ip")
                choices.append(whitelist(value))
    if not choices and returned_id == app_id:
        raise MissingWhitelist("应用详情缺少可信 IP 字段")
    if not choices or any(set(v) != set(choices[0]) for v in choices):
        raise UnknownWhitelist("未读到明确的可信 IP 列表")
    return choices[0]


def qr_mime(raw):
    if len(raw) > 512 * 1024:
        return ""
    for signature, mime in (
        (b"\x89PNG\r\n\x1a\n", "image/png"),
        (b"\xff\xd8\xff", "image/jpeg"),
        (b"GIF8", "image/gif"),
    ):
        if raw.startswith(signature):
            return mime
    return ""


@dataclass(frozen=True, repr=False)
class QR:
    key: str
    url: str
    raw: bytes = field(repr=False)

    def as_data(self):
        return f"data:{qr_mime(self.raw)};base64," + base64.b64encode(self.raw).decode("ascii")


class VerifyRejected(GuardError):
    kind = "验证未通过"


class WeCom:
    def __init__(self, config: Config, cookies=(), stopped=lambda: False):
        self.config = config
        self.stopped = stopped
        self.session = new_session(cookies)
        self.corp = ""
        self._tl_key = ""
        self._status = ""
        self._checked_ids = set()
        self._agents = {}
        self._detail_paths = {}

    @property
    def cookies(self):
        return export_jar(self.session.cookies)

    def close(self):
        self.session.close()
        self.session.cookies.clear()
        self._tl_key = ""

    def _request(self, method, url, **kwargs):
        if self.stopped():
            raise Cancelled()
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.netloc != HOST
            or not parsed.path.startswith("/wework_admin/")
        ):
            raise ProtocolError("企微跳转地址异常")
        try:
            response = self.session.request(
                method, url, timeout=self.config.timeout, allow_redirects=False, **kwargs
            )
        except requests.RequestException:
            raise NetworkError("企微请求超时或连接失败") from None
        if self.stopped():
            raise Cancelled()
        status = response.status_code
        if status == 401:
            raise LoginExpired("企微要求登录")
        if status == 403:
            raise PermissionDenied("请检查管理权限或访问限制")
        if status in (404, 405):
            raise EndpointUnavailable(f"企微接口异常，HTTP {status}")
        if status in (408, 429) or status >= 500:
            raise NetworkError(f"企微暂时不可用，HTTP {status}")
        if status >= 400 or len(response.content) > 8 * 1024 * 1024:
            raise ProtocolError(f"企微接口异常，HTTP {status}")
        return response

    def _json(self, method, path, params=None, **kwargs):
        headers = {"X-Requested-With": "XMLHttpRequest"}
        if path.startswith("/apps/"):
            headers.update({"Origin": ORIGIN, "Cache-Control": "no-cache"})
        response = self._request(
            method,
            ADMIN + path,
            params=AJAX if params is None else params,
            headers=headers,
            **kwargs,
        )
        if 300 <= response.status_code < 400:
            location = urljoin(ADMIN + "/", response.headers.get("Location", ""))
            if location.startswith(
                (ADMIN + "/login", ADMIN + "/wwqrlogin", ORIGIN + "/wework_admin/loginpage")
            ):
                raise LoginExpired("企微跳转至登录页")
            raise ProtocolError("企微接口返回未知跳转")
        return parse_json(response)

    def check(self) -> Identity:
        failures = []
        for method in ("POST", "GET"):
            try:
                identity = catalog(self._json(method, "/getCorpApplication"))
                break
            except (LoginExpired, ProtocolError) as exc:
                failures.append(exc)
        else:
            primary, fallback = failures
            # A missing GET route carries no evidence against a POST login error.
            if all(isinstance(exc, LoginExpired) for exc in failures) or (
                isinstance(primary, LoginRejected) and isinstance(fallback, EndpointUnavailable)
            ):
                raise primary
            raise ProtocolError("未确认企微应用列表接口状态")
        if not identity.corp_id:
            info = self._json("POST", "/contacts/party/cache")
            envelope(info)
            data = info.get("data", {})
            if not isinstance(data, dict):
                raise IdentityError("企微未提供企业身份")
            parties = data.get("party_list", {})
            rows = parties.get("list", []) if isinstance(parties, dict) else []
            root = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}
            identity = replace(
                identity,
                corp_id=first(data, CORP_KEYS) or first(root, CORP_KEYS),
                name=identity.name or first(root, ("name",)),
            )
        if not identity.corp_id:
            raise IdentityError("未能从已登录的企微后台确认企业 ID")
        self.corp = identity.corp_id
        self._agents = {app.app_id: app.agent_id for app in identity.apps}
        self._detail_paths.clear()
        self._checked_ids.clear()
        return identity

    def _details(self, app_id):
        if not APP_ID.fullmatch(app_id):
            raise ProtocolError("管理 ID 无效")
        # Pin the same read endpoint for the preflight, submit check and readback.
        path = self._detail_paths.get(app_id)
        if path:
            return self._fetch_details(path, app_id)
        paths = ("getCorpAppV2", "getOpenApiApp")
        if self._agents.get(app_id):
            paths = paths[::-1]
        try:
            data = self._fetch_details(paths[0], app_id)
            path = paths[0]
        except AdminRejected as first_error:
            # Only a read may try the other management schema. Permission, login,
            # network, identity and malformed-list failures always stop the operation.
            path = paths[1]
            log_event("IP 任务", f"应用管理 ID {app_id} · {first_error}，改用 {path} 只读核对")
            try:
                data = self._fetch_details(path, app_id)
            except AdminRejected as other:
                raise AdminRejected(f"{first_error}，{other}") from None
        self._detail_paths[app_id] = path
        return data

    def _fetch_details(self, path, app_id):
        params = {**AJAX, "app_id": app_id}
        if path == "getOpenApiApp":
            params["bind_mini_program"] = "false"
        try:
            reply = self._json("GET", "/apps/" + path, params)
            envelope(reply)
        except Cancelled:
            raise
        except GuardError as exc:
            raise type(exc)(f"{path} · {exc}") from None
        data = reply.get("data")
        if not isinstance(data, dict):
            raise UnknownWhitelist("企微未返回应用详情")
        for app in (data, data.get("app")):
            if not isinstance(app, dict):
                continue
            actual, agent = application_ids(app)
            if actual and actual != app_id:
                raise IdentityError("后台响应的应用与请求不匹配")
            if agent and self._agents.get(app_id) and agent != self._agents[app_id]:
                raise IdentityError("应用详情 AgentID 与列表不匹配")
            corp = first(app, CORP_KEYS)
            if self.corp and corp and self.corp != corp:
                raise IdentityError("应用归属的企业与登录企业不匹配")
        return data

    def map_agents(self, identity, selected, discover=False):
        """Resolve AgentIDs via application details if the catalog only has admin IDs."""
        missing = {v for v in selected if not any(a.matches(v) for a in identity.apps)}
        apps = list(identity.apps)
        for index, app in enumerate(apps):
            # Match a managed application to its sending AgentID even if the
            # user selected the longer administrative ID in the UI.
            if app.agent_id or not (missing or discover or app.app_id in selected):
                continue
            try:
                data = self._details(app.app_id)
                row = data.get("app", data) if isinstance(data, dict) else {}
                if isinstance(row, dict):
                    _, agent = application_ids(row)
                    apps[index] = replace(app, agent_id=agent)
                    self._agents[app.app_id] = agent
                    missing.discard(agent)
            except (PermissionDenied, ProtocolError, NetworkError, IdentityError) as exc:
                log_event("应用识别", f"管理 ID {app.app_id} · 读取 AgentID 失败 · {exc}", "warning")
                continue
        return replace(identity, apps=tuple(apps))

    def read_ips(self, app_id):
        self._checked_ids.discard(app_id)
        try:
            ips = extract_ips(self._details(app_id), app_id)
        except MissingWhitelist:
            if not self.config.browser_check:
                raise
            from .browser import inspect_page

            ips = inspect_page(self.config, self.cookies, self.stopped, app_id)
        self._checked_ids.add(app_id)
        return ips

    def save_ips(self, app_id, ips):
        if not self.corp or app_id not in self._checked_ids or not ips:
            raise ProtocolError("应用或企业尚未核验，未提交")
        self._checked_ids.remove(app_id)
        values = whitelist(ips)
        reply = self._json("POST", "/apps/saveIpConfig", data={"app_id": app_id, "ipList[]": values})
        if not envelope(reply):
            raise ProtocolError("企微未明确确认写入")
        data = reply.get("data")
        if isinstance(data, dict) and "ipList" in data and set(whitelist(data["ipList"])) != set(values):
            raise ProtocolError("企微写入回执中的可信 IP 与请求不一致")

    def create_qr(self) -> QR:
        now = int(time.time() * 1000)
        response = self._json(
            "GET",
            "/wwqrlogin/mng/get_key",
            {
                "r": now,
                "login_type": "login_admin",
                "callback": "wwqrloginCallback_" + str(now),
                "redirect_uri": ADMIN + "/loginpage_wx?" + urlencode({"redirect_uri": ADMIN + "/frame"}),
                "crossorigin": 1,
            },
        )
        data = response.get("data")
        key = data.get("qrcode_key") if isinstance(data, dict) else None
        if not isinstance(key, str) or not QR_KEY.fullmatch(key):
            raise ProtocolError("企微未返回有效的二维码")
        url = QR_PATH + "?" + urlencode({"qrcode_key": key, "login_type": "login_admin"})
        image = self._request("GET", url)
        if not qr_mime(image.content):
            raise ProtocolError("企微返回的二维码图片格式异常")
        return QR(key, url, image.content)

    def poll(self, qr: QR) -> str:
        params = {"qrcode_key": qr.key, "status": self._status, "r": int(time.time() * 1000)}
        result = self._json("GET", "/wwqrlogin/mng/check", params)
        data = result.get("data")
        if not isinstance(data, dict):
            raise ProtocolError("扫码状态未知，等待重新确认")
        status = data.get("status")
        if status in ("QRCODE_SCAN_NEVER", "QRCODE_SCAN_WAIT"):
            self._status = status
            return "waiting"
        if status in ("QRCODE_SCAN_ING", "QRCODE_SCAN_SCANNED"):
            self._status = status
            return "scanned"
        if status in ("QRCODE_SCAN_EXPIRED", "QRCODE_EXPIRED", "QRCODE_SCAN_TIMEOUT", "QRCODE_SCAN_OVER"):
            return "expired"
        if status in ("QRCODE_SCAN_FAIL", "QRCODE_SCAN_CANCEL"):
            return "cancelled"
        code = data.get("auth_code")
        if status != "QRCODE_SCAN_SUCC" or not isinstance(code, str) or not 0 < len(code) <= 2048:
            raise ProtocolError("扫码状态未知，等待重新确认")
        return self._follow(
            ADMIN
            + "/loginpage_wx?"
            + urlencode(
                {
                    "wwqrlogin": "1",
                    "auth_source": "SOURCE_FROM_WEWORK",
                    "code": code,
                    "qrcode_key": qr.key,
                    "redirect_uri": ADMIN + "/frame",
                    "url_hash": "#/apps",
                    "confirm_type": "0",
                    "auth_redirect_time": int(time.time() * 1000),
                }
            )
        )

    def _follow(self, url):
        for _ in range(6):
            response = self._request("GET", url)
            query = parse_qs(urlsplit(url).query)
            key = query.get("tl_key", [""])[0]
            if key and "mobile_confirm" in urlsplit(url).path:
                self._tl_key = key
                return "verify"
            location = response.headers.get("Location")
            if not location or not 300 <= response.status_code < 400:
                if key and "receive_captcha_panel" in response.text:
                    self._tl_key = key
                    return "verify"
                return "complete"
            url = urljoin(url, location)
        raise ProtocolError("企微登录跳转次数异常")

    def verify(self, code: str):
        if not self._tl_key:
            raise VerifyRejected("当前验证会话已失效")
        reply = self._json(
            "POST",
            "/mobile_confirm/confirm_captcha",
            {**AJAX, "d2st": ""},
            json={"captcha": code, "tl_key": self._tl_key},
        )
        try:
            acknowledged = envelope(reply)
        except ProtocolError:
            raise VerifyRejected("验证未通过，请核对短信验证码") from None
        if not acknowledged and not isinstance(reply.get("data"), dict):
            raise VerifyRejected("验证未通过，请核对短信验证码")
        next_url = ADMIN + "/login/choose_corp?" + urlencode({"tl_key": self._tl_key})
        if self._follow(next_url) == "verify":
            raise VerifyRejected("仍需验证，请核对验证码")
        self._tl_key = ""
