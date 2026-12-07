"""编码课（用户 11-27）：左侧栏单独一页，一课只讲一个小概念：视频 → 讲给十五岁的你 → 电脑一步步怎么跑 → 常见的错 →
法语关键词 → 先猜后看（点选）→ 练习场里 课: pyNN 的三个实验。课笔记在 04-AI学习/编码课/第N级/pyNN.md。
先猜后看全对、每个实验都绿过一次 = 过关，追加一段到 AI学习课/学习记录.md（只记一次）。进度在工作台 data/code-course.json。"""
import json
import re
from datetime import date, datetime
from pathlib import Path

from workbench.lessons import BadNote, NotReady, _bullets, _front, append_record, check_quiz, miss_lines
from workbench.schedule_edit import _write_atomic

SECTIONS = {"讲给十五岁的你": "teach", "电脑一步步怎么跑": "trace", "常见的错": "errors", "法语关键词": "words", "先猜后看": "quiz"}


def root(cfg) -> Path:
    return Path(cfg.map_progress_json).parent / "编码课"


def _state_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("code-course.json")


def _state(cfg, strict: bool = False) -> dict:
    """strict（要写回前读）：还没有文件才当空；读不了、坏了就抛错，不拿空的覆盖别的课的进度。"""
    try:
        d = json.loads(_state_path(cfg).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        if strict:
            raise
        return {}
    if not isinstance(d, dict):
        if strict:
            raise ValueError("code-course.json 不是一个对象")
        return {}
    return d


def _num(p: Path) -> list:
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.stem)]


def _files(cfg) -> list[Path]:
    r = root(cfg)
    return sorted((p for p in r.glob("*/py*.md")), key=lambda p: (_num(p.parent), _num(p))) if r.is_dir() else []


def _parse(lid: str, text: str) -> dict:
    fm, body = _front(text)
    if fm.get("id") != lid:
        raise BadNote(f"笔记里写的 id 是 {fm.get('id')}，文件名是 {lid}")
    parts = {}
    for chunk in re.split(r"^## ", body, flags=re.M)[1:]:
        title, _, rest = chunk.partition("\n")
        if title.strip() in SECTIONS:
            parts[SECTIONS[title.strip()]] = rest.strip()
    missing = [k for k, v in SECTIONS.items() if not parts.get(v)]
    if missing:
        raise BadNote("笔记缺这几块：" + "、".join(missing))
    try:
        m = re.search(r"```json\s*\n(.*)\n```[ \t]*$", parts["quiz"], re.S | re.M)  # 题干里可能有 ```python，收尾的 ``` 要独占一行
        quiz = json.loads(m.group(1) if m else "")
    except ValueError as e:
        raise BadNote(f"先猜后看要放在 ```json 里，读不出来：{e}") from e
    check_quiz(quiz, 3, "先猜后看")
    errors, words = _bullets(parts["errors"]), _bullets(parts["words"])
    if not errors or not words:
        raise BadNote("「常见的错」「法语关键词」要写成 - 开头的列表")
    try:
        t = int(fm.get("video_t", 0))
    except ValueError:
        t = 0
    video = {"yt": fm["video"], "start": t, "title": fm.get("video_title", ""), "ch": fm.get("video_ch", "")} if fm.get("video") else None
    return {"title": fm.get("title", lid), "video": video, "teach": parts["teach"], "trace": parts["trace"],
            "errors": errors, "words": words, "quiz": quiz}


def _status(lid: str, st: dict) -> str:
    s = st.get(lid, {})
    return "passed" if s.get("passed") else "quiz" if s.get("quiz") else "new"


def _mine(lid: str, exps: list[dict]) -> list[dict]:
    return [x for x in exps if x.get("lesson") == lid]


def _about(teach: str) -> str:
    return next((ln.strip() for ln in teach.splitlines() if ln.strip() and not ln.lstrip().startswith(("#", "```"))), "")


_META_CACHE: dict[str, tuple[int, int, dict]] = {}


def _meta(p: Path) -> dict | None:
    """按文件 (mtime_ns, size) 缓存单课元数据，避免 list_all + levels 或状态更新时反复全盘解析 113 篇笔记。"""
    try:
        st = p.stat()
    except OSError:
        return None
    key, sig = str(p), (st.st_mtime_ns, st.st_size)
    hit = _META_CACHE.get(key)
    if hit and hit[0] == sig[0] and hit[1] == sig[1]:
        return hit[2]
    lid = p.stem
    try:
        text = p.read_text(encoding="utf-8-sig")
        fm, _ = _front(text)
    except (BadNote, OSError, UnicodeDecodeError):
        return None
    try:
        about = _about(_parse(lid, text)["teach"])
    except BadNote:
        about = ""
    meta = {"id": lid, "title": fm.get("title", lid), "level": p.parent.name, "about": about[:80]}
    if str(fm.get("min", "")).isdigit() and int(fm["min"]) > 0:
        meta["min"] = int(fm["min"])
    _META_CACHE[key] = (sig[0], sig[1], meta)
    return meta


def list_all(cfg, exps: list[dict]) -> list[dict]:
    """exps：practice.list_all 的结果（带 lesson / done / redo）。写坏的课照样列，只是没有简介。"""
    st, out = _state(cfg), []
    by_lesson: dict[str, list[dict]] = {}
    for x in exps:
        if x.get("lesson"):
            by_lesson.setdefault(x["lesson"], []).append(x)
    for p in _files(cfg):
        m = _meta(p)
        if m is None:
            continue
        lid = m["id"]
        mine = by_lesson.get(lid, ())
        item = {**m, "status": _status(lid, st), "n_exp": len(mine),
                "n_done": sum(bool(x.get("done")) for x in mine),
                "redo": any(x.get("redo") for x in mine)}
        out.append(item)
    return out


def get(lid: str, cfg, exps: list[dict]) -> dict:
    p = next((p for p in _files(cfg) if p.stem == lid), None)
    if p is None:
        raise NotReady(f"没有 {lid} 这一课")
    return {"id": lid, "level": p.parent.name, **_parse(lid, p.read_text(encoding="utf-8-sig")),
            "status": _status(lid, _state(cfg)), "exps": _mine(lid, exps)}


def _entry(l: dict, wrong: list[dict], mine: list[dict]) -> str:
    out = [f"<!-- code:{l['id']} -->", f"### {date.today():%Y-%m-%d} · 编码课 · {l['title']}"]
    miss = miss_lines(l["quiz"], wrong)
    out += ["- 先猜后看第一次猜错：", *miss] if miss else ["- 先猜后看第一次就全对"]
    peeked = [x["title"] for x in mine if x.get("peeked")]
    out.append("- 看了答案才写对的实验：" + "、".join(peeked) if peeked else "- 实验都是自己写对的")
    return "\n".join(out) + "\n"


def progress(lid: str, cfg, exps: list[dict], quiz: bool = False, wrong: list[dict] | None = None) -> dict:
    """quiz=True：先猜后看刚全对。然后看能不能过关：先猜后看过了 + 这课每个实验都做对过。"""
    l = get(lid, cfg, exps)
    st = _state(cfg, strict=True)
    s = st.setdefault(lid, {})
    if quiz and not s.get("quiz"):
        s["quiz"], s["wrong"] = date.today().isoformat(), wrong or []
    if s.get("quiz") and not s.get("passed") and all(x.get("done") for x in l["exps"]):
        append_record(cfg, f"<!-- code:{lid} -->", _entry(l, s.get("wrong"), l["exps"]))  # 写不进就抛 OSError，进度不动
        s["passed"] = date.today().isoformat()
    _write_atomic(_state_path(cfg), json.dumps(st, ensure_ascii=False), False)
    return {"id": lid, "status": _status(lid, st)}


def levels(cfg, exps: list[dict]) -> list[dict]:
    """路线图（用户 11-28）：编码课/ 下每个「第N级」文件夹是一级，_级.md 写这一级叫什么（title）、讲什么（about）、
    学完能做什么（goal）、和股市项目的关系（project），正文 - 列表是打算讲的课；课还没出的级只显示这些标题。"""
    r = root(cfg)
    if not r.is_dir():
        return []
    lessons, out = list_all(cfg, exps), []
    for d in sorted((d for d in r.iterdir() if d.is_dir() and re.fullmatch(r"第\d+级", d.name)), key=_num):
        try:
            fm, body = _front((d / "_级.md").read_text(encoding="utf-8-sig"))
        except (OSError, BadNote, UnicodeDecodeError):
            fm, body = {}, ""
        mine = [l for l in lessons if l["level"] == d.name]
        out.append({"id": d.name, "n": int(re.sub(r"\D", "", d.name)), "title": fm.get("title", ""), "about": fm.get("about", ""),
                    "goal": fm.get("goal", ""), "project": fm.get("project", ""), "planned": _bullets(body),
                    "lessons": mine, "n_passed": sum(l["status"] == "passed" for l in mine)})
    return out


MIRROR = "编码课进度.md"
TUTOR_DIR = "AI老师对话"


def _cell(s) -> str:
    return " ".join(str(s).split("\n")).replace("|", r"\|")


def mirror(cfg, exps: list[dict]) -> str | None:
    """进度副本（用户 11-28：除了代码，编码课的数据都进 Obsidian）。工作台 data/ 里的 json 是正本，这里每次有变化整份重写，
    给人和 AI 看。不抛：写不进返回原因，刚记下的进度照样算。"""
    try:
        st = _state(cfg, strict=True)
        lv = levels(cfg, exps)
        by = {}
        for e in exps:
            by.setdefault(e.get("lesson"), []).append(e)
        ls = [l for x in lv for l in x["lessons"]]
        cur = next((l for l in ls if l["status"] != "passed"), None)
        es_all = [e for l in ls for e in by.get(l["id"], [])]
        out = ["# 编码课进度", "",
               "工作台自动生成：过关、做对实验、看答案都会整份重写，只用来看，要改在工作台里改。"
               "每课过关时先猜后看错了哪几题记在 [[学习记录]]，AI 老师带着改的对话在 `AI老师对话/`，自己写的代码在练习场，不放这里。", "",
               f"- 更新：{datetime.now():%Y-%m-%d %H:%M}",
               f"- 过关 {sum(l['status'] == 'passed' for l in ls)} / {len(ls)} 课，实验做对 {sum(bool(e.get('done')) for e in es_all)} / {len(es_all)} 个",
               f"- 正在学：{cur['level']} {cur['id']} {cur['title']}" if cur else "- 全部学完了"]
        for x in lv:
            if not x["lessons"]:
                continue
            out += ["", f"## {x['id']} · {x['title']}（过关 {x['n_passed']} / {len(x['lessons'])}）", "",
                    "| 课 | 标题 | 状态 | 实验做对 | 看过答案的实验 | 先猜后看第一次猜错 |", "|---|---|---|---|---|---|"]
            for l in x["lessons"]:
                s, es = st.get(l["id"], {}), by.get(l["id"], [])
                ok = sum(bool(e.get("done")) for e in es)
                state = f"过关 {s['passed']}" if s.get("passed") else "先猜后看过了" if s.get("quiz") else "学到一半" if ok else "没开始"
                peek = "、".join(e["title"] for e in es if e.get("peeked")) or "—"
                wrong = f"{len(s.get('wrong') or [])} 题" if s.get("quiz") else "—"
                out.append(f"| {l['id']} | {_cell(l['title'])} | {state} | {ok} / {len(es)} | {_cell(peek)} | {wrong} |")
        _write_atomic(root(cfg) / MIRROR, "\n".join(out) + "\n", False)
    except (OSError, ValueError) as e:
        return str(e)
    return None


def log_tutor(cfg, task: dict, pid: str, rnd: int, why: str, reply: str) -> str | None:
    """AI 老师每回一次，追加到 编码课/AI老师对话/YYYY-MM-DD｜AI老师对话.md（用户 11-28）。只记检查说了什么、老师说了什么，
    不抄学生代码。追加写，用户同时在 Obsidian 里看也不会被覆盖。不抛。"""
    try:
        day = date.today().isoformat()
        p = root(cfg) / TUTOR_DIR / f"{day}｜AI老师对话.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        head = "" if p.exists() else (f"---\ntags:\n  - 编码课\ndate: {day}\n---\n# {day}｜AI老师对话\n\n"
                                      "编码课实验检查没过时 AI 老师说的话，工作台自动追加，只用来看。整体进度见 [[编码课进度]]。\n")
        first = next((ln for ln in (why or "").splitlines() if ln.strip()), "")
        block = [f"\n### {datetime.now():%H:%M} · {task.get('lesson') or ''} · {task.get('title') or pid}（第 {rnd} 次没过）",
                 f"- 检查说：{first[:300]}", "- 老师说：", *("  > " + ln for ln in reply.splitlines())]
        with open(p, "a", encoding="utf-8") as f:
            f.write(head + "\n".join(block) + "\n")
    except OSError as e:
        return str(e)
    return None


def brief(cfg, lid: str | None) -> str:
    """给 AI 老师的一两行：学生学到哪、这一课先猜后看第一次错了几题。"""
    st = _state(cfg)
    passed = sorted((k for k, v in st.items() if v.get("passed")), key=lambda k: int(re.sub(r"\D", "", k) or 0))
    out = [f"已过关 {len(passed)} 课" + (f"，最近过关的是 {passed[-1]}" if passed else "，还没有过关的课")]
    s = st.get(lid or "", {})
    if s.get("quiz"):
        out.append(f"这一课先猜后看第一次猜错 {len(s.get('wrong') or [])} 题")
    return "；".join(out)


