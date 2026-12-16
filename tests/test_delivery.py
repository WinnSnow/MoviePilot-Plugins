"""Directed command replies, fallback decisions and recovery after an IP rejection."""

import pytest
import requests
from app.plugins.wecomipguard.delivery import DeliveryError, WeComSender, check_receipt
from app.plugins.wecomipguard.models import Config, LoginState, NetworkError, ProtocolError
from app.plugins.wecomipguard.wecom import QR
from test_commands import event


def unavailable(*_):
    raise DeliveryError("可信 IP 失效（60020）", 60020)


unavailable.agent_id = "1000001"


@pytest.mark.parametrize(
    "cmd,expect,has_image",
    [
        ("/wxlogin", "已生成登录二维码", True),
        ("/wxqr", "登录管理", True),
        ("/wxcode", "/wxcode 6位验证码", False),
        ("/wxstatus", "待同步 2 个", False),
        ("/wxip", "已记录待同步", False),
        ("/wxsync", "未找到企微管理后台 Cookie", False),
        ("/wxcheck", "已生成登录二维码", True),
        ("/wxcancel", "当前没有登录任务", False),
        ("/wxtest", "PushPlus 已接受测试消息", False),
        ("/wxhelp", "/wxstatus", False),
    ],
)
def test_each_registered_command_replies_even_with_routine_events_off(rig, cmd, expect, has_image):
    g = rig.build(events=(), site_notify=False)
    assert g.command(event(cmd))
    rig.drain(g)
    (reply,) = rig.logs.wechat
    user, title, text, image, deadline = reply
    assert user == "admin" and cmd in title and expect in text
    assert bool(image) is has_image and bool(deadline) is has_image
    assert not rig.logs.site and len(rig.logs.push) == (cmd == "/wxtest")
    assert g.notify.requester == "" and g.status()["health"]["wechat"] == "正常"


def test_concurrent_distinct_users_and_replay(rig):
    g = rig.build(admins=("admin", "second"))
    for user in g.config.admins:
        assert g.command(event(user=user, message_id="id"))
        assert not g.command(event(user=user, message_id="id"))
    rig.drain(g)
    assert [r[0] for r in rig.logs.wechat] == list(g.config.admins)
    assert "企微应用已接受" in g.status()["history"][-1]["message"]
    assert not rig.logs.push
    rig.drain(g, 601)
    assert g.command(event(message_id="id"))


def test_login_owner_keeps_automatic_refresh_and_verification(rig):
    g = rig.build(admins=("admin", "second"), wechat_notify=True, auto_sync=False)
    g.command(event("/wxlogin", user="second"))
    rig.drain(g)
    rig.peer.polls = ["expired", "verify"]
    rig.drain(g, 2)
    rig.drain(g, 2)
    g.submit("verify", nonce=g.login.verification.public()["nonce"], code="012345")
    rig.drain(g)
    assert [r[0] for r in rig.logs.wechat] == ["second"] * 4
    assert [bool(r[3]) for r in rig.logs.wechat] == [True, True, False, False]
    assert "短信验证" in rig.logs.wechat[2][1] and "登录已恢复" in rig.logs.wechat[3][1]
    assert not rig.logs.push


@pytest.mark.parametrize(
    "stage,expect",
    [("scanned", "手机上确认"), ("verify", "短信验证")],
)
def test_no_stale_qr_after_scan(rig, stage, expect):
    g = rig.build()
    g.login.start()
    rig.peer.polls = [stage]
    rig.drain(g, 2)
    g.notify.wechat = unavailable
    g.command(event("/wxcode"))
    rig.drain(g)
    (msg,) = rig.logs.push
    assert expect in msg[1] and "请扫码登录" not in msg[1] and not msg[2]
    assert rig.peer.qrs == 1


def test_failed_wxcode_fallback_does_not_start_new_scan_or_leak_code(rig, caplog):
    g = rig.build()
    g.notify.wechat = unavailable
    assert g.command(event("/wxcode", arg_str="418275"))
    rig.drain(g)
    assert not g.login.active and not rig.peer.qrs and not rig.peer.ip_checks
    assert "没有待验证" in rig.logs.push[-1][1]
    g.login.start()
    rig.peer.polls = ["verify"]
    rig.drain(g, 2)
    assert g.command(event("/wxcode", arg_str="418275"))
    rig.drain(g)
    assert rig.peer.qrs == 1 and not rig.peer.ip_checks
    assert "还可尝试 2 次" in rig.logs.push[-1][1] and not rig.logs.push[-1][2]
    assert "418275" not in str(rig.logs) + caplog.text + rig.store.path.read_text() + str(g.status())


@pytest.mark.parametrize("mode", ["off", "logout", "cancel", "exhausted"])
def test_respect_login_preferences_and_bounds(rig, mode):
    g = rig.build(auto_login=mode != "off", qr_retries=0)
    g.notify.wechat = unavailable
    if mode == "logout":
        g.login.logout()
    elif mode == "exhausted":
        g.login.start()
        rig.drain(g, 120)
        rig.logs.push.clear()
    count = rig.peer.qrs
    g.command(event("/wxcancel" if mode == "cancel" else "/wxstatus"))
    rig.drain(g)
    (msg,) = rig.logs.push
    assert "/wxlogin" in msg[1] and not msg[2] and rig.peer.qrs == count
    assert not g.login.active


def test_manual_cancel_disposes_poll_and_resume_is_explicit(rig):
    g = rig.build()
    g.login.start()
    g.notify.wechat = unavailable
    g.command(event("/wxcancel"))
    rig.drain(g, 1)
    assert g.login.state == LoginState.CANCELLED and not g.scheduler.jobs and rig.peer.qrs == 1
    g.command(event("/wxlogin"))
    rig.drain(g)
    assert g.login.state == LoginState.WAIT_SCAN and rig.peer.qrs == 2
    assert not rig.logs.push[0][2] and rig.logs.push[1][2].key == "2"


def test_login_qr_creation_failure_falls_back_once(rig, monkeypatch):
    g = rig.build()
    g.notify.wechat = unavailable
    original = g.login.factory

    def fail(*args):
        session = original(*args)

        def no_qr():
            raise NetworkError("获取二维码超时")

        session.create_qr = no_qr
        return session

    monkeypatch.setattr(g.login, "factory", fail)
    g.command(event("/wxcheck"))
    rig.drain(g)
    (msg,) = rig.logs.push
    assert "获取二维码超时" in msg[1] and "登录管理" in msg[1]
    assert not msg[2] and "可信 IP 失效" in msg[0] and g.login.state == LoginState.IDLE


def test_duplicate_login_reuses_image_status_does_not_replace_scan(rig):
    g = rig.build()
    g.command(event("/wxlogin"))
    rig.drain(g)
    g.notify.wechat = unavailable
    g.command(event("/wxstatus"))
    rig.drain(g)
    assert rig.logs.push[0][2] is rig.logs.wechat[0][3] and rig.peer.qrs == 1


@pytest.mark.parametrize("error", [None, False, RuntimeError("private-error"), DeliveryError("超时")])
def test_unknown_app_failure_falls_back_without_false_60020(rig, error):
    g = rig.build()

    def fail(*args):
        if isinstance(error, Exception):
            raise error
        return error

    g.notify.wechat = fail
    g.command(event("/wxstatus"))
    rig.drain(g)
    (msg,) = rig.logs.push
    assert "/wxstatus" in msg[1] and "待同步" in msg[1] and not msg[2]
    assert "可信 IP 失效" not in str(msg) and not rig.peer.qrs and not g.notify.blocked_users
    assert "private-error" not in str(msg) + rig.store.path.read_text()


@pytest.mark.parametrize(
    "selected,verify",
    [
        (("1000001", "1000002"), True),
        (("5629500000000001",), True),
        (("1000002",), False),
        ((), False),
    ],
)
def test_only_checked_sending_application_gets_one_recovery_confirmation(rig, selected, verify):
    rig.local()
    g = rig.build(agent_ids=selected)
    g.login.check(startup=True)
    rig.peer.lists["5629500000000002"] = ProtocolError("应用不可用")
    g.notify.wechat = unavailable
    g.command(event("/wxip"))
    rig.drain(g)
    assert g.scheduler.queued("wechat_recheck") == verify
    assert len(rig.logs.push) == 1
    assert not rig.peer.qrs and "扫码登录" not in str(rig.logs.push)
    rig.drain(g, 60)
    assert not g.scheduler.queued("wechat_recheck")
    if verify:
        assert not g.notify.blocked_users and "本轮不再重试" in g.status()["history"][-1]["message"]
        g.submit("ip")
        rig.drain(g)
        assert not g.scheduler.queued("wechat_recheck")


def test_live_session_60020_reconciles_then_rechecks_only_blocked_user(rig):
    rig.local()
    g = rig.build(admins=("admin", "second"))
    g.login.check(startup=True)
    g.notify.wechat = unavailable
    g.command(event("/wxstatus"))
    rig.drain(g)
    assert "已安排重新核对" in rig.logs.push[0][1] and len(rig.peer.posts) == 2
    assert g.scheduler.queued("wechat_recheck")
    recovered = []

    def accept(*args):
        recovered.append(args)
        return True

    g.notify.wechat = accept
    g.command(event("/wxstatus", user="second"))
    rig.drain(g, 59)
    assert [r[0] for r in recovered] == ["second"]
    rig.drain(g, 1)
    assert [r[0] for r in recovered] == ["second", "admin"] and "恢复" in recovered[-1][2]
    assert not g.notify.blocked_users


def test_automatic_expiry_qr_refresh_stop_and_reminder_with_ip_blocked(rig):
    g = rig.build()
    g.notify.wechat = unavailable
    g.login.check()
    for _ in range(3):
        rig.drain(g, 120)
    assert [msg[2].key for msg in rig.logs.push] == ["1", "2", "3"]
    assert all("可信 IP 失效" in msg[0] for msg in rig.logs.push)
    g.login.check()
    assert len(rig.logs.push) == 3
    rig.drain(g, 3600)
    g.login.check()
    assert len(rig.logs.push) == 4 and not rig.logs.push[-1][2]


@pytest.mark.parametrize(
    "data",
    [
        None,
        "OK",
        {"errcode": False},
        {"errcode": "0"},
        {"errcode": 0, "unlicenseduser": "recipient"},
        {"errcode": 60011},
    ],
)
def test_ambiguous_or_failed_receipt(data):
    with pytest.raises(DeliveryError):
        check_receipt(data)


@pytest.mark.parametrize(
    "change",
    [
        {"WECHAT_MODE": "bot"},
        {"WECHAT_ADMINS": "someone"},
        {"WECHAT_APP_ID": "0"},
        {"WECHAT_APP_SECRET": ""},
    ],
)
def test_no_bot_or_unknown_recipient(rig, change):
    config = dict(WECHAT_CORPID="ww-test", WECHAT_APP_SECRET="never-send", WECHAT_APP_ID="42")
    config.update(change)
    sender = WeComSender(rig.config, lambda source: config)
    with pytest.raises(DeliveryError, match="配置不完整|自建应用|未匹配"):
        sender("admin", "测试", "文本")
    with pytest.raises(DeliveryError, match="个人管理员"):
        sender("other", "测试", "文本")


def test_personal_only_even_if_invalid_config_constructed_directly():
    with pytest.raises(DeliveryError, match="个人管理员"):
        WeComSender(Config(wechat_source="mp", admins=("@all",)))("@all", "测试", "文本")


def test_timeout_masks_request_and_does_not_repost(rig, monkeypatch):
    attempts = []

    def request(session, method, url, **options):
        assert not session.trust_env and not options["allow_redirects"]
        attempts.append(method)
        raise requests.Timeout("private credential in URL")

    monkeypatch.setattr(requests.Session, "request", request)
    sender = WeComSender(
        rig.config,
        lambda source: dict(WECHAT_CORPID="ww-test", WECHAT_APP_SECRET="never-send", WECHAT_APP_ID="42"),
        clock=rig.clock,
    )
    with pytest.raises(DeliveryError, match="已超出"):
        sender("admin", "测试", "内容", QR("test", "image", b"image"), rig.clock())
    with pytest.raises(DeliveryError, match="未确认") as info:
        sender("admin", "测试", "内容")
    assert "private" not in str(info.value) and attempts == ["GET"]


def test_slow_qr_probe_expiration_falls_back_to_text_once(rig, monkeypatch):
    g = rig.build()
    g.notify.wechat = unavailable

    def delayed(*args):
        rig.logs.push.append(args)
        if args[2]:
            rig.clock.advance(121)
            raise ProtocolError("二维码已超出发送时限")
        return "文字"

    monkeypatch.setattr(g.notify.push, "send", delayed)
    g.command(event("/wxlogin"))
    rig.drain(g)
    assert rig.logs.push[0][2] and not rig.logs.push[1][2]
    assert "登录管理" in rig.logs.push[1][1]
    assert sum("企微告警" in row["kind"] for row in g.status()["history"]) >= 1
