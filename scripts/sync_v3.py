"""Build a standalone V3 plugin from the shared, tested V2 modules.

MoviePilot installs just one plugin directory. Keep independent host adapters and
ship real files so that GitHub, local repositories and ZIP installs all work.
"""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "plugins.v2/wecomipguard"
V3 = ROOT / "plugins.v3/wecomipguard"
HOST_MODULES = {"__init__.py", "browser.py"}
# V3 wraps the shared gate with bilingual command registration.
SHARED_NAMES = {"commands.py": "command_core.py"}
SDK_EDITS = {
    # Keep V3's existing independent cloud checks, including manual /同步.
    "login.py": [("LOCAL_FIRST = True", "LOCAL_FIRST = False")],
    "verification.py": [
        ("「/wxcode 6位验证码」", "「/wxcode 6位验证码」或「/验证码 6位验证码」"),
    ],
    "storage.py": [("from app.log import logger", "from app.sdk.logging import logger")],
    "delivery.py": [
        (
            "from app.helper.service import ServiceConfigHelper",
            "from app.sdk.services import ServiceConfigHelper",
        ),
        (
            "            channels.setdefault(row.name.strip(), []).append(row.config)",
            "            # Keep duplicate names ambiguous, including notification-only connections.\n"
            '            interactive = getattr(row, "interaction_enabled", None) is not False\n'
            "            channels.setdefault(row.name.strip(), []).append(row.config if interactive else None)",
        ),
    ],
}


def shared_files():
    for path in sorted(V2.glob("*.py")):
        if path.name in HOST_MODULES:
            continue
        source = path.read_text(encoding="utf-8")
        for old, new in SDK_EDITS.get(path.name, ()):
            if source.count(old) != 1:
                raise ValueError(f"Review host adapter in {path.name}")
            source = source.replace(old, new)
        yield V3 / SHARED_NAMES.get(path.name, path.name), source


def sync(check=False):
    changed = []
    for path, source in shared_files():
        if path.is_file() and path.read_text(encoding="utf-8") == source:
            continue
        changed.append(path.name)
        if not check:
            path.write_text(source, encoding="utf-8")
    if check and changed:
        raise ValueError(f"Run python scripts/sync_v3.py to update {', '.join(changed)}")
    return changed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    updated = sync(parser.parse_args().check)
    print("Updated " + ", ".join(updated) if updated else "V3 shared modules are up to date")
