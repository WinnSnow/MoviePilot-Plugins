"""Short lived read-only fallback, called from the single scheduler thread."""

import time
from contextlib import closing, contextmanager
from urllib.parse import urlsplit

from .cookie_manager import ADMIN, ORIGIN, normalize
from .ip_manager import whitelist
from .models import APP_ID, Cancelled, ConfigError, GuardError, LoginExpired, NetworkError, ProtocolError


@contextmanager
def open_page(config, cookies, stopped):
    """Use V3's managed browser. Earlier SDK versions only expose a launch function."""
    if stopped():
        raise Cancelled()
    try:
        from app.sdk import browser
        from playwright.sync_api import TimeoutError as PageTimeout
    except ImportError:
        raise ConfigError("请检查 MoviePilot 的浏览器组件") from None
    options = {"headless": True, "locale": "zh-CN", "service_workers": "block"}
    try:
        if hasattr(browser, "browser_context"):
            session = browser.browser_context(cancelled=stopped, queue_timeout=config.timeout, **options)
        else:
            session = closing(browser.launch_browser_context(**options))
        with session as context:
            if stopped():
                raise Cancelled()
            context.set_default_timeout(config.timeout * 1000)
            context.add_cookies(normalize(cookies))
            yield context.new_page()
    except GuardError:
        raise
    except (TimeoutError, PageTimeout):
        raise NetworkError("浏览器复核超时，未确认登录状态") from None
    except Exception as exc:
        if stopped() or isinstance(exc, getattr(browser, "BrowserQueueCancelledError", ())):
            raise Cancelled() from None
        if isinstance(exc, getattr(browser, "BrowserOperationTimeoutError", ())):
            raise NetworkError("宿主浏览器操作超时") from None
        # Host/browser exceptions can contain the login URL or a local executable path.
        raise ConfigError("浏览器复核失败，请检查 MoviePilot 浏览器设置和页面布局") from None


def inspect_page(config, cookies, stopped, app_id=None):
    if app_id is not None and not APP_ID.fullmatch(app_id):
        raise ProtocolError("应用管理 ID 无效")
    target = ADMIN + "/frame" + (f"#apps/modApiApp/{app_id}" if app_id else "")
    with open_page(config, cookies, stopped) as page:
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
