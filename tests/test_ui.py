"""Load the release federation modules in Chromium without a live MP host."""

import os
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

import pytest
from app.plugins.wecomipguard import WeComIPGuard, ip_manager
from app.plugins.wecomipguard.models import IP_SOURCES, LEGACY_IP_SOURCES, ProtocolError
from conftest import PLUGINS, TARGET
from fastapi import Response
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parents[1]
ASSETS = PLUGINS / "wecomipguard/dist/assets"
VUE = ROOT / "frontend/node_modules/vue/dist/vue.esm-browser.prod.js"
HOST = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#edf1f3}#app{max-width:960px;margin:auto}</style>
<div id="app"></div>
<script type="module">
import * as Vue from '/vue.js'
import {init, get} from '/plugin/file/wecomipguard/dist/assets/remoteEntry.js'
init({vue:{[Vue.version]:{get:()=>Promise.resolve(()=>Vue)}}})
const api = {
  async get(path) { return window.loadStatus(path) },
  async post(path, data) { return window.runAction(path, data) }
}
window.mount = async function (name, initialConfig) {
  if (window.vueApp) window.vueApp.unmount()
  const component = (await get('./' + name))()
  window.vueApp = Vue.createApp(component, {
    api, initialConfig, onSave(config){ window.saved = config },
    onClose(){window.vueApp.unmount()}, onSwitch(){window.switched = true}
  })
  window.vueApp.mount('#app')
}
</script></html>"""


@pytest.fixture(scope="module")
def chromium():
    if not VUE.exists():
        pytest.skip("Run npm ci in frontend/ for host Vue")
    with sync_playwright() as pw:
        path = os.environ.get("WXG_CHROMIUM") or pw.chromium.executable_path
        if not Path(path).exists():
            pytest.skip("Set WXG_CHROMIUM or install Playwright Chromium")
        browser = pw.chromium.launch(headless=True, executable_path=path)
        yield browser
        browser.close()


def screenshot(page, name):
    if os.getenv("WXG_SCREENSHOTS"):
        folder = Path(os.environ["WXG_SCREENSHOTS"])
        folder.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=str(folder / (name + ".png")), full_page=True)


@pytest.fixture
def ui(rig, chromium):
    plugin = WeComIPGuard()
    page = chromium.new_page(viewport={"width": 960, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def route(request):
        path = urlsplit(request.request.url).path
        if path == "/":
            return request.fulfill(content_type="text/html", body=HOST)
        if path == "/vue.js":
            return request.fulfill(path=VUE, content_type="text/javascript")
        file = ASSETS / Path(path).name
        if path.startswith("/plugin/file/wecomipguard/dist/assets/") and file.exists():
            assert "/assets/assets/" not in path
            return request.fulfill(
                path=file, content_type="text/css" if path.endswith(".css") else "text/javascript"
            )
        errors.append(path)
        request.abort()

    def status(path):
        assert path == "plugin/WeComIPGuard/status"
        return plugin.status(Response())

    def action(path, data):
        if path == "plugin/WeComIPGuard/test_ip":
            assert set(data) == {"ip_sources", "timeout"}
            return plugin.test_ip(data, Response())
        g = plugin._guard
        if path.endswith("/verify"):
            result = plugin.verify(data, Response())
        else:
            assert path == "plugin/WeComIPGuard/action"
            result = plugin.action(data)
        if not g.scheduler.thread:
            rig.drain(g)
        return result

    page.set_default_timeout(6000)
    page.route("**/*", route)
    page.expose_function("loadStatus", status)
    page.expose_function("runAction", action)
    page.goto("http://localhost/")
    page.wait_for_function("typeof window.mount === 'function'")
    yield page, plugin
    page.close()
    assert not errors


def test_federated_components(rig, ui):
    page, plugin = ui
    rig.local()
    rig.cloud.data = rig.cookie("cloud")
    g = plugin._guard = rig.build()
    g.start(threaded=False)
    rig.drain(g)
    page.evaluate("mount('Page')")
    page.get_by_text("8.***.***.8", exact=True).wait_for()
    page.get_by_text("· v" + plugin.plugin_version, exact=False).wait_for()
    page.wait_for_function(
        "getComputedStyle(document.querySelector('.wxg')).containerType === 'inline-size'"
    )
    screenshot(page, "desktop")
    page.get_by_label("显示 IP").click()
    page.get_by_text("8.8.8.8", exact=True).wait_for()
    page.get_by_label("隐藏 IP").click()
    page.set_viewport_size({"width": 390, "height": 844})
    screenshot(page, "phone")
    page.get_by_role("button", name="应用管理", exact=True).click()
    page.locator("summary").first.click()
    assert "1.1.1.1" in page.locator("details").first.inner_text()
    screenshot(page, "applications")
    page.get_by_role("button", name="登录管理", exact=True).click()
    rig.peer.polls = ["verify"]
    page.get_by_text("重新登录", exact=True).click()
    page.locator("img.wg-qr").wait_for(state="attached")
    rig.drain(g, 2)
    page.get_by_label("刷新状态").click()
    page.get_by_label("短信验证码").wait_for()
    page.get_by_text("也可在原企微应用发送", exact=False).wait_for()
    assert ("/验证码 6位验证码" in page.locator(".wg-body").inner_text()) == (TARGET == "v3")
    assert 285 < int(page.locator(".wg-badge.wait").inner_text().split()[1]) <= 300
    screenshot(page, "verification")
    page.get_by_label("短信验证码").fill("012345")
    page.get_by_role("button", name="确认验证").click()
    page.get_by_text("登录正常", exact=True).wait_for()
    assert rig.store.read_session() == rig.cookie("verified")
    for width in [320, 600, 960]:
        page.set_viewport_size({"width": width, "height": 840})
        for tab in page.locator("nav button").all():
            tab.click()
            assert page.locator(".wg-body").evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
    page.evaluate("initial=>mount('Config', initial)", g.config.model())
    page.get_by_role("button", name="登录管理", exact=True).click()
    if TARGET == "v3":
        page.get_by_text("由 MoviePilot V3 管理浏览器", exact=False).wait_for()
        assert not page.get_by_label("Chromium 可执行文件路径").count()
    else:
        page.get_by_label("Chromium 可执行文件路径").wait_for()
    page.get_by_role("button", name="应用管理", exact=True).click()
    page.locator(".wg-choice input").first.uncheck()
    page.get_by_role("button", name="通知设置", exact=True).click()
    assert ("/帮助" in page.locator(".wg-body").inner_text()) == (TARGET == "v3")
    page.locator("input[type=password]").fill("private-token")
    screenshot(page, "notifications")
    page.get_by_role("button", name="高级设置", exact=True).click()
    page.locator("input[type=number]").first.fill("8")
    page.get_by_role("button", name="保存配置").click()
    saved = page.evaluate("window.saved")
    assert saved["ip_minutes"] == 8
    assert saved["agent_ids"] == ["1000002"]
    assert saved["push_token"] == "private-token"
    assert saved["enabled"] is True
    page.set_viewport_size({"width": 320, "height": 700})
    page.locator("body").evaluate("el=>el.className='v-theme--dark'")
    for tab in page.locator("nav button").all():
        tab.click()
        assert page.locator(".wg-body").evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
    screenshot(page, "advanced-dark")
    page.get_by_label("关闭", exact=True).click()
    assert page.locator(".wxg").count() == 0


@pytest.mark.skipif(TARGET != "v3", reason="V3 runtime replacement")
def test_reload_rechecks_status_without_replaying_a_failed_action(rig, ui, monkeypatch):
    page, plugin = ui
    plugin._guard = rig.build()
    calls = []

    def retire(payload):
        calls.append(payload["action"])
        plugin.close()
        return {"success": False, "message": "插件已停止"}

    monkeypatch.setattr(plugin, "action", retire)
    page.evaluate("mount('Page')")
    page.get_by_role("button", name="同步 IP", exact=True).click()
    page.get_by_text("正在重新读取插件运行状态…").wait_for()
    assert not page.locator(".wg-warn").count()
    plugin._guard = rig.build()
    page.get_by_text("运行中", exact=True).wait_for()
    assert "插件已停止" not in page.locator(".wg-body").inner_text()
    assert "本次操作未执行" in page.locator(".wg-body").inner_text()
    assert page.get_by_role("button", name="同步 IP", exact=True).is_enabled()
    assert calls == ["ip"] and not plugin._guard.scheduler.jobs


@pytest.mark.skipif(TARGET != "v3", reason="V3 runtime replacement")
def test_stale_route_hint_is_distinct_from_initialization_error_and_disabled(rig, ui):
    page, plugin = ui
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("mount('Page')")
    page.get_by_text("正在重新读取插件运行状态…").wait_for()
    page.get_by_text("高级操作 → 重新加载", exact=False).wait_for()
    assert page.locator(".wg-warn").count() == 1
    assert "保存并启用" not in page.locator(".wg-body").inner_text()
    screenshot(page, "reload-hint")

    plugin.init_plugin({"enabled": True, "timeout": -1})
    page.get_by_label("刷新状态").click()
    page.get_by_text("timeout", exact=False).wait_for()
    assert page.locator(".wg-warn").count() == 1
    assert "重新加载" not in page.locator(".wg-body").inner_text()

    plugin._guard = rig.build(enabled=False)
    page.get_by_label("刷新状态").click()
    page.get_by_text("已停用", exact=True).wait_for()
    assert "保存并启用" in page.locator(".wg-body").inner_text()
    assert page.get_by_role("button", name="同步 IP", exact=True).is_disabled()
    assert not page.get_by_role("alert").count()


def test_read_only_ip_editor_and_restore_while_disabled(rig, ui, monkeypatch):
    page, plugin = ui
    plugin._guard = rig.build(enabled=False)
    values = dict(zip(IP_SOURCES, ["4.4.4.4", "4.4.4.4", "8.8.8.8"], strict=True))
    monkeypatch.setattr(ip_manager, "query", lambda url, timeout: values[url])
    initial = {**plugin.get_form()[1], "ip_sources": ["https://custom.test"]}
    page.evaluate("initial=>mount('Config', initial)", initial)
    page.get_by_role("button", name="高级设置", exact=True).click()
    field = page.get_by_label("公网 IP 查询源")
    assert field.input_value() == "https://custom.test"
    page.get_by_text("恢复国内默认源", exact=True).click()
    assert field.input_value().splitlines() == list(IP_SOURCES)
    page.get_by_text("仅检测 IP", exact=True).click()
    report = page.get_by_role("status")
    report.get_by_text("检测到 4.***.***.4").wait_for()
    assert "8.8.8.8" not in report.inner_text() and "与多数结果不同" in report.inner_text()
    assert not page.evaluate("!!window.saved") and not rig.peer.posts
    screenshot(page, "ip-check")
    page.get_by_label("显示检测 IP").click()
    assert "4.4.4.4" in report.inner_text() and "8.8.8.8" in report.inner_text()
    for width in (320, 390, 600, 960):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.locator(".wg-body").evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
    field.fill("\n".join(IP_SOURCES[1:]))
    assert not report.count()
    page.get_by_text("仅检测 IP", exact=True).click()
    report.get_by_text("查询结果不一致", exact=False).wait_for()
    assert "8.8.8.8" not in report.inner_text()
    field.fill("http://invalid.test")
    page.get_by_text("仅检测 IP", exact=True).click()
    report.get_by_text("请配置 1 到 8 个 HTTPS", exact=False).wait_for()
    page.get_by_text("恢复国内默认源", exact=True).click()
    page.get_by_role("button", name="保存配置").click()
    saved = page.evaluate("window.saved")
    assert saved["ip_sources"] == list(IP_SOURCES) and saved["ip_sources_version"] == 2
    assert not saved["enabled"] and "_ip_defaults" not in saved and "_ip_pending" not in saved
    assert not plugin._guard.scheduler.jobs and not rig.logs.push

    initial.update(ip_sources=list(LEGACY_IP_SOURCES), _ip_pending=True)
    page.evaluate("initial=>mount('Config', initial)", initial)
    page.get_by_role("button", name="高级设置", exact=True).click()
    assert field.input_value().splitlines() == list(IP_SOURCES)
    assert "重新保存" in page.get_by_role("alert").inner_text()


def test_sync_button_progress_result_logs_and_error(rig, ui):
    page, plugin = ui
    rig.local()
    rig.cloud.data = rig.cookie("cloud")
    g = plugin._guard = rig.build()
    g.start(threaded=False)
    rig.drain(g)
    rig.peer.posts.clear()
    release = Event()

    def slow_detector(*args, **kwargs):
        assert release.wait(15)
        return rig.peer.detect(*args, **kwargs)

    g.detector = slow_detector
    g.scheduler.start()
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("mount('Page')")
    button = page.get_by_role("button", name="同步 IP", exact=True)
    panel = page.locator(".wg-ip-activity")
    try:
        button.click()
        panel.get_by_text("正在查询公网 IPv4", exact=False).wait_for()
        assert page.get_by_role("button", name="处理中…").is_disabled()
    finally:
        release.set()
    panel.get_by_text("可信 IP 已一致，无需更新", exact=False).wait_for()
    assert not rig.peer.posts and button.is_enabled()
    assert panel.evaluate(
        "el => el.getBoundingClientRect().bottom <= el.closest('.wg-body').getBoundingClientRect().bottom + 1"
    )
    screenshot(page, "sync-skip")
    panel.get_by_role("button", name="查看日志").click()
    assert page.get_by_label("筛选运行记录").input_value() == "IP"
    assert "应用 1000001 · 可信 IP 已一致" in page.locator(".wg-log").first.inner_text()
    screenshot(page, "sync-logs")
    page.get_by_role("button", name="应用管理", exact=True).click()
    rig.peer.ip = "4.4.4.4"
    button.click()
    panel.get_by_text("已更新 2 个", exact=False).wait_for()
    assert len(rig.peer.posts) == 2
    page.locator("summary").first.click()
    assert "已更新并回读确认" in page.locator("details").first.inner_text()
    rig.peer.ip = ProtocolError("查询结果不一致，已暂停更新")
    button.click()
    panel.get_by_text("查询结果不一致", exact=False).wait_for()
    assert "wg-warn" in panel.get_attribute("class") and len(rig.peer.posts) == 2
    assert button.is_enabled()


def test_cloud_panel_local_first_or_independent_remote_validation(rig, ui):
    page, plugin = ui
    rig.store.status("cloud", "未确认企微应用列表接口状态")
    rig.cloud.data = rig.cookie("bad")
    g = plugin._guard = rig.build(auto_sync=False)
    g.login.start()
    rig.peer.polls = ["complete"]
    rig.drain(g, 2)
    g.start(threaded=False)
    rig.drain(g)
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("mount('Page')")
    page.get_by_role("button", name="CookieCloud", exact=True).click()
    body = page.locator(".wg-body")
    expected = "待命，本地会话有效" if TARGET == "v2" else "本地扫码登录有效，不影响功能使用"
    body.get_by_text(expected, exact=False).wait_for()
    assert "未确认" not in body.inner_text() and "本地会话 · 扫码登录" in body.inner_text()
    screenshot(page, "cloud-local")
    page.get_by_role("button", name="立即同步").click()
    page.get_by_role("status").get_by_text("未读取 CookieCloud" if TARGET == "v2" else expected).wait_for()
    assert rig.cloud.count == (0 if TARGET == "v2" else 2)
    page.get_by_role("button", name="测试连接").click()
    body.get_by_text("上次连接测试", exact=False).wait_for()
    assert expected in body.inner_text() and "连接与解密成功" in body.inner_text()
    assert rig.cloud.count == (1 if TARGET == "v2" else 3)
    assert g.login.valid and rig.store.read_session() == rig.cookie("scan")
    page.evaluate("initial=>mount('Config',initial)", g.config.model())
    page.get_by_role("button", name="CookieCloud", exact=True).click()
    body.get_by_text(expected, exact=False).wait_for()
    assert ("优先核验本地会话" in body.inner_text()) == (TARGET == "v2")
    page.set_viewport_size({"width": 320, "height": 800})
    assert body.evaluate("el=>el.scrollWidth <= el.clientWidth + 1")


def test_cloud_panel_expired_without_local_login(rig, ui):
    page, plugin = ui
    rig.cloud.data = rig.cookie("bad")
    g = plugin._guard = rig.build(auto_login=False, browser_check=False)
    g.start(threaded=False)
    rig.drain(g)
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("mount('Page')")
    page.get_by_role("button", name="CookieCloud", exact=True).click()
    body = page.locator(".wg-body")
    body.get_by_text("请扫码登录，或更新 CookieCloud", exact=False).wait_for()
    assert "CookieCloud 服务器的 Cookie 已失效" in body.inner_text()
    assert "不影响功能使用" not in body.inner_text()
    screenshot(page, "cloud-expired")
    g.login.start()
    rig.peer.polls = ["complete"]
    rig.drain(g, 2)
    page.get_by_label("刷新状态").click()
    body.get_by_text("待命，本地会话有效" if TARGET == "v2" else "不影响功能使用", exact=False).wait_for()
    assert "请扫码登录，或更新" not in body.inner_text()


def test_application_receipts_on_phone(rig, ui):
    from app.plugins.wecomipguard.delivery import DeliveryError
    from test_commands import event

    def blocked(*args):
        raise DeliveryError("可信 IP 失效（60020）", 60020)

    page, plugin = ui
    g = plugin._guard = rig.build()
    g.notify.wechat = blocked
    g.command(event("/wxstatus"))
    rig.drain(g)
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("mount('Page')")
    page.get_by_role("button", name="通知设置", exact=True).click()
    page.get_by_text("可信 IP 失效（60020）", exact=True).wait_for()
    page.get_by_text("/wxstatus · PushPlus 已接受备用通知", exact=True).wait_for()
    screenshot(page, "replies")
    page.get_by_role("button", name="查看企微记录").click()
    assert page.get_by_label("筛选运行记录").input_value() == "企微"
    assert "/wxstatus 执行结果" in page.locator(".wg-body").inner_text()
    assert "登录管理" not in page.locator(".wg-log").first.inner_text()
    for width in (320, 390, 960):
        page.set_viewport_size({"width": width, "height": 800})
        assert page.locator(".wg-body").evaluate("el=>el.scrollWidth <= el.clientWidth + 1")


def test_select_named_wechat_channel_and_correct_invalid_old_value(ui, rig):
    page, plugin = ui
    plugin._guard = rig.build()
    initial = {
        **rig.config.model(),
        "wechat_source": "企业微信",
        "_wechat_sources": ["单测应用", "通知专用"],
    }
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("initial=>mount('Config',initial)", initial)
    page.get_by_role("button", name="通知设置", exact=True).click()
    picker = page.get_by_label("企微消息来源")
    page.get_by_text("原来源与 MP 渠道名称不匹配", exact=False).wait_for()
    assert picker.input_value() == "企业微信"
    # Some Playwright versions retarget is_disabled() to the enclosing labelled select.
    assert picker.locator("option:checked").evaluate("el => el.disabled && el.matches(':disabled')")
    picker.evaluate("element => element.scrollIntoView({block:'center'})")
    screenshot(page, "channel")
    picker.select_option("单测应用")
    assert not page.get_by_text("原来源与 MP 渠道名称不匹配", exact=False).count()
    page.get_by_role("button", name="保存配置").click()
    saved = page.evaluate("window.saved")
    assert saved["wechat_source"] == "单测应用" and saved["admins"] == ["admin"]
    assert "_wechat_sources" not in saved
    page.evaluate("initial=>mount('Config',initial)", saved)
    page.get_by_role("button", name="通知设置", exact=True).click()
    assert page.get_by_label("企微消息来源").input_value() == "单测应用"
