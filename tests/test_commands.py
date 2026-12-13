from concurrent.futures import ThreadPoolExecutor

import pytest
from app.schemas.types import MessageChannel
from wecomipguard.commands import COMMANDS, CommandGate, registration
from wecomipguard.models import ConfigError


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
        event("/wxcode", arg_str="123456"),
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
    gate = CommandGate(rig.config, rig.clock)
    for spec in registry:
        command = spec["cmd"]
        assert spec["event"] == "plugin.action"
        assert spec["data"] == {"action": "wecomipguard", "command": command}
        assert gate.accept(event(command)) == (COMMANDS[command][0], "admin")
    assert gate.accept(event()) is None
    rig.clock.advance(9)
    assert gate.accept(event()) == ("status", "admin")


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
    assert any("验证码只在管理页提交" in row[2] for row in rig.logs.wechat)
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
