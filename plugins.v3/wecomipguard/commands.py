"""MoviePilot V3 中英文企微指令，统一按原英文指令校验、去重和回复。"""

from .command_core import COMMAND_NAMES, COMMANDS, Command
from .command_core import CommandGate as BaseCommandGate
from .command_core import registration as base_registration

__all__ = ["COMMAND_NAMES", "COMMANDS", "HELP", "Command", "CommandGate", "registration"]

ALIASES = {
    "/wxlogin": "/登录",
    "/wxqr": "/二维码",
    "/wxcode": "/验证码",
    "/wxstatus": "/状态",
    "/wxip": "/更新IP",
    "/wxsync": "/同步",
    "/wxcheck": "/检查",
    "/wxcancel": "/取消",
    "/wxtest": "/测试",
    "/wxhelp": "/帮助",
}
CANONICAL = {alias: cmd for cmd, alias in ALIASES.items()}
HELP = "\n".join(f"{cmd} = {ALIASES[cmd]}  {desc}" for cmd, (_, desc) in COMMANDS.items())


def registration(event):
    commands = base_registration(event)
    # MP dispatches hidden commands too. Keep channel menus free of duplicate entries.
    return commands + [
        {**spec, "cmd": ALIASES[spec["cmd"]], "show": False, "data": spec["data"].copy()}
        for spec in commands
    ]


class CommandGate(BaseCommandGate):
    def accept(self, data):
        # Also handle events that carry the typed spelling instead of the registered data.
        cmd = data.get("command") if isinstance(data, dict) else None
        if isinstance(cmd, str) and cmd in CANONICAL:
            data = {**data, "command": CANONICAL[cmd]}
        return super().accept(data)
