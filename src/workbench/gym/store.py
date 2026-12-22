"""健身记录的 SQLite 存取。日期一律存 ISO YYYY-MM-DD。"""
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, day TEXT, kind TEXT, deload INTEGER);
CREATE TABLE IF NOT EXISTS sets(session_id INTEGER, exercise_id TEXT, set_no INTEGER,
                                weight REAL, reps INTEGER, pain INTEGER);
CREATE TABLE IF NOT EXISTS unavailable(exercise_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS resumed(muscle TEXT PRIMARY KEY, day TEXT);
-- 12-12 教练模型 W1：练完的 10 秒反馈、当天处方快照（DPO 的「计划 vs 实际」）
CREATE TABLE IF NOT EXISTS feedback(session_id INTEGER PRIMARY KEY, rpe INTEGER, state TEXT, note TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS plan_log(day TEXT, kind TEXT, source TEXT, plan TEXT, at TEXT, PRIMARY KEY(day, kind));
-- 12-22 懂人的教练（gym/coach.py）
CREATE TABLE IF NOT EXISTS coach_msgs(id INTEGER PRIMARY KEY, at TEXT, who TEXT, text TEXT, card TEXT);
CREATE TABLE IF NOT EXISTS coach_memory(id INTEGER PRIMARY KEY, at TEXT, kind TEXT, text TEXT, avoid TEXT,
                                        deleted INTEGER NOT NULL DEFAULT 0,  -- 0 = 还记着；忘掉了 = 忘掉以后第一条对话的编号
                                        forgot TEXT);
CREATE TABLE IF NOT EXISTS coach_pain(id INTEGER PRIMARY KEY, day TEXT, region TEXT, healed TEXT);
CREATE TABLE IF NOT EXISTS coach_edits(id INTEGER PRIMARY KEY, at TEXT, day TEXT, kind TEXT, after_sid INTEGER,
                                       body TEXT, undone INTEGER NOT NULL DEFAULT 0);  -- undone：第几次「回到原计划」撤掉的，0 = 还管用
CREATE TABLE IF NOT EXISTS coach_spend(id INTEGER PRIMARY KEY, at TEXT, model TEXT, input INTEGER, output INTEGER,
                                       cache_read INTEGER, cache_write INTEGER, usd REAL, outcome TEXT);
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


class Stale(Exception):
    """网页读完以后那天的组又变了（别的设备刚存过）：不能照旧的整项替换，叫它重读。"""


def save_session(db: sqlite3.Connection, day: date, kind: str, deload: bool, sets: list[SetLog], finish: bool = False,
                 cleared: list[str] | None = None, seen: list[SetLog] | None = None) -> tuple[int | None, bool]:
    """网页存的是整节课：同一天同一计划已有就按动作整项换掉，一模一样就不动（超时重存不会记两次）。返回 (节 id, 有没有变)。
    cleared：撤到 0 组的动作；一组都不剩时整节删掉，空的一节会被当成练过。seen：网页交之前读到的组，对不上就抛 Stale。"""
    ids = {s.exercise_id for s in sets} | set(cleared or [])
    with db:
        db.execute("BEGIN IMMEDIATE")  # 对的和改的是同一份，中间别的设备插不进来
        old = db.execute("SELECT id, deload FROM sessions WHERE day=? AND kind=? ORDER BY id DESC",
                         (day.isoformat(), kind)).fetchone()
        have = [s for s in _sets(db, old[0]) if s.exercise_id in ids] if old else []
        if seen is not None and _key(have) != _key(s for s in seen if s.exercise_id in ids):
            raise Stale
        if old is None:
            if not sets:
                return None, False
            sid = db.execute("INSERT INTO sessions(day, kind, deload, finished) VALUES(?,?,?,?)",
                             (day.isoformat(), kind, int(deload), int(finish))).lastrowid
        else:
            sid = old[0]
            done = finish and db.execute("UPDATE sessions SET finished = 1 WHERE id = ? AND finished = 0", (sid,)).rowcount > 0
            if have == list(sets) and bool(old[1]) == deload:
                return sid, done  # 组没变、只是这次点了结束，也算变了
            db.execute("UPDATE sessions SET deload=? WHERE id=?", (int(deload), sid))
            # 只换网页这次交上来的动作；对话框里另记的动作不删（12-01 审计）
            db.executemany("DELETE FROM sets WHERE session_id=? AND exercise_id=?", [(sid, e) for e in ids])
        db.executemany("INSERT INTO sets VALUES(?,?,?,?,?,?)",
                       [(sid, s.exercise_id, s.set_no, s.weight, s.reps, int(s.pain)) for s in sets])
        if not sets and not _sets(db, sid):
            db.execute("DELETE FROM sessions WHERE id=?", (sid,))
            # SQLite 会把删掉的最大号再发给下一节：旧反馈别挂过去，教练给「下一次」的改动也别把它当成改之前那节
            db.execute("DELETE FROM feedback WHERE session_id=?", (sid,))
            db.execute("UPDATE coach_edits SET after_sid = after_sid - 1 WHERE after_sid = ?", (sid,))
    return sid, True


def _key(sets) -> list[tuple]:
    return sorted((s.exercise_id, s.set_no, s.weight, s.reps, s.pain) for s in sets)


def _sets(db: sqlite3.Connection, sid: int) -> list[SetLog]:
    return [SetLog(e, n, w, r, bool(p)) for e, n, w, r, p in db.execute(
        "SELECT exercise_id, set_no, weight, reps, pain FROM sets WHERE session_id=? ORDER BY rowid", (sid,))]


def finish_one(db: sqlite3.Connection, sid: int) -> bool:
    with db:
        return db.execute("UPDATE sessions SET finished = 1 WHERE id = ? AND finished = 0", (sid,)).rowcount > 0


def session_sets(db: sqlite3.Connection, sid: int) -> list[SetLog]:
    return [SetLog(e, n, w, r, bool(p)) for e, n, w, r, p in db.execute(
        "SELECT exercise_id, set_no, weight, reps, pain FROM sets WHERE session_id=? ORDER BY exercise_id, set_no", (sid,))]


def sessions_on(db: sqlite3.Connection, day: date) -> list[tuple[int, str]]:
    return db.execute("SELECT id, kind FROM sessions WHERE day = ? ORDER BY id", (day.isoformat(),)).fetchall()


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


def save_feedback(db: sqlite3.Connection, sid: int, rpe: int | None, state: str | None, note: str = "") -> None:
    """同一节再交一次就覆盖。只说了一句话、没点状态（state None）：只换备注，之前点过的状态留着。"""
    with db:
        if state is None and db.execute("UPDATE feedback SET note = ?, rpe = COALESCE(?, rpe), at = ? WHERE session_id = ?",
                                        (note, rpe, datetime.now().isoformat(timespec="seconds"), sid)).rowcount:
            return
        db.execute("INSERT OR REPLACE INTO feedback VALUES(?,?,?,?,?)",
                   (sid, rpe, state, note, datetime.now().isoformat(timespec="seconds")))


def last_session_id(db: sqlite3.Connection, day: date) -> int | None:
    r = db.execute("SELECT id FROM sessions WHERE day = ? ORDER BY id DESC LIMIT 1", (day.isoformat(),)).fetchone()
    return r[0] if r else None


def last_feedback(db: sqlite3.Connection, today: date, within: int = 3) -> dict | None:
    """today 之前 within 天内最近一节的反馈；最近那节没填就是 None（不往更早翻）。"""
    r = db.execute("SELECT s.day, f.rpe, f.state, f.note, f.session_id FROM sessions s LEFT JOIN feedback f ON f.session_id = s.id "
                   "WHERE s.day < ? AND s.day >= ? ORDER BY s.day DESC, s.id DESC LIMIT 1",
                   (today.isoformat(), (today - timedelta(days=within)).isoformat())).fetchone()
    return {"day": r[0], "rpe": r[1], "state": r[2], "note": r[3]} if r and r[4] is not None else None


def feedback_due(db: sqlite3.Connection, today: date) -> dict | None:
    """今天或昨天练完的最后一节还没反馈：{day, kind}。"""
    r = db.execute(f"SELECT s.day, s.kind, f.session_id FROM sessions s LEFT JOIN feedback f ON f.session_id = s.id "
                   f"WHERE s.day BETWEEN ? AND ? AND {DONE} ORDER BY s.day DESC, s.id DESC LIMIT 1",
                   ((today - timedelta(days=1)).isoformat(), today.isoformat(), today.isoformat())).fetchone()
    return {"day": r[0], "kind": r[1]} if r and r[2] is None else None


# ---- 教练：改动、记忆、疼。next_session 每次都读；写的那几个不自己提交，由 coach.py 一起提交或一起撤 ----
def coach_edit(db: sqlite3.Connection, today: date, day: date, kind: str, open_sid: int | None) -> dict | None:
    """这一节用哪份改动：认日期的只管那一天；没写日期的（后面几天）管到那天练完为止，休息和有氧另有到期日。"""
    for eday, sid, at, text in db.execute(
            "SELECT day, after_sid, at, body FROM coach_edits WHERE kind = ? AND undone = 0 ORDER BY id DESC", (kind,)):
        edit = json.loads(text)
        if eday:
            if eday == day.isoformat():
                return _hush(db, edit)
        elif (open_sid is None or open_sid > sid) and day.isoformat() <= (edit.get("until") or "9") and not _used(db, today, kind, sid, at):
            return _hush(db, edit)  # open_sid：正在练的这节开得更早，改动是给下一次的
    return None


def _hush(db: sqlite3.Connection, edit: dict) -> dict:
    """忘掉之前存的改动照样管用，但写的原因不再给任何人看（里面可能提到忘掉的内容）。"""
    return {**edit, "why": "", "notes": []} if edit["msg"] < forgotten(db)[0] else edit


def _used(db: sqlite3.Connection, today: date, kind: str, sid: int, at: str) -> bool:
    # day >= at：断网补存进来的前几天号更大，但那时还没有这次改动
    return db.execute(f"SELECT 1 FROM sessions WHERE kind = ? AND id > ? AND day >= ? AND {DONE}",
                      (kind, sid, at[:10], today.isoformat())).fetchone() is not None


def coach_edited(db: sqlite3.Connection, today: date) -> bool:
    """还有没有管用的改动（「回到原计划」要不要露出来）。"""
    t = today.isoformat()
    for day, kind, sid, at, text in db.execute("SELECT day, kind, after_sid, at, body FROM coach_edits WHERE undone = 0").fetchall():
        if day:
            if day > t or day == t and not db.execute("SELECT 1 FROM sessions WHERE kind = ? AND day = ? AND finished = 1", (kind, t)).fetchone():
                return True
        elif t <= (json.loads(text).get("until") or "9") and not _used(db, today, kind, sid, at):
            return True
    return False


def coach_kind(db: sqlite3.Connection, day: date) -> str | None:
    """这一天有写明日期的改动：是给第几天（d1–d5）改的。"""
    r = db.execute("SELECT kind FROM coach_edits WHERE day = ? AND undone = 0 ORDER BY id DESC LIMIT 1", (day.isoformat(),)).fetchone()
    return r and r[0]


def add_coach_edit(db: sqlite3.Connection, day: date | None, kind: str, edit: dict) -> None:
    db.execute("INSERT INTO coach_edits(at, day, kind, after_sid, body) VALUES(?,?,?,(SELECT COALESCE(MAX(id), 0) FROM sessions),?)",
               (datetime.now().isoformat(timespec="seconds"), day and day.isoformat(), kind, json.dumps(edit, ensure_ascii=False)))


def coach_memory(db: sqlite3.Connection) -> list[dict]:
    """没被忘掉的。发给 AI、排计划、页面都只走这里。"""
    return [{"id": i, "day": at[:10], "kind": k, "text": t, "avoid": json.loads(a)} for i, at, k, t, a in db.execute(
        "SELECT id, at, kind, text, avoid FROM coach_memory WHERE deleted = 0 ORDER BY id")]


def coach_pains(db: sqlite3.Connection, today: date) -> list[dict]:
    """还没好的疼。没说清部位的（unknown）和头疼这类（other）只管当天。"""
    return [{"id": i, "day": d, "region": r} for i, d, r in db.execute(
        "SELECT id, day, region FROM coach_pain WHERE healed IS NULL AND (region NOT IN ('unknown', 'other') OR day = ?) ORDER BY id",
        (today.isoformat(),))]


def heal(db: sqlite3.Connection, region: str, muscles: list[str], day: date) -> None:
    db.execute("UPDATE coach_pain SET healed = ? WHERE region = ? AND healed IS NULL", (day.isoformat(), region))
    db.executemany("INSERT OR REPLACE INTO resumed VALUES(?,?)", [(m, day.isoformat()) for m in muscles])  # 逐组勾的疼也一起清
    # 疼的时候存的改动里没有那几个动作：一起撤掉，不然好了也回不来
    held = [i for i, b in db.execute("SELECT id, body FROM coach_edits WHERE undone = 0").fetchall() if region in json.loads(b).get("held", [])]
    db.executemany("UPDATE coach_edits SET undone = ? WHERE id = ?", [(n, i) for n in [_next_undo(db)] for i in held])


def _next_undo(db: sqlite3.Connection) -> int:
    return db.execute("SELECT COALESCE(MAX(undone), 0) + 1 FROM coach_edits").fetchone()[0]


def undo_coach(db: sqlite3.Connection, back: int) -> tuple[int, int]:
    """回到原计划：没撤的改动全撤。back = 把第几次撤掉的放回来。返回（动了几条, 这次的编号）。"""
    no = back or _next_undo(db)
    return db.execute("UPDATE coach_edits SET undone = ? WHERE undone = ?", (0, no) if back else (no, 0)).rowcount, no


def forget(db: sqlite3.Connection, mid: int, back: bool = False) -> bool:
    """忘掉一条（只打标记，能撤销；打了标记就不再发给 AI、不再影响计划）。"""
    mark = (0, None) if back else (next_msg(db), datetime.now().isoformat(timespec="seconds"))
    return db.execute("UPDATE coach_memory SET deleted = ?, forgot = ? WHERE id = ?", (*mark, mid)).rowcount > 0


def next_msg(db: sqlite3.Connection) -> int:
    return db.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM coach_msgs").fetchone()[0]


def forgotten(db: sqlite3.Connection) -> tuple[int, str]:
    """最近一次忘掉：（忘掉以后第一条对话的编号, 什么时候）。这之前的对话、备注、改动的原因都不发给 AI。"""
    return db.execute("SELECT COALESCE(MAX(deleted), 0), COALESCE(MAX(forgot), '') FROM coach_memory").fetchone()


def forget_until_now(db: sqlite3.Connection) -> None:
    """把最近一次忘掉往后挪到现在。"""
    db.execute("UPDATE coach_memory SET deleted = ?, forgot = ? WHERE deleted > 0 AND deleted = (SELECT MAX(deleted) FROM coach_memory)",
               (next_msg(db), datetime.now().isoformat(timespec="seconds")))


def coach_spent(db: sqlite3.Connection, month: str) -> float:
    return db.execute("SELECT COALESCE(SUM(usd), 0) FROM coach_spend WHERE at LIKE ?", (month + "%",)).fetchone()[0]
