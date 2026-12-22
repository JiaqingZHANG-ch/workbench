"""AI 学习上课页：课的骨架（标题、周、视频片段）从桌面地图只读取，讲解、流程图、过关题从 Obsidian 里的课笔记取。
过关时先往「学习记录.md」追加一段，再把进度文件里这一课标成过关。"""
import json
import re
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

from workbench import ai_graph, map_sync
from workbench.config import load_config

SECTIONS = {"讲给十岁的你": "kid", "流程图": "flow", "AI 替你做了什么": "ai_does", "AI 常在哪跑偏": "drifts", "你要做的判断": "judge", "过关题": "quiz"}
OPT_SECTIONS = {"跟着做": "follow", "破冰预测": "predict", "费曼反诘": "feynman"}
RECORD = "学习记录.md"
HEAD = "# AI 学习记录\n\n每过一关自动记一段：学了什么、学完能判断什么、第一次答错了哪几题。Claude 读它来了解你。\n"


class NotReady(Exception):
    pass


class BadNote(Exception):
    pass


def notes_dir(cfg) -> Path:
    return Path(cfg.map_progress_json).parent / "AI学习课"


@lru_cache(maxsize=2)
def _map(path: str, mtime: int, size: int) -> dict:
    return {l["id"]: l for l in ai_graph.raw_lessons(Path(path).read_text(encoding="utf-8"))}


def _skeleton(lid: str, cfg) -> dict:
    p = Path(cfg.map_html)
    if not p.is_file():
        raise NotReady("地图文件不在")  # get 会改看笔记自己的属性区
    st = p.stat()
    raw = _map(str(p), st.st_mtime_ns, st.st_size).get(lid)
    if raw is None:
        raise NotReady(f"没有 {lid} 这一课")
    return raw


def _block(text: str, lang: str) -> str | None:
    m = re.search(r"```" + lang + r"\s*\n(.*?)```", text, re.S)
    return m.group(1).strip() if m else None


def _bullets(text: str) -> list[str]:
    return [ln.strip()[2:].strip() for ln in text.splitlines() if ln.strip().startswith(("- ", "* "))]


def _front(text: str) -> tuple[dict, str]:
    """开头 --- 之间的 key: value；只认单行，够课笔记用。"""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise BadNote("开头的 --- 没有闭合")
    _, head, body = parts

    def unquote(v: str) -> str:  # Obsidian 给带冒号的值加引号：title: "Agent: 循环"
        v = v.strip()
        return v[1:-1] if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'" else v
    return {k.strip(): unquote(v) for k, v in (ln.split(":", 1) for ln in head.strip().splitlines() if ":" in ln)}, body


def _parse_note(lid: str, text: str) -> dict:
    fm, body = _front(text)
    if fm.get("id") != lid:
        raise BadNote(f"笔记里写的 id 是 {fm.get('id')}，文件名是 {lid}")
    parts = {}
    for chunk in re.split(r"^## ", body, flags=re.M)[1:]:
        title, _, rest = chunk.partition("\n")
        t = title.strip()
        if t in SECTIONS:
            parts[SECTIONS[t]] = rest.strip()
        elif t in OPT_SECTIONS:
            parts[OPT_SECTIONS[t]] = rest.strip()
    missing = [k for k, v in SECTIONS.items() if not parts.get(v)]
    if missing:
        raise BadNote("笔记缺这几块：" + "、".join(missing))
    flow, quiz = _block(parts["flow"], "mermaid"), _block(parts["quiz"], "json")
    if not flow or not quiz:
        raise BadNote("流程图要放在 ```mermaid 里，过关题要放在 ```json 里")
    try:
        quiz = json.loads(quiz)
    except ValueError as e:
        raise BadNote(f"过关题的 JSON 读不出来：{e}") from e
    check_quiz(quiz, 4, "过关题")
    predict = _parse_predict(parts.get("predict"))
    feynman = _parse_feynman(parts.get("feynman"))
    drifts, judge = _bullets(parts["drifts"]), _bullets(parts["judge"])
    if not drifts or not judge:
        raise BadNote("「AI 常在哪跑偏」「你要做的判断」要写成 - 开头的列表")
    return {**fm, "kid": parts["kid"], "flow": flow, "ai_does": parts["ai_does"], "drifts": drifts, "judge": judge,
            "quiz": quiz, "follow": parts.get("follow") or None, "predict": predict, "feynman": feynman}


def _parse_predict(raw: str | None) -> dict | None:
    if not raw:
        return None
    blk = _block(raw, "json")
    if not blk:
        raise BadNote("破冰预测要放在 ```json 里")
    try:
        p = json.loads(blk)
    except ValueError as e:
        raise BadNote(f"破冰预测的 JSON 读不出来：{e}") from e
    check_quiz([p], 1, "破冰预测")
    return p


def _parse_feynman(raw: str | None) -> dict | None:
    if not raw:
        return None
    blk = _block(raw, "json")
    if not blk:
        raise BadNote("费曼反诘要放在 ```json 里")
    try:
        f = json.loads(blk)
    except ValueError as e:
        raise BadNote(f"费曼反诘的 JSON 读不出来：{e}") from e
    if not (isinstance(f, dict) and isinstance(f.get("q"), str) and f["q"].strip()
            and isinstance(f.get("rubric"), list) and 2 <= len(f["rubric"]) <= 5
            and all(isinstance(x, str) and x.strip() for x in f["rubric"])
            and isinstance(f.get("ref"), str) and f["ref"].strip()):
        raise BadNote("费曼反诘格式不对（要有 q、2–5 条 rubric 判定点、ref 参考要点）")
    return f


def _note_path(lid: str, cfg) -> Path:
    hit = next(notes_dir(cfg).rglob(f"{lid}.md"), None) if notes_dir(cfg).is_dir() else None
    if hit is None:
        raise NotReady("这一课还没备好")
    return hit


def _done(cfg) -> dict:
    d = map_sync.read(cfg.map_progress_json)
    return d["progress"].get("done", {}) if d else {}


def _topic(d: Path) -> dict | None:
    """一个专题文件夹的 _topic.md：line（线的 id，缺了用文件夹名）、name、about、can、link_<从>_<到>: 为什么。"""
    try:
        fm, _ = _front((d / "_topic.md").read_text(encoding="utf-8-sig"))
    except (BadNote, OSError, UnicodeDecodeError):
        return None  # 没有或写坏了：不算专题，别让整张网打不开
    return {**fm, "line": fm.get("line") or d.name, "name": fm.get("name") or d.name}


def _fm_video(n: dict) -> dict:
    """专题课不在地图里，视频写在笔记 frontmatter：video（YouTube id）、video_t（起始秒）、video_title、video_ch、video_seg。"""
    try:
        t = int(n.get("video_t", 0))
    except ValueError:
        t = 0  # 写错了就从头放，别让整课打不开
    return {"id": n.get("video"), "t": t, "title": n.get("video_title", ""), "ch": n.get("video_ch", ""), "seg": n.get("video_seg", "")}


def page_file(lid: str, cfg=None) -> Path | None:
    """图文讲解页：图解/<课号>.html；没有就 None。"""
    root = notes_dir(cfg or load_config()) / "图解"
    if not re.fullmatch(r"[A-Za-z0-9-]+", lid):
        return None
    # 列出来按真名比：Windows 不分大小写，直接拼路径 C2 会命中 c2.html
    f = next((p for p in root.glob("*.html") if p.name == f"{lid}.html"), None)
    return f if f and f.is_file() and f.resolve().is_relative_to(root.resolve()) else None


def get(lid: str, cfg=None) -> dict:
    cfg = cfg or load_config()
    try:
        raw = _skeleton(lid, cfg)
    except NotReady:
        raw = None  # 不在地图里：可能是专题文件夹（工作台实战、AI原理与编排……）里的课，骨架写在笔记 frontmatter
    path = _note_path(lid, cfg)
    n = _parse_note(lid, path.read_text(encoding="utf-8-sig"))
    t = None if raw else _topic(path.parent)
    if raw is None and t is None and not (not Path(cfg.map_html).is_file() and str(n.get("week", "")).isdigit()):
        raise NotReady(f"没有 {lid} 这一课")  # 地图在但没这课、又不在专题里；地图不在时靠属性区 week 认周课
    v = (raw or {}).get("vid") or _fm_video(n)
    week = int(raw["w"]) if raw else int(n["week"]) if t is None else None
    return {"id": lid, "week": week, "min": int(n["min"]) if str(n.get("min", "")).isdigit() and int(n["min"]) > 0 else None,
            "title": n.get("title") or (raw["title"] if raw else lid),  # 笔记写了标题就用笔记的（Agent 课只讲原理，地图标题是动手的话）
            "line": t["line"] if t else (raw or {}).get("dim") or ai_graph._default_line(week), "topic": t["name"] if t else None,
            "video": {"yt": v["id"], "start": int(v.get("t", 0)), "seg": v.get("seg", ""), "title": v.get("title", ""), "ch": v.get("ch", "")} if v.get("id") else None,
            **{k: n[k] for k in ("kid", "flow", "ai_does", "drifts", "judge", "quiz", "follow", "predict", "feynman")},
            "labs": [x.strip() for x in re.split(r"[,，\s]+", str(n.get("labs", ""))) if x.strip()],
            "page": page_file(lid, cfg) is not None,
            "done": bool(_done(cfg).get(lid)),
            "recorded": _marker(lid) in _record_text(cfg)}  # 旧版地图过的课 done 为真但还没记过，新页过关照样要记


def _marker(lid: str) -> str:
    return f"<!-- lesson:{lid} -->"


def _record_text(cfg) -> str:
    rec = notes_dir(cfg) / RECORD
    return rec.read_text(encoding="utf-8") if rec.is_file() else ""


def check_quiz(quiz, n_min: int, name: str) -> None:
    """AI 课的过关题和编码课的先猜后看共用：n_min–6 道，每道 q、3–4 个选项 c、答案下标 a、解释 e。"""
    if not isinstance(quiz, list) or not n_min <= len(quiz) <= 6:
        raise BadNote(f"{name}要 {n_min}–6 道，现在是 {len(quiz) if isinstance(quiz, list) else 0} 道")
    for i, q in enumerate(quiz, 1):
        if not (isinstance(q, dict) and isinstance(q.get("q"), str) and isinstance(q.get("c"), list) and 3 <= len(q["c"]) <= 4
                and isinstance(q.get("a"), int) and 0 <= q["a"] < len(q["c"]) and q.get("e")):
            raise BadNote(f"{name}第 {i} 道格式不对（要有 q、3–4 个选项 c、答案下标 a、解释 e）")


def miss_lines(quiz: list[dict], wrong: list[dict] | None) -> list[str]:
    """第一次答错的那几道，写成学习记录里的子条目；没有答错返回 []。"""
    out = []
    for w in wrong or []:
        if 0 <= w.get("q", -1) < len(quiz):
            q = quiz[w["q"]]
            picked = q["c"][w["picked"]] if 0 <= w.get("picked", -1) < len(q["c"]) else "?"
            out.append(f"  - {q['q'].splitlines()[0]} —— 我选了「{picked}」，对的是「{q['c'][q['a']]}」")
    return out


def append_record(cfg, marker: str, entry: str) -> bool:
    """学习记录.md 里没有这个标记才追加一段，返回追加了没有。写不进就抛 OSError（调用方的进度不动）。"""
    old = _record_text(cfg)
    if marker in old:
        return False
    rec = notes_dir(cfg) / RECORD
    rec.parent.mkdir(parents=True, exist_ok=True)
    with rec.open("a", encoding="utf-8") as f:
        f.write((HEAD if not old else "") + "\n" + entry)
    return True


def _entry(l: dict, wrong: list[dict]) -> str:
    where = f"第 {l['week']} 周" if l["week"] else l["topic"]
    out = [_marker(l["id"]), f"### {date.today():%Y-%m-%d} · {where} · {l['title']}",
           f"- 学完能判断：{l['judge'][0] if l['judge'] else '—'}"]
    miss = miss_lines(l["quiz"], wrong)
    out += ["- 第一次答错：", *miss] if miss else ["- 第一次就全对"]
    return "\n".join(out) + "\n"


def passed(lid: str, wrong: list[dict], cfg=None) -> dict:
    """先记学习记录（写不进就抛 OSError，进度不动），再标进度。同一课只记一段。"""
    cfg = cfg or load_config()
    l = get(lid, cfg)
    recorded = append_record(cfg, _marker(lid), _entry(l, wrong))
    cur = map_sync.read(cfg.map_progress_json)
    prog = dict(cur["progress"]) if cur else {"start": date.today().isoformat()}
    prog["done"] = {**prog.get("done", {}), lid: True}
    map_sync.write(cfg.map_progress_json, {"savedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "progress": prog, "summary": cur.get("summary") if cur else None})
    return {"id": lid, "recorded": recorded}


def _num(p: Path) -> int:
    d = re.sub(r"\D", "", p.stem)
    return int(d) if d else 0


def _lessons_in(d: Path, done: dict, key=_num) -> list[dict]:
    out = []
    for p in sorted((p for p in d.glob("*.md") if not p.name.startswith("_")), key=key):
        try:
            fm, _ = _front(p.read_text(encoding="utf-8-sig"))
        except (BadNote, OSError, UnicodeDecodeError):
            continue  # 写坏的先不列，上课页打开它会说哪里错
        out.append({"id": p.stem, "title": fm.get("title") or p.stem, "done": bool(done.get(p.stem))})
    return out


def _wk(p: Path):
    m = re.match(r"w(\d+)d(\d+)", p.stem)
    return (int(m[1]), int(m[2])) if m else (999, 0)


def catalog(cfg=None) -> list[dict]:
    """全部课：每个专题文件夹一组（按文件夹名），所有 第NN周 文件夹并成最后一组。"""
    cfg = cfg or load_config()
    root, done, groups, weeks = notes_dir(cfg), _done(cfg), [], []
    for d in sorted(x for x in root.iterdir() if x.is_dir()) if root.is_dir() else []:
        if t := _topic(d):
            groups.append({"line": t["line"], "name": t["name"], "lessons": _lessons_in(d, done)})
        elif re.fullmatch(r"第\d+周", d.name):
            weeks.append(d)
    ls = [l for d in weeks for l in _lessons_in(d, done, _wk)]
    ls.sort(key=lambda l: _wk(Path(l["id"])))
    return groups + ([{"line": "weeks", "name": "早先的周课", "lessons": ls}] if ls else [])


FEYNMAN_SYSTEM = """你是一位「严格但不傲慢的 AI 工程面试官 + 耐心把原理讲透的导师」。学生刚学完一节 AI 原理课，正在通过费曼反诘把底层逻辑真正吃透。

评审与教学规矩：
1. 严格判定、不打圆场：空泛堆术语（只甩名词不讲因果）不算答对；对照给定的 rubric 判定点逐条核对。
2. 【最新优先，严禁机械判前后冲突】：
   - 在多轮补充或修改中，如果学生新一轮的说法修正了上一轮的错误或与前文有冲突，一律以学生**最新一轮的修正**为准，绝不因为历史回答里说过错话就判前后矛盾扣分。
   - 即使学生在同一段文本里前后修改（后面补充推翻了前面说错的），也以最后给出的正确结论为准，只顺手轻提一句「表述时把前面旧错句删掉会更利落」。
3. 【多轮模式判定规则】：
   - review（首轮）：逐条对照 rubric，答透因果进 hits，漏掉或讲错进 misses。
   - supplement（补充/修正轮）：上一轮已经命中的 hits 默认累计保留进本轮 hits（除非学生本轮明确推翻了它）；学生只需补齐或修正剩余 misses。只要「历史已命中 + 本轮新补齐/修正」覆盖了全部 rubric 且无逻辑硬伤，就判 passed=true。
   - rewrite（整篇重写轮）：只按本轮完整回答独立评审，忽略前几轮历史错话。
4. 【没答对就重新讲透底层逻辑（核心教学要求）】：
   - critique：2–3 句简明中文，先肯定答对的部分，再直指关键缺口或理解偏差（若修正了旧错，明确告知「以你最新修正为准」）。
   - teach：只要 passed=false，**必须为 misses 里的每一个漏点/错点生成一条精讲**：
     - point：对应的核心判定点名称；
     - gap：学生刚才的理解具体差在哪、为什么这样说不够/不对；
     - logic：把这一块的底层逻辑重新用 2–4 句大白话讲透（讲清「为什么会这样 → 因果链 → 工程上会出什么问题」），绝不只丢结论；
     - example：给一个贴近工作台或真实工程场景的具体小例子，一看就懂。
   - 若 passed=true，teach 可留空数组 []，或只补 1 条进阶工程边界。
5. followup：若 passed=false，只针对剩余 misses 提 1 个具体引导问题（不要重复考已经 hits 的点）；若 passed=true，提 1 个顺手延展的思考题。
6. polished_answer：仅当 passed=true 时，基于学生几轮自己讲过的话整合成一段 3–5 句、逻辑顺畅、无前后冲突的面试口述参考；passed=false 时返回空字符串 ""。"""

FEYNMAN_EXPLAIN_SYSTEM = """你是一位擅长把复杂 AI 底层原理讲透的工程导师。学生对这道费曼反诘题没看明白或没有思路，请你直接把这道题背后的底层逻辑彻底讲清楚，帮他真正吃透后再自己复述。

规矩：
- 不要居高临下，也不要只背定义；用大白话把每条判定点背后的「为什么会这样 → 因果链 → 工程上会出什么事故」拆开讲透。
- summary：1–2 句点破这道题真正考的底层本质。
- teach：严格覆盖全部 rubric 判定点，每条包含：
  - point：核心判定点名称；
  - gap：新手在这一块最容易混淆的直觉误区（如果学生写了一点草稿，顺便指出卡在哪）；
  - logic：2–4 句大白话讲透底层机制与因果链；
  - example：一个具体、贴近工作台或真实 AI 工程的小例子。
- try_prompt：1 句温和具体的复述引导，鼓励学生看懂后合上提示用自己的话讲一遍。"""

_TEACH_ITEM = {
    "type": "object", "additionalProperties": False,
    "required": ["point", "gap", "logic", "example"],
    "properties": {
        "point": {"type": "string"},
        "gap": {"type": "string"},
        "logic": {"type": "string"},
        "example": {"type": "string"},
    },
}

FEYNMAN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["passed", "hits", "misses", "critique", "teach", "followup", "polished_answer"],
    "properties": {
        "passed": {"type": "boolean"},
        "hits": {"type": "array", "items": {"type": "string"}},
        "misses": {"type": "array", "items": {"type": "string"}},
        "critique": {"type": "string"},
        "teach": {"type": "array", "items": _TEACH_ITEM},
        "followup": {"type": "string"},
        "polished_answer": {"type": "string"},
    },
}

FEYNMAN_EXPLAIN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["summary", "teach", "try_prompt"],
    "properties": {
        "summary": {"type": "string"},
        "teach": {"type": "array", "items": _TEACH_ITEM},
        "try_prompt": {"type": "string"},
    },
}


def _lesson_brief(l: dict) -> str:
    bits = []
    if l.get("kid"):
        bits.append("核心类比：" + str(l["kid"])[:600])
    if l.get("ai_does"):
        bits.append("机制要点：" + str(l["ai_does"])[:600])
    if l.get("drifts"):
        bits.append("常见跑偏：" + "；".join(str(x) for x in l["drifts"][:5]))
    if l.get("judge"):
        bits.append("工程判断：" + "；".join(str(x) for x in l["judge"][:5]))
    return "\n".join(bits)


def feynman_review(lid: str, answer: str = "", history: list[dict] | None = None,
                   mode: str = "review", cfg=None, client=None) -> dict:
    """用 AI 面试官按本课费曼反诘的 rubric 评审学生回答，或直接讲透底层逻辑。"""
    from workbench import chat

    l = get(lid, cfg)
    fey = l.get("feynman")
    if not fey:
        raise NotReady("这一课还没有费曼反诘题")
    if mode not in ("review", "supplement", "rewrite", "explain"):
        raise ValueError("不支持的评审模式")
    ans = " ".join((answer or "").split())
    if mode != "explain" and not ans:
        raise ValueError("先写下你的回答再提交")
    eff_mode = "supplement" if (mode == "review" and history) else mode

    parts = [
        f"【课程】{l['title']}",
        f"【题目】{fey['q']}",
        "【判定点 rubric】",
        *(f"- {r}" for r in fey["rubric"]),
        f"【参考高分要点（供你准确讲解，不要照抄模板）】\n{fey['ref']}",
    ]
    brief = _lesson_brief(l)
    if brief:
        parts.append(f"【本课核心讲解上下文】\n{brief}")

    if eff_mode == "explain":
        if ans:
            parts.append(f"【学生目前的想法/卡壳草稿】\n{ans[:1500]}")
        system, schema = FEYNMAN_EXPLAIN_SYSTEM, FEYNMAN_EXPLAIN_SCHEMA
    else:
        mode_desc = {
            "review": "review（首轮作答）",
            "supplement": "supplement（补充/修正轮：保留历史已命中的 hits，只需补齐或修正剩余 misses；有冲突一律以最新说法为准）",
            "rewrite": "rewrite（整篇重写轮：只按本轮完整回答独立评审，不计较历史旧错）",
        }[eff_mode]
        parts.append(f"【当前模式】{mode_desc}")
        if history and eff_mode != "rewrite":
            parts.append("【前几轮交锋记录】")
            for idx, h in enumerate(history[-4:], 1):
                if h.get("answer"):
                    parts.append(f"第{idx}轮学生：{str(h['answer'])[:600]}")
                if h.get("hits"):
                    parts.append("  已命中：" + "；".join(str(x) for x in h["hits"][:8]))
                if h.get("misses"):
                    parts.append("  当时漏点：" + "；".join(str(x) for x in h["misses"][:8]))
                if h.get("critique"):
                    parts.append(f"  面试官：{str(h['critique'])[:400]}")
        parts.append(f"【学生本轮提交内容】\n{ans[:3000]}")
        system, schema = FEYNMAN_SYSTEM, FEYNMAN_SCHEMA

    out, why = chat.structured(system, "\n".join(parts), schema, "AI 面试官", client=client, max_tokens=2600)
    if out is None:
        return {"ok": False, "why": f"{why}，可先对照参考要点自查", "ref": fey["ref"]}
    return {"ok": True, "mode": eff_mode, **out, "ref": fey["ref"]}
