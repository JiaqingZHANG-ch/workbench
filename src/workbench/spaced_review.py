"""每日 10 分钟间隔回测引擎（2026-12-02，依据 Dunlosky 2013 提取练习 + 间隔重复 + Rohrer 跨章混考）：
自动从三个真实来源抽取待回测卡片，零手工建卡：
1. 04-AI学习/AI学习课/学习记录.md 里所有「第一次答错 / 先猜后看第一次猜错」的错题；
2. 已过关 AI 课（含全对课）的核心「费曼反诘」回测卡，确保看完视频就算当天全对也按 D+1/3/7/14/30 复测；
3. data/practice-peek.json 里所有「看过答案的实验」（提示闭卷重写）。
状态存在 data/spaced-review.json，按 D+1 → D+3 → D+7 → D+14 → D+30 排期，跨章交错洗牌。"""
import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path

from workbench import lessons, practice
from workbench.config import load_config
from workbench.schedule_edit import _write_atomic

INTERVALS = [1, 3, 7, 14, 30]
_MARKER = re.compile(r"<!--\s*(lesson|code):([A-Za-z0-9_-]+)\s*-->")
_HEAD = re.compile(r"^###\s*(\d{4}-\d{2}-\d{2})\s*·\s*(.+?)\s*·\s*(.+)$")
_MISS = re.compile(r"^\s*-\s*(.+?)\s*——\s*我选了「(.*?)」，对的是「(.*?)」\s*$")


def state_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("spaced-review.json")


def _load_state(cfg) -> dict:
    try:
        d = json.loads(state_path(cfg).read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _cid(prefix: str, src: str, key: str) -> str:
    h = hashlib.sha1(f"{prefix}:{src}:{key}".encode("utf-8")).hexdigest()[:8]
    return f"sr_{prefix}_{src}_{h}"


def _parse_record(cfg) -> list[dict]:
    rec = lessons.notes_dir(cfg) / lessons.RECORD
    if not rec.is_file():
        return []
    try:
        text = rec.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    items = []
    kind = lid = title = logged = ""
    in_miss = False
    for raw in text.splitlines():
        if m := _MARKER.match(raw.strip()):
            kind, lid = m.groups()
            title = logged = ""
            in_miss = False
            continue
        if m := _HEAD.match(raw.strip()):
            logged, _, title = m.groups()
            in_miss = False
            continue
        s = raw.strip()
        if s.startswith("- 第一次答错") or s.startswith("- 先猜后看第一次猜错"):
            in_miss = True
            continue
        if in_miss and (m := _MISS.match(raw)):
            q, wrong, right = m.groups()
            if not lid or not q.strip():
                continue
            items.append({
                "id": _cid(kind, lid, q.strip()),
                "kind": kind,
                "source_id": lid,
                "source_title": title or lid,
                "href": f"#/{'code' if kind == 'code' else 'lesson'}?id={lid}",
                "logged": logged or date.today().isoformat(),
                "mode": "recall",
                "q": q.strip(),
                "wrong_before": wrong.strip(),
                "answer": right.strip(),
                "explain": "",
                "choices": None,
                "correct_idx": None,
            })
        elif in_miss and s.startswith("- ") and not raw.startswith("  "):
            in_miss = False
    return items


def _enrich_mcq(cfg, items: list[dict]) -> None:
    """尽量把学习记录里的错题还原成原课（AI 原理课 + 编码课）里的完整题干/代码块+选项+解析。"""
    from workbench import code_course
    by_key: dict[tuple[str, str], list[dict]] = {}
    for it in items:
        if it["kind"] in ("lesson", "code"):
            by_key.setdefault((it["kind"], it["source_id"]), []).append(it)
    for (kind, lid), group in by_key.items():
        try:
            l = lessons.get(lid, cfg) if kind == "lesson" else code_course.get(lid, cfg, [])
        except Exception:
            continue
        quiz = l.get("quiz") or []
        used = set()
        for it in group:
            best = None
            for qi, qq in enumerate(quiz):
                if qi in used:
                    continue
                first_ln = (qq.get("q") or "").splitlines()[0].strip()
                ans_ok = bool(qq.get("c") and 0 <= qq.get("a", -1) < len(qq["c"]) and qq["c"][qq["a"]] == it["answer"])
                if first_ln == it["q"] and ans_ok:
                    best = (qi, qq); break
                if best is None and (first_ln == it["q"] or ans_ok):
                    best = (qi, qq)
            if best:
                qi, qq = best
                used.add(qi)
                it["mode"] = "mcq"
                it["q"] = qq["q"]
                it["choices"] = qq["c"]
                it["correct_idx"] = qq["a"]
                it["explain"] = qq.get("e") or ""


def _passed_feynman(cfg) -> list[dict]:
    """已过关的 AI 课（即使当天 4/4 全对）自动抽出 1 张费曼核心考点卡进入 D+1/3/7/14/30 间隔回测。"""
    rec = lessons.notes_dir(cfg) / lessons.RECORD
    if not rec.is_file():
        return []
    try:
        text = rec.read_text(encoding="utf-8-sig")
    except OSError:
        return []
    seen: dict[str, str] = {}
    cur_lid = ""
    for raw in text.splitlines():
        s = raw.strip()
        if m := _MARKER.match(s):
            kind, lid = m.groups()
            cur_lid = lid if kind == "lesson" else ""
            if cur_lid and cur_lid not in seen:
                seen[cur_lid] = date.today().isoformat()
        elif cur_lid and (m := _HEAD.match(s)):
            seen[cur_lid] = m.group(1)
            cur_lid = ""
    out = []
    for lid, logged in seen.items():
        try:
            l = lessons.get(lid, cfg)
        except Exception:
            continue
        f = l.get("feynman")
        if not f:
            continue
        out.append({
            "id": _cid("fey", lid, "feynman"),
            "kind": "feynman",
            "source_id": lid,
            "source_title": f"费曼核心回测 · {l['title']}",
            "href": f"#/lesson?id={lid}",
            "logged": logged,
            "mode": "recall",
            "q": f["q"],
            "wrong_before": "",
            "answer": f["ref"],
            "explain": "核心判定点：" + " ｜ ".join(f.get("rubric") or []),
            "choices": None,
            "correct_idx": None,
        })
    return out


def _peeked_labs(cfg) -> list[dict]:
    try:
        peek = practice.record(cfg, "practice-peek.json")
    except (OSError, ValueError):
        return []
    if not peek:
        return []
    exps = {e["id"]: e for e in practice.exps(cfg)}
    out = []
    for pid, dt in peek.items():
        if not isinstance(dt, str):
            continue
        e = exps.get(pid)
        lid = (e or {}).get("lesson") or ""
        title = (e or {}).get("title") or pid
        href = f"#/project?id={pid.split('-')[0]}-{pid.split('-')[1]}" if pid.startswith("pj") and len(pid.split("-")) >= 2 else (f"#/code?id={lid}&ex={pid}" if lid else "#/code")
        out.append({
            "id": _cid("lab", lid or pid, pid),
            "kind": "lab",
            "source_id": lid or pid,
            "source_title": f"看过答案的实验 · {title}",
            "href": href,
            "lab": pid,  # 回测卡上直接打开实验文件用
            "files": (e or {}).get("files") or [],
            "logged": dt,
            "mode": "lab",
            "q": f"你曾在 {dt} 看过答案才通过实验「{title}」。现在合上答案，能否说出核心写法与最容易踩的坑？",
            "wrong_before": "",
            "answer": "点「去空白重写」打开对应实验，不看提示独立跑绿即算真正掌握。",
            "explain": "看过答案的实验 3 天后极易遗忘，闭卷重敲一遍才能把语法和逻辑刻成肌肉记忆。",
            "choices": None,
            "correct_idx": None,
        })
    return out


def _interleave(cards: list[dict], seed: str) -> list[dict]:
    """跨章交错排布（Rohrer Interleaving）：同一课的错题绝不相邻出现，按日期确定性轮转。"""
    buckets: dict[str, list[dict]] = {}
    for c in cards:
        buckets.setdefault(c["source_id"], []).append(c)
    keys = sorted(buckets.keys(), key=lambda k: hashlib.sha1(f"{seed}:{k}".encode()).hexdigest())
    out = []
    while any(buckets.values()):
        for k in keys:
            if buckets[k]:
                out.append(buckets[k].pop(0))
    return out


def due_queue(cfg=None, limit: int = 6, today: date | None = None) -> dict:
    cfg = cfg or load_config()
    today = today or date.today()
    st = _load_state(cfg)
    raw = _parse_record(cfg) + _passed_feynman(cfg) + _peeked_labs(cfg)
    # 按 id 去重
    uniq = list({x["id"]: x for x in raw}.values())
    _enrich_mcq(cfg, uniq)

    due, mastered = [], 0
    for it in uniq:
        rec = st.get(it["id"]) or {}
        stage = int(rec.get("stage", -1))
        if rec.get("due"):
            try:
                due_dt = date.fromisoformat(rec["due"])
            except ValueError:
                due_dt = today
        else:
            try:
                due_dt = date.fromisoformat(it["logged"]) + timedelta(days=1)
            except ValueError:
                due_dt = today
        if stage >= len(INTERVALS) - 1 and due_dt > today:
            mastered += 1
        if due_dt <= today:
            due.append({**it, "stage": max(stage, 0), "streak": int(rec.get("streak", 0)), "due": due_dt.isoformat()})

    ordered = _interleave(due, today.isoformat())
    return {"today": today.isoformat(), "due_total": len(ordered), "total": len(uniq), "mastered": mastered, "cards": ordered[:limit]}


def grade(item_id: str, ok: bool, cfg=None, today: date | None = None) -> dict:
    cfg = cfg or load_config()
    today = today or date.today()
    if not item_id or not item_id.startswith("sr_"):
        raise ValueError("无效的回测卡 ID")
    st = _load_state(cfg)
    cur = st.get(item_id) or {"stage": -1, "streak": 0}
    if ok:
        stage = min(int(cur.get("stage", -1)) + 1, len(INTERVALS) - 1)
        days = INTERVALS[stage]
        streak = int(cur.get("streak", 0)) + 1
    else:
        stage = 0
        days = 1
        streak = 0
    nxt = (today + timedelta(days=days)).isoformat()
    st[item_id] = {"stage": stage, "streak": streak, "due": nxt, "last": today.isoformat()}
    _write_atomic(state_path(cfg), json.dumps(st, ensure_ascii=False, indent=1), False)
    return {"ok": True, "id": item_id, "stage": stage, "streak": streak, "days": days, "next_due": nxt}
