"""把规则、记录、日程接起来：算出"下次训练"。练哪天跟着日程（五分化，split.json），数字只来自 rules / progress。"""
import json
import re
import math
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta

from workbench.config import Config
from workbench.gym import body, store
from workbench.gym.progress import _down, deload_next_week, next_load, pain_stop_muscles
from workbench.gym.rules import MUSCLE_ZH, MUSCLES, REGIONS, REPS, Prescription, load_demos, load_exercises, load_split, pick_day, stalest
from workbench.schedule import gym_days

# 估时间（11-29 「时间不够」用）：单个动作一组约 2.5 分钟（做 + 90 秒休息），超级组一轮约 3.5 分钟（A + B + 休息）
WARMUP_MIN, SOLO_MIN, PAIR_MIN = 5, 2.5, 3.5

# 教练（大模型）改计划的底线，_coached 里逐条查；提示词里写了不算
MAX_SETS, WEEKLY_CAP, MAX_GROW = 4, 20, 1.25  # 单项组数、一块肌肉每周组数、今天总组数相对原计划
REP_MIN, REP_MAX = 5, 30
ACUTE_WHY = "你说的情况可能是急性伤：今天别练了，先休息；没缓解或者加重就去看医生。好了以后告诉我，再接着排。"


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


def _item(it, ex, demos, db, unavailable, avoid, since, deload, today, banned=frozenset(), taken=frozenset()):
    """banned：讨厌的、牵涉到疼的（教练记的）；taken：这一节已经有的动作，替补时不重复。"""
    e = ex[it["id"]]
    if e.id in unavailable:  # 店里没有：换同部位的替代动作；替代的也没有就这次不练
        e = ex[e.alt]
        if e.id in unavailable:
            return None
    if e.id in banned:  # 换同部位里还能做的；一个都没有就这次不练
        e = next((a for a in sorted(ex.values(), key=lambda a: (a.id != e.alt, a.pattern != e.pattern))
                  if a.primary == e.primary and a.id not in unavailable | banned | taken), None)
    if e is None or e.primary in avoid:
        return None
    x = _build(e, it, demos, db, since, deload, today)
    # 换动作（11-26 器械被占，11-29 找不到器材）：同主练部位的全部动作；练过的（有自己的重量）排最前，再是店里的备选、同类动作
    pool = sorted((a for a in ex.values() if a.primary == e.primary and a.id != e.id and a.id not in unavailable | banned),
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


def _items(pairs: list[dict]) -> list[dict]:
    return [x for p in pairs for x in (p["a"], p["b"]) if x]


def _logged(rows) -> list[dict]:
    return [{"exercise_id": s.exercise_id, "set_no": s.set_no, "weight": s.weight, "reps": s.reps, **({"pain": True} if s.pain else {})} for s in rows]


def is_deload(db, day: date) -> bool:
    """这一天所在的那周是不是减量周（只看上周练得怎么样）。"""
    first, monday = store.first_day(db), _monday(day)
    if not first or first >= monday:  # 第一周没有"上周"，不减量
        return False
    sess_last = store.sessions_between(db, monday - timedelta(days=7), monday - timedelta(days=1))
    n_last = len(sess_last)
    # D7：空周本身就是减量周，下一周正常练；所以上周 0 次时不调用 deload_next_week（它对 0 返回 True）
    # 上周刚是减量周也不连着再减（否则 D5 的旧失败记录会让减量周无限续下去）
    return n_last > 0 and not all(s[2] for s in sess_last) and deload_next_week(_weeks_trained(db, monday), _d5_count(db, load_exercises(), monday), n_last)


def day_log(db, day: date) -> dict:
    """某一天存过的组，按第几天分：训练页存之前先读，好和别的设备记的合到一起。"""
    return {"on": day.isoformat(), "deload": is_deload(db, day),
            "saved": {k: _logged(store.session_sets(db, i)) for i, k in store.sessions_on(db, day)}}


def next_session(cfg: Config, db, today: date, kind: str | None = None, preview: bool = False,
                 problems: list[str] | None = None) -> dict:
    """kind（d1–d5）：用户在训练页点了「换一天练」，这次练那一天，不照日程轮。
    教练改过的计划在这里叠上去（只读不写），所以网页、MCP、快照看到的是同一份。
    preview：看后面某一天，不管今天练到哪、状态好不好。problems：教练存改动之前先试一遍，越界的一条条写进去。"""
    ex, demos, split = load_exercises(), load_demos(), load_split()
    monday = _monday(today)
    sunday = monday + timedelta(days=6)
    done = store.done_between(db, monday, sunday, today)  # 只算练完的（store.DONE）：今天记了组没点结束不算
    logged_today = any(s[0] == today for s in done)
    open_ = store.open_today(db, today)
    open_ = open_ if open_ and not preview and re.fullmatch(r"d[1-5]", open_[1]) else None  # 老数据里的 kind 不是 d1–d5：不当今天这次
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
    try:
        pained = [x["region"] for x in store.coach_pains(db, today)]  # 按记下的先后
    except sqlite3.OperationalError:  # MCP 只读打开的老库还没有教练的表
        pained = []
    pains = set(pained)
    base = {"day": None, "kind": None, "title": None, "about": "", "deload": False, "warmup": [], "pairs": [],
            "stopped_muscles": [], "minutes": 0, "week": {"n": n, "done": len(done), "days": strip},
            "open": None, "rotation": {"last_done": last_done, "next": nxt},  # 清晨排程照 rotation.next 排练哪天
            "days": [{"kind": f"d{x['n']}", "name": x["name"]} for x in split["days"]],  # 「换一天练」的选项
            "feedback_due": store.feedback_due(db, today),  # 12-12 刚练完还没填 10 秒反馈
            "pain_unclear": "unknown" in pains,  # 今天说了疼、没说清哪里：页面拿部位给他点
            "pain_placed": "unknown" in pains and any(r in REGIONS and r != "other" for r in pained[pained.index("unknown"):])}  # 那以后又点了部位
    if named := sorted(pains - {"unknown", "other"}):
        base["pains"] = [{"region": r, "zh": REGIONS[r][0] if r in REGIONS else "急性伤"} for r in named]
    if rest := {k: store.session_sets(db, i) for i, k in store.sessions_on(db, today) if not open_ or i != open_[0]}:
        base["saved"] = {k: _logged(v) for k, v in rest.items()}  # 今天别的几份（结束了的）：训练页补存前拿来对，免得盖掉别的设备记的
    if kind and not future:  # 日程这周没排了，但用户选了练哪天：就今天练
        future = [(today, "")]
    if not future:
        return base

    deload = is_deload(db, today)

    if open_ and future[0][0] == today:  # 没练完：还是这一天，「换一天练」也不换（页面那边也锁着）
        kind = open_[1]
    elif not kind and not preview and future[0][0] == today:  # 今天改的是哪一天，别的设备和 MCP 默认就看哪一天
        try:
            kind = store.coach_kind(db, today)
        except sqlite3.OperationalError:
            pass
    day = split["days"][int(kind[1]) - 1] if kind else pick_day(future[0][1], last_done, seen)
    k = day  # 本周剩下的几天：第一天就是这次算出的，往后照日程文字/轮转
    for g, t in future:
        k = k if g == future[0][0] else pick_day(t, f"d{k['n']}", seen)
        seen = {**seen, f"d{k['n']}": g}  # 排上的这天当作那天练过，后面几天接着绕开它
        if strip[(g - monday).days]["state"] != "done":  # 今天已练过又手选了 kind：别把 done 盖成 planned
            strip[(g - monday).days].update(kind=f"d{k['n']}", state="planned")
            try:
                if store.coach_edit(db, today, g, f"d{k['n']}", open_[0] if open_ and g == today else None):
                    strip[(g - monday).days]["coached"] = True
            except sqlite3.OperationalError:
                pass
    avoid = pain_stop_muscles(_pain_by_muscle(db, ex))
    unavailable = store.unavailable(db)
    last_any = db.execute("SELECT MAX(day) FROM sessions").fetchone()[0]
    since = (today - date.fromisoformat(last_any)).days if last_any else None
    here = future[0][0]
    logged = Counter(s.exercise_id for s in store.session_sets(db, open_[0])) if open_ and here == today else Counter()
    try:
        dislikes = [m for m in store.coach_memory(db) if m["kind"] == "dislike"]
        edit = store.coach_edit(db, today, here, f"d{day['n']}", open_[0] if open_ else None)
    except sqlite3.OperationalError:
        dislikes, edit = [], None
    hated = {i for m in dislikes for i in m["avoid"]}
    old_hated = {i for m in dislikes if m["day"] < today.isoformat() for i in m["avoid"]}  # 早就记着的算原计划，今天才说的算改动
    sore = {m for r in pains if r in REGIONS for m in REGIONS[r][1]}
    banned = {e.id for e in ex.values() if e.id in hated or sore & {e.primary, *e.secondary}}
    ids = {it["id"] for g in day["groups"] for it in g}

    def make(it, out_=frozenset(), taken=frozenset()):
        return _item(it, ex, demos, db, unavailable, avoid, since, deload, today, out_, taken)

    pairs, source = [], {}
    for g in day["groups"]:
        got = []
        for it in g:
            if x := make(it, banned - logged.keys(), ids | source.keys()):
                got.append(x)
                source[x["id"]] = it
                if x["id"] in banned:  # 已经做过几组、后来才说疼：做过的留着，剩下的不做
                    x["sets"] = logged[x["id"]]
        if got:
            pairs.append({"a": got[0], "b": got[1] if len(got) > 1 else None})
    origin = None
    if edit or banned or "acute" in pains:  # 原计划：教练没插手时这一节的样子，算总组数上限和「改了什么」用
        got = [[x for it in g if (x := make(it, old_hated, ids))] for g in day["groups"]]
        origin = {"pairs": [{"a": g[0], "b": g[1] if len(g) > 1 else None} for g in got if g]}
    _trim_alts(pairs)
    if open_ and future[0][0] == today:
        rows = store.session_sets(db, open_[0])
        base["open"] = {"n": len(rows), "logged": _logged(rows)}
    out = {**base, "minutes": 0, "day": future[0][0].isoformat(), "kind": f"d{day['n']}",
           "title": f"第 {day['n']} 天 · {day['name']}", "about": day.get("about", ""), "deload": deload,
           "warmup": _warmup(split, pairs), "pairs": pairs, "stopped_muscles": sorted(avoid)}
    rd = _readiness(db, today) if here == today and not preview else None
    if rd:  # 睡得差 / 静息心率高 / 上次说累：每项少一组，重量不超过上次用的
        out["tired"] = rd
        for o in (out, origin):
            if o:
                drop_one_set(o, db, today, "睡得少：重量不加" if "sleep" in rd["why"] else "状态差：重量不加")
        for x in _items(pairs):  # 做过几组后来才说疼的，还是写做过的那几组
            if x["id"] in banned:
                x["sets"] = logged[x["id"]]
    vague = pains & {"unknown", "other"}
    if vague:
        for x in _items(pairs):
            for y in [x, *x["alts"]]:
                _hold(y, db, today, "你说有地方疼：重量不加")
    if "acute" in pains:
        if problems is not None and edit and edit["mode"] != "rest":
            problems.append("他说的像急性伤，还没说好，只能是 rest")
        edit = {"mode": "rest", "why": ACUTE_WHY, "pairs": [], "notes": [], "cardio_min": None}
    if edit:
        bad = _coached(out, edit, make, db, today, ex, source, unavailable, banned, logged,
                       origin["pairs"],
                       deload, bool(rd), bool(vague), volume(db, today, open_[0] if open_ else None), problems)
        if bad and problems is None:  # 存的时候合规、现在不合规了（比如后来组数堆高了）：回到原计划
            out["coach"] = {"mode": "train", "why": "", "edited": False, "cardio_min": None,
                            "note": "之前改的那版现在不合适了，先按原计划。"}
    if not out["pairs"] and (banned or edit) and "coach" not in out:
        out["coach"] = {"mode": "rest", "why": "这一节的动作都牵涉到疼的地方，或者是你不想做的，没有能练的了。休息，或者轻松走 20 分钟。",
                        "edited": False, "cardio_min": None, "note": ""}
    if not out["pairs"] and "coach" in out:
        out["warmup"] = []
    for x in _items(out["pairs"]):  # 训练页见到 stopped 就只显示做过的组，不能再加
        for y in [x, *x["alts"]]:
            if y["id"] in banned:
                y["stopped"] = True
    remeasure(out)
    if origin:
        remeasure(origin)
        hurt = {e.id: r for r in pains if r in REGIONS for e in ex.values() if set(REGIONS[r][1]) & {e.primary, *e.secondary}}
        diff = _changes(origin["pairs"], out["pairs"], hurt, {n["id"]: n["why"] for n in edit["notes"]} if edit else {})
        if diff or "coach" in out:
            out.setdefault("coach", {"mode": "train", "why": "", "edited": False, "cardio_min": None, "note": ""}).update(
                acute="acute" in pains, changes=diff, done=[i for i in logged if i in {x["id"] for x in _items(out["pairs"])}],
                totals={"items": [len(_items(origin["pairs"])), len(_items(out["pairs"]))],
                        "sets": [sum(x["sets"] for x in _items(p["pairs"])) for p in (origin, out)],
                        "minutes": [origin["minutes"], out["minutes"]]})
    return out


def _changes(old: list[dict], new: list[dict], hurt: dict[str, str], notes: dict[str, str]) -> list[dict]:
    """和原计划比改了什么，一项一条。type：swap 换掉、drop 不练了、pause 因为疼先停、add 新加、tweak 组数次数重量变了。"""
    a, b = {x["id"]: x for x in _items(old)}, {x["id"]: x for x in _items(new)}
    added = [x for i, x in b.items() if i not in a]
    out = []
    for i, x in a.items():
        ache = f"{REGIONS[hurt[i]][0]}疼，先停" if i in hurt else ""
        if i in b:
            y = b[i]
            diff = {k: [x[k], y[k]] for k in ("sets", "weight") if x[k] != y[k] and None not in (x[k], y[k])}
            if (r := [[x["rep_low"], x["rep_high"]], [y["rep_low"], y["rep_high"]]])[0] != r[1]:
                diff["reps"] = r
            if diff:
                out.append({"type": "tweak", "id": i, "zh": x["zh"], "fr": x["fr"], **diff, "why": notes.get(i, "") or ache})
            continue
        was = {"sets": x["sets"], "reps": [x["rep_low"], x["rep_high"]]}  # 教练要能照原样放回来
        y = next((y for y in added if y["primary"] == x["primary"]), None)  # 同一块肌肉一去一来，算换掉
        if y:
            added.remove(y)
            out.append({"type": "swap", "id": y["id"], "zh": y["zh"], "fr": y["fr"], "was": was, "from": i, "from_zh": x["zh"], "from_fr": x["fr"], "sets": [x["sets"], y["sets"]],
                        "why": notes.get(y["id"], "") or notes.get(i, "") or ache})
        else:
            out.append({"type": "pause" if i in hurt else "drop", "id": i, "zh": x["zh"], "fr": x["fr"], "was": was, "why": notes.get(i, "") or ache})
    return out + [{"type": "add", "id": y["id"], "zh": y["zh"], "fr": y["fr"], "sets": [0, y["sets"]], "why": notes.get(y["id"], "")} for y in added]


def _trim_alts(pairs: list[dict]) -> None:
    """这一节本来就要练的动作不当替代。"""
    planned = {x["id"] for x in _items(pairs)}
    for x in _items(pairs):
        x["alts"] = [a for a in x["alts"] if a["id"] not in planned]


def _share(pairs: list[dict], extra: Counter, ex) -> dict[str, float]:
    """这一节给每块肌肉几组：直接 1，连带 0.5，和 volume 一样算。extra：计划外已经做了的。"""
    out = {m: 0.0 for m in MUSCLES}
    for eid, n in [(x["id"], x["sets"]) for x in _items(pairs)] + list(extra.items()):
        out[ex[eid].primary] += n
        for m in ex[eid].secondary:
            out[m] += 0.5 * n
    return out


def _coached(out, edit, make, db, today, ex, source, unavailable, banned, logged, origin,
             deload, tired, vague, vol, problems) -> list[str]:
    """把教练的改动叠到原计划 out 上，返回越界的地方；有一条越界就整份不用，out 不变。
    problems 不是 None = 刚改、要存：不合规的都要说出来让它重出。
    是 None = 平时读：存完以后才发生的事（又做了几组、进了减量周、又有地方疼）就地收一收，不当越界。"""
    fresh, bad, pairs, seen = problems is not None, [], [], set()
    before = {x["id"]: x for x in _items(out["pairs"])}
    skipped, whole = False, sum(x["sets"] for x in _items(origin))
    light = deload or tired or vague
    for p in edit["pairs"] if edit["mode"] == "train" else []:
        got = []
        for it in (p["a"], p["b"]):
            if not it:
                continue
            eid, n, lo, hi = it["id"], it["sets"], it["rep_low"], it["rep_high"]
            if eid not in ex:
                bad.append(f"动作库里没有 {eid}")
                continue
            zh, did = ex[eid].zh, logged[eid]
            if eid in seen:
                bad.append(f"{zh} 排了两次")
                continue
            seen.add(eid)
            if not fresh and eid in banned and not did:  # 存完以后才停的：只少这一个，别的照改过的来
                skipped = True
                continue
            if eid in unavailable:
                bad.append(f"{zh}：店里没有")
                continue
            if deload and not edit["deload"]:  # 改的时候还没到减量周 / 还没发现状态差：照引擎的办法减
                n = math.ceil(n / 2)
            if tired and not edit["tired"]:
                n = max(1, n - 1)
            if not fresh:
                n = did if eid in banned else max(n, did)
            if n < did:
                bad.append(f"{zh} 已经做了 {did} 组，不能改成 {n} 组")
            if eid in banned and n > did:
                bad.append(f"{zh}：他说过不要做，或者牵涉到疼的部位" + ("；做过的留着，剩下的别再做" if did else ""))
            if not 1 <= n <= max(MAX_SETS, did):
                bad.append(f"{zh} {n} 组：单项要在 1–{MAX_SETS} 组")
            old = before.get(eid)
            src = source.get(eid, {})
            if lo is None or hi is None or (old and [lo, hi] == [old["rep_low"], old["rep_high"]]):
                src = {"reps": None if "target" in src else REPS[ex[eid].kind][:2], **src}
            elif REP_MIN <= lo <= hi <= REP_MAX:
                src = {**src, "reps": [lo, hi], "target": None}
            else:
                bad.append(f"{zh} {lo}–{hi} 次：次数要在 {REP_MIN}–{REP_MAX}")
                continue
            x = make({**src, "id": eid, "sets": n})
            if x is None:
                if fresh:
                    bad.append(f"{zh}：这块肌肉最近两次都疼，停练中")
                skipped = True
                continue
            for y in [x, *x["alts"]]:
                y["sets"] = n
                if y["last"] and y["weight"] is not None:  # 改了次数，引擎可能一次给两档：最多上次加一档
                    cap = max(w for w, _ in y["last"]) + y["step_kg"]
                    if y["weight"] > (cap := max(cap, old["weight"] or 0) if old and y is x else cap):
                        y["weight"], y["reason"] = cap, "教练改了次数：最多比上次加一档"
                if light:
                    _hold(y, db, today, "今天重量不加")
            x["alts"] = [a for a in x["alts"] if a["id"] not in banned]
            if light and it["load"] == "up":
                if fresh:
                    bad.append(f"{zh}：今天不能加重")
            elif it["load"] != "plan" and x["weight"] is not None and x["last"]:  # 没有历史的动作 weight 是 None：不给具体重量
                _set_load(x, it["load"], old["weight"] if old else x["weight"])
            got.append(x)
        if got:
            pairs.append({"a": got[0], "b": got[1] if len(got) > 1 else None})
    if edit["mode"] == "train" and not pairs and not skipped:
        bad.append("一个动作都没有；不练就用 rest 或 cardio")
    for eid in logged.keys() & before.keys() - seen:  # 做过的动作留在计划里，剩下的组不做
        if fresh and edit["mode"] == "train":
            bad.append(f"{ex[eid].zh} 已经做了 {logged[eid]} 组，不能拿掉")
        pairs.append({"a": {**before[eid], "sets": logged[eid]}, "b": None})
    adds = edit["mode"] == "train"  # 休息、有氧只留做过的组：超量也不能退回原计划接着练
    total, most = sum(x["sets"] for x in _items(pairs)), whole if light else int(whole * MAX_GROW)
    if adds and total > max(most, sum(logged.values())):
        bad.append(f"一共 {total} 组，今天最多 {most} 组")
    now = _share(pairs, Counter({k: v for k, v in logged.items() if k not in seen | before.keys()}), ex)
    was = _share(out["pairs"] if fresh else origin, Counter({k: v for k, v in logged.items() if k not in before}), ex)
    bad += [f"{MUSCLE_ZH[m]}近 4 周周均加这次有 {vol[m] / 4 + now[m]:.0f} 组，不能超过 {WEEKLY_CAP} 组"
            for m in MUSCLES if adds and vol[m] / 4 + now[m] > WEEKLY_CAP and now[m] > was[m]]  # 原计划自己就超的，不加就行
    if fresh:
        problems += bad
    if not bad:
        _trim_alts(pairs)
        out["pairs"] = pairs
        if skipped and not pairs:  # 全停了：交给 next_session 写「没有能练的了」
            return bad
        out["coach"] = {"mode": edit["mode"], "why": edit["why"], "edited": True, "cardio_min": edit["cardio_min"], "note": ""}
        first = pairs[0]["a"]["video"] if pairs else None
        out["warmup"] = [{**w, "video": first} if i == len(out["warmup"]) - 1 else w for i, w in enumerate(out["warmup"])]
    return bad


def _set_load(x: dict, load: str, engine: float) -> None:
    """教练只说往哪边走（up / hold / down），公斤数在这里算：不高于「引擎给的」和「上次加一档」里较大的那个。"""
    last, step = max(w for w, _ in x["last"]), x["step_kg"]
    if load == "up":
        w, why = min(engine + step, max(engine, last + step)), "教练：这次加一点"
    elif load == "down":
        w, why = _down(last * 0.9, step, 0 if x["equipment"] == "bodyweight" else None), "教练：这次轻一点"
    else:
        w, why = min(engine, last), "教练：重量不加"
    if w != x["weight"]:
        x["weight"], x["reason"] = w, why


def _hold(y: dict, db, today: date, why: str) -> None:
    """重量不超过上次用的。原来的理由是「加 x kg」，换成 why，免得对不上。"""
    last = store.history(db, y["id"], 1, before=today)
    if last and y["weight"] is not None and y["weight"] > (cap := max(s.weight for s in last[0])):
        y["weight"], y["reason"] = cap, why


def drop_one_set(out: dict, db, today: date, why: str) -> None:
    """每项（连同替代动作）少一组，最少 1 组；重量不超过上次用的。"""
    for p in out["pairs"]:
        for x in (p["a"], p["b"]):
            for y in ([x] + x["alts"]) if x else []:
                y["sets"] = max(1, y["sets"] - 1)
                _hold(y, db, today, why)
    remeasure(out)


def remeasure(out: dict) -> None:
    """组数变了以后重算每对和整节的分钟数。"""
    for p in out["pairs"]:
        p["min"] = math.ceil(max(x["sets"] for x in (p["a"], p["b"]) if x) * (PAIR_MIN if p["b"] else SOLO_MIN))
    out["minutes"] = WARMUP_MIN + sum(p["min"] for p in out["pairs"])
    if not out["pairs"] and "coach" in out:  # 休息 0 分钟；轻松有氧按教练给的
        out["minutes"] = out["coach"]["cardio_min"] or 0


def minutes_left(out: dict) -> int:
    """还要练多久。没开练就是整节；开练了只算没做的组，热身和做过的不算。"""
    if not out["open"]:
        return out["minutes"]
    did, n = Counter(s["exercise_id"] for s in out["open"]["logged"]), 0
    for p in out["pairs"]:
        left = max(x["sets"] - did[x["id"]] for x in (p["a"], p["b"]) if x)
        n += math.ceil(max(0, left) * (PAIR_MIN if p["b"] else SOLO_MIN))
    return n + (out.get("coach", {}).get("cardio_min") or 0)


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
        db.execute("INSERT OR IGNORE INTO plan_log VALUES(?,?,?,?,?)", (day.isoformat(), kind,
                   "coach" if out.get("coach", {}).get("edited") else source,
                   json.dumps(snap, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")))


def volume(db, today: date, skip: int | None = None) -> dict[str, float]:
    """最近 4 周每肌群的组数：直接 1，连带 0.5（A8）。skip：不算哪一节（正在练的那节）。"""
    ex = load_exercises()
    out = {m: 0.0 for m in MUSCLES}
    rows = db.execute(
        "SELECT t.exercise_id, COUNT(*) FROM sets t JOIN sessions s ON s.id = t.session_id "
        "WHERE s.day BETWEEN ? AND ? AND s.id IS NOT ? GROUP BY t.exercise_id",
        ((today - timedelta(days=27)).isoformat(), today.isoformat(), skip))
    for eid, c in rows:
        if eid in ex:
            out[ex[eid].primary] += c
            for m in ex[eid].secondary:
                out[m] += 0.5 * c
    return out
