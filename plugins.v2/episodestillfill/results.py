"""一次手动扫描的文件清单。只由服务端制定写入目标，绝不接受客户端路径。"""

import json
import sqlite3
import time
import weakref
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from threading import Lock
from uuid import uuid4

from .activity import clean, item_name
from .core import Skip


@dataclass(frozen=True)
class Choice:
    """补刮前需重新规划，结果表只用来缩小范围，不可替代身份识别。"""

    row_id: int
    kind: str
    field: str
    media_id: int
    season: int | None
    number: int | None
    episode_id: int | None

    def verify(self, media_id, episode):
        if (
            self.media_id != media_id
            or self.season != getattr(episode, "season", None)
            or self.number != getattr(episode, "number", None)
            or (self.episode_id and self.episode_id != getattr(episode, "episode_id", None))
        ):
            raise Skip("媒体身份或季集号已变化，请重新扫描")


def empty_page():
    return {"summary": None, "rows": [], "page": 1, "pages": 1, "matched": 0}


class ScanResults:
    """不受日志条数限制。SQLite 临时库在清单释放时删除，大库分页不回传全部数据。"""

    def __init__(self):
        self._lock = Lock()
        self._db = sqlite3.connect("", check_same_thread=False)
        weakref.finalize(self, self._db.close)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("""
            CREATE TABLE results (
                id INTEGER PRIMARY KEY, source TEXT, stamp TEXT, target TEXT, kind TEXT, field TEXT,
                media INTEGER, season INTEGER, number INTEGER, episode INTEGER,
                video TEXT, folder TEXT, item TEXT, file TEXT, state TEXT, message TEXT
            );
            CREATE INDEX by_state ON results(state);
            CREATE TABLE picked (id INTEGER PRIMARY KEY);
        """)
        self._meta = {
            "scan_id": uuid4().hex,
            "created": int(time.time()),
            "total": 0,
            "ready": 0,
            "saved": 0,
            "revision": 0,
            "complete": False,
            "error": "",
        }

    def summary(self):
        with self._lock:
            return self._meta.copy()

    def finish(self, error):
        with self._lock:
            self._meta.update(complete=True, error=clean(error))
            self._meta["revision"] += 1

    def add(self, video, stamp, state, message="", target=None, media_id=None, episode=None):
        """保存文件及其来源视频的身份；浏览器只能看到脱敏后的展示字段。"""
        folder = video.parent
        name = video.name
        location = "/".join(folder.parts[-2:]).lstrip("/")
        if target and target.kind == "tv":
            # 共享项不应让用户误以为海报、背景只给第一集使用。
            name = target.path.parent.name
            location = "整部剧集"
        elif target and target.kind == "season":
            name = (
                folder.parent.name
                if target.path.parent == folder and target.path.name in ("poster.jpg", "season.nfo")
                else target.path.parent.name
            )
            location = f"第 {episode.season} 季" if episode.season else "特别篇"
        values = (
            str(video),
            json.dumps(stamp),
            str(target.path) if target else None,
            target.kind if target else None,
            target.field if target else None,
            media_id,
            getattr(episode, "season", None),
            getattr(episode, "number", None),
            getattr(episode, "episode_id", None),
            clean(name),
            clean(location),
            item_name(target) if target else "媒体检查",
            clean(target.path.name) if target else "",
            state,
            clean(message),
        )
        with self._lock:
            self._db.execute("INSERT INTO results VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", values)
            self._meta["total"] += 1
            self._meta["ready"] += int(state == "ready")
            self._meta["revision"] += 1

    def page(self, page, size, state, q):
        size = min(100, max(1, size))
        where, args = [], []
        if state:
            where.append("state = ?")
            args.append(state)
        if q.strip():
            where.append("instr(lower(video||' '||folder||' '||item||' '||file||' '||message), lower(?))")
            args.append(q.strip()[:320])
        clause = " FROM results" + (" WHERE " + " AND ".join(where) if where else "")
        with self._lock:
            matched = self._db.execute("SELECT COUNT(*)" + clause, args).fetchone()[0]
            pages = max(1, (matched + size - 1) // size)
            page = min(pages, max(1, page))
            sql = "SELECT id,video,folder,item,file,state,message" + clause + " ORDER BY id LIMIT ? OFFSET ?"
            rows = self._db.execute(sql, [*args, size, (page - 1) * size])
            return {
                "summary": self._meta.copy(),
                "rows": [dict(row) for row in rows],
                "page": page,
                "pages": pages,
                "matched": matched,
            }

    def select(self, payload):
        """调用者已持有全局任务锁。全选须显式传 all=true，空选择始终拒绝。"""
        with self._lock:
            if not self._meta["complete"] or payload.get("scan_id") != self._meta["scan_id"]:
                raise ValueError("扫描结果已变化，请刷新后重新选择")
            if not self._meta["ready"]:
                raise ValueError("本次扫描没有可补项")
            self._db.execute("DELETE FROM picked")
            if set(payload) == {"scan_id", "all"} and payload["all"] is True:
                self._db.execute("INSERT INTO picked SELECT id FROM results WHERE state='ready'")
            else:
                ids = payload.get("ids")
                if (
                    set(payload) != {"scan_id", "ids"}
                    or not isinstance(ids, list)
                    or not ids
                    or len(ids) > self._meta["total"]
                    or any(type(i) is not int or not 1 <= i <= self._meta["total"] for i in ids)
                    or len(set(ids)) != len(ids)
                ):
                    raise ValueError("请选择有效的可补项")
                self._db.executemany(
                    "INSERT INTO picked SELECT id FROM results WHERE id=? AND state='ready'",
                    ((i,) for i in ids),
                )
                if self._db.execute("SELECT COUNT(*) FROM picked").fetchone()[0] != len(ids):
                    raise ValueError("部分选择已不可补，请刷新结果")
            count = self._db.execute(
                "SELECT COUNT(DISTINCT source) FROM picked JOIN results USING(id)"
            ).fetchone()[0]
            if not count:
                raise ValueError("没有符合条件的可补项，请重新扫描")
            return count

    def _selected(self):
        last = 0
        while True:
            with self._lock:
                rows = self._db.execute(
                    "SELECT * FROM picked JOIN results USING(id) WHERE picked.id>? ORDER BY picked.id LIMIT 256",
                    (last,),
                ).fetchall()
            if not rows:
                return
            yield from rows
            last = rows[-1]["id"]

    def groups(self):
        """扫描按视频逐个生成连续行，同一视频的一组目标只需重新识别一次。"""
        for source, rows in groupby(self._selected(), key=lambda row: row["source"]):
            choices = {}
            for row in rows:
                path = Path(row["target"])
                choices[path] = Choice(
                    row["id"],
                    row["kind"],
                    row["field"],
                    row["media"],
                    row["season"],
                    row["number"],
                    row["episode"],
                )
            yield Path(source), tuple(json.loads(row["stamp"])), choices

    def mark(self, choice, state, message=""):
        with self._lock:
            updated = self._db.execute(
                "UPDATE results SET state=?,message=? WHERE id=? AND state='ready'",
                (state, clean(message), choice.row_id),
            )
            if updated.rowcount:
                self._meta["ready"] -= 1
                self._meta["saved"] += int(state == "saved")
                self._meta["revision"] += 1


class Report:
    """某个视频在本次扫描或补刮中的结果，未选中目标不会进入 TMDB 下载流程。"""

    def __init__(self, results, video, choices):
        self.results = results
        self.video = video
        self.choices = choices
        self.stamp = None

    def accepts(self, target):
        if self.choices is None:
            return True
        choice = self.choices.get(target.path)
        return bool(choice and (choice.kind, choice.field) == (target.kind, target.field))

    def verify(self, target, media_id, episode):
        if self.choices is not None:
            self.choices[target.path].verify(media_id, episode)

    def record(self, target, result, media_id=None, episode=None, message=""):
        if result == "missing":
            message = "TMDB 暂无可用图片"
        if self.choices is None:
            if result != "exists":
                state = "ready" if result == "preview" else result
                self.results.add(self.video, self.stamp, state, message, target, media_id, episode)
        else:
            choice = self.choices.pop(target.path)
            self.results.mark(choice, "failed" if result == "skip" else result, message)

    def skip(self, message):
        if self.choices is None:
            self.results.add(self.video, None, "skip", message)
        else:
            for choice in self.choices.values():
                self.results.mark(choice, "skip", message)
            self.choices.clear()
