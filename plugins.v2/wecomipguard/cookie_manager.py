"""WeCom-only cookie jar. Stage changes in a disposable session before promotion."""

import math
import re
import time
from http.cookiejar import Cookie

import requests

HOST = "work.weixin.qq.com"
ORIGIN = "https://" + HOST
ADMIN = ORIGIN + "/wework_admin"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
PARENTS = {"weixin.qq.com", "qq.com"}


def normalize(cookies, now=None) -> list[dict]:
    now = time.time() if now is None else now
    result = {}
    for row in cookies:
        if not isinstance(row, dict):
            continue
        name, value = row.get("name"), row.get("value")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9!#$%&'*+.^_~-]{1,256}", name):
            continue
        if not isinstance(value, str) or len(value) > 8192 or re.search(r"[^\x20-\x7e]|;", value):
            continue
        raw = str(row.get("domain", "")).lower()
        domain = raw.removeprefix(".")
        host_only = row.get("hostOnly", not raw.startswith("."))
        if domain != HOST and (domain not in PARENTS or host_only):
            continue
        if domain in PARENTS and not name.lower().startswith(("ww", "wework", "wxwork")):
            continue
        path = str(row.get("path") or "/")
        if not path.startswith("/") or re.search(r"[\r\n;]", path):
            continue
        expires = row.get("expirationDate", row.get("expires"))
        try:
            expires = float(expires) if expires is not None else -1
            if not math.isfinite(expires) or (expires != -1 and expires <= now):
                continue
        except (ValueError, TypeError, OverflowError):
            continue
        item = {
            "name": name,
            "value": value,
            "domain": domain if host_only else "." + domain,
            "path": path,
            "secure": bool(row.get("secure", True)),
            "expires": int(expires),
            "httpOnly": bool(row.get("httpOnly", False)),
        }
        same = str(row.get("sameSite", "")).lower()
        if same in {"strict", "lax", "none", "no_restriction"}:
            item["sameSite"] = "None" if same == "no_restriction" else same.title()
        result[name, domain, path] = item
    return list(result.values())


def export_jar(jar) -> list[dict]:
    return normalize(
        {
            "name": c.name,
            "value": c.value,
            "domain": c.domain,
            "hostOnly": not c.domain_specified,
            "path": c.path,
            "secure": c.secure,
            "expires": c.expires,
            "httpOnly": c.has_nonstandard_attr("HttpOnly"),
            "sameSite": c.get_nonstandard_attr("SameSite", ""),
        }
        for c in jar
    )


def new_session(cookies=()) -> requests.Session:
    session = requests.Session()
    session.trust_env = False
    session.headers.update(
        {
            "User-Agent": UA,
            "Referer": ADMIN + "/frame",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
    )
    for row in normalize(cookies):
        domain = row["domain"]
        rest = {}
        if row["httpOnly"]:
            rest["HttpOnly"] = None
        if "sameSite" in row:
            rest["SameSite"] = row["sameSite"]
        session.cookies.set_cookie(
            Cookie(
                version=0,
                name=row["name"],
                value=row["value"],
                port=None,
                port_specified=False,
                domain=domain,
                domain_specified=domain.startswith("."),
                domain_initial_dot=domain.startswith("."),
                path=row["path"],
                path_specified=True,
                secure=row["secure"],
                expires=None if row["expires"] == -1 else row["expires"],
                discard=row["expires"] == -1,
                comment=None,
                comment_url=None,
                rest=rest,
            )
        )
    return session
