"""Minimal MoviePilot host and deterministic offline peers.

The requests transport is closed by default. Tests install their own scripted adapter
or route an explicitly selected endpoint to the loopback server.
"""

import logging
import os
import sys
from dataclasses import replace
from enum import Enum
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import requests

TARGET = os.environ.get("WXG_TARGET", "v2")
if TARGET not in ("v2", "v3"):
    raise ValueError("WXG_TARGET must be v2 or v3")
PLUGINS = Path(__file__).resolve().parents[1] / f"plugins.{TARGET}"
collect_ignore = ["test_sdk_v3.py"] if TARGET == "v2" else []


class Channel(Enum):
    Wechat = "微信"
    Telegram = "Telegram"


class Host:
    def __init__(self):
        self.inbox = []
        self.messages = []
        self.saved_configs = []
        self.systemmessage = SimpleNamespace(put=lambda **msg: self.inbox.append(msg))

    def get_data_path(self):
        return self.root

    def get_config(self, name):
        return {}

    def update_config(self, config):
        self.saved_configs.append(config)
        return True

    def post_message(self, **msg):
        self.messages.append(msg)


def admin():
    return SimpleNamespace(is_superuser=True, is_active=True)


def module(name, **kwargs):
    obj = ModuleType(name)
    obj.__dict__.update(kwargs)
    sys.modules[name] = obj
    return obj


for item in ("app", "app.schemas"):
    module(item)
event_type = SimpleNamespace(PluginAction="plugin.action")
event_manager = SimpleNamespace(register=lambda name: lambda f: f)
logger = logging.getLogger("wecomipguard")
if TARGET == "v3":
    module("app.plugins", __path__=[str(PLUGINS)])
    module("app.api")
    module("app.api.dependencies")
    module("app.api.dependencies.auth", get_current_active_superuser=admin)
    module("app.sdk", browser=module("app.sdk.browser"), __path__=[])
    module("app.sdk.config", settings=SimpleNamespace())
    module("app.sdk.events", Event=SimpleNamespace, eventmanager=event_manager)
    module("app.sdk.logging", logger=logger)
    module("app.sdk.plugin", _PluginBase=Host)
    module("app.schemas.types", EventType=event_type, NotificationChannel=Channel)
    SERVICE_MODULE = "app.sdk.services"
else:
    module("app.core")
    module("app.db")
    module("app.core.config", settings=SimpleNamespace())
    module("app.log", logger=logger)
    module("app.core.event", Event=SimpleNamespace, eventmanager=event_manager)
    module("app.db.user_oper", get_current_active_superuser=admin)
    module("app.plugins", _PluginBase=Host, __path__=[str(PLUGINS)])
    module("app.schemas.types", EventType=event_type, MessageChannel=Channel)
    SERVICE_MODULE = "app.helper.service"

from app.plugins.wecomipguard.guard import Guard  # noqa: E402
from app.plugins.wecomipguard.models import Application, Config, Identity, LoginExpired  # noqa: E402
from app.plugins.wecomipguard.pushplus import Notifications  # noqa: E402
from app.plugins.wecomipguard.storage import Store  # noqa: E402
from app.plugins.wecomipguard.wecom import QR, VerifyRejected  # noqa: E402

assert Path(sys.modules["app.plugins.wecomipguard"].__file__).resolve().parent == PLUGINS / "wecomipguard"


@pytest.fixture(autouse=True)
def block_external(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("unexpected network access")

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", deny)


class Clock:
    def __init__(self):
        self.now = 1880000000

    def __call__(self):
        return self.now

    def advance(self, n):
        self.now += n


class Cloud:
    def __init__(self):
        self.count = 0
        self.data = []
        self.configured = True

    def download(self):
        self.count += 1
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


def cookie(value="local"):
    return [{"name": "wwrtx.sid", "value": value, "domain": ".work.weixin.qq.com", "path": "/"}]


class Peer:
    def __init__(self):
        self.apps = [
            Application("5629500000000001", "MoviePilot", "1000001"),
            Application("5629500000000002", "NAS", "1000002"),
        ]
        self.identity = Identity("ww-corp", "测试企业", tuple(self.apps))
        self.lists = {app.app_id: ["1.1.1.1"] for app in self.apps}
        self.posts = []
        self.closed = []
        self.sessions = []
        self.polls = []
        self.qrs = 0
        self.ip = "8.8.8.8"
        self.ip_checks = 0
        self.error = self.save_error = None

    def detect(self, *args, **kwargs):
        self.ip_checks += 1
        if isinstance(self.ip, Exception):
            raise self.ip
        return self.ip

    def factory(self, conf, cookies, stopped):
        peer = self

        class Session:
            def __init__(self):
                self.cookies = cookies
                peer.sessions.append(self)

            def check(self):
                if peer.error:
                    raise peer.error
                if not self.cookies or self.cookies[0]["value"] == "bad":
                    raise LoginExpired("过期")
                if self.cookies[0]["value"] == "wrong":
                    return replace(peer.identity, corp_id="another")
                return peer.identity

            def create_qr(self):
                peer.qrs += 1
                return QR(
                    str(peer.qrs),
                    "https://work.weixin.qq.com/",
                    b"\x89PNG\r\n\x1a\n" + bytes([peer.qrs % 256]),
                )

            def poll(self, qr):
                result = peer.polls.pop(0) if peer.polls else "waiting"
                if isinstance(result, Exception):
                    raise result
                if result == "complete":
                    self.cookies = cookie("scan")
                return result

            def verify(self, code):
                if code != "012345":
                    raise VerifyRejected("验证未通过")
                self.cookies = cookie("verified")

            def map_agents(self, identity, selected, discover=False):
                return identity

            def read_ips(self, app_id):
                value = peer.lists[app_id]
                if isinstance(value, Exception):
                    raise value
                return list(value)

            def save_ips(self, app_id, ips):
                if peer.save_error:
                    raise peer.save_error
                peer.posts.append((app_id, ips))
                peer.lists[app_id] = list(ips)

            def close(self):
                assert self not in peer.closed
                peer.closed.append(self)

        return Session()


@pytest.fixture
def rig(tmp_path):
    peer = Peer()
    clock = Clock()
    cloud = Cloud()
    store = Store(tmp_path, 100, clock)
    logs = SimpleNamespace(push=[], site=[], wechat=[])
    conf = Config(enabled=True, wechat_source="企微 1", admins=("admin",), agent_ids=("1000001", "1000002"))
    guards = []

    class Push:
        def send(self, *args):
            logs.push.append(args)
            return "图片" if args[2] else "文字"

    def build(browser=None, **opts):
        config = replace(conf, **opts)

        def wechat(*args):
            logs.wechat.append(args)
            return True

        notifier = Notifications(config, store, Push(), lambda *a: logs.site.append(a), wechat)
        opts = {"browser": browser} if browser else {}
        guard = Guard(
            config,
            store,
            cloud,
            notifier,
            factory=peer.factory,
            detector=peer.detect,
            monotonic=clock,
            clock=clock,
            **opts,
        )
        guards.append(guard)
        return guard

    def local(value="local"):
        store.set(corp_id="ww-corp", cookie_source="本地")
        store.save_session(cookie(value), "ww-corp")

    def drain(guard, seconds=0):
        clock.advance(seconds)
        for _ in range(100):
            if not guard.scheduler.run_due():
                return
        raise AssertionError("timer spin")

    yield SimpleNamespace(
        peer=peer,
        clock=clock,
        cloud=cloud,
        store=store,
        logs=logs,
        config=conf,
        build=build,
        local=local,
        drain=drain,
        cookie=cookie,
    )
    for guard in guards:
        guard.stop()
