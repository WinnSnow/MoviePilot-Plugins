from concurrent.futures import ThreadPoolExecutor

import pytest
from app.plugins.wecomipguard.commands import COMMANDS, Command, CommandGate, registration
from app.plugins.wecomipguard.models import ConfigError, LoginState
from conftest import TARGET
from conftest import Channel as MessageChannel


def event(command="/wxstatus", **kwargs):
    return {
        "action": "wecomipguard",
        "command": command,
        "channel": MessageChannel.Wechat,
        "source": "企微 1",
        "user": "admin",
        **kwargs,
    }


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"text": "123456"},
        {"text": "电影"},
        event("查电影"),
        event("/wxip extra"),
        event("/wxcode", arg_str="123456", source="企微 2"),
        event("/wxcode", arg_str="123456", user="stranger"),
        event("/wxcode", arg_str="123456", channel=MessageChannel.Telegram),
        event("/wxlogin", arg_str="123456"),
        event("/wxstatus", user="owner"),
        event(channel=MessageChannel.Telegram),
        event(source="企微 2"),
        event("/wxhelp", action="another"),
        event("/WXIP"),
        event("/wxstatus", user=""),
    ],
)
def test_ignore_unrelated_and_unauthorized(rig, data):
    g = rig.build()
    assert not g.command(data)
    rig.drain(g)
    assert not rig.logs.push and not rig.logs.wechat and not g.scheduler.jobs
    assert not rig.peer.sessions and not rig.peer.posts


def test_registered_commands_exact(rig):
    registry = registration("plugin.action")
    assert set(COMMANDS) == {
        "/wxlogin",
        "/wxqr",
        "/wxcode",
        "/wxstatus",
        "/wxip",
        "/wxsync",
        "/wxcheck",
        "/wxcancel",
        "/wxtest",
        "/wxhelp",
    }
    visible = [spec for spec in registry if spec.get("show", True)]
    assert [spec["cmd"] for spec in visible] == list(COMMANDS)
    if TARGET == "v2":
        assert registry == visible
        assert CommandGate(rig.config).accept(event("/登录")) is None
    gate = CommandGate(rig.config, rig.clock)
    for spec in visible:
        command = spec["cmd"]
        assert spec["event"] == "plugin.action"
        assert spec["data"] == {"action": "wecomipguard", "command": command}
        assert gate.accept(event(command)) == Command(COMMANDS[command][0], "admin")
    assert gate.accept(event()) is None
    rig.clock.advance(9)
    assert gate.accept(event()) == Command("status", "admin")


def test_duplicate_concurrent_callbacks(rig):
    g = rig.build()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: g.command(event("/wxlogin", msgid="same")), range(100)))
    assert sum(bool(result) for result in results) == 1
    rig.drain(g)
    assert rig.peer.qrs == 1
    assert not g.command(event("/wxlogin", msgid="same"))
    assert g.command(event("/wxqr", msgid="different"))
    rig.drain(g)
    assert rig.peer.qrs == 2


def test_commands_workflow_and_reply_routing(rig):
    g = rig.build()
    for command in ("/wxstatus", "/wxlogin", "/wxcode", "/wxcheck", "/wxcancel", "/wxtest", "/wxhelp"):
        assert g.command(event(command))
        rig.drain(g)
    assert len(rig.logs.wechat) == 7
    assert "/wxhelp" in rig.logs.wechat[-1][2]
    assert any("/wxcode 6位验证码" in row[2] and "登录管理" in row[2] for row in rig.logs.wechat)
    assert len(rig.logs.push) == 1 and "通知测试" in rig.logs.push[0][1]
    rig.cloud.data = rig.cookie("cloud")
    assert g.command(event("/wxsync"))
    rig.drain(g)
    assert g.login.valid
    assert g.command(event("/wxip"))
    rig.drain(g)
    assert rig.logs.wechat[-1][0] == "admin" and "2/2" in rig.logs.wechat[-1][2]


def test_invalid_actions(rig):
    g = rig.build()
    for name in ("unknown", "retry", "verify"):
        with pytest.raises(ConfigError):
            g.submit(name)
    g.stop()
    with pytest.raises(ConfigError):
        g.submit("login")


def pending_verification(rig, **options):
    g = rig.build(auto_sync=False, **options)
    assert g.command(event("/wxlogin"))
    rig.drain(g)
    rig.peer.polls = ["verify"]
    rig.drain(g, 2)
    assert g.login.state == LoginState.WAIT_VERIFY
    return g


@pytest.mark.parametrize("arg", ["012345", "  012345 ", "+ 012345", "+012345"])
def test_wxcode_query_then_submit_in_same_second(rig, arg, caplog):
    caplog.set_level("INFO", logger="wecomipguard")
    g = pending_verification(rig)
    assert "/wxcode" in rig.logs.wechat[-1][2]
    assert g.command(event("/wxcode"))
    rig.drain(g)
    assert "等待短信验证" in rig.logs.wechat[-1][2]
    nonce = g.login.verification.nonce
    count = len(rig.logs.wechat)
    assert g.command(event("/wxcode", arg_str=arg))
    assert "012345" not in str(g.status()) + str(g.gate.seen) + repr(g.scheduler.jobs)
    assert not g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert g.login.valid and not g.login.active and g.last_action["success"]
    assert rig.store.read_session() == rig.cookie("verified")
    assert len(rig.logs.wechat) == count + 1
    user, title, text, qr, _ = rig.logs.wechat[-1]
    assert user == "admin" and "/wxcode" in title and "验证成功" in text and not qr
    assert not g.command(event("/wxcode", arg_str=arg))
    for secret in ("012345", nonce):
        assert secret not in caplog.text + str(rig.logs) + str(g.status()) + rig.store.path.read_text()


@pytest.mark.parametrize(
    "arg", ["12345", "1234567", "012 345", "１２３４５６", "123456 text", "++012345", 123456, ["012345"]]
)
def test_wxcode_malformed_does_not_consume_or_echo(rig, arg):
    g = pending_verification(rig)
    previous = g.login.verification.public()
    assert g.command(event("/wxcode", arg_str=arg))
    rig.drain(g)
    assert not g.last_action["success"] and "格式" in rig.logs.wechat[-1][2]
    assert str(arg) not in rig.logs.wechat[-1][2]
    assert g.login.verification.public() == previous
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert g.login.valid


def test_wxcode_immediate_retry_and_callback_replay(rig):
    g = pending_verification(rig, events=())
    assert g.command(event("/wxcode", arg_str="529018"))
    rig.drain(g)
    assert not g.last_action["success"] and "还可尝试 2 次" in rig.logs.wechat[-1][2]
    assert not g.command(event("/wxcode", arg_str="529018"))
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert g.login.valid
    assert "529018" not in str(rig.logs) + str(g.gate.seen) + rig.store.path.read_text()


def test_wxcode_early_input_is_discarded_and_does_not_block_resubmission(rig):
    g = rig.build(auto_sync=False)
    g.login.start()
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.peer.polls = ["verify"]
    g.login.poll()
    rig.drain(g)
    assert g.login.verification.attempts == 0 and "没有待验证" in rig.logs.wechat[-1][2]
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert g.login.valid


def test_wxcode_concurrent_callbacks_and_page_submission_use_one_ticket(rig):
    g = pending_verification(rig)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: g.command(event("/wxcode", arg_str="879045")), range(50)))
    assert sum(bool(result) for result in results) == 1
    assert g.submit("verify", nonce=g.login.verification.nonce, code="012345")
    assert all(
        "879045" not in repr(job.callback) and "012345" not in repr(job.callback)
        for job in g.scheduler.jobs.values()
    )
    rig.drain(g)
    assert not g.login.valid and g.login.verification.attempts == 1
    assert "已更新" in g.last_action["message"]


def test_wxcode_only_login_initiator_can_submit(rig):
    g = pending_verification(rig, admins=("admin", "second"))
    assert g.command(event("/wxcode", user="second"))
    rig.drain(g)
    assert "发起人" in rig.logs.wechat[-1][2]
    assert g.command(event("/wxcode", arg_str="012345", user="second"))
    rig.drain(g)
    assert g.login.verification.attempts == 0 and not g.last_action["success"]
    assert rig.logs.wechat[-1][0] == "second" and "发起人" in rig.logs.wechat[-1][2]
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert g.login.valid and rig.logs.wechat[-1][0] == "admin"


def test_wxcode_queued_submission_never_transfers_to_new_login(rig):
    g = pending_verification(rig)
    assert g.command(event("/wxcode", arg_str="012345"))
    g.login.cancel()
    g.login.start()
    rig.peer.polls = ["verify"]
    g.login.poll()
    rig.drain(g)
    assert not g.login.valid and g.login.verification.attempts == 0
    assert "已更新" in rig.logs.wechat[-1][2]


def test_wxcode_expired_or_not_yet_waiting(rig):
    g = rig.build()
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert "没有待验证" in rig.logs.wechat[-1][2] and not rig.peer.sessions
    g.login.start()
    rig.peer.polls = ["verify"]
    rig.drain(g, 2)
    rig.clock.advance(300)
    assert g.command(event("/wxcode", arg_str="012345"))
    rig.drain(g)
    assert not g.login.valid and not g.last_action["success"]
    assert g.login.state == LoginState.FAILED and "已结束" in rig.logs.wechat[-1][2]


def test_wxcode_and_page_share_attempt_limit_even_when_previous_session_valid(rig):
    rig.local()
    g = rig.build()
    g.login.check()
    g.login.start()
    rig.peer.polls = ["verify"]
    rig.drain(g, 2)
    g.submit("verify", nonce=g.login.verification.nonce, code="888888")
    rig.drain(g)
    for attempt in ["111111", "222222"]:
        assert g.command(event("/wxcode", arg_str=attempt))
        rig.drain(g)
        assert not g.last_action["success"]
    assert g.login.valid and not g.login.active and not g.login.candidate
    assert "重新扫码" in rig.logs.wechat[-1][2]
    assert rig.store.read_session() == rig.cookie("local")
