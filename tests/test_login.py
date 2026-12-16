import json

import pytest
from app.plugins.wecomipguard.models import (
    IdentityError,
    LoginExpired,
    LoginState,
    NetworkError,
    PermissionDenied,
    ProtocolError,
)
from app.plugins.wecomipguard.verification import InvalidVerification


def test_restart_and_cookie_encryption(rig):
    rig.local()
    first = rig.build()
    first.login.check(startup=True)
    assert first.login.valid
    first.stop()
    second = rig.build()
    second.login.check(startup=True)
    assert second.login.valid and second.login.client.cookies == rig.cookie()
    assert b"wwrtx.sid" not in rig.store.session.read_bytes()
    assert rig.store.session.stat().st_mode & 0o777 == 0o600
    assert rig.store.key.stat().st_mode & 0o777 == 0o600
    assert "wwrtx.sid" not in json.dumps(second.status())


@pytest.mark.parametrize(
    "error", [NetworkError("超时"), ProtocolError("接口异常"), PermissionDenied("权限")]
)
def test_uncertain_does_not_expire(rig, error):
    rig.local()
    g = rig.build()
    g.login.check()
    previous = g.login.client
    rig.peer.error = error
    with pytest.raises(type(error)):
        g.login.check()
    assert g.login.client == previous
    assert g.login.valid and g.login.state == LoginState.LOGGED_IN
    assert rig.peer.qrs == 0 and not rig.cloud.count
    assert "expired" not in rig.store.get("incidents")


def test_priority_and_browser_release(rig):
    rig.local("bad")
    seen = []

    def inspect(config, cookies, stop):
        seen.append(rig.cloud.count)
        return rig.cookie("browser")

    g = rig.build(browser=inspect)
    g.login.check()
    assert seen == [1]
    assert rig.store.read_session() == rig.cookie("browser")
    assert rig.store.get("cookie_source") == "浏览器复核"
    assert not rig.peer.qrs
    g.stop()
    assert len(rig.peer.sessions) == len(rig.peer.closed)


def test_browser_and_cloud_reject_then_one_scan(rig):
    rig.local("bad")
    rig.cloud.data = rig.cookie("bad")

    def expired(*args):
        raise LoginExpired("已过期")

    g = rig.build(browser=expired)
    g.login.check()
    g.login.check()
    g.login.start()
    assert rig.peer.qrs == 1
    assert g.login.state == LoginState.WAIT_SCAN


def test_qr_expiry_bounded_reminders(rig):
    g = rig.build()
    g.login.check()
    first = g.status()["login"]["image"]
    rig.peer.polls = ["expired"]
    rig.drain(g, 2)
    assert g.status()["login"]["image"] != first
    rig.drain(g, 120)
    rig.drain(g, 120)
    assert g.login.state == LoginState.FAILED
    g.login.check()
    assert rig.peer.qrs == 3 and g.status()["scheduler"]["jobs"] == 0
    rig.clock.advance(3600)
    g.login.check()
    assert rig.peer.qrs == 3
    assert not rig.logs.push
    assert [row[3].key for row in rig.logs.wechat if row[3]] == ["1", "2", "3"]
    assert len(rig.logs.wechat) == 4 and "需要登录" in rig.logs.wechat[-1][1]
    assert rig.logs.wechat[-1][3] is None


def test_pushplus_only_without_a_single_application_recipient(rig):
    g = rig.build(admins=(), wechat_source="")
    g.login.check()
    for _ in range(3):
        rig.drain(g, 120)
    rig.drain(g, 3600)
    g.login.check()
    assert not rig.logs.wechat and rig.peer.qrs == 3
    assert [row[2].key for row in rig.logs.push if row[2]] == ["1", "2", "3"]
    assert sum("需要登录" in x[0] for x in rig.logs.push) == 2


def test_scan_confirmation_freezes_rotation_and_cc(rig):
    g = rig.build()
    g.login.start()
    rig.peer.polls = ["scanned", "waiting", "complete"]
    rig.drain(g, 2)
    assert g.login.state == LoginState.WAIT_CONFIRM
    assert "image" not in g.login.public()
    g.login.start(refresh=True)
    g.login.sync()
    assert rig.peer.qrs == 1 and not rig.cloud.count
    rig.drain(g, 5)
    assert g.login.state == LoginState.WAIT_CONFIRM
    rig.drain(g, 5)
    assert g.login.valid
    assert rig.store.read_session() == rig.cookie("scan")


def test_verification_replay_limit_and_retry(rig):
    g = rig.build()
    g.login.start()
    rig.peer.polls = ["verify"]
    rig.drain(g, 2)
    nonce = g.login.public()["verification"]["nonce"]
    g.login.sync()
    g.login.start(refresh=True)
    assert not rig.cloud.count and rig.peer.qrs == 1
    with pytest.raises(InvalidVerification):
        g.login.verify(nonce, "abcdef")
    g.login.verify(nonce, "000000")
    with pytest.raises(InvalidVerification):
        g.login.verify(nonce, "012345")
    public = g.login.public()
    assert public["verification"]["remaining"] == 2
    g.login.verify(public["verification"]["nonce"], "012345")
    assert g.login.valid
    assert "verification" not in g.login.public()
    assert "012345" not in json.dumps(g.status())
    assert "012345" not in str(rig.logs)
    assert "012345" not in rig.store.path.read_text()
    assert rig.store.read_session() == rig.cookie("verified")


def test_verify_timeout_and_attempts(rig):
    g = rig.build()
    rig.peer.polls = ["verify", "verify"]
    g.login.start()
    rig.drain(g, 2)
    rig.drain(g, 301)
    assert g.login.state == LoginState.FAILED
    g.login.start()
    rig.drain(g, 2)
    for _ in range(3):
        g.login.verify(g.login.public()["verification"]["nonce"], "999999")
    assert g.login.state == LoginState.FAILED and not g.login.candidate


def test_cancel_keeps_valid_session_and_logout_pauses(rig):
    rig.local()
    g = rig.build()
    g.login.check()
    for _ in range(25):
        g.login.start()
        g.login.cancel()
        assert g.login.valid and g.login.state == LoginState.LOGGED_IN
    g.login.logout()
    g.login.check()
    g.login.sync(automatic=True)
    assert rig.store.get("paused") and not rig.store.read_session()
    assert len(rig.peer.closed) == len(rig.peer.sessions)
    assert rig.peer.qrs == 25 and not rig.cloud.count


def test_binding_mismatch_blocks_login(rig):
    rig.local()
    g = rig.build(corp_id="wrong")
    with pytest.raises(IdentityError):
        g.login.check()
    assert not g.login.valid and not rig.peer.posts


def test_recovery_refetches_new_ip_and_pending(rig):
    g = rig.build(auto_login=False)
    g.start(threaded=False)
    rig.drain(g)
    assert len(g.status()["pending"]) == 2
    assert not rig.peer.posts
    rig.peer.ip = "9.9.9.9"
    rig.cloud.data = rig.cookie("fresh")
    g.submit("sync")
    rig.drain(g)
    assert not g.status()["pending"]
    assert all(ips == ["1.1.1.1", "9.9.9.9"] for _, ips in rig.peer.posts)
    assert len(rig.peer.posts) == 2
    assert rig.peer.ip_checks == 2


def test_manual_qr_during_expiry_renews_exactly_once(rig):
    g = rig.build()
    g.login.start()
    rig.peer.polls = ["expired"]
    g.login.start(refresh=True)
    assert rig.peer.qrs == 2 and g.login.batch == 2
    rig.peer.polls = [NetworkError("timeout")]
    g.login.start(refresh=True)
    assert rig.peer.qrs == 2 and g.login.active
    rig.peer.polls = ["scanned"]
    g.login.start(refresh=True)
    assert rig.peer.qrs == 2 and g.login.state == LoginState.WAIT_CONFIRM
