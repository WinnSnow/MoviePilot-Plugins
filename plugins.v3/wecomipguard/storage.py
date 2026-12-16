"""Durable, per-plugin state. Session material never goes in MP config or status."""

import json
import os
import re
import tempfile
import time
from copy import deepcopy
from pathlib import Path
from threading import RLock

from app.sdk.logging import logger
from cryptography.fernet import Fernet, InvalidToken

from .models import ConfigError, mask


def log_event(kind: str, message: str, level="info"):
    """Send only user-facing events to the host, never exceptions or raw upstream replies."""
    text = " ".join(message.split())
    text = re.sub(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", lambda m: mask(m[0]), text)
    try:
        write = {"info": logger.info, "warning": logger.warning, "error": logger.error}[level]
        write(f"【企微可信IP守护】{kind} · {text}")
    except Exception:
        # The host log sink is optional for reconciliation and local history.
        pass


def atomic_write(path: Path, data: bytes):
    fd, tmp = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


class Store:
    def __init__(self, root: Path, limit: int = 100, clock=time.time):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = RLock()
        self.limit = limit
        self.clock = clock
        self.path = self.root / "state.json"
        self.session = self.root / "session.enc"
        self.key = self.root / "session.key"
        self.data = {
            "corp_id": "",
            "corp_name": "",
            "ip": "",
            "previous_ip": "",
            "apps": {},
            "catalog": [],
            "history": [],
            "ip_result": {},
            "incidents": {},
            "times": {},
            "health": {},
            "cookie_source": "",
            "paused": False,
            "auto_scan_used": False,
        }
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_bytes())
                if not isinstance(saved, dict):
                    raise ValueError
                for key, default in self.data.items():
                    if key in saved and not isinstance(saved[key], type(default)):
                        raise ValueError
                self.data.update(saved)
            except (ValueError, OSError):
                raise ConfigError("运行记录损坏，请从备份恢复 state.json") from None
        self.data["history"] = self.data["history"][-limit:]

    def _save(self):
        atomic_write(self.path, json.dumps(self.data, ensure_ascii=False).encode())

    def snapshot(self):
        with self.lock:
            return deepcopy(self.data)

    def get(self, key):
        with self.lock:
            return deepcopy(self.data[key])

    def set(self, **values):
        with self.lock:
            self.data.update(deepcopy(values))
            self._save()

    def status(self, key, message):
        with self.lock:
            self.data["times"][key] = int(self.clock())
            self.data["health"][key] = message
            self._save()

    def record(self, kind: str, message: str, level="info", *, ip_result=False):
        log_event(kind, message, level)
        with self.lock:
            history = self.data["history"]
            row = {"at": int(self.clock()), "kind": kind, "message": message, "level": level}
            history.append(row)
            if ip_result:
                self.data["ip_result"] = {**row, "message": message.partition("\n")[0]}
            del history[: -self.limit]
            self._save()

    def app(self, selected_id: str, **values):
        with self.lock:
            item = self.data["apps"].setdefault(selected_id, {})
            item.update(deepcopy(values), at=int(self.clock()))
            self._save()

    def verified(self, selected_id: str, **values):
        """Move ownership atomically when switching between AgentID and management ID."""
        with self.lock:
            rows = self.data["apps"]
            app_id = rows[selected_id]["app_id"]
            for key, record in rows.items():
                if key != selected_id and record.get("app_id") == app_id:
                    record.update(owned="", pending=True)
            self.app(selected_id, **values)

    def incident(self, key: str, interval: int) -> bool:
        """Claim a reminder slot durably, including across hot reloads."""
        with self.lock:
            last = self.data["incidents"].get(key)
            now = int(self.clock())
            if last is not None and 0 <= now - last < interval:
                return False
            self.data["incidents"][key] = now
            self._save()
            return True

    def recovered(self, *keys: str):
        with self.lock:
            if any(k in self.data["incidents"] for k in keys):
                for k in keys:
                    self.data["incidents"].pop(k, None)
                self._save()

    def save_session(self, cookies: list[dict], corp: str):
        with self.lock:
            if not self.key.exists():
                atomic_write(self.key, Fernet.generate_key())
            raw = json.dumps({"corp": corp, "cookies": cookies}).encode()
            atomic_write(self.session, Fernet(self.key.read_bytes()).encrypt(raw))

    def read_session(self) -> list[dict]:
        with self.lock:
            if not self.session.exists():
                return []
            try:
                raw = Fernet(self.key.read_bytes()).decrypt(self.session.read_bytes())
                saved = json.loads(raw)
                if saved["corp"] != self.data["corp_id"]:
                    raise ValueError
                return saved["cookies"]
            except (OSError, InvalidToken, ValueError, KeyError, TypeError):
                self.record("登录", "本地会话校验失败，等待重新登录", "error")
                return []

    def forget_session(self):
        with self.lock:
            self.session.unlink(missing_ok=True)
            self.set(cookie_source="")
