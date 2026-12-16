import pytest
import requests
from app.plugins.wecomipguard.cookie_manager import ADMIN
from app.plugins.wecomipguard.ip_manager import UnknownWhitelist
from app.plugins.wecomipguard.models import (
    Config,
    IdentityError,
    LoginExpired,
    NetworkError,
    PermissionDenied,
    ProtocolError,
)
from app.plugins.wecomipguard.wecom import QR, WeCom, catalog, envelope, extract_ips, parse_json

APP_ID = "5629500000000001"
CORP = "wwcorp"
APP = {
    "app_id": "opaque",
    "app_open_id": int(APP_ID),
    "agentid": 1000001,
    "corp_id": CORP,
    "name": "MoviePilot",
}
DATA = {"testUser": False, "default_app": [], "custom_app": [], "openapi_app": [APP]}


def reply(payload, status=200, **headers):
    result = requests.Response()
    result.status_code = status
    result._content = payload.encode()
    result.headers.update(headers)
    return result


def test_application_identity_and_agent_resolution():
    identity = catalog({"data": DATA})
    assert identity.corp_id == CORP
    assert identity.resolve("1000001").app_id == APP_ID
    assert identity.resolve(APP_ID).name == "MoviePilot"
    with pytest.raises(IdentityError):
        catalog({"data": {**DATA, "corp_id": "another"}})
    with pytest.raises(ProtocolError):
        identity.resolve("unmapped")


@pytest.mark.parametrize("selected", ["1000001", APP_ID])
def test_detail_fills_missing_agent(monkeypatch, selected):
    identity = catalog({"data": {**DATA, "openapi_app": [{**APP, "agentid": ""}]}})
    client = WeCom(Config())
    monkeypatch.setattr(client, "_details", lambda app_id: {"app": {**APP, "agentid": 1000001}})
    mapped = client.map_agents(identity, (selected,))
    assert mapped.resolve("1000001").app_id == APP_ID


@pytest.mark.parametrize(
    "obj,error",
    [
        ({"errCode": -3}, LoginExpired),
        ({"data": {"errCode": 403}}, PermissionDenied),
        ({"data": {"reject_subadmin_ids": ["rejected"]}}, PermissionDenied),
        ({"errCode": 0, "result": {"ret": -3}}, LoginExpired),
        ({"success": False}, ProtocolError),
        ({"retCode": 1}, ProtocolError),
        ({"data": {"base_resp": {"errcode": 99}}}, ProtocolError),
    ],
)
def test_error_envelopes(obj, error):
    with pytest.raises(error):
        envelope(obj)


def test_html_and_jsonp():
    assert parse_json(reply('cb_123({"data":{"ok":true}});'))["data"]["ok"]
    with pytest.raises(LoginExpired):
        parse_json(reply('<div class="login_stage_title_text"></div>'))
    for text in ("<html>unavailable</html>", "[1]", "callback(private)"):
        with pytest.raises(ProtocolError):
            parse_json(reply(text))


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"app": {}},
        {"app": {"white_ip_list": {}}},
        {"app": {"white_ip_list": None}},
        {"app": {"white_ip_list": {"ip": []}, "ipList": ["1.1.1.1"]}},
    ],
)
def test_unknown_fields_fail_closed(data):
    with pytest.raises(UnknownWhitelist):
        extract_ips(data, APP_ID)


def test_known_whitelist_field_and_mismatch():
    for ips in ([], ["1.1.1.1", "8.8.8.8"]):
        assert extract_ips({"app": {**APP, "white_ip_list": {"ip": ips}}}, APP_ID) == ips
    with pytest.raises(IdentityError):
        extract_ips({"app": APP}, "1234")


def test_network_and_http_status(monkeypatch):
    client = WeCom(Config())

    def fail(*a, **kw):
        raise requests.Timeout("secret URL")

    monkeypatch.setattr(client.session, "request", fail)
    with pytest.raises(NetworkError) as info:
        client.check()
    assert "secret" not in str(info.value)
    for status, cls in [
        (401, LoginExpired),
        (403, PermissionDenied),
        (429, NetworkError),
        (500, NetworkError),
        (404, ProtocolError),
    ]:

        def fail_http(*a, status=status, **kw):
            return reply("private", status)

        monkeypatch.setattr(client.session, "request", fail_http)
        with pytest.raises(cls):
            client.check()


def test_no_foreign_redirect_with_session(monkeypatch):
    client = WeCom(Config())
    calls = []

    def redirect(method, url, **kwargs):
        assert kwargs["allow_redirects"] is False
        calls.append(url)
        return reply("", 302, Location="https://example.invalid/private")

    monkeypatch.setattr(client.session, "request", redirect)
    with pytest.raises(ProtocolError):
        client._follow(ADMIN + "/loginpage_wx")
    assert calls == [ADMIN + "/loginpage_wx"]


def test_mixed_protocol_and_expiry_is_uncertain(monkeypatch):
    client = WeCom(Config())
    responses = iter([reply('{"errCode":-3}'), reply("<html>unknown</html>")])
    monkeypatch.setattr(client.session, "request", lambda *a, **kw: next(responses))
    with pytest.raises(ProtocolError):
        client.check()


@pytest.mark.parametrize("status", [404, 405])
def test_post_login_rejection_is_preserved_if_get_route_unavailable(monkeypatch, status):
    client = WeCom(Config())
    responses = iter([reply('cb({"errCode":-3});'), reply("<html>missing</html>", status)])
    methods = []

    def respond(method, *args, **kwargs):
        methods.append(method)
        return next(responses)

    monkeypatch.setattr(client.session, "request", respond)
    with pytest.raises(LoginExpired, match="errCode=-3"):
        client.check()
    assert methods == ["POST", "GET"]


@pytest.mark.parametrize("first", [reply("{}", 404), reply("invalid"), reply('{"errCode":-4}')])
def test_missing_get_route_alone_never_means_expiry(monkeypatch, first):
    client = WeCom(Config())
    responses = iter([first, reply("missing", 404)])
    monkeypatch.setattr(client.session, "request", lambda *a, **kw: next(responses))
    with pytest.raises(ProtocolError):
        client.check()


@pytest.mark.parametrize(
    "status,state",
    [
        ("QRCODE_SCAN_NEVER", "waiting"),
        ("QRCODE_SCAN_ING", "scanned"),
        ("QRCODE_SCAN_FAIL", "cancelled"),
        ("QRCODE_SCAN_EXPIRED", "expired"),
        ("QRCODE_SCAN_TIMEOUT", "expired"),
    ],
)
def test_scan_states(monkeypatch, status, state):
    client = WeCom(Config())
    monkeypatch.setattr(client, "_json", lambda *a: {"data": {"status": status}})
    assert client.poll(QR("key", "", b"")) == state


def test_write_requires_read_and_acceptance(monkeypatch):
    client = WeCom(Config(browser_check=False))
    with pytest.raises(ProtocolError):
        client.save_ips(APP_ID, ["8.8.8.8"])
    client.corp = CORP
    for msg in ({"data": {}}, {"data": {"ipList": []}}, {"errCode": 0, "data": {"ipList": ["1.1.1.1"]}}):
        client._checked_ids.add(APP_ID)
        monkeypatch.setattr(client, "_json", lambda *args, msg=msg, **kwargs: msg)
        with pytest.raises(ProtocolError):
            client.save_ips(APP_ID, ["8.8.8.8"])


def test_browser_fallback_only_for_unknown_schema(monkeypatch):
    from app.plugins.wecomipguard import browser

    client = WeCom(Config())
    inspected = []

    def inspect(config, cookies, stopped, app_id):
        inspected.append(app_id)
        return ["9.9.9.9"]

    monkeypatch.setattr(browser, "inspect_page", inspect)
    monkeypatch.setattr(client, "_json", lambda *a, **kw: {"data": {"app": APP}})
    assert client.read_ips(APP_ID) == ["9.9.9.9"]
    monkeypatch.setattr(client, "_json", lambda *a, **kw: {"errCode": 403})
    with pytest.raises(PermissionDenied):
        client.read_ips(APP_ID)
    assert inspected == [APP_ID]


def test_malformed_whitelist_never_falls_back_to_implicit_empty(monkeypatch):
    from app.plugins.wecomipguard import browser

    client = WeCom(Config())
    monkeypatch.setattr(browser, "inspect_page", lambda *args: pytest.fail("read was explicitly malformed"))
    for bad in (None, ";;", "malformed", ["8.8.8.8", None]):

        def malformed(*args, bad=bad, **kwargs):
            return {"data": {"app": {**APP, "white_ip_list": {"ip": bad}}}}

        monkeypatch.setattr(client, "_json", malformed)
        with pytest.raises(UnknownWhitelist):
            client.read_ips(APP_ID)


@pytest.mark.parametrize(
    "row",
    [
        {"app_id": APP_ID, "app_open_id": 1000001},
        {"app_id": int(APP_ID), "app_open_id": 1000001, "agentid": "1000001"},
        {"appId": APP_ID, "open_app_id": "1000001"},
        {"app_id": "1000001", "app_open_id": APP_ID},
        {"app_id": "opaque", "app_open_id": APP_ID, "agent_id": 1000001},
        {"app_id": APP_ID, "agentid": 1000001},
    ],
)
def test_received_catalog_keeps_admin_id_separate_from_agent(row):
    identity = catalog({"data": {**DATA, "openapi_app": [{**row, "name": "Demo", "corp_id": CORP}]}})
    app = identity.resolve("1000001")
    assert app.app_id == APP_ID and app.agent_id == "1000001" and identity.resolve(APP_ID) == app
    assert extract_ips({**row, "white_ip_list": {"ip": ["1.1.1.1"]}}, APP_ID) == ["1.1.1.1"]


@pytest.mark.parametrize(
    "rows",
    [
        [{"app_id": APP_ID, "app_open_id": "5629500000000002"}],
        [{"app_id": APP_ID, "app_open_id": 1000001, "agentid": 1000005}],
        [{"app_id": APP_ID, "agentid": 1000001}, {"app_id": APP_ID, "agentid": 1000002}],
    ],
)
def test_ambiguous_ownership_stops_before_writing(rows):
    with pytest.raises(IdentityError):
        catalog({"data": {**DATA, "openapi_app": rows}})


@pytest.mark.parametrize(
    ("err", "exc"),
    [
        (-3, LoginExpired),
        (-4, ProtocolError),
        (403, PermissionDenied),
        (60020, PermissionDenied),
        (60011, PermissionDenied),
        ("no-secret-output", ProtocolError),
    ],
)
def test_read_rejection_does_not_repeat_sensitive_or_ambiguous_requests(monkeypatch, err, exc):
    client = WeCom(Config())
    calls = []

    def fetch(*args):
        calls.append(args[1])
        return {"result": {"errCode": err, "message": "private-response"}}

    monkeypatch.setattr(client, "_json", fetch)
    with pytest.raises(exc) as info:
        client.read_ips(APP_ID)
    assert len(calls) == 1 and not client._checked_ids
    assert "private-response" not in str(info.value) and "no-secret-output" not in str(info.value)


@pytest.mark.parametrize(
    "field", [{"corp_id": "unknown"}, {"app_id": "5629500000000003"}, {"agent_id": "1000008"}]
)
def test_open_detail_rejects_conflicting_catalog_data(monkeypatch, field):
    client = WeCom(Config())
    client.corp = CORP
    client._agents[APP_ID] = "1000001"
    monkeypatch.setattr(client, "_json", lambda *args: {"data": {**field, "white_ip_list": {"ip": []}}})
    with pytest.raises(IdentityError):
        client.read_ips(APP_ID)
    assert not client._checked_ids
