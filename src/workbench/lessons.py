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
        if title.strip() in SECTIONS:
            parts[SECTIONS[title.strip()]] = rest.strip()
        elif title.strip() == "跟着做":  # 可选：只有「跟着 Claude 搭工作台」这条线写
            parts["follow"] = rest.strip()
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
    drifts, judge = _bullets(parts["drifts"]), _bullets(parts["judge"])
    if not drifts or not judge:
        raise BadNote("「AI 常在哪跑偏」「你要做的判断」要写成 - 开头的列表")
    return {**fm, "kid": parts["kid"], "flow": flow, "ai_does": parts["ai_does"], "drifts": drifts, "judge": judge, "quiz": quiz, "follow": parts.get("follow") or None}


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
    """专题课不在地图里，视频写在笔记 frontmatter：video（YouTube id）、video_t（起始秒）、video_title、video_ch。"""
    try:
        t = int(n.get("video_t", 0))
    except ValueError:
        t = 0  # 写错了就从头放，别让整课打不开
    return {"id": n.get("video"), "t": t, "title": n.get("video_title", ""), "ch": n.get("video_ch", "")}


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
            **{k: n[k] for k in ("kid", "flow", "ai_does", "drifts", "judge", "quiz", "follow")}, "done": bool(_done(cfg).get(lid)),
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
