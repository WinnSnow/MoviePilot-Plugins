"""MoviePilot 已注册命令的精确分派，不监听聊天正文。"""

import hmac
import secrets
import time
from dataclasses import dataclass, field, replace
from threading import Lock

from .delivery import channel_names
from .storage import log_event
from .verification import WXCODE_USAGE, InvalidVerification, valid_code

COMMANDS = {
    "/wxlogin": ("login", "发起扫码登录"),
    "/wxqr": ("qr", "刷新并推送二维码"),
    "/wxcode": ("code", "查询验证状态，后接空格和 6 位短信验证码可直接提交"),
    "/wxstatus": ("status", "查询运行状态"),
    "/wxip": ("ip", "检测并更新可信 IP"),
    "/wxsync": ("sync", "同步 CookieCloud"),
    "/wxcheck": ("check", "检查登录状态"),
    "/wxcancel": ("cancel", "取消登录任务"),
    "/wxtest": ("test", "测试 PushPlus"),
    "/wxhelp": ("help", "查看指令帮助"),
}
HELP = "\n".join(f"{cmd}  {desc}" for cmd, (_, desc) in COMMANDS.items())
COMMAND_NAMES = {action: cmd for cmd, (action, _) in COMMANDS.items()}
COMMAND_NAMES["verify"] = "/wxcode"


@dataclass(frozen=True)
class Command:
    name: str
    user: str
    code: str = field(default="", repr=False)
    nonce: str = field(default="", repr=False)
    problem: str = ""


def registration(event):
    return [
        {
            "cmd": cmd,
            "event": event,
            "desc": desc,
            "category": "企微可信IP守护",
            "data": {"action": "wecomipguard", "command": cmd},
        }
        for cmd, (_, desc) in COMMANDS.items()
    ]


class CommandGate:
    def __init__(self, config, clock=time.monotonic, *, verification_nonce=None):
        self.config = config
        self.clock = clock
        self.verification_nonce = verification_nonce
        self._dedup_key = secrets.token_bytes(32)
        self.lock = Lock()
        self.seen = {}
        self.last_issue = ""

    def _reject(self, cmd, reason):
        self.last_issue = f"{cmd} {reason}"
        log_event("企微指令", self.last_issue, "warning")

    @staticmethod
    def _parse(cmd, user, arg):
        if arg is None or (isinstance(arg, str) and not arg.strip()):
            return Command(COMMANDS[cmd][0], user)
        if cmd != "/wxcode":
            log_event("企微指令", f"{cmd} 仅接受无参数指令", "warning")
            return None
        code = arg.strip().removeprefix("+").lstrip() if isinstance(arg, str) else ""
        if not valid_code(code):
            return Command("verify", user, problem="验证码格式有误。" + WXCODE_USAGE)
        return Command("verify", user, code=code)

    def _bind_verification(self, command):
        try:
            if not self.verification_nonce:
                raise InvalidVerification("当前没有待验证的登录")
            return replace(command, nonce=self.verification_nonce(command.user))
        except InvalidVerification as exc:
            # Only queue the explanation. Never apply an early code to a later login.
            return Command("verify", command.user, problem=str(exc))

    def accept(self, data):
        if not isinstance(data, dict) or data.get("action") != "wecomipguard":
            return None
        cmd = data.get("command")
        if not isinstance(cmd, str) or cmd not in COMMANDS:
            return None
        channel = data.get("channel")
        if getattr(channel, "value", channel) not in ("微信", "Wechat"):
            return None
        source = self.config.wechat_source
        user = str(data.get("user") or "")
        received = data.get("source")
        received = received.strip() if isinstance(received, str) else ""
        if not source or received != source:
            if not received:
                hint = "MP 未传入渠道名，请检查消息回调与宿主版本"
            elif received in (channel_names() or []):
                hint = f"请在插件通知设置中选择 MP 渠道「{received}」并保存"
            else:
                hint = "请核对 MP 已启用的企微自建应用渠道名称"
            self._reject(cmd, f"来源不匹配，{hint}")
            return None
        if user not in self.config.admins:
            self._reject(cmd, "未匹配已配置的管理员 UserID")
            return None
        command = self._parse(cmd, user, data.get("arg_str"))
        if not command:
            return None
        msgid = data.get("message_id") or data.get("msgid") or data.get("original_message_id")
        if msgid:
            key = (source, user, "id", str(msgid))
        elif command.code:
            # MP may omit the message ID. Allow immediate corrections without caching the digits.
            tag = hmac.digest(self._dedup_key, command.code.encode("ascii"), "sha256")
            key = (source, user, cmd, tag)
        else:
            key = (source, user, cmd, command.problem)
        if command.code:
            command = self._bind_verification(command)
        # A replay after success still matches the submitted code. An early rejection
        # only deduplicates the feedback, so the user can retry once verification opens.
        feedback = (source, user, cmd, command.problem) if command.problem and not msgid else key
        with self.lock:
            now = self.clock()
            self.seen = {k: v for k, v in self.seen.items() if v > now}
            if key in self.seen or feedback in self.seen:
                log_event("企微指令", f"{cmd} 已忽略重复回调")
                return None
            self.seen[feedback] = now + (600 if msgid else 8)
            self.last_issue = ""
        return command
