"""Public IPv4 consensus and per-application, read-before-write reconciliation."""

import ipaddress
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests

from .models import (
    Cancelled,
    GuardError,
    Identity,
    IdentityError,
    LoginExpired,
    NetworkError,
    ProtocolError,
    mask,
    unique,
)


def public_ipv4(text: str) -> str:
    try:
        ip = ipaddress.IPv4Address(text.strip())
        if ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified):
            return str(ip)
    except (AttributeError, ValueError):
        pass
    raise ProtocolError("查询结果不是有效的公网 IPv4")


def parse_ip(text):
    if not isinstance(text, str) or len(text) > 8192:
        raise ProtocolError("公网 IP 查询结果过长")
    text = text.strip()
    if text.startswith("{"):
        try:
            data = json.loads(text)
            inner = data.get("data")
            values = [
                obj[k]
                for obj in (data, inner)
                if isinstance(obj, dict)
                for k in ("ip", "address", "query", "origin")
                if k in obj
            ]
            if isinstance(inner, str):
                values.append(inner)
            if len(values) != 1:
                raise ValueError
            return public_ipv4(values[0])
        except (ValueError, AttributeError, RecursionError):
            raise ProtocolError("公网 IP 查询结果格式异常") from None
    if text.startswith(("当前 IP", "当前IP", "Current IP Address:", "ip=")):
        matches = re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", text)
        if len(matches) == 1:
            return public_ipv4(matches[0])
    return public_ipv4(text)


def query(url, timeout):
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url, timeout=timeout, stream=True, allow_redirects=False) as response:
            if response.status_code != 200:
                raise NetworkError("公网 IP 查询源响应异常")
            buf = bytearray()
            for part in response.iter_content(2048):
                buf.extend(part)
                if len(buf) > 8192:
                    raise ProtocolError("公网 IP 查询结果过长")
            return bytes(buf).decode("utf-8", errors="replace")


def _probe(url, timeout, fetch):
    try:
        return parse_ip(fetch(url, timeout)), ""
    except requests.Timeout:
        return "", "请求超时"
    except (NetworkError, ProtocolError) as exc:
        return "", str(exc)
    except (OSError, requests.RequestException, ValueError):
        return "", "连接失败"


def _consensus(ips, total):
    """Count all configured sources in the denominator, including failed requests."""
    votes = Counter()
    for ip in ips:
        if ip:
            votes[ip] += 1
            if votes[ip] > total // 2:
                return ip
    if len(votes) > 1:
        raise ProtocolError("公网 IP 查询结果不一致，已暂停更新")
    raise NetworkError("公网 IP 查询成功的来源不足，保留上次记录")


def detect(sources, timeout, fetch=None, stopped=lambda: False) -> str:
    sources = unique(sources)

    def addresses():
        for url in sources:
            if stopped():
                raise Cancelled()
            yield _probe(url, timeout, fetch or query)[0]

    return _consensus(addresses(), len(sources))


def diagnose(sources, timeout):
    """Check all validated URLs without a WeCom session, storage or notifications."""
    sources = unique(sources)

    def check(url):
        ip, error = _probe(url, min(timeout, 10), query)
        return {"host": urlsplit(url).hostname, "ip": ip, "ip_masked": mask(ip), "error": error}

    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="WeComIPCheck") as pool:
        results = list(pool.map(check, sources))
    try:
        ip = _consensus((row["ip"] for row in results), len(sources))
    except ProtocolError:
        return {"success": False, "message": "查询结果不一致，未选定公网 IPv4", "results": results}
    except NetworkError:
        return {"success": False, "message": "有效查询源不足，未选定公网 IPv4", "results": results}
    agreed = sum(row["ip"] == ip for row in results)
    return {
        "success": True,
        "message": f"{agreed}/{len(sources)} 个查询源一致",
        "ip": ip,
        "ip_masked": mask(ip),
        "results": results,
    }


class UnknownWhitelist(ProtocolError):
    pass


def whitelist(value) -> list[str]:
    """An explicit empty list/string is distinct from a missing, null or unknown field."""
    if isinstance(value, str):
        raw = value.strip()
        value = re.split(r"[;；,\r\n]+", raw) if raw else []
        value = [v.strip() for v in value if v.strip()]
        if raw and not value:
            raise UnknownWhitelist("可信 IP 列表格式未知，未执行写入")
    if not isinstance(value, (list, tuple)) or len(value) > 1000:
        raise UnknownWhitelist("可信 IP 列表格式未知，未执行写入")
    result = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise UnknownWhitelist("可信 IP 列表含未知记录，未执行写入")
        item = item.strip()
        try:
            if "-" in item:
                start, end = item.split("-", 1)
                if ipaddress.IPv4Address(start) > ipaddress.IPv4Address(end):
                    raise ValueError
            else:
                ipaddress.IPv4Network(item, strict=False)
        except ValueError:
            raise UnknownWhitelist("可信 IP 列表含未识别的地址，未执行写入") from None
        result.append(item)
    return list(unique(result))


def covers(entry: str, address: ipaddress.IPv4Address) -> bool:
    if "-" in entry:
        start, end = entry.split("-", 1)
        return ipaddress.IPv4Address(start) <= address <= ipaddress.IPv4Address(end)
    return address in ipaddress.IPv4Network(entry, strict=False)


def merge(before, owned: str, current: str) -> tuple[list[str], str]:
    current = public_ipv4(current)
    previous = whitelist(before)
    address = ipaddress.IPv4Address(current)
    # An existing match is always a no-op, even if another owned address is still present.
    if any(covers(entry, address) for entry in previous):
        return previous, owned if owned in previous else ""
    return [entry for entry in previous if entry != owned] + [current], current


@dataclass
class Outcome:
    ok: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    expired: bool = False
    network: bool = False

    @property
    def total(self):
        return len(self.ok) + len(self.failed)


class IPManager:
    def __init__(self, store, stopped=lambda: False, progress=lambda message: None):
        self.store = store
        self.stopped = stopped
        self.progress = progress

    def _check_stop(self):
        if self.stopped():
            raise Cancelled()

    @staticmethod
    def _read(client, app_id, stage):
        try:
            return whitelist(client.read_ips(app_id))
        except Cancelled:
            raise
        except GuardError as exc:
            raise type(exc)(f"{stage} · {exc}") from None

    def pending(self, selected):
        apps = self.store.get("apps")
        return [item for item in selected if apps.get(item, {}).get("pending", True)]

    def mark_pending(self, selected):
        apps = self.store.get("apps")
        for item in selected:
            apps.setdefault(item, {})["pending"] = True
        self.store.set(apps=apps)

    def reconcile(self, client, identity: Identity, selected, current: str, preview=False) -> Outcome:
        current = public_ipv4(current)
        if not identity.corp_id or identity.corp_id != self.store.get("corp_id"):
            raise IdentityError("企业身份与本地绑定不一致")
        outcome = Outcome()
        seen = set()
        for index, item in enumerate(selected, 1):
            self._check_stop()
            try:
                if outcome.expired:
                    raise LoginExpired("登录失效，待恢复后同步")
                self.progress(f"正在读取应用 {item} 的可信 IP（{index}/{len(selected)}）")
                app = identity.resolve(item)
                if app.app_id in seen:
                    raise ProtocolError("同一应用配置了多个 ID，请保留一个")
                seen.add(app.app_id)
                changed = self._one(client, item, app, current, preview)
                outcome.ok.append(item)
                if changed:
                    outcome.changed.append(item)
            except Cancelled:
                raise
            except GuardError as exc:
                outcome.expired |= isinstance(exc, LoginExpired)
                outcome.network |= isinstance(exc, NetworkError)
                outcome.failed.append(item)
                reason = f"{exc.kind} · {exc}"
                if preview:
                    self.store.app(item, preview_error=reason, preview=None)
                else:
                    self.store.app(item, pending=True, error=reason, decision="同步失败")
        return outcome

    def _one(self, client, item, app, current, preview):
        # Ownership is tied to the administrative ID, even when configuration uses AgentID.
        apps = self.store.get("apps")
        rec = apps.get(item, {})
        if rec.get("app_id") and rec["app_id"] != app.app_id:
            raise IdentityError("应用管理 ID 已改变，请核对后重新选择应用")
        aliases = [a for a in apps.values() if a.get("app_id") == app.app_id and a.get("owned")]
        owned = aliases[0]["owned"] if len(aliases) == 1 else ""
        if app.agent_id and app.agent_id != app.app_id:
            self.progress(f"应用 {item} · AgentID {app.agent_id}，管理 ID {app.app_id}")
        before = self._read(client, app.app_id, "读取白名单失败，未提交")
        desired, claim = merge(before, owned, current)
        changed = desired != before
        self.store.app(
            item,
            app_id=app.app_id,
            name=app.name,
            current=before,
            preview=desired,
            preview_error="",
            target=current,
        )
        if preview:
            return changed
        if changed:
            self.progress(f"应用 {item} 缺少当前 IP，正在复核白名单")
            self._check_stop()
            latest = self._read(client, app.app_id, "提交前复核失败，未提交")
            if set(latest) != set(before):
                # Someone else may already have added the same exit since our first read.
                latest_target, claim = merge(latest, owned, current)
                if latest_target != latest:
                    raise ProtocolError("白名单已被其他管理员修改，稍后将重新读取")
                self.store.app(item, current=latest, preview=latest)
                changed = False
        if changed:
            # Persist before the first potentially destructive request. Never retry a POST blindly.
            self.store.app(
                item,
                pending=True,
                before=before,
                after=None,
                attempted=desired,
                write_at=int(self.store.clock()),
            )
            self._check_stop()
            self.progress(f"应用 {item} 正在更新可信 IP")
            try:
                client.save_ips(app.app_id, desired)
            except Cancelled:
                raise
            except GuardError as exc:
                raise type(exc)(f"提交白名单未确认 · saveIpConfig · {exc}") from None
            self._check_stop()
            self.progress(f"应用 {item} 已提交，正在回读确认")
            readback = self._read(client, app.app_id, "已提交，回读失败")
            self.store.app(item, after=readback, current=readback)
            if set(readback) != set(desired):
                raise ProtocolError("后台回读与预期不一致，保留待同步标记")
        decision = "已更新并回读确认" if changed else "可信 IP 已一致，无需更新"
        self.store.verified(
            item,
            owned=claim,
            pending=False,
            error="",
            synced=current,
            decision=decision,
            verified_at=int(self.store.clock()),
        )
        return changed
