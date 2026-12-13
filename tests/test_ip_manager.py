import pytest
from wecomipguard.ip_manager import UnknownWhitelist, detect, merge, parse_ip, public_ipv4, whitelist
from wecomipguard.models import NetworkError, PermissionDenied, ProtocolError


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


def test_preserve_cidr_and_existing_dont_claim():
    values = whitelist("1.1.1.1;10.0.0.0/8;192.168.0.1-192.168.0.9;1.1.1.1")
    assert len(values) == 3
    assert merge(values, "", "1.1.1.1") == (values, "")
    assert merge(values, "", "8.8.8.8") == (values + ["8.8.8.8"], "8.8.8.8")
    assert merge(values + ["8.8.8.8"], "8.8.8.8", "1.1.1.1") == (values, "")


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
