import base64
import hashlib
import json
from types import SimpleNamespace

import pytest
from app.plugins.wecomipguard.cookie_manager import export_jar, new_session, normalize
from app.plugins.wecomipguard.cookiecloud import CookieCloud
from app.plugins.wecomipguard.models import (
    Config,
    ConfigError,
    IdentityError,
    LoginExpired,
    NetworkError,
    ProtocolError,
)
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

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
    assert rig.cloud.count == 1 and len(rig.peer.closed) == 1
    assert rig.store.read_session() == rig.cookie()
    assert g.login.valid and rig.store.get("health")["cloud"] == "正常"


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
