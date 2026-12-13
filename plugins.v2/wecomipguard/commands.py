"""MoviePilot 已注册命令的精确分派，不监听聊天正文。"""

import time
from threading import Lock

from .delivery import channel_names
from .storage import log_event

COMMANDS = {
    "/wxlogin": ("login", "发起扫码登录"),
    "/wxqr": ("qr", "刷新并推送二维码"),
    "/wxcode": ("code", "查询验证状态与入口"),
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
    def __init__(self, config, clock=time.monotonic):
        self.config = config
        self.clock = clock
        self.lock = Lock()
        self.seen = {}
        self.last_issue = ""

    def _reject(self, cmd, reason):
        self.last_issue = f"{cmd} {reason}"
        log_event("企微指令", self.last_issue, "warning")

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
        if data.get("arg_str"):
            log_event("企微指令", f"{cmd} 仅接受无参数指令", "warning")
            return None
        msgid = data.get("message_id") or data.get("msgid") or data.get("original_message_id")
        key = (source, user, str(msgid) if msgid else cmd)
        with self.lock:
            now = self.clock()
            self.seen = {k: v for k, v in self.seen.items() if v > now}
            if key in self.seen:
                log_event("企微指令", f"{cmd} 已忽略重复回调")
                return None
            self.seen[key] = now + (600 if msgid else 8)
            self.last_issue = ""
        return COMMANDS[cmd][0], user
