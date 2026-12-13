"""Load the release federation modules in Chromium without a live MP host."""

import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parents[1]
ASSETS = ROOT / "plugins.v2/wecomipguard/dist/assets"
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


def test_federated_components(rig, chromium):
    rig.local()
    rig.cloud.data = rig.cookie("cloud")
    g = rig.build()
    g.start(threaded=False)
    rig.drain(g)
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
        return g.status()

    def action(path, data):
        if path.endswith("/verify"):
            serial = g.submit("verify", **data)
        else:
            assert path == "plugin/WeComIPGuard/action"
            serial = g.submit(data["action"], app_id=data["app_id"])
        rig.drain(g)
        return {"success": True, "id": serial, "message": "已加入任务队列"}

    page.set_default_timeout(6000)
    page.route("**/*", route)
    page.expose_function("loadStatus", status)
    page.expose_function("runAction", action)
    page.goto("http://localhost/")
    page.wait_for_function("typeof window.mount === 'function'")
    page.evaluate("mount('Page')")
    page.get_by_text("8.***.***.8", exact=True).wait_for()
    page.wait_for_function(
        "getComputedStyle(document.querySelector('.wxg')).containerType === 'inline-size'"
    )
    assert not errors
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
    page.get_by_role("button", name="应用管理", exact=True).click()
    page.locator(".wg-choice input").first.uncheck()
    page.get_by_role("button", name="通知设置", exact=True).click()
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
    assert not errors
    page.close()
