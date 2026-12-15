"""把规则、记录、日程接起来：算出"下次训练"。练哪天跟着日程（五分化，split.json），数字只来自 rules / progress。"""
import json
import re
import math
import sqlite3
from datetime import date, datetime, timedelta

from workbench.config import Config
from workbench.gym import body, store
from workbench.gym.progress import deload_next_week, next_load, pain_stop_muscles
from workbench.gym.rules import MUSCLES, REPS, Prescription, load_demos, load_exercises, load_split, pick_day, stalest
from workbench.schedule import gym_days

# 估时间（11-29 「时间不够」用）：单个动作一组约 2.5 分钟（做 + 90 秒休息），超级组一轮约 3.5 分钟（A + B + 休息）
WARMUP_MIN, SOLO_MIN, PAIR_MIN = 5, 2.5, 3.5


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _weeks_trained(db, this_monday: date) -> int:
    """连续练了几周；减量周的课不算，所以练完一个减量周计数清零（D6/D7）。"""
    n, w = 0, this_monday - timedelta(days=7)
    while any(not s[2] for s in store.sessions_between(db, w, w + timedelta(days=6))):
        n, w = n + 1, w - timedelta(days=7)
    return n


def _rep_floor(split: dict) -> dict[str, int]:
    """每个动作在计划里的次数下限；同一动作出现在几天里取最低的那个，和 next_load 的 D5 用同一个数。"""
    out: dict[str, int] = {}
    for day in split["days"]:
        for g in day["groups"]:
            for it in g:
                if it.get("reps"):
                    out[it["id"]] = min(out.get(it["id"], 99), it["reps"][0])
    return out


def _d5_count(db, ex, before: date) -> int:
    """上周（非减量）真练过的动作里，最近两次课都有组没到次数下限的有几个（D5 的触发条件）。"""
    floor = _rep_floor(load_split())
    ids = {r[0] for r in db.execute(
        "SELECT DISTINCT t.exercise_id FROM sets t JOIN sessions s ON s.id = t.session_id "
        "WHERE s.day BETWEEN ? AND ? AND s.deload = 0",
        ((before - timedelta(days=7)).isoformat(), (before - timedelta(days=1)).isoformat()))}
    c = 0
    for eid in ids & ex.keys():
        lo = floor.get(eid, REPS[ex[eid].kind][0])
        h = store.history(db, eid, 2, before=before)
        c += len(h) == 2 and all(any(s.reps < lo for s in x) for x in h)
    return c


def _pain_by_muscle(db, ex) -> dict[str, list[bool]]:
    rows = db.execute(
        "SELECT s.id, t.exercise_id, MAX(t.pain), s.day FROM sessions s JOIN sets t ON t.session_id = s.id "
        "GROUP BY s.id, t.exercise_id ORDER BY s.day DESC, s.id DESC").fetchall()
    cleared = store.resumed(db)
    per: dict[str, dict[int, bool]] = {}
    for sid, eid, pain, day in rows:
        if eid in ex and day > cleared.get(ex[eid].primary, ""):  # "已好了"之前的课不再算
            m = per.setdefault(ex[eid].primary, {})
            m[sid] = m.get(sid, False) or bool(pain)
    return {m: list(v.values())[:2] for m, v in per.items()}  # dict 保持插入顺序 = 最近在前


def _item(it, ex, demos, db, unavailable, avoid, since, deload, today):
    e = ex[it["id"]]
    if e.id in unavailable:  # 店里没有：换同部位的替代动作；替代的也没有就这次不练
        e = ex[e.alt]
        if e.id in unavailable:
            return None
    if e.primary in avoid:
        return None
    x = _build(e, it, demos, db, since, deload, today)
    # 换动作（11-26 器械被占，11-29 找不到器材）：同主练部位的全部动作；练过的（有自己的重量）排最前，再是店里的备选、同类动作
    pool = sorted((a for a in ex.values() if a.primary == e.primary and a.id != e.id and a.id not in unavailable),
                  key=lambda a: (not store.history(db, a.id, 1), a.id != e.alt, a.pattern != e.pattern))
    x["alts"] = [_build(a, it, demos, db, since, deload, today) for a in pool]
    return x


def _build(e, it, demos, db, since, deload, today):
    sets = max(1, math.ceil(it["sets"] / 2)) if deload else it["sets"]  # 减量周组数减半
    if it.get("reps"):
        lo, hi = it["reps"]
        ld = next_load(e, Prescription(e.id, sets, lo, hi, 0), store.history(db, e.id, before=today), since, deload)  # 今天记的组不算「上次」
        weight, lo, hi, reason = ld.weight, ld.rep_low, ld.rep_high, ld.reason
    else:  # 「力竭」「做到还剩 2 次」这种没有次数区间的（都是自重动作）：沿用上次的附加重量
        last = store.history(db, e.id, 1, before=today)
        weight, lo, hi, reason = (max(x.weight for x in last[0]) if last else 0.0), None, None, ""
    demo = demos.get(e.id, {})
    prev = store.history(db, e.id, 1, before=today)  # 上次每组做了多少（12-01 审核：Strong / Hevy 每组旁都有「上次」）
    return {"last": [[s.weight, s.reps] for s in prev[0]] if prev else [], "id": e.id, "zh": e.zh, "fr": e.fr, "equipment": e.equipment, "sets": sets, "rep_low": lo, "rep_high": hi,
            "target": it.get("target"), "note": "减量周：不做技巧" if deload and it.get("note") else it.get("note", ""),
            "weight": weight, "reason": reason, "step_kg": e.step_kg, "primary": e.primary, "secondary": e.secondary,
            "cues": demo.get("cues", []), "approx": demo.get("approx", False), "video": demo.get("video")}


def _warmup(split: dict, pairs: list[dict]) -> list[dict]:
    first = pairs[0]["a"]["video"] if pairs else None
    return [{"name": w["name"], "time": w["time"], "cues": w["cues"],
             "video": first if w["video_of"] == "first" else split["warmup_videos"][w["video_of"]]}
            for w in split["warmup"]]


def next_session(cfg: Config, db, today: date, kind: str | None = None, force_deload: bool = False) -> dict:
    """kind（d1–d5）：用户在训练页点了「换一天练」，这次练那一天，不照日程轮。
    force_deload：教练旋钮 deload_now（gym/coach.py），只能打开减量周，关不掉引擎判的。"""
    ex, demos, split = load_exercises(), load_demos(), load_split()
    monday = _monday(today)
    sunday = monday + timedelta(days=6)
    done = store.done_between(db, monday, sunday, today)  # 只算练完的（store.DONE）：今天记了组没点结束不算
    logged_today = any(s[0] == today for s in done)
    open_ = store.open_today(db, today)
    open_ = open_ if open_ and re.fullmatch(r"d[1-5]", open_[1]) else None  # 老数据里的 kind 不是 d1–d5：不当今天这次
    future = [(g, t) for g, t in gym_days(cfg, monday) if g > today or (g == today and not logged_today)]
    if open_ and not any(g == today for g, _ in future):  # 今天没排也记了组：还停在今天这次
        future.insert(0, (today, ""))
    n = len(done) + len(future)
    first = store.first_day(db)
    strip = [{"day": (monday + timedelta(days=i)).isoformat(), "kind": None, "state": "rest"} for i in range(7)]
    for g, k, _ in done:
        strip[(g - monday).days].update(kind=k, state="done")
    for g, _ in future:
        strip[(g - monday).days]["state"] = "planned"
    last_done = store.last_done_kind(db, today)
    seen = store.last_day_by_kind(db, today)
    nxt = open_[1] if open_ else f"d{stalest(seen, last_done)['n']}"
    base = {"day": None, "kind": None, "title": None, "about": "", "deload": False, "warmup": [], "pairs": [],
            "stopped_muscles": [], "minutes": 0, "week": {"n": n, "done": len(done), "days": strip},
            "open": None, "rotation": {"last_done": last_done, "next": nxt},  # 清晨排程照 rotation.next 排练哪天
            "days": [{"kind": f"d{x['n']}", "name": x["name"]} for x in split["days"]],  # 「换一天练」的选项
            "feedback_due": store.feedback_due(db, today)}  # 12-12 刚练完还没填 10 秒反馈
    if kind and not future:  # 日程这周没排了，但用户选了练哪天：就今天练
        future = [(today, "")]
    if not future:
        return base

    deload = False
    if first and first < monday:  # 第一周没有"上周"，不减量
        last = monday - timedelta(days=7)
        sess_last = store.sessions_between(db, last, monday - timedelta(days=1))
        n_last = len(sess_last)
        # D7：空周本身就是减量周，下一周正常练；所以上周 0 次时不调用 deload_next_week（它对 0 返回 True）
        # 上周刚是减量周也不连着再减（否则 D5 的旧失败记录会让减量周无限续下去）
        if n_last > 0 and not all(s[2] for s in sess_last):
            deload = deload_next_week(_weeks_trained(db, monday), _d5_count(db, ex, monday), n_last)
    deload = deload or force_deload

    if open_ and future[0][0] == today:  # 没练完：还是这一天，「换一天练」也不换（页面那边也锁着）
        kind = open_[1]
    day = split["days"][int(kind[1]) - 1] if kind else pick_day(future[0][1], last_done, seen)
    k = day  # 本周剩下的几天：第一天就是这次算出的，往后照日程文字/轮转
    for g, t in future:
        k = k if g == future[0][0] else pick_day(t, f"d{k['n']}", seen)
        seen = {**seen, f"d{k['n']}": g}  # 排上的这天当作那天练过，后面几天接着绕开它
        if strip[(g - monday).days]["state"] != "done":  # 今天已练过又手选了 kind：别把 done 盖成 planned
            strip[(g - monday).days].update(kind=f"d{k['n']}", state="planned")
    avoid = pain_stop_muscles(_pain_by_muscle(db, ex))
    unavailable = store.unavailable(db)
    last_any = db.execute("SELECT MAX(day) FROM sessions").fetchone()[0]
    since = (today - date.fromisoformat(last_any)).days if last_any else None
    pairs = []
    for g in day["groups"]:
        got = [x for x in (_item(it, ex, demos, db, unavailable, avoid, since, deload, today) for it in g) if x]
        if got:
            pairs.append({"a": got[0], "b": got[1] if len(got) > 1 else None})
    planned = {x["id"] for p in pairs for x in (p["a"], p["b"]) if x}
    for p in pairs:  # 今天本来就要练的动作不当替代
        for x in (p["a"], p["b"]):
            if x:
                x["alts"] = [a for a in x["alts"] if a["id"] not in planned]
        rounds = max(x["sets"] for x in (p["a"], p["b"]) if x)
        p["min"] = math.ceil(rounds * (PAIR_MIN if p["b"] else SOLO_MIN))
    if open_ and future[0][0] == today:
        logged = store.session_sets(db, open_[0])
        base["open"] = {"n": len(logged), "logged": [{"exercise_id": s.exercise_id, "set_no": s.set_no, "weight": s.weight,
                                                      "reps": s.reps} for s in logged]}
    out = {**base, "minutes": 0, "day": future[0][0].isoformat(), "kind": f"d{day['n']}",
           "title": f"第 {day['n']} 天 · {day['name']}", "about": day.get("about", ""), "deload": deload,
           "warmup": _warmup(split, pairs), "pairs": pairs, "stopped_muscles": sorted(avoid)}
    rd = _readiness(db, today) if future[0][0] == today else None
    if rd:  # 睡得差 / 静息心率高 / 上次说累：每项少一组，重量不超过上次用的
        out["tired"] = rd
        drop_one_set(out, db, today, "睡得少：重量不加" if "sleep" in rd["why"] else "状态差：重量不加")
    else:
        remeasure(out)
    return out


def drop_one_set(out: dict, db, today: date, why: str) -> None:
    """每项（连同替代动作）少一组，最少 1 组；重量不超过上次用的。原来的理由是「加 x kg」，换成 why，免得对不上。"""
    for p in out["pairs"]:
        for x in (p["a"], p["b"]):
            for y in ([x] + x["alts"]) if x else []:
                y["sets"] = max(1, y["sets"] - 1)
                last = store.history(db, y["id"], 1, before=today)
                if last and y["weight"] is not None and y["weight"] > (cap := max(s.weight for s in last[0])):
                    y["weight"], y["reason"] = cap, why
    remeasure(out)


def remeasure(out: dict) -> None:
    """组数变了以后重算每对和整节的分钟数。"""
    for p in out["pairs"]:
        p["min"] = math.ceil(max(x["sets"] for x in (p["a"], p["b"]) if x) * (PAIR_MIN if p["b"] else SOLO_MIN))
    out["minutes"] = WARMUP_MIN + sum(p["min"] for p in out["pairs"])


def _rhr_high(db, day: date) -> tuple[float, float] | None:
    """静息心率比前 7 天均值高 ≥ 5：(当天, 高出多少)；前 7 天少于 4 天有数据就不判。"""
    v = body._daily(db, day, "resting_hr")
    base = [r[0] for r in db.execute("SELECT value FROM health_daily WHERE metric='resting_hr' AND day BETWEEN ? AND ?",
                                     ((day - timedelta(days=7)).isoformat(), (day - timedelta(days=1)).isoformat()))]
    if v is None or len(base) < 4:
        return None
    diff = v - sum(base) / len(base)
    return (v, diff) if diff >= 5 else None


def _readiness(db, today: date) -> dict | None:
    """准备度（12-12，三条都是约定阈值）：睡不到 6 小时 / 静息心率高 / 3 天内最近一节反馈「累」或 RPE ≥ 9。
    连续两天：昨天也被睡眠或心率触发 → rest。昨天不看反馈：同一条反馈会连着两天都算。"""
    try:
        sleep = body.sleep_minutes(db, today)
        why, parts = [], []
        if sleep is not None and sleep < 360:
            why.append("sleep")
            parts.append(f"昨晚只睡了 {sleep // 60} 小时 {sleep % 60} 分")
        if hr := _rhr_high(db, today):
            why.append("rhr")
            parts.append(f"静息心率 {hr[0]:.0f}，比前 7 天平均高 {hr[1]:.0f}")
        fb = store.last_feedback(db, today)
        if fb and (fb["state"] == "tired" or (fb["rpe"] or 0) >= 9):
            why.append("feedback")
            parts.append("上次练完说累" if fb["state"] == "tired" else f"上次练完用力程度 {fb['rpe']}/10")
        if not why:
            return None
        y = today - timedelta(days=1)
        ys = body.sleep_minutes(db, y)
        rest = (ys is not None and ys < 360) or _rhr_high(db, y) is not None
    except sqlite3.OperationalError:  # 库里还没有身体数据表：当没数据
        return None
    reason = "，".join(parts) + "，今天每项少做一组，重量不加" + ("。连续两天状态差，今天建议休息或只做轻松有氧" if rest else "")
    return {"sleep_min": sleep if "sleep" in why else None, "why": why, "reason": reason, "rest": rest}


def snapshot(cfg: Config, db, day: date, kind: str, source: str = "engine") -> None:
    """当天第一次存这一节之前，把当时的处方存一份（DPO 的「计划 vs 实际」）；已有就不动。"""
    if db.execute("SELECT 1 FROM plan_log WHERE day=? AND kind=?", (day.isoformat(), kind)).fetchone():
        return
    out = next_session(cfg, db, day, kind)
    snap = {"items": [{k: x[k] for k in ("id", "sets", "rep_low", "rep_high", "weight")}
                      for p in out["pairs"] for x in (p["a"], p["b"]) if x],
            "deload": out["deload"], "tired": out.get("tired", {}).get("why", [])}
    with db:
        db.execute("INSERT OR IGNORE INTO plan_log VALUES(?,?,?,?,?)", (day.isoformat(), kind, source,
                   json.dumps(snap, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")))


def volume(db, today: date) -> dict[str, float]:
    """最近 4 周每肌群的组数：直接 1，连带 0.5（A8）。"""
    ex = load_exercises()
    out = {m: 0.0 for m in MUSCLES}
    rows = db.execute(
        "SELECT t.exercise_id, COUNT(*) FROM sets t JOIN sessions s ON s.id = t.session_id "
        "WHERE s.day BETWEEN ? AND ? GROUP BY t.exercise_id",
        ((today - timedelta(days=27)).isoformat(), today.isoformat()))
    for eid, c in rows:
        if eid in ex:
            out[ex[eid].primary] += c
            for m in ex[eid].secondary:
                out[m] += 0.5 * c
    return out
