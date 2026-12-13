"""Short lived read-only fallback, called from the single scheduler thread."""

import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from .cookie_manager import ADMIN, ORIGIN, normalize
from .ip_manager import whitelist
from .models import APP_ID, Cancelled, ConfigError, GuardError, LoginExpired, NetworkError, ProtocolError


@contextmanager
def open_page(config, cookies):
    try:
        from playwright.sync_api import Error, TimeoutError, sync_playwright
    except ImportError:
        raise ConfigError("请安装 Playwright 和 Chromium 以启用浏览器复核") from None
    try:
        with sync_playwright() as engine:
            browser = engine.chromium.launch(
                headless=True,
                executable_path=config.browser_path or None,
                timeout=config.timeout * 1000,
            )
            try:
                context = browser.new_context(locale="zh-CN", service_workers="block")
                context.set_default_timeout(config.timeout * 1000)
                context.add_cookies(normalize(cookies))
                yield context.new_page()
            finally:
                browser.close()
    except GuardError:
        raise
    except TimeoutError:
        raise NetworkError("浏览器复核超时，未确认登录状态") from None
    except Error as exc:
        if "executable" in str(exc).lower():
            raise ConfigError("未找到 Chromium，请检查浏览器路径") from None
        raise ProtocolError("浏览器未完成复核，请检查浏览器环境和页面布局") from None


def inspect_page(config, cookies, stopped, app_id=None):
    if app_id is not None and not APP_ID.fullmatch(app_id):
        raise ProtocolError("应用管理 ID 无效")
    target = ADMIN + "/frame" + (f"#apps/modApiApp/{app_id}" if app_id else "")
    with open_page(config, cookies) as page:
        if stopped():
            raise Cancelled()
        response = page.goto(target, wait_until="domcontentloaded")
        if not response or response.status >= 400:
            raise NetworkError("管理页面暂不可用")
        deadline = time.monotonic() + config.timeout
        while time.monotonic() < deadline:
            if stopped():
                raise Cancelled()
            if not page.url.startswith(ORIGIN + "/"):
                raise ProtocolError("管理页面跳转到未知来源")
            if page.locator(".login_stage_title_text, iframe[src*='login_qrcode']").first.is_visible():
                raise LoginExpired("浏览器确认企微已退出登录")
            if urlsplit(page.url).path == "/wework_admin/frame":
                if app_id:
                    button = page.locator(".js_show_ipConfig_dialog").first
                    if button.is_visible() and page.url.rstrip("/").endswith("/" + app_id):
                        button.click()
                        area = page.locator("textarea.js_ipConfig_textarea")
                        area.wait_for(state="visible")
                        if not area.is_editable():
                            raise ProtocolError("当前应用的可信 IP 暂不可编辑")
                        return whitelist(area.input_value())
                elif page.locator(
                    ".index_greeting, .index_info, .frame_sidebar, .frame_nav"
                ).first.is_visible():
                    return normalize(page.context.cookies(ADMIN + "/frame"))
            page.wait_for_timeout(200)
        raise ProtocolError("未识别企微管理页面，保留原登录状态")
