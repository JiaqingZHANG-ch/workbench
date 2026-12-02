"""完成记录和不会的问题。网页上点「完成」、知识库里的 Claude 会话通过 MCP 记一笔，都写进 data/log.db。
单独一个库文件：变动只推 "log"，不会让健身页跟着刷新。"""
import sqlite3
from datetime import date, datetime
from pathlib import Path

SCHEMA = """CREATE TABLE IF NOT EXISTS log(
 id INTEGER PRIMARY KEY, at TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
 start TEXT, course TEXT, note TEXT, source TEXT NOT NULL, resolved INTEGER NOT NULL DEFAULT 0)"""
KINDS = ("done", "question", "change")  # change：日程被改了一次（title 是那句说明，note 是用户说的原因）


def path_for(cfg) -> Path:
    return Path(cfg.db_path).with_name("log.db")


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=5)  # 网页和 MCP 两个进程都会写：撞上锁就等一会儿
    db.row_factory = sqlite3.Row
    db.execute(SCHEMA)
    return db


def norm(s: str) -> str:
    return " ".join(s.split())  # 网页那边用同一条规则比对标题


def add(db, kind: str, title: str, day: date, *, start: str | None = None, course: str | None = None,
        note: str | None = None, source: str = "web") -> int:
    """记一笔，返回 id。同一天同一件事（开始时间 + 标题）重复点完成只算一次。"""
    title = norm(title or "")
    if kind not in KINDS or not title:
        raise ValueError("kind 只能是 done / question / change，标题不能为空")
    with db:
        db.execute("BEGIN IMMEDIATE")  # 查和插在同一把写锁里：手机上连点两下「完成」不会两个都查到「没有」
        if kind == "done":
            row = db.execute("SELECT id FROM log WHERE kind='done' AND day=? AND title=? AND start IS ?",
                             (day.isoformat(), title, start)).fetchone()
            if row:
                return row[0]
        cur = db.execute("INSERT INTO log(at, day, kind, title, start, course, note, source) VALUES(?,?,?,?,?,?,?,?)",
                         (datetime.now().astimezone().isoformat(timespec="seconds"), day.isoformat(), kind, title,
                          start, course, note, source))
    return cur.lastrowid


def undo_done(db, day: date, title: str, start: str | None = None) -> int:
    with db:
        return db.execute("DELETE FROM log WHERE kind='done' AND day=? AND title=? AND start IS ?",
                          (day.isoformat(), norm(title), start)).rowcount


def between(db, start: date, end: date) -> list[dict]:
    """完成记录和问题（不含 change）。"""
    rows = db.execute("SELECT * FROM log WHERE kind!='change' AND day BETWEEN ? AND ? ORDER BY day, at",
                      (start.isoformat(), end.isoformat()))
    return [dict(r) for r in rows]


def changes(db, start: date, end: date) -> list[dict]:
    rows = db.execute("SELECT * FROM log WHERE kind='change' AND day BETWEEN ? AND ? ORDER BY day, at",
                      (start.isoformat(), end.isoformat()))
    return [dict(r) for r in rows]


def open_questions(db, course: str | None = None) -> list[dict]:
    rows = db.execute("SELECT * FROM log WHERE kind='question' AND resolved=0 AND (? IS NULL OR course=?) ORDER BY at DESC",
                      (course, course))
    return [dict(r) for r in rows]


def course_of(db, qid: int) -> str | None:
    row = db.execute("SELECT course FROM log WHERE id=? AND kind='question'", (qid,)).fetchone()
    return row[0] if row else None


def resolve(db, qid: int) -> bool:
    with db:
        return db.execute("UPDATE log SET resolved=1 WHERE id=? AND kind='question'", (qid,)).rowcount == 1
