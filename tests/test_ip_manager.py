import pytest
import requests
from app.plugins.wecomipguard import ip_manager
from app.plugins.wecomipguard.ip_manager import (
    UnknownWhitelist,
    detect,
    diagnose,
    merge,
    parse_ip,
    public_ipv4,
    whitelist,
)
from app.plugins.wecomipguard.models import (
    IP_SOURCES,
    Cancelled,
    NetworkError,
    PermissionDenied,
    ProtocolError,
)


@pytest.mark.parametrize(
    "ip",
    [
        "",
        "0.0.0.0",
        "127.0.0.1",
        "224.0.0.1",
        "100.64.0.5",
        "10.0.0.5",
        "192.168.0.1",
        "203.0.113.123",
        "169.254.0.5",
        "999.1.1.1",
        "::1",
        "8.8.8.8;1.1.1.1",
        "255.255.255.255",
    ],
)
def test_non_public_or_invalid(ip):
    with pytest.raises(ProtocolError):
        public_ipv4(ip)


def test_public_ip_majority():
    responses = {"a": "8.8.8.8", "b": "9.9.9.9", "c": '{"data":{"ip":"8.8.8.8"}}'}
    assert detect(responses, 10, fetch=lambda u, timeout: responses[u]) == "8.8.8.8"
    with pytest.raises(ProtocolError):
        detect(["a", "b"], 10, fetch=lambda u, timeout: responses[u])
    with pytest.raises(NetworkError):
        detect(["a", "b"], 10, fetch=lambda u, timeout: "not an IP")
    assert parse_ip("当前 IP：8.8.8.8 来自于：测试") == "8.8.8.8"
    with pytest.raises(ProtocolError):
        parse_ip("<p>503 unavailable on 8.8.8.8</p>")


@pytest.mark.parametrize(
    ("answers", "problem"),
    [
        (["9.9.9.9", "8.8.8.8", "9.9.9.9"], None),
        (["8.8.8.8", "10.0.0.1", "8.8.8.8"], None),
        (["8.8.8.8", "10.0.0.1", "::1"], NetworkError),
        (["8.8.8.8", "9.9.9.9", "error"], ProtocolError),
        (["8.8.8.8", "9.9.9.9", "4.4.4.4"], ProtocolError),
    ],
)
def test_probe_and_sync_share_majority_with_failed_and_duplicate_sources(monkeypatch, answers, problem):
    mapping = dict(zip(IP_SOURCES, answers, strict=True))
    monkeypatch.setattr(ip_manager, "query", lambda url, timeout: mapping[url])
    urls = (*IP_SOURCES, IP_SOURCES[0])
    report = diagnose(urls, 10)
    assert len(report["results"]) == 3
    if problem:
        assert not report["success"] and "ip" not in report
        with pytest.raises(problem):
            detect(urls, 10)
    else:
        assert report["success"] and report["ip"] == detect(urls, 10) == answers[0]


def test_diagnostic_hides_query_and_does_not_echo_upstream_content(monkeypatch):
    urls = [f"https://{name}.test/private?key=secret" for name in ("slow", "broken", "invalid")]

    def mock(url, timeout):
        assert timeout == 10
        if url == urls[0]:
            raise requests.Timeout(url)
        if url == urls[1]:
            raise requests.ConnectionError(url)
        return "secret error page with 8.8.8.8"

    monkeypatch.setattr(ip_manager, "query", mock)
    report = diagnose(urls, 60)
    assert not report["success"] and "secret" not in str(report) and "/private" not in str(report)
    assert [r["host"] for r in report["results"]] == ["slow.test", "broken.test", "invalid.test"]
    assert all(r["error"] and not r["ip"] for r in report["results"])


def test_stop_before_next_query():
    seen = []

    def mock(url, timeout):
        seen.append(url)
        return "8.8.8.8"

    with pytest.raises(Cancelled):
        detect(IP_SOURCES, 10, fetch=mock, stopped=lambda: bool(seen))
    assert seen == [IP_SOURCES[0]]


def test_preserve_cidr_and_existing_dont_claim():
    values = whitelist("1.1.1.1;10.0.0.0/8;192.168.0.1-192.168.0.9;1.1.1.1")
    assert len(values) == 3
    assert merge(values, "", "1.1.1.1") == (values, "")
    assert merge(values, "", "8.8.8.8") == (values + ["8.8.8.8"], "8.8.8.8")
    assert merge(values + ["8.8.8.8"], "8.8.8.8", "1.1.1.1") == (values + ["8.8.8.8"], "8.8.8.8")


@pytest.mark.parametrize("entry", ["8.8.8.8", "8.8.8.8/32", "8.8.8.0/24", "8.8.8.1-8.8.8.8"])
def test_covered_address_never_submits_or_claims(rig, entry):
    for values in rig.peer.lists.values():
        values.append(entry)
    g = start(rig)
    assert not rig.peer.posts and not g.status()["pending"]
    assert all(not app["owned"] for app in g.status()["apps"].values())
    assert "无需更新" in g.status()["ip_result"]["message"]
    rig.peer.ip = "8.8.9.8"
    g.submit("ip")
    rig.drain(g)
    assert len(rig.peer.posts) == 2
    assert all(row == ["1.1.1.1", entry, "8.8.9.8"] for row in rig.peer.lists.values())


@pytest.mark.parametrize("raw", [None, {}, ["unknown"], ["1.1.1.1", None], ["1.1.1.1|2.2.2.2"]])
def test_unknown_whitelist_must_not_become_empty(raw):
    with pytest.raises(UnknownWhitelist):
        whitelist(raw)


def start(rig):
    rig.local()
    g = rig.build()
    g.start(threaded=False)
    rig.drain(g)
    return g


def test_independent_ownership_and_change(rig):
    a, b = rig.peer.lists
    rig.peer.lists[b].append("8.8.8.8")
    g = start(rig)
    assert rig.peer.posts == [(a, ["1.1.1.1", "8.8.8.8"])]
    assert g.status()["apps"]["1000002"]["owned"] == ""
    rig.peer.ip = "9.9.9.9"
    g._update()
    assert rig.peer.lists[a] == ["1.1.1.1", "9.9.9.9"]
    assert rig.peer.lists[b] == ["1.1.1.1", "8.8.8.8", "9.9.9.9"]
    snap = g.status()["apps"]["1000001"]
    assert snap["before"] == ["1.1.1.1", "8.8.8.8"] and snap["after"] == rig.peer.lists[a]
    assert snap["owned"] == "9.9.9.9"


def test_already_present_target_leaves_old_owned_ip_untouched(rig):
    g = start(rig)
    rig.peer.ip = "9.9.9.9"
    first, second = rig.peer.lists
    rig.peer.lists[first].append(rig.peer.ip)
    rig.peer.posts.clear()
    g.submit("ip")
    rig.drain(g)
    assert rig.peer.posts == [(second, ["1.1.1.1", "9.9.9.9"])]
    assert g.status()["apps"]["1000001"]["owned"] == "8.8.8.8"
    assert "已更新 1 个，无需更新 1 个" in g.last_action["message"]
    entry = g.status()["history"][-1]
    assert "应用 1000001 · 可信 IP 已一致" in entry["message"]
    assert "应用 1000002 · 已更新并回读确认" in entry["message"]
    rig.peer.ip = "4.4.4.4"
    g.submit("ip")
    rig.drain(g)
    assert rig.peer.lists[first] == ["1.1.1.1", "9.9.9.9", "4.4.4.4"]


def test_repeat_sync_no_notifications_but_logs_and_shows_result(rig, caplog):
    g = start(rig)
    rig.logs.push.clear()
    caplog.set_level("INFO", logger="wecomipguard")
    for _ in range(2):
        g.submit("ip")
        rig.drain(g)
        assert g.last_action["success"] and "2/2 个应用可信 IP 已一致" in g.last_action["message"]
    assert len([row for row in g.status()["history"] if row["kind"] == "手动同步 IP"]) == 2
    assert not rig.logs.push and len(rig.peer.posts) == 2
    assert "正在查询公网 IPv4" in caplog.text and "8.8.8.8" not in caplog.text
    assert "无需更新" in caplog.text and "正在更新可信 IP" not in caplog.text
    result = g.status()["ip_result"]
    g.submit("status")
    rig.drain(g)
    assert g.last_action["name"] == "status" and g.status()["ip_result"] == result
    assert not g.status()["ip_progress"]


def test_failure_summary_remains_visible_when_alert_is_deduplicated(rig):
    g = start(rig)
    rig.logs.push.clear()
    rig.peer.ip = NetworkError("公网 IP 查询超时")
    for _ in range(2):
        g.submit("ip")
        rig.drain(g)
        result = g.status()["ip_result"]
        assert result["level"] == "error" and "超时" in result["message"]
        assert not g.last_action["success"] and not g.status()["ip_progress"]
    assert len(rig.logs.push) == 1 and len(rig.peer.posts) == 2
    assert [row["kind"] for row in g.status()["history"][-2:]] == ["手动同步 IP"] * 2


def test_pending_or_unconfigured_explains_why_no_write(rig):
    g = rig.build(agent_ids=())
    g.submit("ip")
    rig.drain(g)
    assert "尚未选择应用" in g.status()["ip_result"]["message"]
    assert not g.last_action["success"]
    g.stop()
    g = rig.build()
    g.submit("ip")
    rig.drain(g)
    result = g.status()["ip_result"]
    assert "等待登录" in result["message"] and result["level"] == "warning"
    assert not rig.peer.posts and not g.last_action["success"]


def test_readback_failed_shows_reason_without_false_success(rig):
    g = start(rig)
    g.login.client.save_ips = lambda app, ips: None
    rig.peer.ip = "9.9.9.9"
    g.submit("ip")
    rig.drain(g)
    assert not g.last_action["success"] and "失败 2 个" in g.last_action["message"]
    assert g.status()["ip_result"]["level"] == "error"
    assert "回读与预期不一致" in g.status()["history"][-1]["message"]
    assert all(row["decision"] == "同步失败" for row in g.status()["apps"].values())


def test_read_failure_skips_one_and_retry_only_failed(rig):
    a, b = rig.peer.lists
    rig.peer.lists[a] = ProtocolError("不可读")
    g = start(rig)
    assert g.status()["pending"] == ["1000001"]
    assert [x[0] for x in rig.peer.posts] == [b]
    rig.peer.lists[a] = ["4.4.4.4"]
    g.submit("retry", app_id="1000001")
    rig.drain(g)
    assert not g.status()["pending"] and rig.peer.posts[-1] == (a, ["4.4.4.4", "8.8.8.8"])
    assert "update" not in rig.store.get("incidents")


def test_failed_post_and_readback_do_not_claim(rig):
    rig.peer.save_error = PermissionDenied("权限不足")
    g = start(rig)
    assert len(g.status()["pending"]) == 2
    assert all(not v.get("owned") for v in g.status()["apps"].values())
    g.login.client.save_ips = lambda app, ips: None
    g._update()
    assert len(g.status()["pending"]) == 2
    assert all(v["before"] == v["after"] and "回读" in v["error"] for v in g.status()["apps"].values())
    assert not any("更新成功" in row[0] for row in rig.logs.push)


def test_readback_must_include_originals(rig):
    g = start(rig)
    rig.peer.ip = "9.9.9.9"

    def lost_others(app_id, ips):
        rig.peer.lists[app_id] = [ips[-1]]

    g.login.client.save_ips = lost_others
    g._update()
    assert all(v["owned"] == "8.8.8.8" and v["pending"] for v in g.status()["apps"].values())


def test_read_changed_between_preview_and_save(rig):
    g = start(rig)
    rig.peer.posts.clear()
    rig.peer.ip = "9.9.9.9"
    values = iter([["1.1.1.1"], ["4.4.4.4"]])
    g.login.client.read_ips = lambda app_id: next(values)
    g._update(single="1000001")
    assert not rig.peer.posts and "其他管理员" in g.status()["apps"]["1000001"]["error"]


def test_preview_no_mutation_of_managed_records(rig):
    g = start(rig)
    original = rig.store.get("ip")
    rig.peer.ip = "9.9.9.9"
    g._update(preview=True)
    assert len(rig.peer.posts) == 2 and rig.store.get("ip") == original
    assert all(
        v["preview"] == ["1.1.1.1", "9.9.9.9"] and v["owned"] == original
        for v in g.status()["apps"].values()
    )


def test_preview_logs_failed_read_without_marking_synced_apps_as_pending(rig):
    g = start(rig)
    rig.peer.lists[next(iter(rig.peer.lists))] = ProtocolError("读取失败")
    g.submit("preview")
    rig.drain(g)
    assert not g.last_action["success"] and "未写入" in g.last_action["message"]
    assert g.status()["ip_result"]["level"] == "error"
    assert "读取失败" in g.status()["history"][-1]["message"]
    assert not g.status()["pending"] and len(rig.peer.posts) == 2


def test_do_not_write_when_sources_fail(rig):
    g = start(rig)
    rig.peer.ip = NetworkError("offline")
    with pytest.raises(NetworkError):
        g._update()
    assert len(rig.peer.posts) == 2 and rig.store.get("ip") == "8.8.8.8"


def test_integrity_repairs_omission_without_change(rig):
    g = start(rig)
    a = next(iter(rig.peer.lists))
    rig.peer.lists[a] = ["1.1.1.1"]
    rig.drain(g, 300)
    assert len(rig.peer.posts) == 2
    rig.drain(g, 1500)
    assert len(rig.peer.posts) == 3 and rig.peer.lists[a] == ["1.1.1.1", "8.8.8.8"]


def test_persist_ownership_across_restart(rig):
    g = start(rig)
    g.stop()
    rig.peer.ip = "9.9.9.9"
    again = rig.build()
    again.start(threaded=False)
    rig.drain(again)
    assert all(x == ["1.1.1.1", "9.9.9.9"] for x in rig.peer.lists.values())


def test_alias_switches_preserve_only_verified_ownership(rig):
    g = start(rig)
    g.stop()
    a = next(iter(rig.peer.lists))
    for selection, target in ((a, "9.9.9.9"), ("1000001", "4.4.4.4")):
        rig.peer.ip = target
        g = rig.build(agent_ids=(selection,))
        g.start(threaded=False)
        rig.drain(g)
        assert rig.peer.lists[a] == ["1.1.1.1", target]
        assert g.status()["apps"][selection]["owned"] == target
        g.stop()


def test_network_retry_is_scoped_to_failed_app_and_deduplicates_notifications(rig):
    g = start(rig)
    app = next(iter(rig.peer.lists))
    rig.peer.lists[app] = NetworkError("timeout")
    rig.logs.push.clear()
    g.submit("retry", app_id="1000001")
    rig.drain(g)
    assert g.last_action["success"] is False
    assert len(rig.logs.push) == 1 and "同步异常" in rig.logs.push[0][0]
    assert "retry_app_1000001" in g.scheduler.jobs
    rig.peer.lists[app] = ["1.1.1.1"]
    rig.drain(g, 30)
    assert not g.status()["pending"]
    assert "retry_app_1000001" not in g.scheduler.jobs
    assert len(rig.peer.posts) == 3


def test_periodic_and_manual_ip_failure_share_one_incident_and_retry(rig):
    g = start(rig)
    rig.logs.push.clear()
    rig.peer.ip = NetworkError("timeout")
    g._execute("periodic_ip")
    g._execute("ip")
    g._execute("integrity")
    assert list(g.scheduler.jobs).count("retry_ip") == 1 and len(rig.logs.push) == 1
    rig.peer.ip = "8.8.8.8"
    g._execute("ip")
    assert "retry_ip" not in g.scheduler.jobs


def test_concurrent_admin_already_added_target_avoids_save_and_claim(rig):
    rig.local()
    g = rig.build(agent_ids=("1000001",))
    g.login.check(startup=True)
    reads = iter([["1.1.1.1"], ["1.1.1.1", "8.8.8.8"]])
    g.login.client.read_ips = lambda app_id: next(reads)
    g.submit("ip")
    rig.drain(g)
    app = g.status()["apps"]["1000001"]
    assert not app["owned"] and not app["pending"] and app["current"] == ["1.1.1.1", "8.8.8.8"]
    assert "无需更新" in app["decision"] and "write_at" not in app and not rig.peer.posts
