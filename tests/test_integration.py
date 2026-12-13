"""Local loopback HTTP integration for the real requests clients and all response parsers."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from fastapi import Response
from test_cookiecloud import encrypted_document
from wecomipguard import WeComIPGuard
from wecomipguard.cookiecloud import CookieCloud
from wecomipguard.guard import Guard
from wecomipguard.models import IP_SOURCES, LEGACY_IP_SOURCES, Config, LoginState, migrate_ip_sources
from wecomipguard.pushplus import Notifications, PushPlus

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
        writes=[],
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
                if host == "www.pushplus.plus":
                    assert path == "/send"
                    env.push.append(json.loads(body))
                    return self.respond({"code": 200})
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
                            "openapi_app": [entry],
                            "corp_name": "测试企业",
                            "testUser": False,
                        }
                    },
                    headers={
                        "Set-Cookie": "wwrtx.keep=rotated; Path=/wework_admin; Secure; HttpOnly; SameSite=Lax"
                    },
                )
            if path == "/apps/getCorpAppV2":
                assert query["app_id"] == [env.app]
                assert "wwrtx.keep=rotated" in cookies
                return self.respond(
                    {"data": {"app": {**entry, "agent_id": 1000007, "white_ip_list": {"ip": env.raw}}}}
                )
            if path == "/apps/saveIpConfig":
                params = parse_qs(body.decode())
                assert params["app_id"] == [env.app] and self.command == "POST"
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
        if u.hostname in env.routes:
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
