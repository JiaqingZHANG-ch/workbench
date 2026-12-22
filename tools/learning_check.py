"""每日学习核对脚本（确定性抽取与 grep，不做语义判断）：
复用 workbench.memory_digest 的会话解析（Claude 助理与 Antigravity 助理），
抽取出某天主人对各助理说的话里命中纠正词表的条目，取 8 字以上连续无标点片段，
到该助理家目录的 MEMORY.md、memory/、skills/ 里 grep，输出记了没与命中文件:行号。

用法：
  .venv\\Scripts\\python.exe tools/learning_check.py --day 2026-12-16 --json
"""
import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from workbench import memory_digest as md

CORRECTION_WORDS: tuple[str, ...] = (
    "不对",
    "不是",
    "错了",
    "为什么没",
    "我说过",
    "我说了",
    "又",
    "还是",
    "重新",
    "太丑",
    "不行",
)

MIN_SEGMENT_LEN = 8
_PUNCT_RE = re.compile(
    r"[\s，。！？、；：“”‘’（）【】《》「」『』—…·,.!?;:()\[\]{}<>\"'`~@#$%^&*+=|\\/-]+"
)
_FORBIDDEN_PARTS = ("07-个人档案/性格", "07-个人档案/财务")
_SKIP_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".svg",
    ".mp3", ".mp4", ".wav", ".m4a", ".mov", ".avi", ".mkv",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".db", ".sqlite", ".pyc", ".exe", ".dll",
}


def redact(text: str) -> str:
    return md.redact(text)


def matched_correction_words(text: str) -> list[str]:
    return [w for w in CORRECTION_WORDS if w in text]


def extract_segments(text: str, min_len: int = MIN_SEGMENT_LEN) -> list[str]:
    """去标点后取 8 字以上的连续片段（可多段）；长口播段按步长滑窗切出 8 字片段，便于在精简笔记里命中。"""
    runs = [r for r in _PUNCT_RE.split(text) if r]
    long_runs = [r for r in runs if len(r) >= min_len]
    if not long_runs:
        joined = "".join(runs)
        if len(joined) >= min_len:
            long_runs = [joined]

    segs: list[str] = []
    seen: set[str] = set()

    def _add(s: str) -> None:
        if len(s) >= min_len and s not in seen:
            seen.add(s)
            segs.append(s)

    for run in long_runs:
        if len(run) <= 12:
            _add(run)
        else:
            step = max(min_len // 2, 1)
            for i in range(0, len(run) - min_len + 1, step):
                _add(run[i:i + min_len])
            _add(run[-min_len:])
    return segs


def _is_forbidden(path: Path) -> bool:
    norm = str(path.resolve()).replace("\\", "/")
    return any(bad in norm for bad in _FORBIDDEN_PARTS)


def _iter_memory_files(bot_home: Path | None) -> list[tuple[str, Path]]:
    """收集助理家目录下 MEMORY.md、memory/、skills/ 的可读文本文件，返回 [(相对路径, Path), ...]。"""
    if not bot_home or not bot_home.is_dir():
        return []
    files: list[tuple[str, Path]] = []
    mem_md = bot_home / "MEMORY.md"
    if mem_md.is_file() and not _is_forbidden(mem_md):
        files.append(("MEMORY.md", mem_md))
    for sub in ("memory", "skills"):
        d = bot_home / sub
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*")):
            if not p.is_file():
                continue
            if p.suffix.lower() in _SKIP_EXTS:
                continue
            if _is_forbidden(p):
                continue
            rel = p.relative_to(bot_home).as_posix()
            files.append((rel, p))
    return files


def _grep_segments(files: list[tuple[str, Path]], segments: list[str]) -> list[str]:
    if not files or not segments:
        return []
    hits: list[str] = []
    seen: set[str] = set()
    for rel, path in files:
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8-sig", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            norm_line = _PUNCT_RE.sub("", line)
            if not norm_line:
                continue
            if any(seg in norm_line for seg in segments):
                loc = f"{rel}:{lineno}"
                if loc not in seen:
                    seen.add(loc)
                    hits.append(loc)
    return hits


def check_day(
    day: date,
    *,
    projects: Path | None = None,
    agy: Path | None = None,
    bots_dir: Path | None = None,
    bots_prefix: str | None = None,
) -> dict:
    """检查指定日期所有助理收到的命中纠正词的主人消息，返回可 JSON 序列化的结构。"""
    bdir = md.BOTS_DIR if bots_dir is None else Path(bots_dir)
    proj = (Path.home() / ".claude" / "projects") if projects is None else Path(projects)
    if agy is None:
        appdata = os.environ.get("APPDATA")
        agy_dir = (Path(appdata) / "orca" / "agy-sessions") if appdata else None
    else:
        agy_dir = Path(agy)
    prefix = md.BOTS_PREFIX if bots_prefix is None else bots_prefix

    stats: dict = {}
    entries, _ = md.collect_bot_turns(day, projects=proj, agy=agy_dir, bots_dir=bdir, bots_prefix=prefix, stats=stats)
    assistants: dict[str, list[dict]] = {}
    summary: dict[str, dict[str, int]] = {}

    for ent in entries.values():
        name = ent["name"]
        files = _iter_memory_files(ent["home"])
        items = assistants.setdefault(name, [])
        for dt, user_text, _reply in ent["turns"]:
            words = matched_correction_words(user_text)
            if not words:
                continue
            clean_text = redact(user_text)
            segs = extract_segments(clean_text)
            hits = _grep_segments(files, segs)
            items.append(
                {
                    "助理": name,
                    "时间": f"{dt:%H:%M}",
                    "原话": clean_text,
                    "命中词": words,
                    "记了没": bool(hits),
                    "命中": hits,
                }
            )
        recorded = sum(1 for x in items if x["记了没"])
        summary[name] = {"总数": len(items), "已记": recorded, "未记": len(items) - recorded}

    return {"day": day.isoformat(), "来源": stats["source"], "提示": stats["warning"], "报错": stats["error"], "assistants": assistants, "summary": summary}


def _format_plain(data: dict) -> str:
    lines = [f"学习核对 · {data['day']}", *filter(None, [data["提示"]])]
    for name, items in data["assistants"].items():
        st = data["summary"][name]
        lines.append(f"\n## {name}（命中 {st['总数']} 条，已记 {st['已记']}，未记 {st['未记']}）")
        if not items:
            lines.append("- （无命中纠正词的主人消息）")
            continue
        for it in items:
            flag = "已记" if it["记了没"] else "未记"
            where = f" → {', '.join(it['命中'][:3])}" if it["命中"] else ""
            snippet = it["原话"].replace("\n", " ")[:100]
            lines.append(f"- [{flag}] {it['时间']} {snippet}{where}")
    return redact("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools/learning_check.py")
    ap.add_argument("--day", default=(date.today() - timedelta(days=1)).isoformat(), help="YYYY-MM-DD，默认昨天")
    ap.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 格式输出")
    ap.add_argument("--projects", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument(
        "--agy",
        default=str(Path(os.environ["APPDATA"]) / "orca" / "agy-sessions") if os.environ.get("APPDATA") else None,
    )
    ap.add_argument("--bots", default=str(md.BOTS_DIR))
    a = ap.parse_args(argv)

    data = check_day(
        date.fromisoformat(a.day),
        projects=Path(a.projects),
        agy=Path(a.agy) if a.agy else None,
        bots_dir=Path(a.bots),
    )
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.as_json:
        print(redact(json.dumps(data, ensure_ascii=False, indent=2)))
    else:
        print(_format_plain(data), end="")
    return 1 if data["报错"] else 0  # Orca 库里 0 条主人的话：结果照打，但不能当成没说话


if __name__ == "__main__":
    raise SystemExit(main())
