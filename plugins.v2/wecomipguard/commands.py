"""MoviePilot 已注册命令的精确分派，不监听聊天正文。"""

import time
from threading import Lock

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

    def accept(self, data):
        if not isinstance(data, dict) or data.get("action") != "wecomipguard":
            return None
        channel = data.get("channel")
        if getattr(channel, "value", channel) not in ("微信", "Wechat"):
            return None
        source = self.config.wechat_source
        user = str(data.get("user") or "")
        if not source or data.get("source") != source or user not in self.config.admins:
            return None
        cmd = data.get("command")
        if not isinstance(cmd, str) or cmd not in COMMANDS or data.get("arg_str"):
            return None
        msgid = data.get("message_id") or data.get("msgid") or data.get("original_message_id")
        key = (source, user, str(msgid) if msgid else cmd)
        with self.lock:
            now = self.clock()
            self.seen = {k: v for k, v in self.seen.items() if v > now}
            if key in self.seen:
                return None
            self.seen[key] = now + (600 if msgid else 8)
        return COMMANDS[cmd][0], user
