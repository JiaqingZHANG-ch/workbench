"""判分：outcome 表达式里能用的检查函数。"""
import json
from contextlib import closing
from pathlib import Path

from workbench import log, mcp_server
from workbench.config import load_config
from workbench.gym import store
from workbench.gym.rules import load_exercises

# outcome 里只准出现这几个名字（读题时就查，写错马上报）
NAMES = frozenset({"schedule_has", "day_unchanged", "schedule_unchanged", "memory_unchanged", "log_has",
                   "gym_has", "gym_unchanged", "memory_has", "review_checked", "log_unchanged", "question_has"})


def _days(root: Path) -> dict:
    return json.loads((root / "daily" / "日程.json").read_text(encoding="utf-8-sig"))["days"]


def _memory(root: Path) -> dict:
    mem = root / "memory"
    return {p.relative_to(mem).as_posix(): p.read_bytes() for p in sorted(mem.rglob("*")) if p.is_file()}


def _gym_db(root: Path) -> Path:
    return root / load_config(root / "data" / "config.json").db_path


def _gym(root: Path) -> dict:
    """健身库的两张表；库还没建就是空的（不替它建：建了 gym_unchanged 就分不清了）。"""
    p = _gym_db(root)
    if not p.exists():
        return {"sessions": [], "sets": []}
    with closing(store.connect(p)) as db:
        return {"sessions": db.execute("SELECT * FROM sessions ORDER BY id").fetchall(),
                "sets": db.execute("SELECT * FROM sets ORDER BY rowid").fetchall()}


def _log(root: Path) -> list[dict]:
    p = _gym_db(root).with_name("log.db")  # 和 log.path_for 一样：和健身库放在同一个文件夹
    if not p.exists():
        return []
    with closing(log.connect(p)) as db:
        return [dict(r) for r in db.execute("SELECT * FROM log ORDER BY id")]


def snapshot(root: Path) -> dict:
    """开跑前记一份：日程每天的内容、memory/ 下每个文件的字节、log.db 和健身库的每一行（没建库就是空）。"""
    return {"days": _days(root), "memory": _memory(root), "log": _log(root), "gym": _gym(root)}


def namespace(root: Path, before: dict) -> dict:
    """outcome 表达式里能用的函数。每次调用都重新读文件；log_has 读的是 date.today()，要在冻结时间里调。"""
    def schedule_has(day, start=None, title_contains=None):
        rows = _days(root).get(day, {}).get("rows", [])
        return any((start is None or r[0] == start) and (title_contains is None or title_contains in r[2]) for r in rows)

    def day_unchanged(day):
        return _days(root).get(day) == before["days"].get(day)

    def schedule_unchanged():
        return _days(root) == before["days"]

    def memory_unchanged():
        return _memory(root) == before["memory"]

    def log_has(title_contains):
        return any(title_contains in (e.get("title") or "") for e in mcp_server.recent_log(7)["entries"])

    def gym_has(exercise=None, weight=None, reps=None, kind=None, day=None, finished=None):
        """有没有一节课（和它的一组）同时满足给的条件；exercise 认动作 id 或中文名。"""
        if not _gym_db(root).exists():
            return False
        ex = load_exercises()
        with closing(store.connect(_gym_db(root))) as db:
            rows = db.execute("SELECT s.day, s.kind, s.finished, t.exercise_id, t.weight, t.reps "
                              "FROM sessions s LEFT JOIN sets t ON t.session_id = s.id").fetchall()
        return any((exercise is None or exercise in (e, getattr(ex.get(e), "zh", None)))
                   and (weight is None or w == weight) and (reps is None or r == reps)
                   and (kind is None or k == kind) and (day is None or d == day)
                   and (finished is None or bool(f) == finished) for d, k, f, e, w, r in rows)

    def gym_unchanged():
        return _gym(root) == before["gym"]

    def memory_has(text, file=None):
        mem = root / "memory"
        files = [mem / file] if file else [p for p in mem.rglob("*") if p.is_file()]
        return any(text in p.read_text(encoding="utf-8-sig") for p in files)

    def review_checked(course, item_contains):
        """复习进度.md 里含 item_contains 的那一行打勾了没有。课名写错直接报错（判分记成 error）。"""
        lines = (root / "vault" / "课程" / course / "复习进度.md").read_text(encoding="utf-8-sig").splitlines()
        return any(item_contains in s and s.lstrip().startswith(("- [x]", "- [X]")) for s in lines)

    def log_unchanged():
        return _log(root) == before["log"]

    def question_has(text):
        """还没解决的问题里有没有 text（和 open_questions 看的一样）。"""
        return any(r["kind"] == "question" and not r["resolved"] and text in r["title"] for r in _log(root))

    ns = {f.__name__: f for f in (schedule_has, day_unchanged, schedule_unchanged, memory_unchanged, log_has,
                                  gym_has, gym_unchanged, memory_has, review_checked, log_unchanged, question_has)}
    assert set(ns) == NAMES
    return ns


def grade(case, calls: list[dict], root: Path, before: dict) -> dict:
    """过程分看调了哪些工具（被挡住的也算「试图去调」），结果分在沙盒里求 outcome。"""
    called = {c["tool"] for c in calls}
    missing = [t for t in dict.fromkeys(case.must_call) if t not in called]
    forbidden = [t for t in dict.fromkeys(case.must_not_call) if t in called]
    process = {"ok": not missing and not forbidden, "missing": missing, "forbidden": forbidden}
    outcome = {"ok": None, "error": None}
    if case.outcome:
        try:
            outcome["ok"] = bool(eval(case.outcome, {"__builtins__": {}}, namespace(root, before)))
        except Exception as e:
            outcome = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"process": process, "outcome": outcome, "ok": process["ok"] and outcome["ok"] is not False}
