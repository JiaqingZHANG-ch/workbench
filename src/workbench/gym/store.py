"""健身记录的 SQLite 存取。日期一律存 ISO YYYY-MM-DD。"""
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, day TEXT, kind TEXT, deload INTEGER);
CREATE TABLE IF NOT EXISTS sets(session_id INTEGER, exercise_id TEXT, set_no INTEGER,
                                weight REAL, reps INTEGER, pain INTEGER);
CREATE TABLE IF NOT EXISTS unavailable(exercise_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS resumed(muscle TEXT PRIMARY KEY, day TEXT);
"""


@dataclass
class SetLog:
    exercise_id: str
    set_no: int
    weight: float
    reps: int
    pain: bool


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    if "finished" not in {r[1] for r in db.execute("PRAGMA table_info(sessions)")}:  # 12-01：点了「结束训练」才算练完
        db.execute("ALTER TABLE sessions ADD COLUMN finished INTEGER NOT NULL DEFAULT 0")
        db.commit()
    return db


# 「这次练完了」只看这一处（用户 12-01）：自己点了结束训练，或者那天已经过去（过去的没法再接着练）。
# 今天记了组、还没点结束 = 还在练：轮换不往后走、训练环不打勾、页面停在这一次。
DONE = "(finished = 1 OR day < ?)"


def done_between(db: sqlite3.Connection, start: date, end: date, today: date) -> list[tuple[date, str, bool]]:
    rows = db.execute(f"SELECT day, kind, deload FROM sessions WHERE day BETWEEN ? AND ? AND {DONE} ORDER BY day, id",
                      (start.isoformat(), end.isoformat(), today.isoformat()))
    return [(date.fromisoformat(d), k, bool(dl)) for d, k, dl in rows]


def last_done_kind(db: sqlite3.Connection, today: date) -> str | None:
    r = db.execute(f"SELECT kind FROM sessions WHERE {DONE} ORDER BY day DESC, id DESC LIMIT 1", (today.isoformat(),)).fetchone()
    return r[0] if r else None


def last_day_by_kind(db: sqlite3.Connection, today: date) -> dict[str, date]:
    """每一天（d1–d5）最后一次练完是哪天；没练过的不在里面。"""
    rows = db.execute(f"SELECT kind, MAX(day) FROM sessions WHERE {DONE} GROUP BY kind", (today.isoformat(),))
    return {k: date.fromisoformat(d) for k, d in rows}


def open_today(db: sqlite3.Connection, today: date) -> tuple[int, str] | None:
    """今天记了组、还没点结束的那一节 (id, kind)。"""
    r = db.execute("SELECT id, kind FROM sessions WHERE day = ? AND finished = 0 ORDER BY id DESC LIMIT 1",
                   (today.isoformat(),)).fetchone()
    return (r[0], r[1]) if r else None


def finish(db: sqlite3.Connection, day: date, done: bool = True) -> int:
    """把这一天的训练标成练完（done=False 是撤销）。返回改了几节；那天没记过组就是 0。"""
    with db:
        return db.execute("UPDATE sessions SET finished = ? WHERE day = ?", (int(done), day.isoformat())).rowcount


def log_session(db: sqlite3.Connection, day: date, kind: str, deload: bool, sets: list[SetLog]) -> int:
    with db:
        sid = db.execute("INSERT INTO sessions(day, kind, deload) VALUES(?,?,?)",
                         (day.isoformat(), kind, int(deload))).lastrowid
        db.executemany("INSERT INTO sets VALUES(?,?,?,?,?,?)",
                       [(sid, s.exercise_id, s.set_no, s.weight, s.reps, int(s.pain)) for s in sets])
    return sid


def save_session(db: sqlite3.Connection, day: date, kind: str, deload: bool, sets: list[SetLog],
                 finish: bool = False) -> tuple[int, bool]:
    """网页存的是整节课：同一天同一计划已有就整节换掉，一模一样就不动（超时重存不会记两次）。返回 (节 id, 有没有变)。"""
    old = db.execute("SELECT id, deload FROM sessions WHERE day=? AND kind=? ORDER BY id DESC",
                     (day.isoformat(), kind)).fetchone()
    if old is None:
        sid = log_session(db, day, kind, deload, sets)
        if finish:
            with db:
                db.execute("UPDATE sessions SET finished = 1 WHERE id = ?", (sid,))
        return sid, True
    sid, ids = old[0], {s.exercise_id for s in sets}
    have = [SetLog(e, n, w, r, bool(p)) for e, n, w, r, p in db.execute(
        "SELECT exercise_id, set_no, weight, reps, pain FROM sets WHERE session_id=? ORDER BY rowid", (sid,))
        if e in ids]
    if have == list(sets) and bool(old[1]) == deload:
        if finish:  # 组没变、只是这次点了结束
            return sid, finish_one(db, sid)
        return sid, False
    with db:  # 只换网页这次交上来的动作；对话框里另记的动作不删（12-01 审计）
        db.execute("UPDATE sessions SET deload=? WHERE id=?", (int(deload), sid))
        if finish:
            db.execute("UPDATE sessions SET finished = 1 WHERE id = ?", (sid,))
        db.executemany("DELETE FROM sets WHERE session_id=? AND exercise_id=?", [(sid, e) for e in ids])
        db.executemany("INSERT INTO sets VALUES(?,?,?,?,?,?)",
                       [(sid, s.exercise_id, s.set_no, s.weight, s.reps, int(s.pain)) for s in sets])
    return sid, True


def finish_one(db: sqlite3.Connection, sid: int) -> bool:
    with db:
        return db.execute("UPDATE sessions SET finished = 1 WHERE id = ? AND finished = 0", (sid,)).rowcount > 0


def session_sets(db: sqlite3.Connection, sid: int) -> list[SetLog]:
    return [SetLog(e, n, w, r, bool(p)) for e, n, w, r, p in db.execute(
        "SELECT exercise_id, set_no, weight, reps, pain FROM sets WHERE session_id=? ORDER BY exercise_id, set_no", (sid,))]


def history(db: sqlite3.Connection, exercise_id: str, limit: int = 3,
            before: date | None = None) -> list[list[SetLog]]:
    """before：只看这一天之前（不含）的课，用来还原"上周末"的状态。"""
    sids = [r[0] for r in db.execute(
        "SELECT DISTINCT s.id FROM sessions s JOIN sets t ON t.session_id = s.id "
        "WHERE t.exercise_id = ? AND s.day < ? AND s.deload = 0 ORDER BY s.day DESC, s.id DESC LIMIT ?",
        (exercise_id, (before or date.max).isoformat(), limit))]
    return [[SetLog(e, n, w, r, bool(p)) for e, n, w, r, p in db.execute(
        "SELECT exercise_id, set_no, weight, reps, pain FROM sets "
        "WHERE session_id = ? AND exercise_id = ? ORDER BY set_no", (sid, exercise_id))] for sid in sids]


def mark_unavailable(db: sqlite3.Connection, exercise_id: str) -> None:
    with db:
        db.execute("INSERT OR IGNORE INTO unavailable VALUES(?)", (exercise_id,))


def resume(db: sqlite3.Connection, muscle: str, day: date) -> None:
    """E3：用户说"已好了"——这天（含）之前的痛不再算。"""
    with db:
        db.execute("INSERT OR REPLACE INTO resumed VALUES(?,?)", (muscle, day.isoformat()))


def resumed(db: sqlite3.Connection) -> dict[str, str]:
    return dict(db.execute("SELECT muscle, day FROM resumed"))


def unavailable(db: sqlite3.Connection) -> set[str]:
    return {r[0] for r in db.execute("SELECT exercise_id FROM unavailable")}


def sessions_between(db: sqlite3.Connection, start: date, end: date) -> list[tuple[date, str, bool]]:
    rows = db.execute("SELECT day, kind, deload FROM sessions WHERE day BETWEEN ? AND ? ORDER BY day, id",
                      (start.isoformat(), end.isoformat()))
    return [(date.fromisoformat(d), k, bool(dl)) for d, k, dl in rows]


def first_day(db: sqlite3.Connection) -> date | None:
    d = db.execute("SELECT MIN(day) FROM sessions").fetchone()[0]
    return date.fromisoformat(d) if d else None
