import base64
import hashlib
import json
from types import SimpleNamespace

import pytest
import requests
from app.plugins.wecomipguard.cookie_manager import export_jar, new_session, normalize
from app.plugins.wecomipguard.cookiecloud import CookieCloud
from app.plugins.wecomipguard.models import (
    Config,
    ConfigError,
    IdentityError,
    LoginExpired,
    NetworkError,
    PermissionDenied,
    ProtocolError,
)
from app.plugins.wecomipguard.wecom import WeCom
from conftest import TARGET
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from test_commands import event
from test_wecom import reply

COOKIES = [
    {
        "name": "wwrtx.sid",
        "value": "test-only",
        "domain": ".work.weixin.qq.com",
        "secure": True,
        "httpOnly": True,
        "sameSite": "lax",
        "path": "/wework_admin",
        "expirationDate": 4102444800,
    },
    {"name": "sub", "value": "value", "domain": "work.weixin.qq.com", "hostOnly": True, "path": "/"},
]


def encrypted_document(fixed, content=None):
    # Independently construct CookieCloud's two public wire formats.
    raw = json.dumps(
        content
        or {
            "cookie_data": {
                "qq.com": COOKIES,
                "other": [{"name": "x", "value": "y", "domain": "qq.com.evil.example"}],
            }
        }
    ).encode()
    digest = hashlib.md5(b"myid-secret").hexdigest()[:16].encode()
    header = b""
    if fixed:
        key, iv = digest, bytes(16)
    else:
        salt = bytes(range(8))
        header = b"Salted__" + salt
        a = hashlib.md5(digest + salt).digest()
        b = hashlib.md5(a + digest + salt).digest()
        key, iv = a + b, hashlib.md5(b + digest + salt).digest()
    encoder = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    padder = padding.PKCS7(128).padder()
    data = encoder.update(padder.update(raw) + padder.finalize()) + encoder.finalize()
    return {
        "encrypted": base64.b64encode(header + data).decode(),
        "crypto_type": "aes-128-cbc-fixed" if fixed else "legacy",
    }


@pytest.mark.parametrize("fixed", [False, True])
def test_local_config_with_metadata(tmp_path, fixed):
    settings = SimpleNamespace(
        COOKIECLOUD_KEY="myid",
        COOKIECLOUD_PASSWORD="secret",
        COOKIECLOUD_ENABLE_LOCAL=True,
        COOKIE_PATH=tmp_path,
    )
    (tmp_path / "myid.json").write_text(json.dumps(encrypted_document(fixed)))
    cloud = CookieCloud.from_config(Config(), settings)
    assert cloud.configured and cloud.download() == normalize(COOKIES)
    session = new_session(cloud.download())
    assert export_jar(session.cookies) == normalize(COOKIES)
    session.close()
    assert "secret" not in repr(cloud)
    with pytest.raises(ProtocolError):
        CookieCloud("", "myid", "bad", local=tmp_path).download()
    with pytest.raises(ConfigError):
        CookieCloud("", "../myid", "secret", local=tmp_path).download()


def test_cookie_filtering():
    other = [
        {"domain": domain, "name": "wwrtx.sid", "value": "discard"}
        for domain in ("qq.com", ".co", ".weixin.qq.com.attacker.site", "other.work.weixin.qq.com")
    ]
    other += [
        {"domain": ".qq.com", "name": "unrelated", "value": "discard"},
        {**COOKIES[0], "expirationDate": 1},
        {**COOKIES[0], "value": "a\r\nb"},
        {**COOKIES[0], "expirationDate": "nan"},
        {**COOKIES[0], "path": "relative"},
        {**COOKIES[0], "name": "invalid name"},
        None,
    ]
    assert normalize(other) == []
    cookies = normalize(COOKIES)
    assert cookies[0]["expires"] == 4102444800
    assert cookies[0]["httpOnly"] and cookies[0]["sameSite"] == "Lax"
    assert cookies[1]["domain"] == "work.weixin.qq.com"


@pytest.mark.parametrize(
    ("result", "kind"),
    [
        ("wrong", IdentityError),
        ("bad", LoginExpired),
        (NetworkError("offline"), NetworkError),
    ],
)
def test_failed_cloud_never_replaces_valid_local(rig, result, kind):
    rig.local()
    g = rig.build()
    g.login.check()
    old = g.login.client
    rig.cloud.data = result if isinstance(result, Exception) else rig.cookie(result)
    if TARGET == "v2":
        assert "未读取 CookieCloud" in g.login.sync()
        assert not rig.cloud.count and g.login.valid
        assert g.login.client is not old and old in rig.peer.closed
    else:
        with pytest.raises(kind):
            g.login.sync()
        assert g.login.client is old and old not in rig.peer.closed
    assert rig.store.read_session() == rig.cookie()
    assert not rig.peer.qrs


def test_good_cloud_never_replaces_healthy_local(rig):
    rig.local()
    rig.cloud.data = rig.cookie("fresh")
    g = rig.build()
    g.login.check(startup=True)
    assert rig.store.read_session() == rig.cookie()
    assert g.login.valid
    if TARGET == "v2":
        assert not rig.cloud.count and not rig.peer.closed
        assert "cloud" not in rig.store.get("times")
        assert g.status()["health"]["cloud_status"] == "待命，本地会话有效"
    else:
        assert rig.cloud.count == 1 and len(rig.peer.closed) == 1
        assert rig.store.get("health")["cloud"] == "正常"


def test_cloud_before_browser_and_test_is_readonly(rig):
    rig.local("bad")
    rig.cloud.data = rig.cookie("fresh")
    g = rig.build(browser=lambda *args: pytest.fail("browser should not start"))
    g.login.sync(test=True)
    assert not g.login.valid and rig.store.read_session() == rig.cookie("bad")
    g.login.check()
    assert rig.store.read_session() == rig.cookie("fresh")
    assert rig.store.get("cookie_source") == "CookieCloud"


def test_cloud_offline_startup_still_allows_login(rig):
    rig.cloud.data = NetworkError("offline")
    g = rig.build()
    g.login.check(startup=True)
    assert rig.peer.qrs == 1 and g.login.active
    assert rig.store.get("health")["cloud"] == "offline"


def test_connection_test_does_not_clear_or_replace_cloud_validation(rig):
    g = rig.build(auto_login=False)
    rig.cloud.data = rig.cookie("bad")
    with pytest.raises(LoginExpired, match="请扫码登录，或更新"):
        g.login.sync()
    failed = g.status()
    assert "已失效" in failed["health"]["cloud"]
    assert "cloud" in rig.store.get("incidents")
    for data, expected in [(rig.cloud.data, "解密成功"), (NetworkError("offline"), "offline")]:
        rig.clock.advance(5)
        rig.cloud.data = data
        g.submit("test_cloud")
        rig.drain(g)
        status = g.status()
        assert expected in status["health"]["cloud_test"]
        assert status["times"]["cloud_test"] > status["times"]["cloud"]
        assert status["times"]["cloud"] == failed["times"]["cloud"]
        assert status["health"]["cloud"] == failed["health"]["cloud"]
        assert "请扫码" in status["health"]["cloud_status"]
        assert "cloud" in rig.store.get("incidents")
    rig.cloud.data = rig.cookie("fresh")
    assert "恢复登录" in g.login.sync()
    assert g.login.valid and "cloud" not in rig.store.get("incidents")
    assert g.status()["health"]["cloud"] == "正常"


def test_sync_policy_after_scan_and_non_overlapping_timer(rig):
    rig.store.status("cloud", "未确认企微应用列表接口状态")
    previous = rig.store.get("times")["cloud"]
    rig.cloud.data = rig.cookie("bad")
    g = rig.build(cc_minutes=1, auto_sync=False)
    g.login.start()
    rig.peer.polls = ["complete"]
    rig.drain(g, 2)
    g.start(threaded=False)
    rig.drain(g)
    rig.drain(g, 60)
    assert g.command(event("/wxsync"))
    rig.drain(g)
    status = g.status()
    assert status["cookie_source"] == "扫码登录" and status["login"]["valid"]
    assert rig.store.read_session() == rig.cookie("scan")
    assert "未确认" not in status["health"]["cloud_status"] + g._brief()
    if TARGET == "v2":
        assert not rig.cloud.count and status["times"]["cloud"] == previous
        assert "未读取 CookieCloud" in rig.logs.wechat[-1][2]
        assert "待命" in g._brief()
    else:
        assert rig.cloud.count == 3 and status["times"]["cloud"] > previous
        assert "本地扫码登录有效，不影响功能使用" in rig.logs.wechat[-1][2]
        assert "不影响功能使用" in g._brief()


@pytest.mark.parametrize("trigger", ["manual", "startup", "keepalive", "periodic"])
def test_expired_local_cookie_adopts_healthy_cloud_only_once(rig, trigger):
    rig.local("bad")
    rig.cloud.data = rig.cookie("fresh")
    g = rig.build(auto_sync=False)
    if trigger in ("manual", "periodic"):
        g.login.sync(automatic=trigger == "periodic")
    else:
        g.login.check(startup=trigger == "startup")
    assert rig.cloud.count == 1 and g.login.valid
    assert rig.store.get("cookie_source") == "CookieCloud"
    assert rig.store.read_session() == rig.cookie("fresh")
    assert not rig.peer.qrs


@pytest.mark.parametrize(
    "error", [NetworkError("timeout"), PermissionDenied("权限"), ProtocolError("异常")]
)
def test_uncertain_sync_keeps_login_and_reports_the_checked_source(rig, error):
    rig.local()
    rig.cloud.data = rig.cookie("fresh")
    g = rig.build()
    g.login.check()
    old = g.login.client
    rig.peer.error = error
    with pytest.raises(type(error)):
        g.login.sync()
    assert g.login.client is old and g.login.valid
    assert not rig.peer.qrs
    health = g.status()["health"]
    if TARGET == "v2":
        assert not rig.cloud.count and health["keepalive"] == str(error)
        assert "待复核" in health["cloud_status"]
    else:
        assert rig.cloud.count == 1 and health["keepalive"] == "正常"
        assert health["cloud_status"] == str(error)
    assert "已失效" not in health["cloud_status"]


def test_connection_test_is_not_a_login_check_even_on_first_run(rig):
    rig.cloud.data = rig.cookie("bad")
    g = rig.build()
    assert "连接与解密成功" in g.login.sync(test=True)
    status = g.status()
    assert "cloud" not in status["times"] and "cloud" not in status["health"]
    assert status["health"]["cloud_status"] == "待检查"
    assert not rig.peer.sessions and not g.login.valid


def test_delayed_sync_observes_new_scan_and_host_policy(rig):
    rig.cloud.data = NetworkError("timeout")
    g = rig.build(auto_sync=False)
    g.submit("sync")
    rig.drain(g)
    assert g.scheduler.queued("retry_sync") and rig.cloud.count == 1
    g.login.start()
    rig.peer.polls = ["complete"]
    rig.drain(g, 2)
    rig.cloud.data = rig.cookie("cloud")
    rig.drain(g, 30)
    assert rig.cloud.count == (1 if TARGET == "v2" else 2)
    assert g.login.valid and rig.store.read_session() == rig.cookie("scan")


def test_logout_cancels_pending_manual_cloud_retry(rig):
    rig.cloud.data = NetworkError("timeout")
    g = rig.build()
    g.submit("sync")
    rig.drain(g)
    assert g.scheduler.queued("retry_sync")
    g.submit("logout")
    rig.drain(g)
    rig.cloud.data = rig.cookie("fresh")
    rig.drain(g, 60)
    assert rig.cloud.count == 1 and rig.store.get("paused")
    assert not g.login.valid and not rig.store.read_session()


def test_real_post_rejection_and_get_404_apply_to_the_right_session(rig, monkeypatch):
    # The report from a working scanned login with an expired browser export.
    g = rig.build(auto_sync=False, auto_login=False, browser_check=False)
    g.login.start()
    rig.peer.polls = ["complete"]
    rig.drain(g, 2)
    g.login.factory = WeCom
    rig.cloud.data = rig.cookie("cloud")
    calls = []

    def respond(session, method, url, **kwargs):
        assert url.endswith("/getCorpApplication")
        who = session.cookies.get("wwrtx.sid")
        calls.append((who, method))
        if who == "scan" and TARGET == "v2" and len(calls) == 1:
            return reply('{"errCode":0,"data":{"corp_id":"ww-corp","apps":[]}}')
        return reply('{"errCode":-3}') if method == "POST" else reply("<html>404</html>", 404)

    monkeypatch.setattr(requests.Session, "request", respond)
    if TARGET == "v2":
        assert "未读取" in g.login.sync()
        assert calls == [("scan", "POST")] and not rig.cloud.count
    else:
        with pytest.raises(LoginExpired, match="不影响功能使用"):
            g.login.sync()
        assert calls == [("cloud", "POST"), ("cloud", "GET")]
    assert g.login.valid and rig.store.get("cookie_source") == "扫码登录"
    g.login.check()
    assert not g.login.valid
    assert calls[-4:] == [("scan", "POST"), ("scan", "GET"), ("cloud", "POST"), ("cloud", "GET")]
    assert "请扫码登录，或更新" in g.status()["health"]["cloud_status"]
