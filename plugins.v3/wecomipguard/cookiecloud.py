"""Read only encrypted CookieCloud exports, retaining the browser cookie schema."""

import base64
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import requests
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .cookie_manager import normalize
from .models import Config, ConfigError, NetworkError, ProtocolError, valid_url

MAX_BYTES = 16 * 1024 * 1024


def decrypt(document, uuid: str, password: str) -> dict:
    try:
        secret = hashlib.md5(f"{uuid}-{password}".encode()).hexdigest()[:16].encode()
        payload = base64.b64decode(document["encrypted"], validate=True)
        if document.get("crypto_type") == "aes-128-cbc-fixed":
            key, iv = secret, bytes(16)
        else:
            if not payload.startswith(b"Salted__"):
                raise ValueError
            salt, payload = payload[8:16], payload[16:]
            material = block = b""
            for _ in range(3):
                block = hashlib.md5(block + secret + salt).digest()
                material += block
            key, iv = material[:32], material[32:]
        decoder = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        raw = decoder.update(payload) + decoder.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        data = json.loads(unpadder.update(raw) + unpadder.finalize())
        groups = data.get("cookie_data", data)
        if not isinstance(groups, dict):
            raise TypeError
        return groups
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise ProtocolError("CookieCloud 解密失败，请核对 UUID、密码和加密方式") from None


@dataclass(frozen=True)
class CookieCloud:
    host: str
    key: str = field(repr=False)
    password: str = field(repr=False)
    timeout: int = 10
    local: Path | None = None
    auth: str = field(default="", repr=False)

    @classmethod
    def from_config(cls, config: Config, settings):
        if not config.cc_global:
            return cls(config.cc_host, config.cc_key, config.cc_password, config.timeout)
        local = Path(settings.COOKIE_PATH) if getattr(settings, "COOKIECLOUD_ENABLE_LOCAL", False) else None
        return cls(
            (getattr(settings, "COOKIECLOUD_HOST", "") or "").strip(),
            (getattr(settings, "COOKIECLOUD_KEY", "") or "").strip(),
            (getattr(settings, "COOKIECLOUD_PASSWORD", "") or "").strip(),
            config.timeout,
            local,
            getattr(settings, "COOKIECLOUD_AUTH_HEADER", "") or "",
        )

    @property
    def configured(self):
        return bool(
            re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", self.key)
            and self.password
            and (self.local or valid_url(self.host))
        )

    def download(self):
        if not self.configured:
            raise ConfigError("请先配置 CookieCloud 地址、UUID 和密码")
        try:
            if self.local:
                with (self.local / f"{self.key}.json").open("rb") as f:
                    raw = f.read(MAX_BYTES + 1)
            else:
                url = self.host.rstrip("/") + "/get/" + self.key
                headers = {"Authorization": self.auth} if self.auth else {}
                with requests.Session() as session:
                    session.trust_env = False
                    with session.get(
                        url, headers=headers, timeout=self.timeout, stream=True, allow_redirects=False
                    ) as response:
                        if response.status_code != 200:
                            raise NetworkError(f"CookieCloud 返回 HTTP {response.status_code}")
                        raw = response.raw.read(MAX_BYTES + 1, decode_content=True)
            if len(raw) > MAX_BYTES:
                raise ProtocolError("CookieCloud 数据超过 16 MiB")
            groups = decrypt(json.loads(raw), self.key, self.password)
        except (OSError, requests.RequestException):
            raise NetworkError("CookieCloud 连接或读取失败") from None
        except (ValueError, RecursionError):
            raise ProtocolError("CookieCloud 响应格式异常") from None
        return normalize(item for group in groups.values() if isinstance(group, list) for item in group)
