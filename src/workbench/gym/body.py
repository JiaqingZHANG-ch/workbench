"""减脂目标工程：目标、体重、喝水、Apple Watch 每日汇总，和由它们算出的每天目标、四个环、自动调整。
规则见 docs/superpowers/specs/2026-11-29-fitness-goal-design.md「规则」「今天的四个环」。日期一律存 ISO YYYY-MM-DD。"""
import math
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from workbench.gym import store
from workbench.schedule import load_day

SCHEMA = """
CREATE TABLE IF NOT EXISTS body_goal(id INTEGER PRIMARY KEY CHECK(id=1), height_cm REAL, age INTEGER, sex TEXT,
    start_day TEXT, start_kg REAL, target_lo REAL, target_hi REAL, end_day TEXT, bottle_ml INTEGER);
CREATE TABLE IF NOT EXISTS body_weight(day TEXT PRIMARY KEY, kg REAL, source TEXT);
CREATE TABLE IF NOT EXISTS body_water(id INTEGER PRIMARY KEY, day TEXT, ml INTEGER, at TEXT);
CREATE TABLE IF NOT EXISTS body_adjust(week TEXT PRIMARY KEY, day TEXT, delta INTEGER, reason TEXT);
CREATE TABLE IF NOT EXISTS health_daily(day TEXT, metric TEXT, value REAL, PRIMARY KEY(day, metric));
CREATE TABLE IF NOT EXISTS health_samples(uid TEXT PRIMARY KEY, metric TEXT, start TEXT, end TEXT, value REAL);
CREATE TABLE IF NOT EXISTS health_workouts(id TEXT PRIMARY KEY, name TEXT, start TEXT, end TEXT,
    duration_s REAL, kcal REAL, avg_hr REAL);
"""
GOAL_KEYS = ("height_cm", "age", "sex", "start_day", "start_kg", "target_lo", "target_hi", "end_day", "bottle_ml")
ADJUST_MIN, ADJUST_MAX, STEP = -600, 300, 150
SLEEP_TARGET, SLEEP_ENOUGH, MOVE_DEFAULT = 450, 420, 400


def connect(path: Path) -> sqlite3.Connection:
    db = store.connect(path)  # 同一个库：四个环要看今天存过的训练
    db.executescript(SCHEMA)
    return db


def _d(x) -> date:
    return date.fromisoformat(str(x))


def _round_to(x: float, n: int) -> int:
    return int(math.floor(x / n + 0.5) * n)


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def get_goal(db: sqlite3.Connection) -> dict | None:
    row = db.execute(f"SELECT {', '.join(GOAL_KEYS)} FROM body_goal WHERE id=1").fetchone()  # nosec B608 -- 列名是上面写死的常量
    return dict(zip(GOAL_KEYS, row)) if row else None


def set_goal(db: sqlite3.Connection, goal: dict) -> None:
    vals = [str(goal[k]) if k.endswith("_day") else goal[k] for k in GOAL_KEYS]
    old = get_goal(db)
    with db:
        if old and old["start_day"] != vals[GOAL_KEYS.index("start_day")]:
            db.execute("DELETE FROM body_adjust")  # 换了起点是重新开始：旧调整属于旧计划
        db.execute(f"INSERT OR REPLACE INTO body_goal(id, {', '.join(GOAL_KEYS)}) VALUES(1{', ?' * len(GOAL_KEYS)})", vals)


def weights(db: sqlite3.Connection, since: str | date = "") -> list[tuple[date, float, str]]:
    """since：只要这天及以后的（目标起点之前 Apple 健康补传的旧体重不算进走势和图）。"""
    return [(_d(d), kg, s) for d, kg, s in
            db.execute("SELECT day, kg, source FROM body_weight WHERE day >= ? ORDER BY day", (str(since),))]


def log_weight(db: sqlite3.Connection, day: date, kg: float, source: str = "manual") -> bool:
    """同一天手动的优先：health 不覆盖 manual。返回有没有改。"""
    old = db.execute("SELECT kg, source FROM body_weight WHERE day=?", (day.isoformat(),)).fetchone()
    if old == (kg, source) or (old and old[1] == "manual" and source != "manual"):
        return False
    with db:
        db.execute("INSERT OR REPLACE INTO body_weight VALUES(?,?,?)", (day.isoformat(), kg, source))
    return True


def water_ml(db: sqlite3.Connection, day: date) -> int:
    return db.execute("SELECT COALESCE(SUM(ml), 0) FROM body_water WHERE day=?", (day.isoformat(),)).fetchone()[0]


def add_water(db: sqlite3.Connection, day: date, ml: int) -> int:
    with db:
        db.execute("INSERT INTO body_water(day, ml, at) VALUES(?,?,?)",
                   (day.isoformat(), ml, datetime.now().isoformat(timespec="seconds")))
    return water_ml(db, day)


def undo_water(db: sqlite3.Connection, day: date) -> int:
    with db:
        db.execute("DELETE FROM body_water WHERE id=(SELECT MAX(id) FROM body_water WHERE day=?)", (day.isoformat(),))
    return water_ml(db, day)


def _mid(goal: dict) -> float:
    return (goal["target_lo"] + goal["target_hi"]) / 2


def _span(goal: dict) -> int:
    return (_d(goal["end_day"]) - _d(goal["start_day"])).days


def expected_kg(goal: dict, day: date) -> float:
    f = min(max((day - _d(goal["start_day"])).days / _span(goal), 0), 1) if _span(goal) > 0 else 1
    return goal["start_kg"] - (goal["start_kg"] - _mid(goal)) * f


def planned_rate(goal: dict) -> float:
    # 接口挡住了期限不在起点之后的目标；库里已有的坏行别让页面 500
    return (goal["start_kg"] - _mid(goal)) / (_span(goal) / 7) if _span(goal) > 0 else 0


def trend(weights: list[tuple], today: date) -> float | None:
    """最近 28 天的称重至少 3 次、首尾跨 ≥ 14 天，用最小二乘算每周掉多少 kg（正数是在掉）；不够返回 None。
    weights 是 [(日期, kg, ...)]。"""
    pts = [(w[0], w[1]) for w in weights if today - timedelta(days=28) <= w[0] <= today]
    if len(pts) < 3 or (max(d for d, _ in pts) - min(d for d, _ in pts)).days < 14:
        return None
    xs = [(d - today).days for d, _ in pts]
    mx, my = sum(xs) / len(xs), sum(kg for _, kg in pts) / len(pts)
    slope = sum((x - mx) * (kg - my) for x, (_, kg) in zip(xs, pts)) / sum((x - mx) ** 2 for x in xs)
    return -slope * 7


def latest_kg(db: sqlite3.Connection, goal: dict) -> float:
    # 只看起点以后：健康 App 会补传几年前的体重
    row = db.execute("SELECT kg FROM body_weight WHERE day >= ? ORDER BY day DESC LIMIT 1",
                     (str(goal["start_day"]),)).fetchone()
    return row[0] if row else goal["start_kg"]


def bmr(goal: dict, kg: float) -> float:
    """Mifflin-St Jeor。"""
    return 10 * kg + 6.25 * goal["height_cm"] - 5 * goal["age"] + (5 if goal["sex"] == "male" else -161)


def _daily(db: sqlite3.Connection, day: date, metric: str) -> float | None:
    row = db.execute("SELECT value FROM health_daily WHERE day=? AND metric=?", (day.isoformat(), metric)).fetchone()
    return row[0] if row else None


def sleep_minutes(db: sqlite3.Connection, day: date) -> int | None:
    v = _daily(db, day, "sleep_min")
    return None if v is None else round(v)


WEEK_METRICS = ("sleep_min", "steps", "active_kcal")


def seven_days(db: sqlite3.Connection, today: date) -> list[dict]:
    """近 7 天（含今天，旧的在前）的睡眠、步数、活动，给健身页的周图；那天没数据就是 None，不当 0。"""
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    got = {(d, m): v for d, m, v in db.execute(
        "SELECT day, metric, value FROM health_daily WHERE day BETWEEN ? AND ? AND metric IN (?, ?, ?)",
        (days[0].isoformat(), today.isoformat(), *WEEK_METRICS))}
    return [{"day": d.isoformat(), **{m: None if (v := got.get((d.isoformat(), m))) is None else round(v) for m in WEEK_METRICS}}
            for d in days]


def _gym_day(cfg, day: date) -> bool:
    d, _ = load_day(cfg, day)
    return bool(d and any(r[2].startswith("健身") for r in d.rows))


def _water_target(gym_day: bool) -> int:
    return 2500 + (500 if gym_day else 0)


def targets(db: sqlite3.Connection, goal: dict, today: date, gym_day: bool = False) -> dict:
    """gym_day：今天日程里有健身（多喝 500 ml）；summary 从日程里查好传进来。"""
    kg = latest_kg(db, goal)
    b = bmr(goal, kg)
    # 只看昨天往前 7 天：今天的活动还没完，拿进来会把平均拉低
    act = [r[0] for r in db.execute("SELECT value FROM health_daily WHERE metric='active_kcal' AND day BETWEEN ? AND ?",
                                    ((today - timedelta(days=7)).isoformat(), (today - timedelta(days=1)).isoformat()))]
    if len(act) >= 4:
        # Apple 的总消耗就是静息 + 活动，不再乘 1.1（那样会把吃饭的消耗多算一遍，目标偏高）
        tdee, basis, reasons = b + sum(act) / len(act), "watch", ["按 Apple Watch 近 7 天活动估每天消耗" if len(act) >= 7 else f"按 Apple Watch 近 7 天活动（只有 {len(act)} 天有数据）估每天消耗"]  # 7 天都有就不再写「（7 天）」
    else:
        tdee, basis, reasons = b * 1.5, "estimate", ["按一周练三次估每天消耗（估算）"]
    adj = db.execute("SELECT COALESCE(SUM(delta), 0) FROM body_adjust WHERE week <= ?",
                     (_monday(today).isoformat(),)).fetchone()[0]
    if adj:
        reasons.append(f"累计调整 {adj:+d} kcal")
    week = db.execute("SELECT delta, reason FROM body_adjust WHERE week=?", (_monday(today).isoformat(),)).fetchone()
    if week:
        reasons.append(f"本周 {week[0]:+d} kcal：{week[1]}")
    if gym_day:
        reasons.append("今天练，多喝 500 ml")
    floor = math.ceil(b / 50) * 50
    return {"kcal": max(_round_to(tdee - 500 + adj, 50), floor), "protein_g": _round_to(1.8 * kg, 5),
            "water_ml": _water_target(gym_day), "tdee": round(tdee), "basis": basis, "adjust_total": adj, "reasons": reasons}


def _ring(value, target, enough=None) -> dict:
    if value is None:
        return {"value": None, "target": target, "done": None, "state": "nodata"}
    done = value >= (target if enough is None else enough)
    return {"value": value, "target": target, "done": done, "state": "done" if done else "todo"}


def rings(db: sqlite3.Connection, cfg, goal: dict, today: date) -> dict:
    """四个环。done=None：没有 Apple Watch 数据，不算满也不算没满。"""
    gym_day, trained = _gym_day(cfg, today), bool(store.done_between(db, today, today, today))  # 点了结束训练才打勾
    if gym_day or trained:
        training = _ring(int(trained), 1)
    else:
        training = {"value": 0, "target": 0, "done": True, "state": "rest"}
    move = db.execute("SELECT value FROM health_daily WHERE metric='move_goal' AND day <= ? ORDER BY day DESC LIMIT 1",
                      (today.isoformat(),)).fetchone()
    act = _daily(db, today, "active_kcal")
    return {"training": training,
            "activity": _ring(None if act is None else round(act), round(move[0]) if move else MOVE_DEFAULT),
            "sleep": _ring(sleep_minutes(db, today), SLEEP_TARGET, SLEEP_ENOUGH),
            "water": _ring(water_ml(db, today), _water_target(gym_day))}


def maybe_adjust(db: sqlite3.Connection, today: date) -> dict | None:
    """有新体重写入后跑：一周最多一条；走势不够不动；慢了 −150、太快 +150；累计限在 [−600, +300]。返回新加的那条。"""
    goal = get_goal(db)
    week = _monday(today).isoformat()
    if not goal or db.execute("SELECT 1 FROM body_adjust WHERE week=?", (week,)).fetchone():
        return None
    rate = trend(weights(db, goal["start_day"]), today)
    if rate is None:
        return None
    if rate < planned_rate(goal) - 0.2:
        delta, reason = -STEP, f"近 4 周每周掉 {rate:.1f} kg，比计划慢"
    elif rate > latest_kg(db, goal) * 0.01:
        delta, reason = STEP, f"近 4 周每周掉 {rate:.1f} kg，掉得太快，容易掉肌肉"
    else:
        return None
    total = db.execute("SELECT COALESCE(SUM(delta), 0) FROM body_adjust").fetchone()[0]
    if not ADJUST_MIN <= total + delta <= ADJUST_MAX:
        return None
    with db:
        db.execute("INSERT INTO body_adjust VALUES(?,?,?,?)", (week, today.isoformat(), delta, reason))
    return {"week": week, "day": today.isoformat(), "delta": delta, "reason": reason}


# health_samples → health_daily：metric 直接用 health_daily 的名字。sleep_min 归到醒来那天（sample_day），其余归到开始时间那天；
# resting_hr 取平均，move_goal 取最大，其余加总。summary_<metric>（FreeReps 的 activity_summary）有就顶替样本加总。
_MEAN, _MAX = {"resting_hr"}, {"move_goal"}


def _local_day(s: str) -> date:
    return datetime.fromisoformat(s).astimezone().date()  # 带时区的换成本机时区；不带的当本机时间


NIGHT = timedelta(hours=6)


def sample_day(metric: str, start: str, end: str) -> date:
    """样本归哪一天。睡眠按结束时间往后挪 6 小时：一晚的阶段有的在午夜前就结束了，也要一起归到醒来那天
    （18 点以后结束的觉算第二天的「昨晚」）。"""
    if metric == "sleep_min":
        return (datetime.fromisoformat(end).astimezone() + NIGHT).date()
    return _local_day(start)


def _asleep_min(spans: list[tuple[str, str]]) -> float:
    """几段睡眠合起来一共多少分钟：两个来源（Watch + AutoSleep 之类）记了同一晚，重叠的只算一次。"""
    total, last = 0.0, None
    for a, b in sorted((datetime.fromisoformat(a).astimezone(), datetime.fromisoformat(b).astimezone()) for a, b in spans):
        a = max(a, last) if last else a
        total += max((b - a).total_seconds(), 0)
        last = max(last, b) if last else b
    return total / 60


def recompute_daily(db: sqlite3.Connection, days: set[date]) -> None:
    """不自己开关事务：调用的人包在一个事务里（freereps.ingest 和写样本同一个事务，并发的请求才不会互相删掉别的项）。"""
    for day in days:
        lo, hi = (day - timedelta(days=1)).isoformat(), (day + timedelta(days=1)).isoformat()
        vals: dict[str, list] = {}
        for metric, start, end, value in db.execute(
                "SELECT metric, start, end, value FROM health_samples "
                "WHERE substr(start,1,10) BETWEEN ? AND ? OR substr(end,1,10) BETWEEN ? AND ?", (lo, hi, lo, hi)):
            if sample_day(metric, start, end) == day:
                vals.setdefault(metric, []).append((start, end) if metric == "sleep_min" else value)
        out = {}
        for m, v in vals.items():
            if not m.startswith("summary_"):
                # shortcut: 非 Apple 来源的步数、活动（华为、Keep……）直接加在 Apple 健康上面，会多算；要准就按来源只留一个
                out[m] = (_asleep_min(v) if m == "sleep_min" else sum(v) / len(v) if m in _MEAN
                          else max(v) if m in _MAX else sum(v))
        for m, v in vals.items():
            if m.startswith("summary_"):
                out[m.removeprefix("summary_")] = v[-1]
        iso = day.isoformat()
        if dict(db.execute("SELECT metric, value FROM health_daily WHERE day=?", (iso,)).fetchall()) == out:
            continue  # 没变就不写：重发不碰库文件，页面也不会跟着重画
        db.execute("DELETE FROM health_daily WHERE day=?", (iso,))
        db.executemany("INSERT INTO health_daily VALUES(?,?,?)", [(iso, m, v) for m, v in out.items()])


def summary(db: sqlite3.Connection, cfg, today: date) -> dict:
    """/api/body 的全部内容。没设目标：goal 为 None，其余要用目标算的都是 None。"""
    goal = get_goal(db)
    ws = weights(db, goal["start_day"] if goal else "")
    out = {"goal": None, "weights": [{"day": d.isoformat(), "kg": kg, "source": s} for d, kg, s in ws],
           "plan": None, "status": None, "trend": None, "targets": None, "rings": None,
           "adjusts": [{"week": w, "day": d, "delta": n, "reason": r}
                       for w, d, n, r in db.execute("SELECT week, day, delta, reason FROM body_adjust ORDER BY week")],
           "lost": None, "progress": None, "week": seven_days(db, today)}
    if not goal:
        return out
    mid, kg = _mid(goal), latest_kg(db, goal)
    if ws:
        diff = ws[-1][1] - expected_kg(goal, ws[-1][0])
        status = {"state": "on" if abs(diff) <= 0.5 else "ahead" if diff < 0 else "behind",
                  "diff": round(diff, 1), "day": ws[-1][0].isoformat()}
    else:
        status = {"state": "nodata", "diff": None, "day": None}
    rate = trend(ws, today)
    lost = goal["start_kg"] - kg
    out.update(goal=goal, status=status, trend=None if rate is None else round(rate, 2),
               plan={"rate": round(planned_rate(goal), 3), "mid": mid, "expected_today": round(expected_kg(goal, today), 2),
                     "points": [{"day": goal["start_day"], "kg": goal["start_kg"]}, {"day": goal["end_day"], "kg": mid}]},
               targets=targets(db, goal, today, _gym_day(cfg, today)), rings=rings(db, cfg, goal, today),
               lost=round(lost, 1),
               progress=round(min(max(lost / (goal["start_kg"] - mid), 0), 1), 3) if goal["start_kg"] > mid else 0)
    return out
