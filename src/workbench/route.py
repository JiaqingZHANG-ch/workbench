"""学习路线（用户 11-28）：一周一块，几周看笔记里写了几个周头，写在库里 04-AI学习/学习路线.md。
周头「## 第N周 ｜ 标题 ｜ YYYY-MM-DD」（竖线中英文都认），第一步之前可写「目标：…」和「短名：…」（主页站名）；别的都是给人看的话。标题以「选学」开头的周不算进 core_done / core_total。
每周只认四种步：「- code:<课号>」编码课、「- ai:<课号>」AI 课、「- wf:<id> 说明（分钟）」工作流实战、「- iv:<id> 说明（分钟）」面试题。
默认分钟：code 60、ai 25、wf/iv 30；课笔记里写了 min 就用它。每天预算：周一到周五 120，周六日 240。
完成：编码课看 code-course.json，AI 课看训练进度，wf/iv 手动打勾（存在 route-checks.json）。课还没写好的步算「待补」，跳过、不当下一步。
wf 是项目步（用户 11-29：Wayfinder 先停，项目以本机工作台为主）：id 以 pj 开头的对应练习场里「<id>-名字」那个实验，
链到 #/project?id=<id>，实验检查绿了就算做完；实验还没出算待补。别的 wf 照旧手动打勾。
第一个周头之前的步进 stray，不算数。"""
import json
import re
from datetime import date
from pathlib import Path

from workbench import code_course, lessons
from workbench.schedule_edit import _write_atomic

FILE = "学习路线.md"
WEEK = re.compile(r"^## 第(\d+)周\s*[｜|]\s*(.+?)\s*[｜|]\s*(\d{4}-\d{2}-\d{2})\s*$")
GOAL = re.compile(r"^目标[：:]\s*(.+)$")
SHORT = re.compile(r"^短名[：:]\s*(.+)$")
STEP = re.compile(r"^- (code|ai|wf|iv):([A-Za-z0-9-]+)\s*(.*)$")  # 课号只认字母数字和横线，后面紧跟中文标点也不会粘上
MINS = re.compile(r"[（(](\d+)[）)]\s*$")
YT_LINK = re.compile(r"(?:https?://)?youtu\.be/([A-Za-z0-9_-]{11})")
TS_START = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*[–—-]")
DEFAULT_MIN = {"code": 60, "ai": 25, "wf": 30, "iv": 30}
BUDGET_WEEKDAY, BUDGET_WEEKEND, MAX_TODAY_STEPS = 60, 90, 3


def _video_url(note: str) -> str:
    """从 wf:vNN 说明里提取 YouTube 片段直达链接（含起始秒数），让学习页一键直达。"""
    m = YT_LINK.search(note or "")
    if not m:
        return ""
    vid = m.group(1)
    t = TS_START.search(note)
    if not t:
        return f"https://youtu.be/{vid}"
    a, b, c = int(t.group(1)), int(t.group(2)), int(t.group(3)) if t.group(3) is not None else None
    sec = a * 3600 + b * 60 + c if c is not None else a * 60 + b
    return f"https://youtu.be/{vid}?t={sec}" if sec > 0 else f"https://youtu.be/{vid}"


def _video_title(note: str) -> tuple[str, str]:
    """路线里写的是「看《片名》链接 片段 A–B：要点」：标题只留片名和要点，链接和片段另放（片段给学习页做成小标签）"""
    m = re.search(r"\s*" + YT_LINK.pattern + r"\s*([^：]*)：\s*", note)
    if m:
        return note[:m.start()] + "：" + note[m.end():], m.group(2).strip()
    # 没冒号：「片段 A–B 要点 + C–D 要点」，每段时间后面直接跟要点
    m = re.search(r"\s*" + YT_LINK.pattern + r"\s*", note)
    head, tail = (note[:m.start()], note[m.end():]) if m else (note, "")
    rng = r"\d{1,2}:\d{2}(?::\d{2})?\s*[–—-]\s*\d{1,2}:\d{2}(?::\d{2})?"
    clips = re.findall(rng, tail)
    if not clips:
        return (head + " " + tail).strip(), ""
    points = [p.strip(" +") for p in re.split(rng, re.sub(r"^片段\s*", "", tail))]
    points = "、".join(p for p in points if p)
    return head + ("：" + points if points else ""), "片段 " + " + ".join(clips)


def path(cfg) -> Path:
    return Path(cfg.map_progress_json).parent / FILE


def checks_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("route-checks.json")


def _checks(cfg, strict: bool = False) -> dict:
    """strict（打勾前读）：还没有文件才当空；读不了抛 OSError、坏了抛 ValueError，不能当空再整份覆盖。"""
    try:
        d = json.loads(checks_path(cfg).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        if strict:
            raise
        return {}
    if not isinstance(d, dict):
        if strict:
            raise ValueError("route-checks.json 不是一个对象")
        return {}
    return d


def _valid(day: str) -> bool:
    try:
        date.fromisoformat(day)
    except ValueError:
        return False
    return True


def _scan(text: str) -> tuple[list[dict], list[str], list[str]]:
    weeks, stray, dup, seen = [], [], [], set()
    for ln in text.splitlines():
        ln = ln.strip()
        if (m := WEEK.match(ln)) and _valid(m[3]):  # 周头日期写错（2-30）就不当周头，别让整页 500（12-01 审计）
            weeks.append({"n": int(m[1]), "title": m[2], "start": m[3], "goal": "", "short": "",
                          "optional": m[2].startswith("选学"), "steps": []})
        elif weeks and not weeks[-1]["steps"] and not weeks[-1]["goal"] and (m := GOAL.match(ln)):
            weeks[-1]["goal"] = m[1].strip()
        elif weeks and not weeks[-1]["steps"] and not weeks[-1]["short"] and (m := SHORT.match(ln)):
            weeks[-1]["short"] = m[1].strip()
        elif m := STEP.match(ln):
            kind, lid, rest = m.groups()
            if not weeks:
                stray.append(lid)  # 不进 seen，周里再写同一课照样算
                continue
            if lid in seen:
                dup.append(lid)
                continue
            seen.add(lid)
            mm = MINS.search(rest) if kind in ("wf", "iv") else None
            note = rest[:mm.start()].strip() if mm else rest.strip() if kind in ("wf", "iv") else ""
            weeks[-1]["steps"].append({"kind": kind, "id": lid, "week": weeks[-1]["n"], "note": note,
                                       "min": int(mm[1]) if mm else None})
    return weeks, stray, dup


def toggle(cfg, sid: str, day: date) -> bool:
    """wf/iv 步打勾或取消；返回之后是不是打了勾。不是路线里的 wf/iv 步抛 KeyError。"""
    try:
        weeks = _scan(path(cfg).read_text(encoding="utf-8-sig"))[0]
    except FileNotFoundError:
        weeks = []
    if not any(s["id"] == sid and s["kind"] in ("wf", "iv") for w in weeks for s in w["steps"]):
        raise KeyError(sid)
    d = _checks(cfg, strict=True)
    on = sid not in d
    d.pop(sid, None)
    if on:
        d[sid] = day.isoformat()
    _write_atomic(checks_path(cfg), json.dumps(d, ensure_ascii=False, indent=1), False)
    return on


def _empty(error: str) -> dict:
    return {"error": error, "weeks": [], "steps": [], "stray": [], "done": 0, "total": 0, "core_done": 0, "core_total": 0, "next": None, "week": None,
            "stuck": False, "missing": [], "dup": [], "today": [], "budget": 120,
            "code": {"passed": 0, "total": 0, "labs": 0, "levels": []},
            "feedback": {"ahead": 0, "hard": [], "passed": 0, "peeked": 0}}


def _feedback(weeks: list[dict], flat: list[dict], code: dict, exps: list[dict], cfg, today: date) -> dict:
    """首页路线卡底下的「反馈」（用户 11-28）：只用真记录，不说落后。
    ahead：第 1 周还没开始就做完的步数；hard：先猜后看第一次猜错 ≥2 题的课（最多 4 个）；
    passed / peeked：过关的编码课里，有几课看过答案。"""
    first = min(date.fromisoformat(w["start"]) for w in weeks)
    st = code_course._state(cfg)
    hard = sorted(({"id": k, "title": code[k]["title"], "wrong": len(v.get("wrong") or [])}
                   for k, v in st.items() if k in code and isinstance(v, dict) and len(v.get("wrong") or []) >= 2),
                  key=lambda x: -x["wrong"])[:4]
    passed = {k for k, l in code.items() if l.get("status") == "passed"}
    return {"ahead": sum(s["done"] for s in flat) if today < first else 0, "hard": hard, "passed": len(passed),
            "peeked": len({e.get("lesson") for e in exps if e.get("peeked") and e.get("lesson") in passed})}


def status(cfg, exps: list[dict], today: date | None = None) -> dict:
    """exps：practice.list_all 的结果，编码课列课时要用。"""
    today = today or date.today()
    try:
        weeks, stray, dup = _scan(path(cfg).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return _empty(f"还没有学习路线：在库里写 04-AI学习/{FILE}")
    if not weeks:
        return _empty("学习路线里没有认得的周头（## 第N周 ｜ 标题 ｜ YYYY-MM-DD）")
    code = {l["id"]: l for l in code_course.list_all(cfg, exps)}
    done_ai, checked = lessons._done(cfg), _checks(cfg)
    for w in weeks:
        for s in w["steps"]:
            k, lid = s["kind"], s["id"]
            s.update(tag="", href="")
            if k == "code":
                l = code.get(lid)
                s.update(ready=l is not None, title=l["title"] if l else lid, done=bool(l and l["status"] == "passed"),
                         href=f"#/code?id={lid}", level=l["level"] if l else "", min=s["min"] or (l or {}).get("min") or DEFAULT_MIN[k])
                if s["level"] and re.sub(r"\D", "", s["level"]) in ("6", "7"):
                    s["tag"] = "面试题型"
            elif k == "ai":
                try:
                    l = lessons.get(lid, cfg)
                    s.update(ready=True, title=l["title"], min=l.get("min") or DEFAULT_MIN[k])
                except (lessons.NotReady, lessons.BadNote, OSError):
                    s.update(ready=False, title=lid, min=DEFAULT_MIN[k])
                s.update(done=bool(done_ai.get(lid)), href=f"#/lesson?id={lid}")
            elif k == "wf" and lid.startswith("pj"):
                lab = next((e for e in exps if e["id"].startswith(lid + "-")), None)
                s.update(ready=lab is not None, title=s["note"] or lid, min=s["min"] or DEFAULT_MIN[k],
                         done=lid in checked or bool(lab and lab.get("done") and not lab.get("redo")), href=f"#/project?id={lid}")
            else:
                vurl = _video_url(s["note"]) if k == "wf" else ""
                s.update(ready=True, title=s["note"] or lid, done=lid in checked, min=s["min"] or DEFAULT_MIN[k])
                if vurl:
                    s["video_url"] = vurl
                    s["title"], s["clip"] = _video_title(s["note"])
        steps = w["steps"]
        w["done"], w["total"] = sum(s["done"] for s in steps), len(steps)
        w["min_plan"], w["min_done"] = sum(s["min"] for s in steps), sum(s["min"] for s in steps if s["done"])
        w["by_kind"] = {k: [sum(s["min"] for s in steps if s["kind"] == k and s["done"]), sum(s["min"] for s in steps if s["kind"] == k)]
                        for k in DEFAULT_MIN}
    flat = [s for w in weeks for s in w["steps"]]
    for s in flat:
        s.pop("level", None)
    nxt, done = next((s for s in flat if s["ready"] and not s["done"]), None), sum(s["done"] for s in flat)
    budget, plan, used = (BUDGET_WEEKEND if today.weekday() >= 5 else BUDGET_WEEKDAY), [], 0
    for s in flat[flat.index(nxt):] if nxt else []:
        if len(plan) >= MAX_TODAY_STEPS or (plan and used >= budget):
            break
        if s["ready"] and not s["done"]:
            plan.append(s)
            used += s["min"]
    # 编码能力（11-30 审查）：和 #/code 路线图同一份——整门编码课的全部课、全部级，不只路线里排到的那些
    levels = [{"n": v["n"], "passed": v["n_passed"], "total": len(v["lessons"])} for v in code_course.levels(cfg, exps)]
    core = [w for w in weeks if not w["optional"]]
    return {"weeks": weeks, "steps": flat, "stray": stray, "done": done, "total": len(flat), "next": nxt,
            "core_done": sum(w["done"] for w in core), "core_total": sum(w["total"] for w in core),
            "week": nxt["week"] if nxt else None,
            "stuck": nxt is None and done < len(flat),  # 没走完，但剩下的课都还没写
            "missing": [s["id"] for s in flat if not s["ready"]], "dup": dup, "today": plan, "budget": budget,
            "code": {"passed": sum(l["status"] == "passed" for l in code.values()), "total": len(code),
                     "labs": sum(bool(e.get("done")) for e in exps), "levels": levels},
            "feedback": _feedback(weeks, flat, code, exps, cfg, today)}
