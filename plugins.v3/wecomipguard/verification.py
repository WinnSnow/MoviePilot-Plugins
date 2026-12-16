"""管理页与企微指令共用的短时、一次性校验票据。"""

import re
import secrets
import time
from dataclasses import dataclass, field

from .models import GuardError

WXCODE_USAGE = "在企微自建应用中发送「/wxcode 6位验证码」或「/验证码 6位验证码」，指令和数字之间留一个空格。"


def valid_code(code):
    return isinstance(code, str) and re.fullmatch(r"[0-9]{6}", code) is not None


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
            raise InvalidVerification("验证请求已更新，请刷新状态后再试")
        if not valid_code(code):
            raise InvalidVerification("请输入 6 位数字验证码")
        self.attempts += 1
        self.nonce = secrets.token_urlsafe(24)

    def expired(self, now):
        return now >= self.expires or self.attempts >= self.limit

    def public(self):
        return {"nonce": self.nonce, "remaining": self.limit - self.attempts, "expires": int(self.expires)}
