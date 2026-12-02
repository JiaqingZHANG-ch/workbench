"""技能清单底账：把编码课、AI 原理课、学习路线、学校课程里已学完/勾完的条目整份写进知识库的 技能清单.md（放哪个文件夹看 config 的 skills_dir）。"""
import re
from pathlib import Path

from workbench import code_course, lessons, review, route
from workbench.schedule_edit import _write_atomic

FILE = "技能清单.md"
HEAD = "# 技能清单\n\n工作台自动生成，只用来看：学完一课、勾完一章就整份重写。"
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_RECORD_RE = re.compile(r"<!--\s*lesson:([^\s>]+)\s*-->\s*\r?\n###\s*(\d{4}-\d{2}-\d{2})\b")
_WIKILINK_RE = re.compile(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]")
_CODE_PREFIX_RE = re.compile(r"^(?:[A-Z0-9_-]*\d[A-Z0-9_-]*|[A-Z]{2,})(?:\s+|$)")


def _iso_date(v) -> str | None:
    return v if isinstance(v, str) and _DATE_RE.fullmatch(v) else None


def _sort_lines(rows: list[tuple[str | None, str]]) -> list[str]:
    dated = [r for r in rows if r[0]]
    undated = [r for r in rows if not r[0]]
    dated.sort(key=lambda r: r[0], reverse=True)
    return [r[1] for r in dated] + [r[1] for r in undated]


def _clean_wikilinks(text: str) -> str:
    return _WIKILINK_RE.sub(r"\1", text).strip()


def _french_name(code: str) -> str:
    s = _CODE_PREFIX_RE.sub("", (code or "").strip()).strip()
    return s if re.search(r"[A-Za-z]", s) else ""


def _code_group(cfg, exps: list[dict]) -> list[str]:
    st = code_course._state(cfg)
    lv = code_course.levels(cfg, exps)
    done_exps: dict[str, list[str]] = {}
    for e in exps:
        if e.get("lesson") and e.get("done"):
            done_exps.setdefault(e["lesson"], []).append(e["id"])
    rows: list[tuple[str | None, str]] = []
    for x in lv:
        for l in x["lessons"]:
            if l.get("status") != "passed":
                continue
            lid = l["id"]
            dt = _iso_date((st.get(lid) or {}).get("passed"))
            ex_ids = done_exps.get(lid) or []
            ev = f"{lid} · 实验 {'、'.join(ex_ids)}" if ex_ids else lid
            rows.append((dt, f"- {l['title']} · {ev} · {dt or '—'}"))
    return _sort_lines(rows)


def _ai_group(cfg) -> list[str]:
    dates = dict(_RECORD_RE.findall(lessons._record_text(cfg)))
    seen: set[str] = set()
    rows: list[tuple[str | None, str]] = []
    for g in lessons.catalog(cfg):
        for l in g["lessons"]:
            lid = l["id"]
            if not l.get("done") or lid in seen:
                continue
            seen.add(lid)
            dt = _iso_date(dates.get(lid))
            rows.append((dt, f"- {l['title']} · {lid} · {dt or '—'}"))
    return _sort_lines(rows)


def _route_group(cfg, exps: list[dict]) -> list[str]:
    st = route.status(cfg, exps)
    checks = route._checks(cfg)
    rows: list[tuple[str | None, str]] = []
    for w in st.get("weeks", []):
        for s in w.get("steps", []):
            if s.get("kind") in ("code", "ai") or not s.get("done"):
                continue
            dt = _iso_date(checks.get(s["id"]))
            if not dt and s.get("kind") == "wf" and s["id"].startswith("pj"):
                lab = next((e for e in exps if e.get("id", "").startswith(s["id"] + "-")), None)
                dt = _iso_date(lab.get("done")) if lab else None
            rows.append((dt, f"- {s['title']} · 第 {s['week']} 周 · {dt or '—'}"))
    return _sort_lines(rows)


def _review_group(cfg) -> tuple[list[tuple[str, list[str]]], int]:
    courses = review.load_courses(cfg.courses_dir)
    weights = {w["name"]: w for w in review.load_weights(cfg.courses_dir)}
    groups: list[tuple[str, list[str]]] = []
    total = 0
    for c in courses:
        done = [it for it in c.items if it.done]
        if not done:
            continue
        fr = _french_name(weights.get(c.name, {}).get("code", ""))
        head = f"### {c.name} {fr}" if fr else f"### {c.name}"
        lines = [f"- {_clean_wikilinks(it.text)} · {c.name} · —" for it in done]
        groups.append((head, lines))
        total += len(done)
    return groups, total


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


def build(cfg, exps: list[dict]) -> str:
    """从四个现有来源现算底账 Markdown，不写盘；单个来源异常时只置空该组。"""
    code_lines = _safe(lambda: _code_group(cfg, exps), [])
    ai_lines = _safe(lambda: _ai_group(cfg), [])
    route_lines = _safe(lambda: _route_group(cfg, exps), [])
    review_groups, review_count = _safe(lambda: _review_group(cfg), ([], 0))

    summary = (
        f"Python 编码 {len(code_lines)} 课 · AI 原理与 Agent {len(ai_lines)} 课"
        f" · 学习路线 {len(route_lines)} 步 · 学校课程 {review_count} 章"
    )
    out = [HEAD, "", summary]

    for title, lines in (
        ("## Python 编码", code_lines),
        ("## AI 原理与 Agent 工程", ai_lines),
        ("## 学习路线", route_lines),
    ):
        out += ["", title, ""]
        out += lines if lines else ["还没有"]

    out += ["", "## 学校课程", ""]
    if not review_groups:
        out.append("还没有")
    else:
        for i, (head, lines) in enumerate(review_groups):
            if i:
                out.append("")
            out += [head, "", *lines]

    return "\n".join(out) + "\n"


def mirror(cfg, exps: list[dict]) -> str | None:
    """将底账原子写进知识库的 技能清单.md；不抛，写不进或未配置返回原因。"""
    if not getattr(cfg, "vault_dir", None):
        return "vault_dir 未配置"
    try:
        code_course._state(cfg, strict=True)
        text = build(cfg, exps)
        out = Path(cfg.vault_dir) / str(cfg.skills_dir or "") / FILE
        out.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(out, text, False)
    except (OSError, ValueError) as e:
        return str(e)
    return None
