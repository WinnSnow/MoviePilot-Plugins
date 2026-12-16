import asyncio
import json
from pathlib import Path
from threading import Event, Thread
from threading import enumerate as threads
from types import SimpleNamespace

import pytest
from app.plugins.wecomipguard import WeComIPGuard
from app.plugins.wecomipguard.guard import Guard
from app.plugins.wecomipguard.models import IP_SOURCES, LEGACY_IP_SOURCES, Config, ConfigError, NetworkError
from app.plugins.wecomipguard.scheduler import Scheduler
from app.plugins.wecomipguard.storage import Store
from conftest import TARGET
from conftest import admin as get_current_active_superuser
from fastapi import FastAPI, Response
from httpx import ASGITransport, AsyncClient


def test_default_model_and_market():
    plugin = WeComIPGuard()
    manifest = Path(__file__).parents[1] / f"package.{TARGET}.json"
    entry = json.loads(manifest.read_text())[type(plugin).__name__]
    assert entry["version"] == plugin.plugin_version == {"v2": "1.0.6", "v3": "2.0.2"}[TARGET]
    assert entry["name"] == plugin.plugin_name
    assert plugin.get_render_mode() == ("vue", "dist/assets")
    assert plugin.get_page() is None and plugin.get_service() == []
    assert len(plugin.get_command()) == {"v2": 10, "v3": 20}[TARGET]
    assert Config.load(plugin.get_form()[1]) == Config()
    assert plugin.get_form()[1]["ip_sources"] == list(IP_SOURCES)
    assert not plugin.get_state()


@pytest.mark.parametrize("legacy", [list(LEGACY_IP_SOURCES), "\n".join(LEGACY_IP_SOURCES)])
def test_upgrade_migrates_only_the_original_defaults_once(tmp_path, legacy):
    plugin = WeComIPGuard()
    plugin.root = tmp_path
    original = {"ip_sources": legacy, "timeout": 12, "untouched": {"test": 1}}
    plugin.init_plugin(original)
    assert plugin._guard.config.ip_sources == IP_SOURCES
    assert original["ip_sources"] == legacy
    (saved,) = plugin.saved_configs
    assert saved == {**original, "ip_sources": list(IP_SOURCES), "ip_sources_version": 2}
    assert {**plugin.get_form()[1], **saved}["ip_sources"] == list(IP_SOURCES)
    plugin.init_plugin(saved)
    assert len(plugin.saved_configs) == 1
    plugin.close()


@pytest.mark.parametrize(
    "config",
    [
        {},
        {"ip_sources": ["https://custom.test/check"]},
        {"ip_sources": [*LEGACY_IP_SOURCES[:2], "https://another.test"]},
        {"ip_sources": list(reversed(LEGACY_IP_SOURCES))},
        {"ip_sources_version": 2, "ip_sources": list(LEGACY_IP_SOURCES)},
    ],
)
def test_upgrade_preserves_custom_or_deliberately_selected_sources(tmp_path, config):
    plugin = WeComIPGuard()
    plugin.root = tmp_path
    plugin.init_plugin(config)
    assert plugin._guard.config.ip_sources == tuple(config.get("ip_sources", IP_SOURCES))
    assert not plugin.saved_configs
    plugin.close()


@pytest.mark.parametrize("raises", [True, False])
def test_migration_write_failure_keeps_new_runtime_and_form_defaults(tmp_path, monkeypatch, raises):
    plugin = WeComIPGuard()
    plugin.root = tmp_path

    def fail(config):
        if raises:
            raise OSError("database error")
        return False

    monkeypatch.setattr(plugin, "update_config", fail)
    plugin.init_plugin({"ip_sources": list(LEGACY_IP_SOURCES)})
    assert plugin._guard.config.ip_sources == IP_SOURCES
    assert plugin.get_form()[1]["_ip_pending"]
    assert "重新保存" in plugin.inbox[-1]["message"]
    plugin.init_plugin({"ip_sources": list(IP_SOURCES)})
    assert not plugin.get_form()[1]["_ip_pending"]
    plugin.close()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"ip_sources": []},
        {"ip_sources": ["http://plain.test"]},
        {"ip_sources": ["https://user:pass@test.invalid/"]},
        {"ip_sources": [f"https://test{i}.invalid" for i in range(9)]},
        {"ip_sources": list(IP_SOURCES), "timeout": 100},
    ],
)
def test_test_ip_checks_inputs_before_request(payload):
    plugin = WeComIPGuard()
    response = Response()
    result = plugin.test_ip(payload, response)
    assert not result["success"] and "results" not in result
    assert "no-store" in response.headers["Cache-Control"]


def test_only_one_diagnostic_batch():
    plugin = WeComIPGuard()
    with plugin._probe_lock:
        result = plugin.test_ip({"ip_sources": list(IP_SOURCES)}, Response())
        assert not result["success"] and "正在检测" in result["message"]


def test_disabled_does_not_start_and_invalid_config(tmp_path):
    p = WeComIPGuard()
    p.root = tmp_path
    p.init_plugin({"enabled": False})
    assert not p.get_state()
    assert not p.action({"action": "ip"})["success"]
    assert not p._guard.scheduler.thread
    p.init_plugin({"enabled": True, "timeout": -1})
    assert not p.get_state() and "timeout" in p.inbox[-1]["message"]
    p.close()


def test_only_one_worker_reloads_release_resources(tmp_path, monkeypatch):
    p = WeComIPGuard()
    p.root = tmp_path
    other = WeComIPGuard()
    other.root = tmp_path
    monkeypatch.setattr(Guard, "_startup", lambda self: None)
    for seconds in range(5, 18):
        p.init_plugin({"enabled": True, "timeout": seconds})
        assert p.get_state()
        assert len([thread for thread in threads() if thread.name == "WeComIPGuard"]) == 1
    other.init_plugin({"enabled": True})
    assert not other.get_state()
    p.init_plugin({"enabled": False})
    assert not [thread for thread in threads() if thread.name == "WeComIPGuard"]
    other.init_plugin({"enabled": True})
    assert other.get_state()
    other.close()
    p.close()
    assert not [thread for thread in threads() if thread.name == "WeComIPGuard"]


def test_routes_require_active_superuser_and_post_only_verify(rig):
    plugin = WeComIPGuard()
    g = rig.build(push_token="private-token", cc_password="private-pass")
    plugin._guard = g
    app = FastAPI()
    for entry in plugin.get_api():
        assert entry.pop("auth") == "bear"
        assert "allow_anonymous" not in entry
        app.add_api_route(**entry)

    async def exercise_routes():
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            for admin, active in ((False, True), (True, False)):

                def unauthorized(active=active, admin=admin):
                    return SimpleNamespace(is_active=active, is_superuser=admin)

                app.dependency_overrides[get_current_active_superuser] = unauthorized
                assert (await client.get("/status")).status_code == 403
                assert (await client.post("/action", json={"action": "login"})).status_code == 403
                assert (await client.post("/verify", json={"code": "000000"})).status_code == 403
                assert (
                    await client.post("/test_ip", json={"ip_sources": list(IP_SOURCES)})
                ).status_code == 403
            app.dependency_overrides.clear()
            assert (await client.get("/verify")).status_code == 405
            assert (await client.get("/test_ip")).status_code == 405
            probe = await client.post("/test_ip", json={"ip_sources": []})
            assert probe.status_code == 200 and not probe.json()["success"]
            assert "no-store" in probe.headers["Cache-Control"]
            assert not (await client.post("/action", json={"action": "verify"})).json()["success"]
            assert (await client.post("/action", json={"action": "login"})).json()["success"]
            rig.drain(g)
            rig.peer.polls = ["verify"]
            rig.drain(g, 2)
            response = await client.get("/status")
            assert "no-store" in response.headers["Cache-Control"]
            nonce = response.json()["login"]["verification"]["nonce"]
            assert (await client.post("/verify", json={"code": "012345", "nonce": nonce})).json()["success"]
            rig.drain(g)
            data = await client.get("/status")
            assert data.json()["login"]["valid"]
            assert all(
                value not in data.text
                for value in ("private-token", "private-pass", "012345", nonce, "wwrtx.sid")
            )

    asyncio.run(exercise_routes())
    plugin.stop_service()


def test_24h_virtual_periods_and_overlap(rig):
    rig.local()
    rig.cloud.data = rig.cookie("fresh")
    g = rig.build()
    g.start(threaded=False)
    g.start(threaded=False)
    rig.drain(g)
    for _ in range(24 * 60):
        rig.drain(g, 60)
        assert g.scheduler.status()["jobs"] == 1
    assert len(rig.peer.posts) == 2
    assert rig.peer.ip_checks == 289
    expected_cloud = 0 if TARGET == "v2" else 49
    assert rig.cloud.count == expected_cloud
    assert len(rig.peer.sessions) == 145 + expected_cloud
    assert len(rig.peer.closed) == len(rig.peer.sessions) - 1
    assert len(rig.logs.push) == 2
    g.stop()
    assert not g.scheduler.jobs
    assert len(rig.peer.closed) == len(rig.peer.sessions)


def test_retry_delays_cap_and_recovery(rig):
    rig.local()
    rig.peer.ip = NetworkError("offline")
    g = rig.build()
    g.submit("ip")
    rig.drain(g)
    for seconds in (30, 60, 120):
        assert g.scheduler.status()["next_at"] == rig.clock() + seconds
        rig.drain(g, seconds)
    assert not g.scheduler.jobs and rig.peer.ip_checks == 4
    assert len(rig.logs.push) == 1
    rig.peer.ip = "8.8.8.8"
    g.submit("ip")
    rig.drain(g)
    assert "task:ip" not in rig.store.get("incidents")


def test_concurrent_manual_work_coalesces_and_stop_waits():
    entered, release = Event(), Event()

    def work():
        entered.set()
        release.wait(3)

    scheduler = Scheduler(lambda *args: pytest.fail("worker error"))
    scheduler.schedule("ip", work)
    scheduler.start()
    assert entered.wait(2)
    assert not scheduler.schedule("ip", work)
    assert scheduler.schedule("extra", lambda: pytest.fail("discard on stop"))
    done = Thread(target=scheduler.stop)
    done.start()
    assert scheduler.stopping.wait(1)
    release.set()
    done.join(timeout=2)
    assert not done.is_alive() and not scheduler.thread.is_alive()
    assert not scheduler.jobs
    assert not scheduler.schedule("new", work)


def test_store_limit_and_corruption(tmp_path):
    store = Store(tmp_path, limit=10)
    for i in range(25):
        store.record("test", str(i))
    assert len(store.snapshot()["history"]) == 10
    store.save_session([{"data": "test-only"}], "")
    store.session.write_bytes(b"corrupt")
    assert not store.read_session()
    store.path.write_bytes(b"invalid")
    with pytest.raises(ConfigError):
        Store(tmp_path)


def test_ip_summary_persists_after_restart_and_host_log_failure(tmp_path, monkeypatch):
    from app.plugins.wecomipguard import storage

    def broken(message):
        raise OSError("host log offline")

    monkeypatch.setattr(storage.logger, "info", broken)
    store = Store(tmp_path)
    store.record("手动同步 IP", "无需更新\n应用 1000001 · 无需更新", ip_result=True)
    store.record("登录", "登录正常")
    saved = Store(tmp_path).snapshot()
    assert saved["ip_result"]["message"] == "无需更新" and len(saved["history"]) == 2


@pytest.mark.parametrize(
    "raw",
    [
        {"ip_sources": ["http://invalid"]},
        {"ip_sources": []},
        {"agent_ids": ["undefined"]},
        {"admins": ["@all", "group|x"]},
        {"cc_global": False, "cc_host": "not-a-url"},
        {"retries": 100},
        {"retry_delays": []},
        {"enabled": "false"},
    ],
)
def test_reject_bad_config(raw):
    with pytest.raises(ConfigError):
        Config.load(raw)


def test_reserved_group_is_not_a_personal_recipient():
    with pytest.raises(ConfigError):
        Config.load({"admins": ["@all"]})
