"""Local loopback HTTP integration for the real requests clients and all response parsers."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from app.plugins.wecomipguard import WeComIPGuard
from app.plugins.wecomipguard.cookiecloud import CookieCloud
from app.plugins.wecomipguard.guard import Guard
from app.plugins.wecomipguard.models import (
    IP_SOURCES,
    LEGACY_IP_SOURCES,
    Config,
    LoginState,
    migrate_ip_sources,
)
from app.plugins.wecomipguard.pushplus import Notifications, PushPlus
from conftest import SERVICE_MODULE, TARGET
from conftest import Channel as MessageChannel
from fastapi import Response
from test_cookiecloud import encrypted_document

ORIGINAL_SEND = requests.adapters.HTTPAdapter.send
PNG = b"\x89PNG\r\n\x1a\n" + bytes(64)


@pytest.fixture
def local_peers(monkeypatch):
    env = SimpleNamespace(
        app="5629500000000001",
        ip="8.8.8.8",
        raw=["1.1.1.1", "9.9.9.9"],
        calls=[],
        push=[],
        push_status=200,
        receipts={},
        application=[],
        tokens=0,
        uploads=0,
        writes=[],
        open_apps={},
        detail_errors={},
        detail_reads=[],
        save_error=None,
        cc_enabled=True,
        logins=0,
        signed_in=False,
        errors=[],
        routes={},
        qr_stage="QRCODE_SCAN_NEVER",
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, data, status=200, headers=None):
            raw = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Content-Type", "image/png" if raw == PNG else "application/json")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(raw)

        def handle_request(self):
            host = self.headers["X-Test-Host"]
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            path = url.path.removeprefix("/wework_admin")
            cookies = self.headers.get("Cookie", "")
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            env.calls.append((host, self.command, path))
            if host != "work.weixin.qq.com":
                assert not cookies
                if host == "qyapi.weixin.qq.com":
                    assert not self.headers.get("Authorization")
                    if path == "/cgi-bin/gettoken":
                        assert self.command == "GET" and not body
                        assert query == {"corpid": ["ww-test"], "corpsecret": ["app-test-only"]}
                        env.tokens += 1
                        op = "gettoken"
                        receipt = {
                            "errcode": 0,
                            "access_token": f"local-token-{env.tokens}",
                            "expires_in": 7200,
                        }
                    else:
                        assert self.command == "POST"
                        assert query.pop("access_token") == [f"local-token-{env.tokens}"]
                        if path == "/cgi-bin/media/upload":
                            assert query == {"type": ["image"]}
                            assert self.headers.get_content_type() == "multipart/form-data"
                            assert b'name="media"; filename="login.png"' in body
                            assert b"Content-Type: image/png" in body and PNG in body
                            env.uploads += 1
                            op = "upload"
                            receipt = {"errcode": 0, "type": "image", "media_id": "local-media-only"}
                        else:
                            assert path == "/cgi-bin/message/send" and not query
                            doc = json.loads(body)
                            assert doc["touser"] == "tester" and doc["agentid"] == 1000007
                            op = doc["msgtype"]
                            assert op in ("image", "text") and set(doc) == {
                                "touser",
                                "agentid",
                                "msgtype",
                                op,
                            }
                            if op == "image":
                                assert doc[op] == {"media_id": "local-media-only"}
                            env.application.append(doc)
                            receipt = {"errcode": 0, "msgid": "accepted"}
                    if env.receipts.get(op):
                        receipt = env.receipts[op].pop(0)
                    return self.respond(receipt)
                if host == "www.pushplus.plus":
                    assert path == "/send"
                    env.push.append(json.loads(body))
                    return self.respond({"code": env.push_status})
                if host == "cloud.test":
                    assert self.command == "GET" and path == "/cookiecloud/get/myid"
                    assert not body and "secret" not in url.query
                    return self.respond(
                        encrypted_document(False) if env.cc_enabled else {}, 200 if env.cc_enabled else 503
                    )
                if host in env.routes:
                    assert self.command == "GET" and not body and not self.headers.get("Authorization")
                    return self.respond(*env.routes[host])
                assert host in ("first.test", "second.test", "third.test")
                return self.respond({"ip": env.ip})

            if path == "/wwqrlogin/mng/get_key":
                env.logins += 1
                return self.respond(
                    b'wwqrloginCallback_1({"data":{"qrcode_key":"round-id"}});',
                    headers={"Set-Cookie": "qrctx=session-step; Path=/; HttpOnly; Secure"},
                )
            if path == "/wwqrlogin/mng/qrcode":
                assert query["qrcode_key"] == ["round-id"]
                return self.respond(PNG)
            if path == "/wwqrlogin/mng/check":
                assert "qrctx=session-step" in cookies
                return self.respond({"data": {"status": env.qr_stage, "auth_code": "one-use"}})
            if path == "/loginpage_wx":
                assert query["code"] == ["one-use"]
                return self.respond(
                    b"", 302, {"Location": "/wework_admin/mobile_confirm?tl_key=transaction"}
                )
            if path == "/mobile_confirm":
                return self.respond(b"<div class='receive_captcha_panel'>confirm</div>")
            if path == "/mobile_confirm/confirm_captcha":
                assert json.loads(body) == {"captcha": "012345", "tl_key": "transaction"}
                assert "012345" not in self.path
                return self.respond({"errcode": 0})
            if path == "/login/choose_corp":
                assert query["tl_key"] == ["transaction"]
                env.signed_in = True
                return self.respond(
                    b"",
                    302,
                    {
                        "Location": "/wework_admin/frame",
                        "Set-Cookie": "wwrtx.sid=verified; Path=/; HttpOnly; Secure",
                    },
                )
            if path == "/frame":
                return self.respond(b"ok")

            if "wwrtx.sid=test-only" not in cookies and "wwrtx.sid=verified" not in cookies:
                return self.respond({"errCode": -3})
            entry = {
                "corp_id": "ww-test",
                "name": "测试应用",
                "app_open_id": int(env.app),
                "app_id": "opaque",
            }
            if path == "/getCorpApplication":
                return self.respond(
                    {
                        "data": {
                            "default_app": [],
                            "custom_app": [],
                            "openapi_app": [
                                {
                                    "app_id": int(app_id),
                                    "app_open_id": agent,
                                    "corp_id": "ww-test",
                                    "name": f"测试 {i}",
                                }
                                for i, (app_id, agent) in enumerate(env.open_apps.items())
                            ]
                            or [entry],
                            "corp_name": "测试企业",
                            "testUser": False,
                        }
                    },
                    headers={
                        "Set-Cookie": "wwrtx.keep=rotated; Path=/wework_admin; Secure; HttpOnly; SameSite=Lax"
                    },
                )
            if path in ("/apps/getCorpAppV2", "/apps/getOpenApiApp"):
                assert self.command == "GET" and not body
                app = query["app_id"][0]
                env.detail_reads.append((path, app))
                if path == "/apps/getOpenApiApp":
                    assert query["bind_mini_program"] == ["false"]
                if path in env.detail_errors:
                    return self.respond(
                        {"result": {"errCode": env.detail_errors[path], "message": "private-response"}}
                    )
                if env.open_apps:
                    assert app in env.open_apps
                    detail = {
                        "app_id": app,
                        "app_open_id": env.open_apps[app],
                        "corp_id": "ww-test",
                        "white_ip_list": {"ip": env.raw},
                    }
                    return self.respond(
                        {
                            "result": {"errCode": 0},
                            "data": detail if path.endswith("getOpenApiApp") else {"app": detail},
                        }
                    )
                assert query["app_id"] == [env.app]
                assert "wwrtx.keep=rotated" in cookies
                return self.respond(
                    {"data": {"app": {**entry, "agent_id": 1000007, "white_ip_list": {"ip": env.raw}}}}
                )
            if path == "/apps/saveIpConfig":
                params = parse_qs(body.decode())
                assert params["app_id"] == [env.app] and self.command == "POST"
                if env.save_error:
                    return self.respond(
                        {"result": {"errCode": env.save_error, "message": "private-response"}}
                    )
                env.raw = params["ipList[]"]
                env.writes.append(env.raw)
                return self.respond({"data": {"reject_subadmin_ids": [], "ipList": env.raw}})
            raise AssertionError(f"unhandled path {path}")

        def do_GET(self):
            try:
                self.handle_request()
            except Exception as exc:
                env.errors.append(exc)
                self.respond({}, 500)

        do_POST = do_GET

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    worker.start()

    def send(adapter, request, **kwargs):
        original = request.url
        u = urlsplit(original)
        assert u.scheme == "https"
        if u.hostname in env.routes or u.hostname in (
            "work.weixin.qq.com",
            "qyapi.weixin.qq.com",
            "www.pushplus.plus",
        ):
            assert not kwargs.get("proxies")
        request.headers["X-Test-Host"] = u.hostname
        request.url = f"http://127.0.0.1:{httpd.server_port}" + u.path + ("?" + u.query if u.query else "")
        try:
            response = ORIGINAL_SEND(adapter, request, **kwargs)
            response.url = original
            return response
        finally:
            request.url = original

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    yield env
    httpd.shutdown()
    httpd.server_close()
    worker.join(timeout=1)
    assert not env.errors


def guard(rig, sources=("https://first.test", "https://second.test", "https://third.test")):
    config = Config(
        enabled=True,
        agent_ids=("1000007",),
        cc_global=False,
        cc_host="https://cloud.test/cookiecloud",
        cc_key="myid",
        cc_password="secret",
        corp_id="ww-test",
        browser_check=False,
        timeout=3,
        ip_sources=sources,
    )
    cloud = CookieCloud.from_config(config, None)
    notify = Notifications(
        config,
        rig.store,
        PushPlus("dummy", clock=rig.clock),
        lambda *args: rig.logs.site.append(args),
        lambda *args: None,
    )
    g = Guard(config, rig.store, cloud, notify, clock=rig.clock, monotonic=rig.clock)
    g.start(threaded=False)
    rig.drain(g)
    return g


def test_split_routing_upgrade_replaces_only_owned_vpn_ip(rig, local_peers, monkeypatch):
    env = local_peers
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    env.routes = {urlsplit(url).hostname: (b"8.8.8.8",) for url in LEGACY_IP_SOURCES}
    env.routes.update(
        {"ipv4.ddnspod.com": (b"4.4.4.4",), "v4.ipip.net": (b"4.4.4.4",), "ip.3322.net": (b"4.4.4.4\n",)}
    )
    old = guard(rig, LEGACY_IP_SOURCES)
    assert env.writes == [["1.1.1.1", "9.9.9.9", "8.8.8.8"]]
    old.stop()
    env.calls.clear()
    config = Config.load(migrate_ip_sources({"ip_sources": list(LEGACY_IP_SOURCES)}))
    g = guard(rig, config.ip_sources)
    assert [host for host, *_ in env.calls if host in env.routes] == ["ipv4.ddnspod.com", "v4.ipip.net"]
    assert env.writes[-1] == ["1.1.1.1", "9.9.9.9", "4.4.4.4"]
    assert g.status()["apps"]["1000007"]["owned"] == "4.4.4.4"
    env.routes["ipv4.ddnspod.com"] = (b"8.8.8.8",)
    env.routes["v4.ipip.net"] = (b"error", 503)
    env.calls.clear()
    g.submit("ip")
    rig.drain(g)
    assert [host for host, *_ in env.calls if host in env.routes] == [
        urlsplit(u).hostname for u in IP_SOURCES
    ]
    assert "不一致" in g.last_action["message"] and not g.last_action["success"]
    assert g.status()["ip"] == "4.4.4.4" and len(env.writes) == 2
    g.stop()


def test_read_only_draft_probe_with_plugin_disabled(local_peers, tmp_path):
    env = local_peers
    env.routes = {
        "ipv4.ddnspod.com": (b"4.4.4.4",),
        "v4.ipip.net": (b"4.4.4.4",),
        "ip.3322.net": (b"8.8.8.8\n",),
    }
    plugin = WeComIPGuard()
    plugin.root = tmp_path
    plugin.init_plugin({"enabled": False, "ip_sources": ["https://saved.test"]})
    state = plugin._guard.store.snapshot()
    response = Response()
    report = plugin.test_ip({"ip_sources": list(IP_SOURCES), "timeout": 2}, response)
    assert report["success"] and report["ip"] == "4.4.4.4"
    assert [row["ip"] for row in report["results"]] == ["4.4.4.4", "4.4.4.4", "8.8.8.8"]
    assert sorted(env.calls) == sorted((host, "GET", "/") for host in env.routes)
    assert not env.push and not env.writes and not plugin.saved_configs
    assert plugin._guard.store.snapshot() == state and not plugin._guard.scheduler.jobs
    assert plugin._guard.config.ip_sources == ("https://saved.test",)
    assert not plugin.inbox and "no-store" in response.headers["Cache-Control"]
    plugin.close()


def test_http_cloud_cookie_rotation_ip_migration_and_restart(rig, local_peers):
    env = local_peers
    g = guard(rig)
    assert g.login.valid and not g.status()["pending"]
    assert rig.store.get("corp_id") == "ww-test"
    assert env.writes == [["1.1.1.1", "9.9.9.9", "8.8.8.8"]]
    assert all("topic" not in row and row["channel"] == "wechat" for row in env.push)
    assert "8.8.8.8" not in str(env.push)
    assert any(
        x["name"] == "wwrtx.keep"
        and x["httpOnly"]
        and x["path"] == "/wework_admin"
        and x["sameSite"] == "Lax"
        for x in rig.store.read_session()
    )
    g.stop()
    env.ip = "4.4.4.4"
    env.cc_enabled = False
    g = guard(rig)
    assert g.login.valid and not env.logins
    assert env.writes[-1] == ["1.1.1.1", "9.9.9.9", "4.4.4.4"]
    assert len(env.writes) == 2
    g.stop()


def test_http_manual_sync_compares_live_list_and_only_posts_for_missing_ip(rig, local_peers, caplog):
    env = local_peers
    env.raw.append(env.ip)
    g = guard(rig)
    assert not env.writes and not g.status()["apps"]["1000007"]["owned"]
    env.calls.clear()
    env.push.clear()
    caplog.set_level("INFO", logger="wecomipguard")

    def sync():
        assert g.submit("ip")
        assert "排队" in g.status()["ip_progress"]
        rig.drain(g)
        assert not g.status()["ip_progress"]
        assert g.last_action["success"]
        assert g.status()["ip_result"]["message"] == g.last_action["message"]
        return g.status()["ip_result"]["message"]

    assert "无需更新" in sync()
    assert [host for host, *_ in env.calls if host.endswith(".test")] == ["first.test", "second.test"]
    assert any(path == "/apps/getCorpAppV2" for _, _, path in env.calls)
    assert not env.writes and not env.push
    assert "应用 1000007 · 可信 IP 已一致，无需更新" in caplog.text
    # The local IP is unchanged but someone removed the address in WeCom.
    env.raw.remove(env.ip)
    assert "已更新 1 个" in sync()
    assert env.writes == [["1.1.1.1", "9.9.9.9", "8.8.8.8"]]
    assert "已更新并回读确认" in caplog.text
    assert "无需更新" in sync() and len(env.writes) == 1
    env.ip = "4.4.4.4"
    assert "已更新 1 个" in sync()
    assert env.writes[-1] == ["1.1.1.1", "9.9.9.9", "4.4.4.4"]
    assert sum(path == "/apps/saveIpConfig" for _, _, path in env.calls) == 2
    assert "4.***.***.4" in caplog.text
    for raw in ("8.8.8.8", "4.4.4.4", "secret", "wwrtx.sid", "myid", "test-only", "dummy"):
        assert raw not in caplog.text and raw not in str(g.status()["history"])
    g.stop()


def test_http_scan_sms_and_pending_resume(rig, local_peers):
    env = local_peers
    env.cc_enabled = False
    g = guard(rig)
    assert g.login.state == LoginState.WAIT_SCAN and env.logins == 1
    assert any(row["template"] == "html" and "round-id" in row["content"] for row in env.push)
    assert g.status()["pending"] == ["1000007"]
    env.qr_stage = "QRCODE_SCAN_ING"
    rig.drain(g, 2)
    assert g.login.state == LoginState.WAIT_CONFIRM
    env.qr_stage = "QRCODE_SCAN_SUCC"
    rig.drain(g, 2)
    assert g.login.state == LoginState.WAIT_VERIFY
    env.ip = "4.4.4.4"
    nonce = g.status()["login"]["verification"]["nonce"]
    g.submit("verify", nonce=nonce, code="012345")
    rig.drain(g)
    assert g.login.valid and env.signed_in and not g.status()["pending"]
    assert env.writes == [["1.1.1.1", "9.9.9.9", "4.4.4.4"]]
    assert not any(
        key in json.dumps(g.status()) + rig.store.path.read_text()
        for key in ["012345", "one-use", "transaction", "wwrtx.sid", "round-id", nonce]
    )
    g.stop()


@pytest.fixture
def application_plugin(rig, tmp_path, local_peers, monkeypatch):
    """Exercise the plugin entry point, MP channel selection and real HTTP clients together."""
    config = {
        "WECHAT_ADMINS": " owner, tester ",
        "WECHAT_APP_ID": "1000007",
        "WECHAT_CORPID": "ww-test",
        "WECHAT_APP_SECRET": "app-test-only",
    }
    channels = [
        SimpleNamespace(name="未指定渠道", enabled=True, type="wechat", config={}),
        SimpleNamespace(name="单测应用", enabled=False, type="wechat", config={}),
        SimpleNamespace(name="单测应用", enabled=True, type="other", config={}),
        SimpleNamespace(name="单测应用", enabled=True, type="wechat", config=config),
    ]
    service = SimpleNamespace(get_notification_configs=lambda: channels)
    monkeypatch.setitem(sys.modules, SERVICE_MODULE, SimpleNamespace(ServiceConfigHelper=service))
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    monkeypatch.setattr(Guard, "start", lambda self: None)
    plugin = WeComIPGuard()
    plugin.root = tmp_path
    plugin.init_plugin(
        {
            "enabled": True,
            "wechat_source": "单测应用",
            "admins": ["tester"],
            "agent_ids": ["1000007"],
            "cc_enabled": False,
            "browser_check": False,
            "push_reuse": False,
            "push_token": "local-push-only",
            "site_notify": False,
            "ip_sources": ["https://first.test", "https://second.test"],
        }
    )
    assert plugin.get_state()
    g = plugin._guard
    g.clock = g.monotonic = g.login.clock = g.store.clock = g.gate.clock = rig.clock
    g.scheduler.clock = g.scheduler.wall = g.notify.push.clock = rig.clock
    g.notify.wechat.clock = g.notify.wechat.monotonic = rig.clock
    commands = {item["cmd"]: item["data"] for item in plugin.get_command()}

    def send(cmd, **overrides):
        data = dict(commands[cmd], channel=MessageChannel.Wechat, source="单测应用", user="tester")
        data.update(overrides)
        plugin.command_action(SimpleNamespace(event_data=data))
        rig.drain(g)

    yield SimpleNamespace(send=send, plugin=plugin, guard=g, config=config, channels=channels)
    plugin.close()


def test_application_status_qr_refresh_and_mp_event_contract(application_plugin, local_peers, caplog):
    host, env = application_plugin, local_peers
    caplog.set_level("INFO", logger="wecomipguard")
    host.send("/wxstatus", source=None)
    host.send("/wxstatus", user="stranger")
    host.send("/wxcode", arg_str="999999", user="stranger")
    assert not env.calls and "来源不匹配" in caplog.text and "管理员 UserID" in caplog.text
    host.send("/wxstatus")
    host.send("/wxstatus")
    assert len(env.application) == 1 and "忽略重复回调" in caplog.text
    assert (
        "/wxstatus" in env.application[0]["text"]["content"]
        and "待同步 1 个" in env.application[0]["text"]["content"]
    )
    assert "收到 /wxstatus" in caplog.text and "/wxstatus 执行结果" in caplog.text
    assert "/wxstatus · 企微应用已接受文字" in caplog.text
    host.send("/wxlogin")
    host.send("/wxlogin", message_id="different")
    assert env.logins == 1 and env.uploads == 2
    host.send("/wxqr")
    assert env.logins == 2 and env.uploads == 3 and env.tokens == 1
    assert [item["msgtype"] for item in env.application] == [
        "text",
        "text",
        "image",
        "text",
        "image",
        "text",
        "image",
    ]
    assert not env.push and not host.plugin.messages and not host.plugin.inbox
    assert host.guard.status()["health"]["wechat"] == "正常"
    logs = caplog.text + host.guard.store.path.read_text()
    for hidden in (
        "999999",
        "local-token-",
        "app-test-only",
        "local-media-only",
        "local-push-only",
        "round-id",
        "qrctx",
        "qrcode_key",
        "https://",
    ):
        assert hidden not in logs


@pytest.mark.parametrize(
    "login,code,arg",
    [("/wxlogin", "/wxcode", "012345")]
    + ([("/登录", "/验证码", "012345"), ("/wxlogin", "/验证码", "+ 012345")] if TARGET == "v3" else []),
)
def test_application_wxcode_submits_to_same_scan_and_resumes_sync(
    application_plugin, local_peers, rig, caplog, login, code, arg
):
    host, env = application_plugin, local_peers
    caplog.set_level("INFO", logger="wecomipguard")
    host.send(login)
    host.send("/wxlogin")
    assert env.logins == env.uploads == 1
    env.qr_stage = "QRCODE_SCAN_SUCC"
    rig.drain(host.guard, 2)
    assert "/wxcode" in env.application[-1]["text"]["content"]
    nonce = host.guard.login.verification.nonce
    host.send("/wxcode")
    assert "等待短信验证" in env.application[-1]["text"]["content"]
    host.send(code, arg_str=arg, message_id="verification")
    host.send("/wxcode", arg_str="012345", message_id="verification")
    assert host.guard.login.valid and env.signed_in and len(env.writes) == 1
    assert sum(path == "/mobile_confirm/confirm_captcha" for _, _, path in env.calls) == 1
    assert "验证成功" in env.application[-1]["text"]["content"]
    assert not host.guard.status()["pending"]
    for hidden in ("012345", nonce, "transaction"):
        assert hidden not in (
            caplog.text
            + str(env.application)
            + str(env.push)
            + str(host.plugin.inbox)
            + str(host.guard.status())
            + host.guard.store.path.read_text()
        )


@pytest.mark.parametrize(
    ("stage", "cmd"),
    [("gettoken", "/wxstatus"), ("text", "/wxip"), ("upload", "/wxlogin"), ("image", "/wxqr")],
)
def test_both_unavailable_pushplus_qr_and_command_result(
    application_plugin, local_peers, stage, cmd, caplog
):
    host, env = application_plugin, local_peers
    caplog.set_level("INFO", logger="wecomipguard")
    env.receipts[stage] = [{"errcode": 60020, "errmsg": "test-only-private-address 8.8.8.8"}]
    host.send(cmd)
    assert not env.writes and env.logins == 1 and host.guard.login.state == LoginState.WAIT_SCAN
    (msg,) = env.push
    assert msg["title"] == "可信 IP 失效 · 更新可信 IP 失败"
    assert msg["template"] == "html" and "topic" not in msg
    for field in (cmd, "扫码登录", "60020", "登录管理", "第 1 批", "round-id", "<img"):
        assert field in msg["content"]
    assert msg["content"].count("登录管理") == 1
    assert int(msg["timestamp"]) == host.guard.login.deadline * 1000
    assert "PushPlus 已接受备用通知" in caplog.text and "企微应用已接受" not in caplog.text
    assert "60020" in host.guard.status()["health"]["wechat"]
    for hidden in (
        "8.8.8.8",
        "test-only-private-address",
        "app-test-only",
        "local-token-",
        "local-media-only",
    ):
        assert hidden not in caplog.text + str(env.push) + str(host.guard.status()["history"])
    assert "round-id" not in caplog.text + host.guard.store.path.read_text()


def test_automatic_expiry_and_both_down_recovery(application_plugin, local_peers, rig):
    host, env = application_plugin, local_peers
    g = host.guard
    g.store.save_session(rig.cookie("bad"), "")
    env.receipts["text"] = [{"errcode": 60020}] * 3
    g.login.check()
    assert env.logins == 1 and len(env.push) == 1 and env.push[0]["template"] == "html"
    assert "更新可信 IP 失败" in env.push[0]["title"]
    env.qr_stage = "QRCODE_SCAN_SUCC"
    rig.drain(g, 2)
    assert g.login.state == LoginState.WAIT_VERIFY and "短信验证" in env.push[-1]["content"]
    assert env.push[-1]["template"] == "txt"
    g.submit("verify", nonce=g.login.public()["verification"]["nonce"], code="012345")
    rig.drain(g)
    assert g.login.valid and not g.status()["pending"] and len(env.writes) == 1
    assert g.scheduler.queued("wechat_recheck")
    rig.drain(g, 59)
    assert len(env.application) == 3
    rig.drain(g, 1)
    assert "已恢复" in env.application[-1]["text"]["content"]
    assert g.status()["health"]["wechat"] == "正常"
    rig.drain(g, 3600)
    assert len(env.application) == 4 and not g.scheduler.queued("wechat_recheck")


def test_channel_errors_and_incomplete_receipts_never_claim_success(application_plugin, local_peers):
    host, env = application_plugin, local_peers
    env.receipts["text"] = [{"errcode": 0, "invaliduser": "tester"}, {"errmsg": "no code"}]
    host.send("/wxstatus")
    host.send("/wxhelp")
    host.channels.append(host.channels[-1])
    host.send("/wxcode")
    assert len(env.application) == 2
    assert len(env.push) == 3 and not env.logins and not env.writes
    assert "无效" in env.push[0]["content"] and "回执" in env.push[1]["content"]
    assert "渠道名称" in env.push[2]["content"]
    assert all("可信 IP 失效" not in str(msg) for msg in env.push)


def test_token_rejected_bounded_refresh_and_reuse(application_plugin, local_peers, rig):
    host, env = application_plugin, local_peers
    env.receipts["text"] = [{"errcode": 42001}, {"errcode": 0}, {"errcode": 40014}, {"errcode": 40014}]
    host.send("/wxstatus")
    assert env.tokens == 2 and not env.push
    host.send("/wxhelp")
    assert env.tokens == 3 and len(env.push) == 1 and len(env.application) == 4
    host.send("/wxcode")
    assert env.tokens == 4 and len(env.application) == 5
    rig.clock.advance(7200)
    host.send("/wxstatus")
    assert env.tokens == 5 and len(env.application) == 6


def test_all_delivery_channels_fail_mp_inbox_and_history(application_plugin, local_peers, caplog):
    host, env = application_plugin, local_peers
    env.receipts["text"] = [{"errcode": 60020}]
    env.push_status = 500
    host.send("/wxcheck")
    (notice,) = host.plugin.inbox
    assert "可信 IP 失效" in notice["title"] and "扫码登录" in notice["message"]
    assert "/wxcheck" in notice["message"] and "登录管理" in notice["message"]
    assert "round-id" not in str(notice)
    assert "备用推送未成功" in host.guard.status()["history"][-1]["message"]
    assert "PushPlus 未接受" in caplog.text


@pytest.mark.parametrize("selected", ["1000007", "5629500000000001"])
def test_application_ip_command_check_live_list_recovery(application_plugin, local_peers, rig, selected):
    from dataclasses import replace

    host, env = application_plugin, local_peers
    g = host.guard
    g.config = replace(g.config, agent_ids=(selected,))
    g.store.save_session(rig.cookie("test-only"), "")
    g.login.check(startup=True)
    env.receipts["text"] = [{"errcode": 60020}]
    host.send("/wxip")
    assert len(env.writes) == 1 and g.scheduler.queued("wechat_recheck")
    assert "已更新 1 个" in env.push[0]["content"] and not env.logins
    rig.drain(g, 60)
    assert len(env.application) == 2 and "发送已恢复" in env.application[-1]["text"]["content"]
    host.send("/wxip")
    assert len(env.writes) == 1 and "无需更新" in env.application[-1]["text"]["content"]


def test_invalid_image_receipt_falls_back_to_pushplus_once(application_plugin, local_peers):
    host, env = application_plugin, local_peers
    env.receipts["upload"] = [{"errcode": 0, "type": "image"}]
    host.send("/wxlogin")
    assert len(env.application) == 1 and env.uploads == 1
    assert "未确认二维码图片上传" in env.push[0]["content"] and env.push[0]["template"] == "html"
    assert "可信 IP 失效" not in env.push[0]["title"]


def test_managed_ids_for_two_open_apps_reconcile_and_retry(application_plugin, local_peers, rig, caplog):
    from dataclasses import replace

    host, env = application_plugin, local_peers
    g = host.guard
    env.open_apps = {env.app: 1000007, "5629500000000009": 1000009}
    env.raw.append(env.ip)
    g.config = replace(g.config, agent_ids=("1000007", "1000009"))
    g.store.save_session(rig.cookie("test-only"), "")
    g.login.check(startup=True)
    caplog.set_level("INFO", logger="wecomipguard")
    for action in ("preview", "ip"):
        g.submit(action)
        rig.drain(g)
        assert g.last_action["success"]
    assert "2/2 个应用可信 IP 已一致" in g.last_action["message"]
    assert env.detail_reads == [("/apps/getOpenApiApp", app) for app in env.open_apps] * 2
    assert not env.writes and not g.status()["pending"]
    assert "AgentID 1000007，管理 ID " + env.app in caplog.text
    assert "8.8.8.8" not in caplog.text
    env.raw.remove(env.ip)
    env.detail_reads.clear()
    g.submit("retry", app_id="1000007")
    rig.drain(g)
    assert env.detail_reads == [("/apps/getOpenApiApp", env.app)] * 3
    assert env.writes == [["1.1.1.1", "9.9.9.9", "8.8.8.8"]]
    assert "已更新 1 个" in g.last_action["message"]
    host.send("/wxip")
    assert "无需更新" in env.application[-1]["text"]["content"] and len(env.writes) == 1


def test_refused_read_cannot_be_inferred_from_cache(application_plugin, local_peers, rig, caplog):
    host, env = application_plugin, local_peers
    g = host.guard
    env.open_apps = {env.app: 1000007}
    env.raw.append(env.ip)
    g.store.save_session(rig.cookie("test-only"), "")
    g.login.check(startup=True)
    g.submit("ip")
    rig.drain(g)
    assert "无需更新" in g.last_action["message"]
    env.detail_errors = {"/apps/getOpenApiApp": -100, "/apps/getCorpAppV2": 103}
    env.detail_reads.clear()
    host.send("/wxip")
    assert not env.writes and g.status()["pending"] == ["1000007"]
    assert env.detail_reads == [(path, env.app) for path in env.detail_errors]
    message = g.status()["apps"]["1000007"]["error"]
    for field in ("读取白名单失败，未提交", "getCorpAppV2", "errCode=103", "getOpenApiApp", "errCode=-100"):
        assert field in message and field in caplog.text
    assert "private-response" not in caplog.text + g.store.path.read_text()
    assert not g.last_action["success"] and "失败 1 个" in g.last_action["message"]
    assert "读取白名单失败" in env.application[-1]["text"]["content"]
    del env.detail_errors["/apps/getCorpAppV2"]
    g.submit("ip")
    rig.drain(g)
    assert not g.status()["pending"] and "无需更新" in g.last_action["message"]
    assert not env.writes


def test_legacy_detail_rejection_tries_read_only_open_api_then_pins_for_verification(rig, local_peers):
    env = local_peers
    env.detail_errors = {"/apps/getCorpAppV2": -100}
    g = guard(rig)
    assert env.detail_reads == [("/apps/getCorpAppV2", env.app)] + [("/apps/getOpenApiApp", env.app)] * 4
    assert len(env.writes) == 1 and not g.status()["pending"]
    g.stop()


def test_write_rejection_keeps_pending_and_reports_phase(rig, local_peers, caplog):
    env = local_peers
    env.save_error = -321
    g = guard(rig)
    assert g.status()["pending"] == ["1000007"] and not env.writes
    assert sum(path == "/apps/saveIpConfig" for _, _, path in env.calls) == 1
    error = g.status()["apps"]["1000007"]["error"]
    assert "提交白名单未确认" in error and "saveIpConfig" in error and "errCode=-321" in error
    assert "private-response" not in caplog.text + g.store.path.read_text()
    g.stop()


def test_mp_channel_choice_uses_saved_name_and_rejects_other_known_sources(
    application_plugin, local_peers, caplog
):
    host, env = application_plugin, local_peers
    host.channels.append(
        SimpleNamespace(name="机器人", type="wechat", enabled=True, config={"WECHAT_MODE": "bot"})
    )
    form = host.plugin.get_form()[1]
    assert form["_wechat_sources"] == ["未指定渠道", "单测应用"]
    assert "app-test-only" not in str(form)
    host.send("/wxstatus", source="未指定渠道")
    assert not env.calls and "选择 MP 渠道「未指定渠道」" in caplog.text
    assert "来源不匹配" in host.guard.status()["wechat_issue"]
    host.send("/wxstatus", source="private-unverified-data")
    assert not env.calls and "private-unverified-data" not in caplog.text
    host.send("/wxstatus", source=" 单测应用 ")
    assert len(env.application) == 1 and not host.guard.status()["wechat_issue"]
    host.channels.append(host.channels[0])
    assert host.plugin.get_form()[1]["_wechat_sources"] == ["单测应用"]
