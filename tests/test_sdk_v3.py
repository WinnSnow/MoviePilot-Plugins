"""V3-only host contracts. Run with WXG_TARGET=v3 in an independent interpreter."""

import gc
import importlib.util
import json
import os
import subprocess
import sys
import tomllib
from types import SimpleNamespace
from weakref import ref

import pytest
from app.plugins.wecomipguard import WeComIPGuard, ip_manager
from app.plugins.wecomipguard.api_models import DiagnosticResult, StatusResult
from app.plugins.wecomipguard.browser import open_page
from app.plugins.wecomipguard.commands import COMMANDS, CommandGate
from app.plugins.wecomipguard.delivery import DeliveryError, channel_config, channel_names
from app.plugins.wecomipguard.models import IP_SOURCES, Cancelled, Config, ConfigError, NetworkError
from app.sdk import browser
from conftest import PLUGINS, SERVICE_MODULE, Host
from fastapi import Response
from test_commands import event

ROOT = PLUGINS.parent
PLUGIN = PLUGINS / "wecomipguard"


def test_native_marketplace_package():
    previous = json.loads((ROOT / "package.v2.json").read_text())["WeComIPGuard"]
    current = json.loads((ROOT / "package.v3.json").read_text())["WeComIPGuard"]
    assert previous["v3"] is False
    assert previous["system_version"] == ">=2.12.0,<3"
    assert current["system_version"] == ">=3.0.0,<4"
    assert current["release"] is True
    assert next(iter(current["history"])) == "v" + current["version"]
    assert current["version"] == WeComIPGuard.plugin_version
    assert current["description"] == WeComIPGuard.plugin_desc
    assert current["labels"] == WeComIPGuard.plugin_label
    assert current["version"].split(".")[0] == str(int(previous["version"].split(".")[0]) + 1)
    project = tomllib.loads((PLUGIN / "pyproject.toml").read_text())["project"]
    assert project["name"] == "moviepilot-plugin-wecomipguard"
    assert project["dynamic"] == ["version"] and "version" not in project
    assert project["requires-python"] == ">=3.14"
    assert not (PLUGIN / "requirements.txt").exists()
    assert not any(path.is_symlink() for path in PLUGIN.rglob("*"))
    subprocess.run([sys.executable, ROOT / "scripts/sync_v3.py", "--check"], check=True)


def test_early_v3_host_base_class(monkeypatch, rig):
    class EarlyHost(Host):
        pass

    monkeypatch.delitem(sys.modules, "app.sdk.plugin")
    monkeypatch.setattr(sys.modules["app.plugins"], "_PluginBase", EarlyHost, raising=False)
    name = "app.plugins.wecomipguard"
    spec = importlib.util.spec_from_file_location(name, PLUGIN / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    plugin = module.WeComIPGuard()
    assert isinstance(plugin, EarlyHost)
    assert plugin.get_render_mode() == ("vue", "dist/assets")
    assert {spec["cmd"] for spec in plugin.get_command()} >= {"/wxlogin", "/登录"}
    plugin._guard = rig.build()
    routes = endpoints(plugin)
    assert routes["/status"](Response())["enabled"]
    previous = ref(plugin)
    plugin.close()
    del plugin
    gc.collect()
    assert previous() is None and not routes["/status"](Response())["enabled"]


def test_bilingual_registration_and_help(rig):
    pairs = {
        "/登录": "/wxlogin",
        "/二维码": "/wxqr",
        "/验证码": "/wxcode",
        "/状态": "/wxstatus",
        "/更新IP": "/wxip",
        "/同步": "/wxsync",
        "/检查": "/wxcheck",
        "/取消": "/wxcancel",
        "/测试": "/wxtest",
        "/帮助": "/wxhelp",
    }
    specs = WeComIPGuard.get_command()
    registry = {spec["cmd"]: spec for spec in specs}
    assert len(registry) == len(specs) == 20
    assert set(pairs.values()) == set(COMMANDS)
    g = rig.build()
    assert g.command(event("/帮助"))
    rig.drain(g)
    help_text = rig.logs.wechat[-1][2]
    assert len(help_text.splitlines()) == len(pairs)
    gate = CommandGate(rig.config, rig.clock)
    for alias, cmd in pairs.items():
        assert registry[alias] == {**registry[cmd], "cmd": alias, "show": False}
        assert f"{cmd} = {alias}  {COMMANDS[cmd][1]}" in help_text
        data = event(alias)
        assert gate.accept(data).name == COMMANDS[cmd][0]
        assert data["command"] == alias
        assert gate.accept(event(cmd)) is None


def test_aliases_keep_source_admin_arguments_and_exact_matching(rig):
    g = rig.build()
    for data in (
        event("/登录", user="stranger"),
        event("/登录", source="企微 2"),
        event("/登录", channel="Telegram"),
        event("/登录", action="other"),
        event("/登录", arg_str="extra"),
        event("登录"),
        event("/登录中"),
        event("/验证码 012345"),
        event(["/登录"]),
    ):
        assert not g.command(data)
    assert not g.scheduler.jobs and not rig.logs.wechat and not rig.peer.qrs


def test_alias_verification_shares_owner_and_retry_budget(rig):
    g = rig.build(admins=("admin", "second"), auto_sync=False)
    assert g.command(event("/登录"))
    rig.drain(g)
    rig.peer.polls = ["verify"]
    rig.drain(g, 2)
    assert "/验证码 6位验证码" in rig.logs.wechat[-1][2]
    assert g.command(event("/验证码", user="second", arg_str="012345"))
    rig.drain(g)
    assert "发起人" in rig.logs.wechat[-1][2] and g.login.verification.attempts == 0
    assert g.command(event("/验证码", arg_str="123"))
    rig.drain(g)
    assert "格式" in rig.logs.wechat[-1][2] and g.login.verification.attempts == 0
    assert g.command(event("/wxcode", arg_str="529018"))
    assert not g.command(event("/验证码", arg_str="+ 529018"))
    rig.drain(g)
    assert g.login.verification.attempts == 1
    assert g.command(event("/验证码", arg_str="+ 012345"))
    rig.drain(g)
    assert g.login.valid
    assert not g.command(event("/wxcode", arg_str="012345"))


def test_v2_upgrade_preserves_existing_state(tmp_path):
    # Load V2 in another interpreter so both generations use the production import path.
    write_v2 = """
import json
import sys
from pathlib import Path
from conftest import Config, Store, cookie

directory = Path(sys.argv[1])
store = Store(directory)
store.set(corp_id="ww-corp", ip="8.8.8.8", cookie_source="本地")
store.app("1000001", app_id="5629500000000001", owned="8.8.8.8", pending=False)
store.record("IP", "已回读")
store.save_session(cookie("v2-local"), "ww-corp")
config = Config(corp_id="ww-corp", agent_ids=("1000001",), wechat_source="企微", admins=("tester",))
print(json.dumps(config.model()))
"""
    result = subprocess.run(
        [sys.executable, "-c", write_v2, str(tmp_path)],
        cwd=ROOT / "tests",
        env={**os.environ, "WXG_TARGET": "v2"},
        check=True,
        capture_output=True,
        text=True,
    )
    original = json.loads(result.stdout)
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    plugin = WeComIPGuard()
    plugin.root = tmp_path
    plugin.init_plugin(original)
    try:
        assert plugin._guard.config.model() == original
        assert plugin._guard.store.read_session()[0]["value"] == "v2-local"
        data = plugin.status(Response())
        assert data["corp_id"] == "ww-corp" and data["history"][-1]["message"] == "已回读"
        assert data["apps"]["1000001"]["owned"] == "8.8.8.8"
        assert not data["pending"] and "v2-local" not in str(data)
    finally:
        plugin.close()
    assert before == {path: path.read_bytes() for path in tmp_path.iterdir()}


def test_clone_does_not_consume_original_command(rig):
    class WeComIPGuardOffice(WeComIPGuard):
        is_clone = True

    primary, clone = WeComIPGuard(), WeComIPGuardOffice()
    primary._guard, clone._guard = rig.build(), rig.build()
    assert len(primary.get_command()) == 20 and not clone.get_command()
    request = SimpleNamespace(event_data=event("/登录"))
    for instance in (clone, primary):
        instance.command_action(request)
        rig.drain(instance._guard)
    assert rig.peer.qrs == 1
    assert primary._guard.login.active and not clone._guard.login.active
    assert len(clone.get_api()) == 4


@pytest.fixture
def running(monkeypatch):
    manager = SimpleNamespace(running_plugins={})
    sdk = SimpleNamespace(get_existing_instance=lambda: manager)
    monkeypatch.setattr(sys.modules["app.sdk.plugin"], "PluginManager", sdk, raising=False)
    return manager.running_plugins


def endpoints(plugin):
    return {item["path"]: item["endpoint"] for item in plugin.get_api()}


def test_registered_routes_do_not_retain_a_worker_or_restore_an_unregistered_one(rig, running):
    old = running["WeComIPGuard"] = WeComIPGuard()
    old._guard = rig.build()
    routes = endpoints(old)
    assert routes["/status"](Response())["enabled"]
    running.clear()
    # Even a still-live worker is not authoritative once removed from the host registry.
    response = Response()
    assert not routes["/status"](response)["enabled"] and old.get_state()
    assert "no-store" in response.headers["Cache-Control"]
    assert not routes["/action"]({"action": "check"})["success"]
    assert not routes["/verify"]({"code": "012345", "nonce": "old"}, Response())["success"]
    assert not routes["/test_ip"]({"ip_sources": list(IP_SOURCES)}, Response())["success"]
    assert not old._guard.scheduler.jobs
    previous = ref(old)
    running["WeComIPGuard"] = old
    old.close()
    assert routes["/test_ip"]({"ip_sources": []}, Response())["message"] == "插件已停止"
    running.clear()
    del old
    gc.collect()
    assert previous() is None
    assert not routes["/status"](Response())["enabled"]
    current = running["WeComIPGuard"] = WeComIPGuard()
    current._guard = rig.build()
    assert routes["/status"](Response())["enabled"]
    assert routes["/action"]({"action": "check"})["success"]
    assert current._guard.serial == 1


def test_retired_routes_use_current_worker_once_without_taking_ownership(rig, running):
    old = WeComIPGuard()
    old._guard = rig.build()
    routes = endpoints(old)
    old.close()
    current = running["WeComIPGuard"] = WeComIPGuard()
    guard = current._guard = rig.build(auto_sync=False)
    response = Response()
    assert routes["/status"](response)["enabled"]
    assert "no-store" in response.headers["Cache-Control"]
    guard.store.record("巡检", "来自当前实例")
    assert routes["/status"](Response())["history"][-1]["message"] == "来自当前实例"
    with current._probe_lock:
        probe = routes["/test_ip"]({"ip_sources": list(IP_SOURCES)}, Response())
        assert not probe["success"] and "正在检测" in probe["message"]

    old.command_action(SimpleNamespace(event_data=event("/登录")))
    assert not guard.scheduler.jobs and not old.get_state()
    assert old.status(Response())["error"] == "插件已停止"
    assert not old.action({"action": "login"})["success"]
    assert not routes["/action"]({"action": "verify"})["success"]
    assert routes["/action"]({"action": "login"})["id"] == 1
    rig.drain(guard)
    rig.peer.polls = ["verify"]
    rig.drain(guard, 2)
    nonce = routes["/status"](Response())["login"]["verification"]["nonce"]
    assert routes["/verify"]({"code": "012345", "nonce": "old"}, Response())["id"] == 2
    rig.drain(guard)
    assert guard.login.verification.attempts == 0 and not guard.login.valid
    response = Response()
    assert routes["/verify"]({"code": "012345", "nonce": nonce}, response)["id"] == 3
    assert "no-store" in response.headers["Cache-Control"]
    rig.drain(guard)
    assert guard.serial == 3 and rig.peer.qrs == 1 and guard.login.valid
    old.close()
    assert old._guard is None and current.get_state() and not guard.scheduler.stopping.is_set()


def test_retired_routes_follow_reimport_disable_failure_and_unload(monkeypatch, running, tmp_path):
    routes = endpoints(WeComIPGuard())
    name = WeComIPGuard.__module__
    monkeypatch.setattr(sys.modules["app.plugins"], "wecomipguard", None)
    for key in list(sys.modules):
        if key == name or key.startswith(name + "."):
            monkeypatch.delitem(sys.modules, key)
    module = importlib.import_module(name)
    assert module.WeComIPGuard is not WeComIPGuard and module.ConfigError is not ConfigError
    current = running["WeComIPGuard"] = module.WeComIPGuard()
    current.root = tmp_path
    current.init_plugin({"enabled": False})
    status = routes["/status"](Response())
    assert not status["enabled"] and "error" not in status and not status["scheduler"]["jobs"]
    assert routes["/action"]({"action": "ip"}) == {"success": False, "message": "插件未启用"}
    current.close()

    failed = running["WeComIPGuard"] = module.WeComIPGuard()
    failed.init_plugin({"enabled": True, "timeout": -1})
    assert "timeout" in routes["/status"](Response())["error"]
    assert routes["/action"]({"action": "ip"})["message"] == failed._error
    running.clear()
    assert routes["/status"](Response())["error"] == "插件已停止"
    assert not routes["/action"]({"action": "ip"})["success"]


def test_retired_clone_never_falls_back_to_primary(rig, running):
    class WeComIPGuardOffice(WeComIPGuard):
        is_clone = True
        plugin_instance_id = "WeComIPGuardOffice"
        plugin_source_id = "WeComIPGuard"

    routes = endpoints(WeComIPGuardOffice())
    primary = running["WeComIPGuard"] = WeComIPGuard()
    primary._guard = rig.build()
    assert routes["/status"](Response())["error"] == "插件已停止"
    clone = running["WeComIPGuardOffice"] = WeComIPGuardOffice()
    clone._guard = rig.build(agent_ids=("1000003",))
    assert routes["/status"](Response())["agent_ids"] == ["1000003"]
    assert routes["/action"]({"action": "check"})["success"]
    assert clone._guard.serial == 1 and primary._guard.serial == 0
    running["WeComIPGuardOffice"] = primary
    assert not routes["/action"]({"action": "check"})["success"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("_http_contract", None),
        ("plugin_author", "other"),
        ("is_clone", True),
        ("plugin_instance_id", "WeComIPGuardOffice"),
        ("plugin_source_id", "other"),
    ],
)
def test_retired_routes_reject_unrelated_same_id(rig, running, field, value):
    routes = endpoints(WeComIPGuard())
    other = running["WeComIPGuard"] = WeComIPGuard()
    other._guard = rig.build()
    setattr(other, field, value)
    assert routes["/status"](Response())["error"] == "插件已停止"
    assert not routes["/action"]({"action": "check"})["success"]
    assert other._guard.serial == 0


def test_no_implicit_manager_creation_or_fallback_during_shutdown(monkeypatch, rig):
    calls = []

    class Manager:
        def __init__(self):
            pytest.fail("HTTP must not construct the host manager")

        @staticmethod
        def get_existing_instance():
            calls.append(True)
            if len(calls) == 1:
                return None
            raise RuntimeError("unavailable")

    monkeypatch.setattr(sys.modules["app.sdk.plugin"], "PluginManager", Manager, raising=False)
    old = WeComIPGuard()
    old._guard = rig.build()
    routes = endpoints(old)
    assert old.get_state() and not calls
    assert routes["/status"](Response())["error"] == "插件已停止"
    assert routes["/action"]({"action": "ip"})["message"] == "插件已停止"
    assert len(calls) == 2 and not old._guard.scheduler.jobs


def test_v3_interactions_and_legacy_channels(monkeypatch):
    def connection(name, **kwargs):
        return SimpleNamespace(
            name=name, enabled=True, type="wechat", config={"secret": "hidden"}, **kwargs
        )

    connections = [
        connection("旧配置"),
        connection("未设置", interaction_enabled=None),
        connection("互动", notification_enabled=False, interaction_enabled=True),
        connection("仅通知", notification_enabled=True, interaction_enabled=False),
        connection("同名", interaction_enabled=True),
        connection("同名", interaction_enabled=False),
    ]
    service = SimpleNamespace(get_notification_configs=lambda: connections)
    monkeypatch.setitem(sys.modules, SERVICE_MODULE, SimpleNamespace(ServiceConfigHelper=service))
    assert channel_names() == ["旧配置", "未设置", "互动"]
    assert WeComIPGuard().get_form()[1]["_wechat_sources"] == channel_names()
    assert "hidden" not in str(WeComIPGuard().get_form())
    assert channel_config("互动") == {"secret": "hidden"}
    for source in ("仅通知", "同名"):
        with pytest.raises(DeliveryError):
            channel_config(source)


def test_early_browser_lifecycle(monkeypatch, rig):
    calls = []
    context = SimpleNamespace(
        close=lambda: calls.append("closed"),
        set_default_timeout=lambda value: calls.append(value),
        add_cookies=lambda value: calls.append(value[0]["value"]),
        new_page=lambda: "page",
    )

    def launch(**kwargs):
        assert kwargs == {"headless": True, "locale": "zh-CN", "service_workers": "block"}
        calls.append("started")
        return context

    monkeypatch.setattr(browser, "launch_browser_context", launch, raising=False)
    with open_page(Config(timeout=9, browser_path="/old/location"), rig.cookie(), lambda: False) as page:
        assert page == "page"
    assert calls == ["started", 9000, "local", "closed"]
    stopped = iter([False, True])
    with pytest.raises(Cancelled), open_page(Config(), rig.cookie(), lambda: next(stopped)):
        pytest.fail("must stop before using a page")
    assert calls[-2:] == ["started", "closed"]


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("BrowserQueueCancelledError", Cancelled),
        ("BrowserOperationTimeoutError", NetworkError),
        ("wait", NetworkError),
        ("launch", ConfigError),
    ],
)
def test_browser_queue_failures(monkeypatch, rig, reason, expected):
    errors = {"wait": TimeoutError, "launch": RuntimeError}
    for name in ("BrowserQueueCancelledError", "BrowserOperationTimeoutError"):
        errors[name] = type(name, (RuntimeError,), {})
        monkeypatch.setattr(browser, name, errors[name], raising=False)

    def fail(**kwargs):
        raise errors[reason]("/local/path?key=credential")

    monkeypatch.setattr(browser, "browser_context", fail, raising=False)
    with pytest.raises(expected) as error, open_page(Config(), rig.cookie(), lambda: False):
        pytest.fail("failed queue must not allocate a page")
    assert "credential" not in str(error.value) and "/local/path" not in str(error.value)


def test_status_model_preserves_all_public_fields(rig):
    plugin = WeComIPGuard()

    def check():
        status = plugin.status(Response())
        assert StatusResult.model_validate(status).model_dump(exclude_unset=True) == status

    check()
    plugin._guard = rig.build(enabled=False)
    check()
    guard = plugin._guard = rig.build()
    guard.submit("login")
    rig.drain(guard)
    check()
    rig.peer.polls = ["verify"]
    rig.drain(guard, 2)
    check()
    guard.command(event("/wxcode", arg_str="+ 012345"))
    rig.drain(guard)
    assert guard.login.valid
    check()


@pytest.mark.parametrize("failed", [True, False])
def test_diagnostic_model(monkeypatch, failed):
    def query(url, timeout):
        if failed:
            raise NetworkError("offline")
        return "8.8.8.8"

    monkeypatch.setattr(ip_manager, "query", query)
    data = WeComIPGuard().test_ip({"ip_sources": list(IP_SOURCES)}, Response())
    assert data["success"] is not failed
    assert DiagnosticResult.model_validate(data).model_dump(exclude_unset=True) == data
