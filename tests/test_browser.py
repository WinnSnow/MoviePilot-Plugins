"""Chromium fallback test with all page resources fulfilled in-process."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import Browser, BrowserContext, sync_playwright
from wecomipguard.browser import inspect_page
from wecomipguard.models import Cancelled, Config, LoginExpired, ProtocolError


def test_actual_browser_release_and_readonly(monkeypatch, rig):
    path = os.environ.get("WXG_CHROMIUM")
    if not path:
        with sync_playwright() as playwright:
            path = playwright.chromium.executable_path
    if not Path(path).exists():
        pytest.skip("Set WXG_CHROMIUM or install Playwright Chromium")
    config = Config(browser_path=path, timeout=5)
    new_page = BrowserContext.new_page
    close = Browser.close
    closed = []
    pages = []
    observed = []

    def intercept(context):
        page = new_page(context)

        def local(route):
            observed.append(route.request.method)
            doc = (
                """<!doctype html><html><head><meta charset="utf-8"></head>
            <body>"""
                + pages[-1]
                + "</body></html>"
            )
            route.fulfill(body=doc, content_type="text/html")

        page.route("**/*", local)
        return page

    def watch_close(browser):
        close(browser)
        closed.append(not browser.is_connected())

    monkeypatch.setattr(BrowserContext, "new_page", intercept)
    monkeypatch.setattr(Browser, "close", watch_close)
    pages.append("<div class='index_greeting'>已登录</div>")
    cookies = inspect_page(config, rig.cookie(), lambda: False)
    assert cookies[0]["value"] == "local"
    pages.append("""<button class="js_show_ipConfig_dialog"
      onclick="document.querySelector('textarea').style.display='block'">配置</button>
      <textarea class="js_ipConfig_textarea" style="display:none">1.1.1.1;9.9.9.9</textarea>""")
    assert inspect_page(config, rig.cookie(), lambda: False, "12345678") == ["1.1.1.1", "9.9.9.9"]
    pages.append("<div class='login_stage_title_text'>登录</div>")
    with pytest.raises(LoginExpired):
        inspect_page(config, rig.cookie(), lambda: False)
    with pytest.raises(Cancelled):
        inspect_page(config, rig.cookie(), lambda: True)
    with pytest.raises(ProtocolError):
        inspect_page(config, rig.cookie(), lambda: False, "invalid")
    assert closed == [True, True, True, True]
    assert set(observed) == {"GET"}
