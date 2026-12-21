"""AI 前沿雷达：GitHub Trending 与 X 热门条目的存储、排行统计、深拆解写入、排队队列与健康检查。

独立数据库 data/radar.db（backup.py 会自动备份 data/*.db）。
HTTP 请求链路里绝不联网，所有抓取由 tools/radar_fetch.py 在定时任务中执行。
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

BOARDS = ("github_daily", "github_weekly", "x_hot")
METRIC_KIND = {
    "github_daily": "stars_today",
    "github_weekly": "stars_week",
    "x_hot": "likes",
}
TAG_VOCAB = (
    "Agent",
    "Harness",
    "Skill",
    "3D/动效",
    "桌面控制",
    "上下文工程",
    "科研工具",
    "工程实战",
)
TAG_VOCAB_SET = frozenset(TAG_VOCAB)
SECTION_KEYS = ("pain", "how", "why_now", "vs", "value")
SECTION_KEYS_SET = frozenset(SECTION_KEYS)
STATE_KEYS = frozenset({"is_read", "saved_to_topic", "queued_for_deep_dive"})
STALE_HOURS = 36
MAX_ONE_LINER_LEN = 40
MAX_SECTION_MD_LEN = 6000

# 公开 AI 关键词表：短词按词边界匹配，长词/短语按子串（大小写不敏感）匹配
AI_WORD_RE = re.compile(
    r"\b("
    r"ai|ml|llm|llms|rag|mcp|vlm|vlms|asr|tts|ocr|nlp|agi|rlhf|dpo|grpo|lora|qlora|"
    r"gguf|onnx|cuda|gpt|gpt-\d[\w.-]*|o1|o3|o4|qwen|llama|mistral|deepseek|claude|"
    r"gemini|openai|anthropic|ollama|vllm|comfyui|aider|cline|opencode|openclaw|"
    r"langchain|langgraph|autogen|crewai|pytorch|tensorflow|diffusers|transformers|"
    r"whisper|copilot|codex|cursor|harness|evals?"
    r")\b",
    re.IGNORECASE,
)
AI_PHRASES = (
    "agent",
    "agentic",
    "artificial intelligence",
    "machine learning",
    "deep learning",
    "neural network",
    "foundation model",
    "language model",
    "vision-language",
    "multimodal",
    "diffusion",
    "fine-tun",
    "finetun",
    "embedding",
    "vector database",
    "vector search",
    "semantic search",
    "knowledge graph",
    "prompt engineering",
    "context engineering",
    "model context protocol",
    "computer use",
    "browser use",
    "coding assistant",
    "code generation",
    "autonomous",
    "inference engine",
    "speech recognition",
    "text-to-speech",
    "text-to-video",
    "text-to-image",
    "image generation",
    "video generation",
    "gaussian splatting",
    "path tracing",
    "world model",
    "robotics",
    "hugging face",
    "huggingface",
    "synthetic data",
    "deep research",
    "reasoning model",
    "智能体",
    "大模型",
    "人工智能",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    author_name TEXT,
    handle TEXT,
    avatar_url TEXT,
    url TEXT NOT NULL,
    desc TEXT,
    lang TEXT,
    ai_related INTEGER NOT NULL DEFAULT 0,
    first_seen TEXT NOT NULL,
    posted_at TEXT,
    one_liner TEXT,
    tags TEXT NOT NULL DEFAULT '[]',
    is_read INTEGER NOT NULL DEFAULT 0,
    saved_to_topic INTEGER NOT NULL DEFAULT 0,
    queued_for_deep_dive INTEGER NOT NULL DEFAULT 0,
    queued_at TEXT,
    deep_dive TEXT,
    deep_dive_at TEXT
);

CREATE TABLE IF NOT EXISTS board_entries (
    board TEXT NOT NULL,
    day TEXT NOT NULL,
    item_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    metric_value INTEGER NOT NULL,
    metric_total INTEGER NOT NULL,
    PRIMARY KEY (board, day, item_id)
);

CREATE INDEX IF NOT EXISTS idx_board_entries_item
    ON board_entries(item_id, day);

CREATE TABLE IF NOT EXISTS star_snapshots (
    item_id TEXT NOT NULL,
    day TEXT NOT NULL,
    stars INTEGER NOT NULL,
    PRIMARY KEY (item_id, day)
);

CREATE TABLE IF NOT EXISTS fetch_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    board TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    error TEXT
);

CREATE INDEX IF NOT EXISTS idx_fetch_runs_board
    ON fetch_runs(board, started_at, id);
"""


class ValidationError(ValueError):
    """请求参数或写入内容不符合接口合同（HTTP 422）。"""


class NotFoundError(LookupError):
    """条目不存在（HTTP 404）。"""


def path_for(cfg) -> Path:
    return Path(cfg.db_path).with_name("radar.db")


def connect(path: Path) -> sqlite3.Connection:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(p, timeout=5)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


def now_iso(now: datetime | None = None) -> str:
    dt = now if now is not None else datetime.now().astimezone()
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt.isoformat(timespec="seconds")


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def is_stale(as_of: str | None, *, now: datetime | None = None) -> bool:
    if not as_of:
        return True
    ref = now if now is not None else datetime.now().astimezone()
    if ref.tzinfo is None:
        ref = ref.astimezone()
    try:
        dt = _parse_iso(as_of)
    except ValueError:
        return True
    return (ref - dt) > timedelta(hours=STALE_HOURS)


def is_ai_related(title: str, desc: str | None = None, topics: list[str] | None = None) -> bool:
    """对仓库名/标题、描述原文和 topics 做公开关键词匹配。"""
    parts = [title or "", desc or ""]
    if topics:
        parts.extend(str(t) for t in topics)
    haystack = " ".join(parts)
    if not haystack.strip():
        return False
    if AI_WORD_RE.search(haystack):
        return True
    low = haystack.lower()
    return any(p in low for p in AI_PHRASES)


def record_fetch_run(
    db: sqlite3.Connection,
    board: str,
    *,
    ok: bool,
    error: str | None = None,
    started_at: str | None = None,
) -> None:
    if board not in BOARDS:
        raise ValidationError(f"非法 board：{board}")
    ts = started_at or now_iso()
    with db:
        db.execute(
            "INSERT INTO fetch_runs(board, started_at, ok, error) VALUES(?, ?, ?, ?)",
            (board, ts, 1 if ok else 0, None if ok else (error or "抓取失败")),
        )


def save_board_snapshot(
    db: sqlite3.Connection,
    board: str,
    day: str,
    raw_items: list[dict],
    *,
    started_at: str | None = None,
) -> int:
    """事务性写入某榜某天的一整期快照，并记一条成功的 fetch_runs。"""
    if board not in BOARDS:
        raise ValidationError(f"非法 board：{board}")
    ts = started_at or now_iso()
    with db:
        db.execute("DELETE FROM board_entries WHERE board=? AND day=?", (board, day))
        for rank, raw in enumerate(raw_items, start=1):
            item_id = raw["id"]
            source = raw["source"]
            title = raw["title"]
            author_name = raw.get("author_name")
            handle = raw.get("handle")
            avatar_url = raw.get("avatar_url")
            url = raw["url"]
            desc = raw.get("desc")
            lang = raw.get("lang")
            ai_flag = 1 if raw.get("ai_related") else 0
            posted_at = raw.get("posted_at")
            metric_value = int(raw.get("metric_value", 0))
            metric_total = int(raw.get("metric_total", 0))

            db.execute(
                """
                INSERT INTO items(
                    id, source, title, author_name, handle, avatar_url,
                    url, desc, lang, ai_related, first_seen, posted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    source=excluded.source,
                    title=excluded.title,
                    author_name=excluded.author_name,
                    handle=excluded.handle,
                    avatar_url=excluded.avatar_url,
                    url=excluded.url,
                    desc=excluded.desc,
                    lang=excluded.lang,
                    ai_related=excluded.ai_related,
                    posted_at=COALESCE(excluded.posted_at, items.posted_at)
                """,
                (
                    item_id, source, title, author_name, handle, avatar_url,
                    url, desc, lang, ai_flag, day, posted_at,
                ),
            )
            db.execute(
                """
                INSERT INTO board_entries(board, day, item_id, rank, metric_value, metric_total)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(board, day, item_id) DO UPDATE SET
                    rank=excluded.rank,
                    metric_value=excluded.metric_value,
                    metric_total=excluded.metric_total
                """,
                (board, day, item_id, rank, metric_value, metric_total),
            )
        db.execute(
            "INSERT INTO fetch_runs(board, started_at, ok, error) VALUES(?, ?, 1, NULL)",
            (board, ts),
        )
    return len(raw_items)


def record_star_snapshot(db: sqlite3.Connection, item_id: str, day: str, stars: int) -> None:
    with db:
        db.execute(
            """
            INSERT INTO star_snapshots(item_id, day, stars)
            VALUES (?, ?, ?)
            ON CONFLICT(item_id, day) DO UPDATE SET stars=excluded.stars
            """,
            (item_id, day, int(stars)),
        )


def _compute_spark(db: sqlite3.Connection, item_id: str, *, anchor_day: str | None = None) -> list[int] | None:
    """最近 7 天窗口内，仅对日期正好相差 1 天的相邻快照相减；缺数据跳过、掉星保留负数。"""
    end_day = date.fromisoformat(anchor_day) if anchor_day else date.today()
    start_snap = end_day - timedelta(days=7)
    rows = db.execute(
        "SELECT day, stars FROM star_snapshots WHERE item_id=? AND day BETWEEN ? AND ? ORDER BY day ASC",
        (item_id, start_snap.isoformat(), end_day.isoformat()),
    ).fetchall()
    if len(rows) < 2:
        return None
    by_day = {date.fromisoformat(r["day"]): int(r["stars"]) for r in rows}
    deltas: list[int] = []
    for offset in range(6, -1, -1):
        d = end_day - timedelta(days=offset)
        prev = d - timedelta(days=1)
        if d in by_day and prev in by_day:
            deltas.append(by_day[d] - by_day[prev])
    return deltas if deltas else None


def _compute_rank_prev_and_streak(
    db: sqlite3.Connection,
    board: str,
    day: str,
    item_id: str,
) -> tuple[int | None, int]:
    prev_row = db.execute(
        "SELECT MAX(day) AS prev_day FROM board_entries WHERE board=? AND day < ?",
        (board, day),
    ).fetchone()
    prev_day = prev_row["prev_day"] if prev_row else None
    rank_prev = None
    if prev_day:
        rp = db.execute(
            "SELECT rank FROM board_entries WHERE board=? AND day=? AND item_id=?",
            (board, prev_day, item_id),
        ).fetchone()
        if rp is not None:
            rank_prev = int(rp["rank"])

    day_rows = db.execute(
        "SELECT day FROM board_entries WHERE board=? AND item_id=? AND day <= ? ORDER BY day DESC",
        (board, item_id, day),
    ).fetchall()
    expected = date.fromisoformat(day)
    streak = 0
    for r in day_rows:
        d = date.fromisoformat(r["day"])
        if d == expected:
            streak += 1
            expected -= timedelta(days=1)
        else:
            break
    return rank_prev, max(1, streak)


def _build_item(
    db: sqlite3.Connection,
    row: sqlite3.Row,
    *,
    board: str,
    day: str | None,
    rank: int,
    metric_value: int,
    metric_total: int,
    include_deep_dive: bool = False,
) -> dict:
    if day is not None:
        rank_prev, streak_days = _compute_rank_prev_and_streak(db, board, day, row["id"])
        is_new = row["first_seen"] == day
    else:
        rank_prev, streak_days, is_new = None, 1, False

    tags_raw = row["tags"]
    try:
        tags = json.loads(tags_raw) if tags_raw else []
    except ValueError:
        tags = []

    item = {
        "id": row["id"],
        "source": row["source"],
        "title": row["title"],
        "author_name": row["author_name"],
        "handle": row["handle"],
        "avatar_url": row["avatar_url"],
        "url": row["url"],
        "one_liner": row["one_liner"],
        "desc": row["desc"],
        "tags": tags,
        "lang": row["lang"],
        "metric": {
            "kind": METRIC_KIND[board],
            "value": int(metric_value),
            "total": int(metric_total),
        },
        "spark": _compute_spark(db, row["id"], anchor_day=day),
        "rank": int(rank),
        "rank_prev": rank_prev,
        "streak_days": streak_days,
        "posted_at": row["posted_at"],
        "is_new": is_new,
        "is_read": bool(row["is_read"]),
        "saved_to_topic": bool(row["saved_to_topic"]),
        "queued_for_deep_dive": bool(row["queued_for_deep_dive"]),
        "has_deep_dive": row["deep_dive"] is not None,
    }
    if include_deep_dive:
        dd_raw = row["deep_dive"]
        item["deep_dive"] = json.loads(dd_raw) if dd_raw is not None else None
    return item


def get_board(
    db: sqlite3.Connection,
    board: str | None,
    *,
    include_all: bool = False,
    now: datetime | None = None,
) -> dict:
    if not board or board not in BOARDS:
        raise ValidationError("board 参数非法，只能是 github_daily、github_weekly 或 x_hot")

    last_ok = db.execute(
        "SELECT started_at FROM fetch_runs WHERE board=? AND ok=1 ORDER BY started_at DESC, id DESC LIMIT 1",
        (board,),
    ).fetchone()
    last_run = db.execute(
        "SELECT ok, error FROM fetch_runs WHERE board=? ORDER BY started_at DESC, id DESC LIMIT 1",
        (board,),
    ).fetchone()

    as_of = last_ok["started_at"] if last_ok else None
    stale = is_stale(as_of, now=now)
    if last_run is None or last_run["ok"]:
        error = None
    else:
        error = last_run["error"] or "抓取失败"

    day_row = db.execute(
        "SELECT MAX(day) AS cur_day FROM board_entries WHERE board=?",
        (board,),
    ).fetchone()
    cur_day = day_row["cur_day"] if day_row else None

    items: list[dict] = []
    if cur_day:
        where_ai = "" if include_all else "AND i.ai_related = 1"
        rows = db.execute(
            f"""
            SELECT i.*, e.rank, e.metric_value, e.metric_total
            FROM board_entries e
            JOIN items i ON i.id = e.item_id
            WHERE e.board = ? AND e.day = ? {where_ai}
            ORDER BY e.rank ASC
            """,
            (board, cur_day),
        ).fetchall()
        for r in rows:
            items.append(
                _build_item(
                    db,
                    r,
                    board=board,
                    day=cur_day,
                    rank=r["rank"],
                    metric_value=r["metric_value"],
                    metric_total=r["metric_total"],
                    include_deep_dive=False,
                )
            )

    return {
        "board": board,
        "as_of": as_of,
        "stale": stale,
        "error": error,
        "items": items,
    }


def _latest_entry_for_item(db: sqlite3.Connection, item_id: str, source: str) -> tuple[str, str | None, int, int, int]:
    entry = db.execute(
        """
        SELECT board, day, rank, metric_value, metric_total
        FROM board_entries
        WHERE item_id=?
        ORDER BY day DESC,
                 CASE board WHEN 'github_daily' THEN 0 WHEN 'github_weekly' THEN 1 ELSE 2 END ASC
        LIMIT 1
        """,
        (item_id,),
    ).fetchone()
    if entry:
        return entry["board"], entry["day"], entry["rank"], entry["metric_value"], entry["metric_total"]
    fallback_board = "x_hot" if source == "x" else "github_daily"
    return fallback_board, None, 0, 0, 0


def get_item(db: sqlite3.Connection, item_id: str, *, include_deep_dive: bool = True) -> dict | None:
    row = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if row is None:
        return None
    board, day, rank, mv, mt = _latest_entry_for_item(db, item_id, row["source"])
    return _build_item(
        db,
        row,
        board=board,
        day=day,
        rank=rank,
        metric_value=mv,
        metric_total=mt,
        include_deep_dive=include_deep_dive,
    )


def update_state(
    db: sqlite3.Connection,
    item_id: str,
    patch: dict,
    *,
    now: datetime | None = None,
) -> dict:
    if not isinstance(patch, dict):
        raise ValidationError("请求体必须是 JSON 对象")
    extra = set(patch.keys()) - STATE_KEYS
    if extra:
        raise ValidationError(f"包含不允许修改的字段：{', '.join(sorted(extra))}")
    for k, v in patch.items():
        if not isinstance(v, bool):
            raise ValidationError(f"字段 {k} 必须是布尔值")

    exists = db.execute("SELECT 1 FROM items WHERE id=?", (item_id,)).fetchone()
    if exists is None:
        raise NotFoundError(f"找不到条目 {item_id}")

    sets: list[str] = []
    params: list[object] = []
    if "is_read" in patch:
        sets.append("is_read=?")
        params.append(1 if patch["is_read"] else 0)
    if "saved_to_topic" in patch:
        sets.append("saved_to_topic=?")
        params.append(1 if patch["saved_to_topic"] else 0)
    if "queued_for_deep_dive" in patch:
        if patch["queued_for_deep_dive"]:
            sets.append("queued_for_deep_dive=1")
            sets.append("queued_at=COALESCE(queued_at, ?)")
            params.append(now_iso(now))
        else:
            sets.append("queued_for_deep_dive=0")
            sets.append("queued_at=NULL")

    if sets:
        params.append(item_id)
        with db:
            db.execute(f"UPDATE items SET {', '.join(sets)} WHERE id=?", params)

    out = get_item(db, item_id, include_deep_dive=True)
    assert out is not None
    return out


def _validate_analysis(payload: dict, *, now: datetime | None = None) -> tuple[str, list[str], dict]:
    if not isinstance(payload, dict):
        raise ValidationError("请求体必须是 JSON 对象")

    one_liner = payload.get("one_liner")
    if not isinstance(one_liner, str) or not one_liner.strip() or len(one_liner) > MAX_ONE_LINER_LEN:
        raise ValidationError(f"one_liner 必须是 1–{MAX_ONE_LINER_LEN} 个字符的字符串")

    tags = payload.get("tags")
    if not isinstance(tags, list) or len(tags) > 3:
        raise ValidationError("tags 必须是长度 0–3 的列表")
    clean_tags: list[str] = []
    for t in tags:
        if not isinstance(t, str) or t not in TAG_VOCAB_SET:
            raise ValidationError(f"tags 包含词表外的标签：{t!r}")
        clean_tags.append(t)

    dd = payload.get("deep_dive")
    if not isinstance(dd, dict):
        raise ValidationError("deep_dive 必须是对象")

    tldr = dd.get("tldr")
    if not isinstance(tldr, str) or not tldr.strip():
        raise ValidationError("deep_dive.tldr 不能为空")

    sections = dd.get("sections")
    if not isinstance(sections, list) or len(sections) < 1:
        raise ValidationError("deep_dive.sections 至少需要 1 段")
    seen_keys: set[str] = set()
    clean_sections: list[dict] = []
    for i, sec in enumerate(sections):
        if not isinstance(sec, dict):
            raise ValidationError(f"deep_dive.sections[{i}] 必须是对象")
        key = sec.get("key")
        if not isinstance(key, str) or key not in SECTION_KEYS_SET:
            raise ValidationError(f"deep_dive.sections[{i}].key 非法，只能取 {', '.join(SECTION_KEYS)}")
        if key in seen_keys:
            raise ValidationError(f"deep_dive.sections 中 key 重复：{key}")
        seen_keys.add(key)
        title = sec.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValidationError(f"deep_dive.sections[{i}].title 不能为空")
        md = sec.get("md")
        if not isinstance(md, str) or len(md) > MAX_SECTION_MD_LEN:
            raise ValidationError(f"deep_dive.sections[{i}].md 必须是字符串且不超过 {MAX_SECTION_MD_LEN} 字符")
        clean_sections.append({"key": key, "title": title, "md": md})

    how_steps_raw = dd.get("how_steps")
    if how_steps_raw is None:
        clean_steps = None
    else:
        if not isinstance(how_steps_raw, list):
            raise ValidationError("deep_dive.how_steps 必须是列表或 null")
        clean_steps = []
        for i, st in enumerate(how_steps_raw):
            if not isinstance(st, dict) or not isinstance(st.get("title"), str) or not isinstance(st.get("text"), str):
                raise ValidationError(f"deep_dive.how_steps[{i}] 必须包含字符串字段 title 和 text")
            clean_steps.append({"title": st["title"], "text": st["text"]})

    links_raw = dd.get("links", [])
    if not isinstance(links_raw, list):
        raise ValidationError("deep_dive.links 必须是列表")
    clean_links: list[dict] = []
    for i, lk in enumerate(links_raw):
        if not isinstance(lk, dict):
            raise ValidationError(f"deep_dive.links[{i}] 必须是对象")
        label = lk.get("label")
        url = lk.get("url")
        if not isinstance(label, str) or not label.strip():
            raise ValidationError(f"deep_dive.links[{i}].label 不能为空")
        if not isinstance(url, str) or not (url.startswith("http://") or url.startswith("https://")):
            raise ValidationError(f"deep_dive.links[{i}].url 必须以 http:// 或 https:// 开头")
        clean_links.append({"label": label, "url": url})

    generated_at = now_iso(now)
    clean_dd = {
        "tldr": tldr,
        "generated_at": generated_at,
        "sections": clean_sections,
        "how_steps": clean_steps,
        "links": clean_links,
    }
    return one_liner, clean_tags, clean_dd


def save_analysis(
    db: sqlite3.Connection,
    item_id: str,
    payload: dict,
    *,
    now: datetime | None = None,
) -> dict:
    one_liner, clean_tags, clean_dd = _validate_analysis(payload, now=now)
    exists = db.execute("SELECT 1 FROM items WHERE id=?", (item_id,)).fetchone()
    if exists is None:
        raise NotFoundError(f"找不到条目 {item_id}")

    with db:
        db.execute(
            """
            UPDATE items
            SET one_liner=?,
                tags=?,
                deep_dive=?,
                deep_dive_at=?,
                queued_for_deep_dive=0,
                queued_at=NULL
            WHERE id=?
            """,
            (
                one_liner,
                json.dumps(clean_tags, ensure_ascii=False),
                json.dumps(clean_dd, ensure_ascii=False),
                clean_dd["generated_at"],
                item_id,
            ),
        )
    out = get_item(db, item_id, include_deep_dive=True)
    assert out is not None
    return out


def get_queue(db: sqlite3.Connection, *, now: datetime | None = None) -> dict:
    """定时任务深拆解队列：
    1. queued_for_deep_dive = true 的条目（按 queued_at 从早到晚）；
    2. 当天三个榜里 is_new 为真且 has_deep_dive 为假的条目，每个榜各取前 3 条，去重。
    """
    result: list[dict] = []
    seen: set[str] = set()

    queued_rows = db.execute(
        "SELECT * FROM items WHERE queued_for_deep_dive=1 ORDER BY COALESCE(queued_at, '') ASC, id ASC"
    ).fetchall()
    for row in queued_rows:
        item = get_item(db, row["id"], include_deep_dive=False)
        if item and item["id"] not in seen:
            seen.add(item["id"])
            result.append(item)

    for board in BOARDS:
        board_data = get_board(db, board, include_all=False, now=now)
        candidates = [it for it in board_data["items"] if it["is_new"] and not it["has_deep_dive"]]
        for it in candidates[:3]:
            if it["id"] not in seen:
                seen.add(it["id"])
                result.append(it)

    return {"items": result}


def health_status(db_path: Path, *, now: datetime | None = None) -> dict:
    """/api/health 顶层 radar 字段：三个榜都在 36 小时内成功抓过为 ok，否则 warn（绝不泄漏路径）。"""
    p = Path(db_path)
    if not p.exists():
        return {"status": "warn", "detail": "还没抓过"}

    db = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
    db.row_factory = sqlite3.Row
    try:
        board_as_of: dict[str, str | None] = {}
        board_err: dict[str, str | None] = {}
        for board in BOARDS:
            ok_row = db.execute(
                "SELECT started_at FROM fetch_runs WHERE board=? AND ok=1 ORDER BY started_at DESC, id DESC LIMIT 1",
                (board,),
            ).fetchone()
            last_row = db.execute(
                "SELECT ok, error FROM fetch_runs WHERE board=? ORDER BY started_at DESC, id DESC LIMIT 1",
                (board,),
            ).fetchone()
            board_as_of[board] = ok_row["started_at"] if ok_row else None
            board_err[board] = None if (not last_row or last_row["ok"]) else last_row["error"]
    except sqlite3.OperationalError:
        return {"status": "warn", "detail": "还没抓过"}
    finally:
        db.close()

    if all(v is None for v in board_as_of.values()):
        return {"status": "warn", "detail": "还没抓过"}

    problems: list[str] = []
    for board in BOARDS:
        as_of = board_as_of[board]
        if as_of is None:
            reason = f"（{board_err[board]}）" if board_err[board] else ""
            problems.append(f"{board} 还没抓过{reason}")
        elif is_stale(as_of, now=now):
            problems.append(f"{board} 上次成功 {as_of}（已超过 {STALE_HOURS} 小时）")

    if not problems:
        return {"status": "ok", "detail": f"三个榜均在 {STALE_HOURS} 小时内更新"}
    return {"status": "warn", "detail": "；".join(problems)}


# ---- X 采集器（卡 B，jackwener/twitter-cli v0.9.0）----
# 只读：只调 `twitter user-posts <handle> --max 20 --json`，不发帖、不点赞、不关注。
X_COOKIE_FILE = "x_cookie.env"  # 放在 data/ 下，内容是小号的完整 Cookie 请求头；.env 后缀 backup.py 不备份
X_CLI_HOME = "x_cli_home"  # data/ 下的空目录，当 twitter-cli 的家目录和浏览器目录
X_MAX_PER_HANDLE = 20
X_TOP_N = 20
X_TIMEOUT_SECONDS = 60
X_WINDOW_HOURS = 48
X_HANDLE_RE = re.compile(r"[A-Za-z0-9_]{1,15}")
_X_ERROR_CODE_RE = re.compile(r"[a-z_]{1,30}")
_X_PASS_ENV = ("PATH", "PATHEXT", "SYSTEMROOT", "TEMP", "TMP",
               "TWITTER_PROXY", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")


class XFetchError(RuntimeError):
    """X 抓取失败；消息直接进 fetch_runs.error，只写中文原因，绝不带 cookie 或工具原始输出。"""


def parse_twitter_cli_posts(stdout: str, handle: str = "?") -> list[dict]:
    """把 twitter-cli 的 JSON 输出 {ok, schema_version, data:[tweet]} 转成 save_board_snapshot 要的条目。

    转推和广告跳过（不是作者本人的帖子）；账号不存在返回 []，其余错误抛 XFetchError。
    """
    try:
        payload = json.loads(stdout)
    except ValueError:
        raise XFetchError(f"twitter-cli 输出解析失败（@{handle}：不是 JSON）") from None
    if isinstance(payload, dict) and payload.get("ok") is False:
        code = (payload.get("error") or {}).get("code") if isinstance(payload.get("error"), dict) else None
        code = code if isinstance(code, str) and _X_ERROR_CODE_RE.fullmatch(code) else "未知错误"
        if code == "not_authenticated":
            raise XFetchError(f"X cookie 失效或不完整，请用小号重新登录并更新 data/{X_COOKIE_FILE}")
        if code == "not_found":
            return []  # 账号改名或注销：跳过这一个，不拖垮整个榜
        raise XFetchError(f"X 抓取失败（@{handle}：{code}）")
    try:
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            raise ValueError
        out: list[dict] = []
        for tw in payload["data"]:
            if tw.get("isRetweet") or tw.get("isPromoted"):
                continue
            tweet_id = str(tw["id"])
            screen = str(tw["author"]["screenName"])
            if not tweet_id.isdigit() or not X_HANDLE_RE.fullmatch(screen):
                raise ValueError
            likes = int(tw["metrics"]["likes"])
            text = " ".join(str(tw.get("text") or "").split())
            try:
                dt = datetime.fromisoformat(tw.get("createdAtISO") or "")
                posted_at = dt.isoformat() if dt.tzinfo else None
            except ValueError:
                posted_at = None
            out.append({
                "id": f"x:{tweet_id}",
                "tweet_id": tweet_id,
                "source": "x",
                "title": text[:80],
                "author_name": tw["author"].get("name") or None,
                "handle": f"@{screen}",
                "avatar_url": tw["author"].get("profileImageUrl") or None,
                "url": f"https://x.com/{screen}/status/{tweet_id}",
                "desc": text or None,
                "lang": None,
                "ai_related": is_ai_related(text),
                "posted_at": posted_at,
                "likes": likes,
                "metric_value": likes,
                "metric_total": likes,
            })
    except (KeyError, TypeError, ValueError, AttributeError):
        raise XFetchError(f"twitter-cli 输出解析失败（@{handle}：格式不对）") from None
    return out


def fetch_x(handles: list[str], *, data_dir: Path | str = Path("data"),
            timeout: float = X_TIMEOUT_SECONDS, now: datetime | None = None) -> list[dict]:
    """可插拔的 X 采集器入口：每个账号取最近 20 条，只留 48 小时内的，合并后按点赞数取前 20。失败抛 XFetchError。"""
    names = [str(h).strip().lstrip("@") for h in (handles or [])]
    unique: dict[str, str] = {}
    for n in names:
        unique.setdefault(n.lower(), n)  # X 账号名不分大小写，按小写去重
    names = list(unique.values())
    if not names:
        raise XFetchError("没配置 radar_x_handles")
    if not all(X_HANDLE_RE.fullmatch(n) for n in names):
        raise XFetchError("radar_x_handles 里有非法账号名（只能是字母、数字、下划线，最多 15 位）")
    exe = shutil.which("twitter")
    if not exe:
        raise XFetchError("twitter-cli 未安装")
    data_dir = Path(data_dir)
    try:
        cookie = (data_dir / X_COOKIE_FILE).read_text(encoding="utf-8-sig").strip()
    except FileNotFoundError:
        cookie = ""
    except (OSError, UnicodeError):
        # 不带原异常：UnicodeDecodeError 里有文件的原始字节
        raise XFetchError(f"X cookie 文件读不了（data/{X_COOKIE_FILE} 要是 UTF-8 文本）") from None
    if not cookie:
        raise XFetchError(f"没有 X cookie（data/{X_COOKIE_FILE} 不存在或为空）")

    # cookie 走环境变量不走命令行；家目录和浏览器目录指向空沙箱，cookie 失效时 twitter-cli
    # 会回退去读本机浏览器 cookie（可能是主号），这里让它什么也读不到。
    home = (data_dir / X_CLI_HOME).resolve()  # 相对路径会在子进程 cwd 里再嵌套一层
    home.mkdir(parents=True, exist_ok=True)
    env = {k: os.environ[k] for k in _X_PASS_ENV if k in os.environ}
    env.update({k: str(home) for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")})
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", TWITTER_COOKIE_STRING=cookie)

    tweets: dict[str, dict] = {}
    ref = now if now is not None else datetime.now().astimezone()
    if ref.tzinfo is None:
        ref = ref.astimezone()
    cutoff = ref - timedelta(hours=X_WINDOW_HOURS)
    fetched_any = False
    for name in names:
        try:
            proc = subprocess.run(
                [exe, "user-posts", name, "--max", str(X_MAX_PER_HANDLE), "--json"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout, env=env, cwd=str(home),
            )
        except subprocess.TimeoutExpired:
            raise XFetchError(f"twitter-cli 超时（@{name}，超过 {timeout:g} 秒）") from None
        except OSError:
            raise XFetchError("twitter-cli 无法启动") from None
        posts = parse_twitter_cli_posts(proc.stdout, name)
        fetched_any = fetched_any or bool(posts)
        for it in posts:
            if it["posted_at"] and datetime.fromisoformat(it["posted_at"]) >= cutoff:
                tweets[it["tweet_id"]] = it
    if not tweets:
        if not fetched_any:
            raise XFetchError("X 一条帖子都没抓到（关注名单里的账号都不存在，或最近 20 条全是转推、广告）")
        raise XFetchError("X 账号都正常，只是 48 小时内没人发新帖（不是账号坏了，旧数据先留着）")
    return sorted(tweets.values(), key=lambda it: it["likes"], reverse=True)[:X_TOP_N]
