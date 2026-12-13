"""短时、一次性校验票据。验证码只随当前 POST 任务进入内存。"""

import re
import secrets
import time
from dataclasses import dataclass, field

from .models import GuardError


class InvalidVerification(GuardError):
    kind = "验证请求失效"


@dataclass(repr=False)
class Verification:
    expires: float
    nonce: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    attempts: int = 0
    limit: int = 3

    def consume(self, nonce: str, code: str, now=None):
        if self.expired(time.time() if now is None else now):
            raise InvalidVerification("验证已结束，请重新扫码")
        if (
            not isinstance(nonce, str)
            or not nonce.isascii()
            or not secrets.compare_digest(self.nonce, nonce)
        ):
            raise InvalidVerification("验证页已更新，请刷新后再试")
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            raise InvalidVerification("请输入 6 位数字验证码")
        self.attempts += 1
        self.nonce = secrets.token_urlsafe(24)

    def expired(self, now):
        return now >= self.expires or self.attempts >= self.limit

    def public(self):
        return {"nonce": self.nonce, "remaining": self.limit - self.attempts, "expires": int(self.expires)}
