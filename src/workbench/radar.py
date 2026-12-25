"""AI 前沿雷达：GitHub Trending 与 X 热门条目的存储、排行统计、深拆解写入、排队队列与健康检查。

独立数据库 data/radar.db（backup.py 会自动备份 data/*.db）。
HTTP 请求链路里绝不联网，所有抓取由 tools/radar_fetch.py 在定时任务中执行。
"""
import contextlib
import html
import http.client
import json
import math
import os
import re
import shutil
import signal
import sqlite3
import statistics
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from workbench import radar_media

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
SECTION_KEYS = ("basics", "pain", "how", "example", "why_now", "vs", "value")  # 也是页面和笔记里的顺序
SECTION_KEYS_SET = frozenset(SECTION_KEYS)
# 新写的深拆解这四段必须有；只读到标题和简介、没法讲的，tldr 用这句开头就放行
REQUIRED_SECTIONS = {"basics": "从头讲起", "how": "它怎么做到的", "example": "走一遍例子", "value": "对你有什么用"}
TITLE_ONLY_PREFIX = "只看到标题和简介"
MAX_TERMS = 8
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

CREATE TABLE IF NOT EXISTS domain_days (
    domain TEXT NOT NULL,
    day TEXT NOT NULL,
    picked_at TEXT,
    note TEXT,
    PRIMARY KEY (domain, day)
);

-- 领域候选不放 board_entries：旧版代码读到不认识的 board 会报错，退回旧版就打不开条目和队列
CREATE TABLE IF NOT EXISTS domain_entries (
    domain TEXT NOT NULL,
    day TEXT NOT NULL,
    item_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    metric_value INTEGER NOT NULL,
    metric_total INTEGER NOT NULL,
    score INTEGER NOT NULL,
    grp TEXT, -- 领域里的分组，比如 法语
    estimated INTEGER NOT NULL, -- 周涨星是估的
    shown_rank INTEGER, -- 页面上的顺序：没挑时按规则（rule_shown），挑过就是写入顺序；空 = 只是候选。GitHub、X 各自第几名见 _source_rank
    pick_reason TEXT,
    PRIMARY KEY (domain, day, item_id)
);

CREATE INDEX IF NOT EXISTS idx_domain_entries_item
    ON domain_entries(item_id, day);
"""


# 卡 H：本地封面图和头像（radar_media 写入）。老库靠 connect() 补列
MEDIA_COLUMNS = (
    ("avatar_file", "TEXT"),
    ("cover_file", "TEXT"),
    ("cover_kind", "TEXT"),
    ("cover_w", "INTEGER"),
    ("cover_h", "INTEGER"),
    ("media_at", "TEXT"),  # 最近一次抓榜用到这些图的日期，清理按它算 30 天
    ("cover_rule", "INTEGER"),  # 封面按哪一版规则挑完的（radar_media.COVER_RULE）；空 = 老规则存的，或没挑完
)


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
    have = {r[1] for r in db.execute("PRAGMA table_info(items)")}
    for col, typ in MEDIA_COLUMNS:
        if col not in have:
            try:
                db.execute(f"ALTER TABLE items ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError as e:  # 另一个连接刚加过
                if "duplicate column" not in str(e):
                    raise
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


def _upsert_item(db: sqlite3.Connection, raw: dict, day: str, *, keep_ai: bool = False) -> None:
    """写一条 items（不提交）。keep_ai：已有条目的 ai_related 不动，免得领域抓取把三个榜上的条目筛掉。"""
    db.execute(
        f"""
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
            ai_related={"items" if keep_ai else "excluded"}.ai_related,
            posted_at=COALESCE(excluded.posted_at, items.posted_at)
        """,
        (
            raw["id"], raw["source"], raw["title"], raw.get("author_name"), raw.get("handle"), raw.get("avatar_url"),
            raw["url"], raw.get("desc"), raw.get("lang"), 1 if raw.get("ai_related") else 0, day, raw.get("posted_at"),
        ),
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
            _upsert_item(db, raw, day)
            db.execute(
                """
                INSERT INTO board_entries(board, day, item_id, rank, metric_value, metric_total)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(board, day, item_id) DO UPDATE SET
                    rank=excluded.rank,
                    metric_value=excluded.metric_value,
                    metric_total=excluded.metric_total
                """,
                (board, day, raw["id"], rank, int(raw.get("metric_value", 0)), int(raw.get("metric_total", 0))),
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
    if board in DOMAIN_NAMES:
        table, key, col = "domain_entries", "domain", "shown_rank"  # 只是候选、没上页面的不算
    else:
        table, key, col = "board_entries", "board", "rank"
    prev_row = db.execute(
        f"SELECT MAX(day) AS prev_day FROM {table} WHERE {key}=? AND day < ?",
        (board, day),
    ).fetchone()
    prev_day = prev_row["prev_day"] if prev_row else None
    rank_prev = None
    if prev_day and board in DOMAIN_NAMES:
        rank_prev = _source_rank(db, board, prev_day, item_id)
    elif prev_day:
        rp = db.execute(
            "SELECT rank FROM board_entries WHERE board=? AND day=? AND item_id=?",
            (board, prev_day, item_id),
        ).fetchone()
        if rp is not None:
            rank_prev = int(rp["rank"])

    day_rows = db.execute(
        f"SELECT day FROM {table} WHERE {key}=? AND item_id=? AND day <= ? AND {col} IS NOT NULL ORDER BY day DESC",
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
        "avatar_url": radar_media.url_for(row["avatar_file"]),  # 只给本地地址，前端不直连外网
        "cover_url": radar_media.url_for(row["cover_file"]),
        "cover_kind": row["cover_kind"] if row["cover_file"] else "none",
        "cover_w": row["cover_w"] if row["cover_file"] else None,
        "cover_h": row["cover_h"] if row["cover_file"] else None,
        "url": row["url"],
        "one_liner": row["one_liner"],
        "desc": row["desc"],
        "tags": tags,
        "lang": row["lang"],
        "metric": {
            "kind": METRIC_KIND.get(board) or ("likes" if row["source"] == "x" else "stars_week"),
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
    newer = db.execute("SELECT domain, day FROM domain_entries WHERE item_id=? AND day > ? ORDER BY day DESC LIMIT 1",
                       (item_id, day or "")).fetchone()  # 同一天两边都有就按榜单的
    if newer is not None:
        return _domain_items(db, newer["domain"], newer["day"], item_id=item_id, include_deep_dive=include_deep_dive)[0]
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


def _validate_analysis(payload: dict, *, now: datetime | None = None) -> tuple[str, list[str], dict | None]:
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
    if dd is None:  # 合同 v1.2：不带 deep_dive 就只写一句话和标签
        return one_liner, clean_tags, None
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
    if not tldr.startswith(TITLE_ONLY_PREFIX):
        filled = {sec["key"] for sec in clean_sections if sec["md"].strip()}
        missing = [f"{k}（{name}）" for k, name in REQUIRED_SECTIONS.items() if k not in filled]
        if missing:
            raise ValidationError(f"deep_dive.sections 缺这几段，或正文是空的：{'、'.join(missing)}")

    terms = dd.get("terms") or []
    if not isinstance(terms, list) or len(terms) > MAX_TERMS:
        raise ValidationError(f"deep_dive.terms 必须是最多 {MAX_TERMS} 个词的列表")
    clean_terms: list[dict] = []
    for i, term in enumerate(terms):
        if not isinstance(term, dict) or not all(isinstance(term.get(k), str) and term[k].strip() for k in ("word", "plain")):
            raise ValidationError(f"deep_dive.terms[{i}] 的 word 和 plain 都要是非空字符串")
        clean_terms.append({"word": term["word"].strip(), "plain": term["plain"].strip()})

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
    if clean_terms:
        clean_dd["terms"] = clean_terms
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
        if clean_dd is None:
            db.execute(
                "UPDATE items SET one_liner=?, tags=? WHERE id=?",
                (one_liner, json.dumps(clean_tags, ensure_ascii=False), item_id),
            )
        else:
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
    2. 各领域挑中（picked）的条目里 has_deep_dive 为假的，按领域顺序、名次排；没挑过的领域不排；
    3. 当天三个榜（和榜单页一样只看 AI 相关）里 has_deep_dive 为假的全部条目，
       按 github_daily → github_weekly → x_hot、榜内名次排，跨榜去重。
    另给 needs_one_liner：第 2、3 项同样范围里 one_liner 为空的全部条目，顺序相同，去重。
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

    needs: list[dict] = []
    needs_seen: set[str] = set()
    groups = []
    for domain, _ in DOMAINS:
        latest = _domain_day(db, domain)
        if latest is not None and latest["picked_at"]:
            groups.append(_domain_items(db, domain, latest["day"], shown=True))
    groups += [get_board(db, board, include_all=False, now=now)["items"] for board in BOARDS]
    for items in groups:
        for it in items:
            if not it["has_deep_dive"] and it["id"] not in seen:
                seen.add(it["id"])
                result.append(it)
            if it["one_liner"] is None and it["id"] not in needs_seen:
                needs_seen.add(it["id"])
                needs.append(it)

    return {"items": result, "needs_one_liner": needs}


def health_status(db_path: Path, *, now: datetime | None = None) -> dict:
    """/api/health 顶层 radar 字段：外层是三个榜，domains 是 7 个领域（各自 ok / warn，绝不泄漏路径）。"""
    return {**_boards_health(db_path, now=now), "domains": _domains_health(db_path, now=now)}


def _domains_health(db_path: Path, *, now: datetime | None = None) -> dict:
    """7 个领域都配好来源、36 小时内成功抓过为 ok，否则合成一条 warn；同样的问题并在一起说。"""
    p = Path(db_path)
    last_ok: dict[str, str] = {}
    if p.exists():
        db = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True, timeout=2.0)
        try:
            last_ok = dict(db.execute(
                "SELECT board, MAX(started_at) FROM fetch_runs WHERE ok=1 AND board LIKE 'domain:%' GROUP BY board"))
        except sqlite3.OperationalError:
            pass  # 老库还没有这些表：下面按没抓过算
        finally:
            db.close()
    problems: dict[str, list[str]] = {}
    sources = load_domain_sources(p.parent)
    for domain, name in DOMAINS:
        src, as_of = sources[domain], last_ok.get(f"domain:{domain}")
        if src["problem"]:
            problems.setdefault(src["problem"], []).append(name)
        if not has_sources(src):
            if not src["problem"]:
                problems.setdefault(NO_SOURCES, []).append(name)
        elif as_of is None:
            problems.setdefault("还没抓过", []).append(name)
        elif is_stale(as_of, now=now):
            problems.setdefault(f"超过 {STALE_HOURS} 小时没更新", []).append(name)
    if not problems:
        return {"status": "ok", "detail": f"7 个领域均在 {STALE_HOURS} 小时内更新"}
    return {"status": "warn", "detail": "；".join(f"{msg}：{'、'.join(names)}" for msg, names in problems.items())}


def _boards_health(db_path: Path, *, now: datetime | None = None) -> dict:
    """三个榜都在 36 小时内成功抓过为 ok，否则 warn。"""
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


# ---- X 采集器（卡 C，X 官方 API v2，app-only Bearer token，按量付费）----
# 只读：只调 GET /2/users/by 和 GET /2/users/:id/tweets，不发帖、不点赞、不关注。
X_API_BASE = "https://api.x.com/2"
X_API_ENV_FILE = "x_api.env"  # data/ 下，一行 X_BEARER_TOKEN=...；.env 后缀 backup.py 不备份
X_USER_CACHE_FILE = "x_users.json"  # data/ 下，handle -> 用户 id、名字、头像，只有新 handle 才去查
X_DEFAULT_PER_HANDLE = 5  # GET /2/users/:id/tweets 的 max_results 下限 5、上限 100
X_DEFAULT_READS_PER_RUN = 100
X_TOP_N = 20
X_TIMEOUT_SECONDS = 30
X_WINDOW_HOURS = 48
X_NO_NEW_POSTS = "X 账号都正常，只是 48 小时内没人发新帖（不是账号坏了，旧数据先留着）"
X_REST_NO_NEW_POSTS = "其余账号 48 小时内都没发新帖（旧数据先留着）"  # 有账号没抓到时用，免得说「账号都正常」
X_HANDLE_RE = re.compile(r"[A-Za-z0-9_]{1,15}")
_X_TOKEN_RE = re.compile(r"[A-Za-z0-9%._~+/=-]{1,1000}")  # 挡住空格、换行（否则 urllib 报错会带出 token）
_X_USER_ID_RE = re.compile(r"[0-9]{1,19}")


class XFetchError(RuntimeError):
    """X 抓取失败；消息直接进 fetch_runs.error，只写中文原因，绝不带 token 或接口原始响应。"""


class XPartialFetch(XFetchError):
    """抓到了一部分（有账号不存在或为了省钱跳过了）：items 照常写入，消息照样记成这次的 error。"""

    def __init__(self, message: str, items: list[dict]):
        super().__init__(message)
        self.items = items


def _x_token(data_dir: Path) -> str:
    token = os.environ.get("X_BEARER_TOKEN", "").strip()
    if not token:
        try:
            text = (data_dir / X_API_ENV_FILE).read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            text = ""
        except (OSError, UnicodeError):
            # 不带原异常：UnicodeDecodeError 里有文件的原始字节
            raise XFetchError(f"X token 文件读不了（data/{X_API_ENV_FILE} 要是 UTF-8 文本）") from None
        for line in text.splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key.strip() == "X_BEARER_TOKEN":
                token = value.strip().strip('"').strip("'")
    if not token:
        raise XFetchError(f"没配置 X token（环境变量 X_BEARER_TOKEN 或 data/{X_API_ENV_FILE}）")
    if not _X_TOKEN_RE.fullmatch(token):
        raise XFetchError("X token 格式不对（含空格、换行或其他非法字符），请从开发者控制台重新复制 Bearer Token")
    return token


def _x_problem_type(body: bytes) -> str:
    """只取错误体里的 type 末段（如 credits-depleted），其余内容一律不用。"""
    try:
        payload = json.loads(body)
        t = payload.get("type") or ((payload.get("errors") or [{}])[0] or {}).get("type") or ""
    except (ValueError, AttributeError, IndexError, TypeError):
        return ""
    return str(t).rsplit("/", 1)[-1]


def _x_get(path: str, params: dict, token: str, timeout: float) -> tuple[int, dict]:
    """GET 一个 X 接口。返回 (状态码, JSON)；404 原样返回给调用方判断，其余错误转成中文 XFetchError。"""
    req = urllib.request.Request(f"{X_API_BASE}{path}?{urllib.parse.urlencode(params, safe=',:')}",
                                 headers={"User-Agent": "workbench-radar/1.0"})
    req.add_unredirected_header("Authorization", f"Bearer {token}")  # 被重定向到别处时不带 token
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        status = 200
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            raw = e.read() or b""
        except (OSError, AttributeError):
            raw = b""
        kind = _x_problem_type(raw)
        if status == 404 or kind in ("resource-not-found", "user-suspended", "user-deactivated"):
            return 404, {}
        if kind in ("spend-cap-reached", "usage-capped"):
            raise XFetchError("X 到了花费上限或本月用量上限（下个账单周期恢复，或去 console.x.com 调高上限）") from None
        if status == 402 or kind == "credits-depleted":
            raise XFetchError("X 额度用完或没充值（402），去 console.x.com 充值") from None
        if status == 401:
            raise XFetchError("X token 无效（401），去开发者控制台重新生成 Bearer Token 再换上") from None
        if status == 429:
            raise XFetchError("X 接口限流（429），过 15 分钟再试") from None
        if status == 403:
            raise XFetchError("X 拒绝访问（403），检查开发者 App 有没有开通读接口") from None
        raise XFetchError(f"X 接口出错（HTTP {status}）") from None
    except (TimeoutError, urllib.error.URLError) as e:
        if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
            raise XFetchError(f"X 接口超时（超过 {timeout:g} 秒）") from None
        raise XFetchError("连不上 X 接口（网络或代理问题）") from None
    except (OSError, http.client.HTTPException):  # IncompleteRead、BadStatusLine 不是 OSError
        raise XFetchError("连不上 X 接口（网络或代理问题）") from None
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError
    except ValueError:
        raise XFetchError("X 接口返回的不是 JSON") from None
    return status, payload


def _x_load_user_cache(path: Path) -> dict:
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # 缓存坏了就当没有，大不了重新查一次 id
    if not isinstance(cache, dict):
        return {}
    return {k: v for k, v in cache.items()
            if isinstance(v, dict) and _X_USER_ID_RE.fullmatch(str(v.get("id", "")))
            and X_HANDLE_RE.fullmatch(str(v.get("username", "")))}


def _x_save_user_cache(path: Path, cache: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")  # 转义着写：名字里可能有半个 emoji
    tmp.replace(path)


def _x_int(value, default: int, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return min(max(value, lo), hi)


def _whole(text) -> str:
    """去掉半个 emoji（落单的代理字符）：它写不进 SQLite，也编不成 UTF-8。"""
    return re.sub(r"[\ud800-\udfff]", "", str(text or ""))


def _x_lines(text: str) -> str:
    """帖子正文：保留换行，行内多余空白合并，连续空行最多留一行。"""
    return re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(ln.split()) for ln in text.splitlines())).strip()


def parse_x_api_posts(payload: dict, user: dict) -> list[dict]:
    """把 GET /2/users/:id/tweets 的响应（data[] 里要有 created_at、public_metrics）转成 save_board_snapshot 要的条目。

    作者名和头像来自 GET /2/users/by 查到并缓存的 user（帖子接口不带 expansions，省 User: Read 的钱）。
    """
    try:
        screen = str(user["username"])
        if not X_HANDLE_RE.fullmatch(screen):
            raise ValueError
        out: list[dict] = []
        for tw in payload.get("data") or []:
            tweet_id = str(tw["id"])
            if not _X_USER_ID_RE.fullmatch(tweet_id):
                raise ValueError
            likes = int(tw["public_metrics"]["like_count"])
            desc = _x_lines(_whole(tw.get("text")))
            text = " ".join(desc.split())  # 标题和 AI 判断用压成一行的
            try:
                dt = datetime.fromisoformat(tw.get("created_at") or "")
                posted_at = dt.isoformat() if dt.tzinfo else None
            except ValueError:
                posted_at = None
            out.append({
                "id": f"x:{tweet_id}",
                "tweet_id": tweet_id,
                "source": "x",
                "title": text[:80],
                "author_name": _whole(user.get("name")) or None,
                "handle": f"@{screen}",
                "avatar_url": _whole(user.get("profile_image_url")) or None,
                "url": f"https://x.com/{screen}/status/{tweet_id}",
                "desc": desc[:X_DESC_MAX] or None,
                "lang": None,
                "ai_related": is_ai_related(text),
                "posted_at": posted_at,
                "likes": likes,
                "metric_value": likes,
                "metric_total": likes,
            })
    except (KeyError, TypeError, ValueError, AttributeError):
        raise XFetchError(f"X 接口返回的帖子格式不对（@{user.get('username', '?')}）") from None
    return out


def _x_clean_handles(handles) -> list[str]:
    names = [str(h).strip().lstrip("@") for h in (handles or [])]
    unique: dict[str, str] = {}
    for n in names:
        unique.setdefault(n.lower(), n)  # X 账号名不分大小写，按小写去重
    names = list(unique.values())
    if not names:
        raise XFetchError("没配置 radar_x_handles")
    if not all(X_HANDLE_RE.fullmatch(n) for n in names):
        raise XFetchError("radar_x_handles 里有非法账号名（只能是字母、数字、下划线，最多 15 位）")
    return names


def _x_mark_ai(posts: list[dict], name: str, filter_handles) -> None:
    """关注名单是挑过的 AI 账号，帖子一律算 AI 相关；只有 filter_handles 里的（不专讲 AI 的）账号才看关键词表。"""
    if name.lower() not in {str(h).strip().lstrip("@").lower() for h in filter_handles or ()}:
        for p in posts:
            p["ai_related"] = True


def fetch_x(handles: list[str], *, data_dir: Path | str = Path("data"), now: datetime | None = None,
            max_per_handle=X_DEFAULT_PER_HANDLE, max_reads_per_run=X_DEFAULT_READS_PER_RUN,
            timeout: float = X_TIMEOUT_SECONDS, filter_handles=()) -> list[dict]:
    """X 采集器入口：每个账号读 48 小时内最多 max_per_handle 条原创帖，合并后按点赞数取前 20。

    全部失败抛 XFetchError；部分账号不存在或为了省钱被跳过时抛 XPartialFetch（带已读到的条目）。
    """
    names = _x_clean_handles(handles)
    data_dir = Path(data_dir)
    token = _x_token(data_dir)
    per_handle = _x_int(max_per_handle, X_DEFAULT_PER_HANDLE, 5, 100)
    reads_cap = _x_int(max_reads_per_run, X_DEFAULT_READS_PER_RUN, 0, 1_000_000)

    ref = now if now is not None else datetime.now().astimezone()
    if ref.tzinfo is None:
        ref = ref.astimezone()
    start_time = (ref - timedelta(hours=X_WINDOW_HOURS)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 用户名 -> id：只查缓存里没有的（User: Read 按个收钱），一次最多 100 个
    cache_path = data_dir / X_USER_CACHE_FILE
    cache = _x_load_user_cache(cache_path)
    todo = [n for n in names if n.lower() not in cache]
    for i in range(0, len(todo), 100):
        _, payload = _x_get("/users/by", {"usernames": ",".join(todo[i:i + 100]),
                                          "user.fields": "profile_image_url"}, token, timeout)
        for u in payload.get("data") or []:
            if isinstance(u, dict) and _X_USER_ID_RE.fullmatch(str(u.get("id", ""))) \
                    and X_HANDLE_RE.fullmatch(str(u.get("username", ""))):
                cache[str(u["username"]).lower()] = {k: u.get(k) for k in ("id", "username", "name", "profile_image_url")}
    if todo:
        _x_save_user_cache(cache_path, cache)

    tweets: dict[str, dict] = {}
    missing: list[str] = []
    skipped: list[str] = []
    reads = 0
    any_account_ok = False
    for name in names:
        user = cache.get(name.lower())
        if user is None:
            missing.append(name)
            continue
        if reads + per_handle > reads_cap:  # 硬上限：按最坏情况（读满 max_results）预留
            skipped.append(name)
            continue
        status, payload = _x_get(f"/users/{user['id']}/tweets", {
            "max_results": per_handle, "start_time": start_time, "exclude": "retweets,replies",
            "tweet.fields": "created_at,public_metrics"}, token, timeout)
        if status == 404:  # 缓存之后账号没了：跳过并从缓存里删掉
            missing.append(name)
            cache.pop(name.lower(), None)
            _x_save_user_cache(cache_path, cache)
            continue
        any_account_ok = True
        posts = parse_x_api_posts(payload, user)
        _x_mark_ai(posts, name, filter_handles)
        reads += len(posts)
        for it in posts:
            tweets[it["tweet_id"]] = it

    notes = []
    if missing:
        notes.append(f"X 账号不存在（改名、注销或被封），已跳过：{'、'.join('@' + n for n in missing)}")
    if skipped:
        notes.append(f"为了控制花费，跳过了 {len(skipped)} 个账号（{'、'.join('@' + n for n in skipped)}），"
                     f"本次读帖上限 {reads_cap} 条")
    if not tweets:
        if any_account_ok:
            base = X_NO_NEW_POSTS if not (missing or skipped) else X_REST_NO_NEW_POSTS
        elif not skipped:
            base = "X 一条帖子都没抓到（关注名单里的账号都不存在）"
        else:
            base = ""
        raise XFetchError("；".join(m for m in [base, *notes] if m))
    items = sorted(tweets.values(), key=lambda it: it["likes"], reverse=True)[:X_TOP_N]
    if notes:
        raise XPartialFetch("；".join(notes), items)
    return items


# ---- X 采集器（卡 D，默认）：本机 RSSHub，免费、不登录 ----
# 每次抓取临时起 RSSHub（只听 127.0.0.1、环境变量只传白名单），抓完在 finally 里关掉整棵进程树；
# 1200 上已经有 RSSHub 在响应就直接用，用完不关。只读：只 GET 公开账号的时间线。
RSSHUB_PORT = 1200
RSSHUB_BASE = f"http://127.0.0.1:{RSSHUB_PORT}"
RSSHUB_READY_TIMEOUT = 90.0
RSSHUB_POLL_SECONDS = 0.5
RSSHUB_FETCH_TIMEOUT = 60.0
X_DESC_MAX = 2000  # 长帖正文进库前截到这么多字
X_BUDGET_SECONDS = 900.0  # 一次抓取里 X 部分（起 RSSHub + 读全部账号）的总上限
RSSHUB_LOG_FILE = "rsshub.log"  # data/ 下，RSSHub 自己的输出，起不来时看它
X_SOURCE_BROKEN = "X 源今天断了（RSSHub 起不来或 X 改版了，不是没人发帖），旧数据先留着"
_RSSHUB_LIKES_RE = re.compile(r"^\[(\d+)\]\s*")  # showLikesCountInTitle=1 的标题前缀；正文为空时标题只有 [12345]
_X_STATUS_URL_RE = re.compile(r"^https://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/([0-9]{1,19})(?:[/?#]|$)")
_TAG_RE = re.compile(r"</?[a-z][^>\n]*>", re.I)  # RSSHub 不转义正文，裸的「< 100」不是标签；不跨行
_BREAK_RE = re.compile(r"<br\s*/?>|</(?:p|div|li)\s*>", re.I)
# RSSHub 把配图渲染成 <img src=".../media/...">、视频渲染成 <video poster=...>（见 RSSHub lib/routes/twitter/utils.ts）
_X_IMG_RE = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"'](https://pbs\.twimg\.com/media/[^\"']+)[\"']", re.I)
_X_POSTER_RE = re.compile(r"<video\b[^>]*?\bposter\s*=\s*[\"'](https://pbs\.twimg\.com/[^\"']+)[\"']", re.I)
# RSSHub 是第三方程序、依赖上千个 npm 包：只传它运行要的系统变量和联网用的代理设置，密钥一律不传
_RSSHUB_ENV_KEEP = frozenset({
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
    "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
    "LANG", "LC_ALL", "TZ",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    "PROXY_URI", "PROXY_PROTOCOL", "PROXY_HOST", "PROXY_PORT", "PROXY_AUTH", "PROXY_URL_REGEX", "PROXY_STRATEGY",
})
_RSSHUB_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 127.0.0.1 不走系统代理


def _rsshub_open(url: str, timeout: float) -> bytes:
    with _RSSHUB_OPENER.open(url, timeout=timeout) as resp:
        return resp.read()


def _rsshub_probe() -> str:
    """'rsshub'：1200 上有 RSSHub 在响应；'free'：没人在听；'other'：别的程序占着。"""
    try:
        body = _rsshub_open(f"{RSSHUB_BASE}/healthz", 3)
    except urllib.error.HTTPError:
        return "other"
    except urllib.error.URLError as e:
        return "free" if isinstance(e.reason, ConnectionRefusedError) else "other"
    except ConnectionRefusedError:
        return "free"
    except (OSError, http.client.HTTPException):
        return "other"
    return "rsshub" if body.strip() == b"ok" else "other"


def _rsshub_node(rdir: Path) -> Path | None:
    """先找 radar_rsshub_dir/.local/node/ 下的便携 Node（RSSHub 要 Node 26+），没有再用 PATH 里的。"""
    for rel in ("node.exe", "node", "bin/node"):
        p = rdir / ".local" / "node" / rel
        if p.is_file():
            return p
    found = shutil.which("node")
    return Path(found) if found else None


def _rsshub_spawn(cmd: list[str], *, cwd: str, env: dict, log_path: Path):
    kw: dict = {"start_new_session": True} if os.name != "nt" else {
        "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    with open(log_path, "ab") as log:
        return subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, **kw)


def _kill_tree(proc) -> None:
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=15)
        except (OSError, subprocess.TimeoutExpired):  # taskkill 用不了或卡住：至少把主进程关掉
            with contextlib.suppress(OSError):
                proc.kill()
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(OSError):
            proc.kill()


@contextlib.contextmanager
def _rsshub_session(rsshub_dir, log_path: Path):
    state = _rsshub_probe()
    if state == "rsshub":
        yield
        return
    if state == "other":
        raise XFetchError(f"{X_SOURCE_BROKEN}：端口 {RSSHUB_PORT} 被别的程序占着（不是 RSSHub），关掉它再试")
    rdir = Path(rsshub_dir).expanduser()
    entry = rdir / "dist" / "index.mjs"
    if not entry.is_file():
        raise XFetchError("radar_rsshub_dir 下没找到 dist/index.mjs（RSSHub 没装好或没构建，照 RSSHub 文档跑 pnpm i 和 pnpm build）")
    node = _rsshub_node(rdir)
    if node is None:
        raise XFetchError("找不到 Node（RSSHub 要 Node 26 以上：放进 radar_rsshub_dir/.local/node/，或装到 PATH 里）")
    env = {k: v for k, v in os.environ.items() if k.upper() in _RSSHUB_ENV_KEEP}  # 不含 SOCKET、TWITTER_*、各种 key
    env.update(NODE_ENV="production", LISTEN_INADDR_ANY="0", PORT=str(RSSHUB_PORT), ENABLE_CLUSTER="0",
               NODE_OPTIONS="--max-http-header-size=32768")
    env["PATH"] = str(node.parent) + os.pathsep + env.get("PATH", "")
    try:
        proc = _rsshub_spawn([str(node), str(entry)], cwd=str(rdir), env=env, log_path=log_path)
    except OSError:
        raise XFetchError(f"{X_SOURCE_BROKEN}：RSSHub 起不来（Node 启动失败）") from None
    try:
        deadline = time.monotonic() + RSSHUB_READY_TIMEOUT
        while True:
            code = proc.poll()
            if code is not None:
                raise XFetchError(f"{X_SOURCE_BROKEN}：RSSHub 起不来（进程退出了，退出码 {code}；"
                                  f"看 data/{RSSHUB_LOG_FILE}，常见原因是 Node 低于 26）")
            if _rsshub_probe() == "rsshub":
                break
            if time.monotonic() >= deadline:
                raise XFetchError(f"{X_SOURCE_BROKEN}：RSSHub 启动超时（{RSSHUB_READY_TIMEOUT:g} 秒内没就绪，"
                                  f"看 data/{RSSHUB_LOG_FILE}）")
            time.sleep(RSSHUB_POLL_SECONDS)
        yield
    finally:
        _kill_tree(proc)


def parse_rsshub_feed(feed: dict) -> list[dict]:
    """RSSHub /twitter/user/<handle>/showLikesCountInTitle=1?format=json（JSON Feed 1.1）→ 条目，含置顶老帖。

    没有点赞前缀或不是帖子链接的条目跳过；有条目却一条都解析不出来，当格式变了（抛 ValueError）。
    """
    raw_items = feed["items"]
    if not isinstance(raw_items, list):
        raise ValueError
    out: list[dict] = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        m = _RSSHUB_LIKES_RE.match(str(it.get("title") or ""))
        u = _X_STATUS_URL_RE.match(str(it.get("url") or ""))
        if not m or not u:
            continue
        screen, tweet_id = u.groups()
        title_text = " ".join(html.unescape(_whole(it["title"])[m.end():]).split())
        content = _whole(it.get("content_html"))
        body = _BREAK_RE.sub("\n", " ".join(content.split()))  # HTML 源码里的换行只是空白，这几个标签才是换行
        desc = _x_lines(html.unescape(_TAG_RE.sub(" ", body))) or title_text
        text = " ".join(desc.split())  # 标题和 AI 判断用压成一行的
        try:
            dt = datetime.fromisoformat(str(it.get("date_published") or ""))
            posted_at = dt.isoformat() if dt.tzinfo else None
        except ValueError:
            posted_at = None
        author = (it.get("authors") or [{}])[0]
        author = author if isinstance(author, dict) else {}
        likes = int(m.group(1))
        main = content.split("rsshub-quote", 1)[0]  # 引用推文排在主帖后面，它的图不算这条的封面
        pic = _X_POSTER_RE.search(main) or _X_IMG_RE.search(main)  # 视频帖用缩略图，不用第一帧
        out.append({
            "id": f"x:{tweet_id}",
            "tweet_id": tweet_id,
            "source": "x",
            "title": text[:80] or "（图片或视频帖，没有文字）",
            "author_name": _whole(author.get("name")) or None,
            "handle": f"@{screen}",
            "avatar_url": _whole(author.get("avatar")) or None,
            "media_url": html.unescape(pic.group(1)) if pic else None,  # 只给 radar_media 取封面用，不进库
            "url": f"https://x.com/{screen}/status/{tweet_id}",
            "desc": desc[:X_DESC_MAX] or None,
            "lang": None,
            "ai_related": is_ai_related(text),
            "posted_at": posted_at,
            "likes": likes,
            "metric_value": likes,
            "metric_total": likes,
        })
    if raw_items and not out:
        raise ValueError("没有带点赞数的帖子")
    return out


def read_x_feeds(names: list[str], *, rsshub_dir, data_dir: Path | str,
                 deadline: float | None = None) -> dict[str, list[dict] | str]:
    """起一次 RSSHub，逐个读账号：小写账号名 → 帖子列表（含老帖），没读到的是中文原因。

    整段（含启动）最多 X_BUDGET_SECONDS 秒，deadline（time.monotonic）更早就按它；到点剩下的不读，已读到的照用。
    """
    if not rsshub_dir:
        raise XFetchError("没配置 radar_rsshub_dir")
    end = time.monotonic() + X_BUDGET_SECONDS
    if deadline is not None:
        end = min(end, deadline)
    out: dict[str, list[dict] | str] = {}
    with _rsshub_session(rsshub_dir, Path(data_dir) / RSSHUB_LOG_FILE):
        for name in names:
            left = end - time.monotonic()
            if left <= 0:
                out[name.lower()] = "到时间上限了，没读"
                continue
            url = f"{RSSHUB_BASE}/twitter/user/{name}/showLikesCountInTitle=1?format=json"
            try:
                got = parse_rsshub_feed(json.loads(_rsshub_open(url, min(RSSHUB_FETCH_TIMEOUT, left))))
            except urllib.error.HTTPError as e:  # RSSHub 对不存在的账号、X 改版都回 503
                got = f"HTTP {e.code}"
            except urllib.error.URLError as e:
                got = "超时" if isinstance(e.reason, TimeoutError) else "连不上 RSSHub"
            except TimeoutError:
                got = "超时"
            except (OSError, http.client.HTTPException):
                got = "连不上 RSSHub"
            except (ValueError, KeyError, TypeError, AttributeError):
                got = "返回格式不对"
            out[name.lower()] = got
    return out


def _like_base(posts: list[dict]) -> float:
    """这个账号平时的点赞水平：这次返回的全部帖子（含老帖）的中位数，0 按 1 算。"""
    return max(statistics.median([p["likes"] for p in posts]), 1) if posts else 1


def fetch_x_rsshub(handles: list[str], *, rsshub_dir, data_dir: Path | str = Path("data"),
                   now: datetime | None = None, filter_handles=(), feeds=None) -> list[dict]:
    """X 采集器（默认）：经本机 RSSHub 读每个账号最新 5 条原创，只留 48 小时内的，按相对热度取前 20。

    排序分 score = 这条点赞 ÷ 该账号这次返回的全部帖子（含老帖）点赞中位数（中位数 0 按 1 算）；
    score 只决定 rank，不进合同字段。单个账号失败只跳过它（XPartialFetch），全部失败算 X 源断了。
    feeds：这次抓取已经读好的结果（read_x_feeds 的返回，或读的时候抛的 XFetchError），给了就不再读。
    """
    names = _x_clean_handles(handles)
    if feeds is None:
        feeds = read_x_feeds(names, rsshub_dir=rsshub_dir, data_dir=data_dir)
    if isinstance(feeds, XFetchError):
        raise feeds
    ref = now if now is not None else datetime.now().astimezone()
    if ref.tzinfo is None:
        ref = ref.astimezone()
    cutoff = ref - timedelta(hours=X_WINDOW_HOURS)

    posts: dict[str, dict] = {}
    failed: list[str] = []
    for name in names:
        got = feeds[name.lower()]
        if isinstance(got, str):
            failed.append(f"@{name}（{got}）")
            continue
        _x_mark_ai(got, name, filter_handles)
        base = _like_base(got)
        for p in got:
            if p["posted_at"] and datetime.fromisoformat(p["posted_at"]) >= cutoff:
                p["score"] = p["likes"] / base
                posts[p["tweet_id"]] = p

    if len(failed) == len(names):
        raise XFetchError(f"{X_SOURCE_BROKEN}：{len(names)} 个账号全部没抓到（{'、'.join(failed)}）")
    note = f"X 有 {len(failed)} 个账号这次没抓到，已跳过：{'、'.join(failed)}" if failed else ""
    if not posts:
        raise XFetchError("；".join(m for m in [X_REST_NO_NEW_POSTS if failed else X_NO_NEW_POSTS, note] if m))
    items = sorted(posts.values(), key=lambda it: (it["score"], it["likes"]), reverse=True)[:X_TOP_N]
    if note:
        raise XPartialFetch(note, items)
    return items


# ---- 按领域推荐（卡 I）----
# 抓取时按规则打分、每个领域留最多 15 条候选；定时任务里的模型再从候选里挑（save_picks）。
# GitHub 和 X 分开推荐，各有名额（SHOWN_BY_SOURCE），一边不够不拿另一边补；没挑之前页面用 rule_shown。
# 来源只有 GitHub 搜索和 X 账号，都由 tools/radar_fetch.py 抓。
DOMAINS = (
    ("ai_product", "AI 产品"),
    ("creator", "自媒体短视频"),
    ("learning", "学习方法"),
    ("pkm", "知识管理"),
    ("workbench", "个人工作台与工程"),
    ("ui_design", "UI 设计"),
    ("quant", "量化交易"),
)
DOMAIN_NAMES = dict(DOMAINS)
# X 账号文件里的中文名 → (领域, 分组)。有分组的保底：有合格的帖子就至少留 1 条在候选和 rule_shown 里，占 X 的名额
ACCOUNT_KEYS = {
    "AI产品": ("ai_product", None),
    "自媒体": ("creator", None),
    "学习方法": ("learning", None),
    "知识管理": ("pkm", None),
    "工作台": ("workbench", None),
    "设计": ("ui_design", None),
    "量化": ("quant", None),
    "法语": ("learning", "法语"),
}
DOMAIN_CANDIDATES = 15
SHOWN_BY_SOURCE = {"github": 3, "x": 2}  # 每个领域页面上各最多几条
SOURCE_LABELS = {"github": "GitHub", "x": "X"}
X_DOMAIN_WINDOW_HOURS = 168  # 领域这条路看 7 天的 X；X 热榜仍是 X_WINDOW_HOURS
POSTS_PER_ACCOUNT = 2  # 一个领域里同一个 X 账号最多占几条，免得一个人刷屏
SOURCE_PLACES = 5  # 候选里 GitHub、X 各先保这么多名额（够分才算）：两边的分不完全可比，不保的话热门仓库会把帖子全挤掉
DOMAIN_MIN_SCORE = 40  # 不到这个分不进候选
RULE_MIN_SCORE, RULE_MIN_LIKES = 55, 50  # 宁缺毋滥：没挑之前页面上只放够 55 分的，X 帖另要 50 赞
MIN_REASON_LEN, MAX_REASON_LEN = 10, 60
STAR_KEEP_DAYS = 30
NO_SOURCES = "这个领域还没配来源"
_LINK_OR_MENTION_RE = re.compile(r"https?://\S+|@\w+")


def load_domain_sources(data_dir: Path | str) -> dict[str, dict]:
    """7 个领域各自的来源：{"github": [搜索式], "accounts": {账号: 分组或 None}, "problem": 中文说明或 None}。

    读 <data_dir>/config.json 的 radar_domains 和 radar_x_accounts_file。从不抛错：写错、读不了的都变成 problem（不带路径）。
    """
    out = {d: {"github": [], "accounts": {}, "problem": None} for d, _ in DOMAINS}

    def problem(domain, msg):
        have = out[domain]["problem"]
        out[domain]["problem"] = f"{have}；{msg}" if have else msg

    try:
        cfg = json.loads((Path(data_dir) / "config.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        cfg = {}
    cfg = cfg if isinstance(cfg, dict) else {}

    domains = cfg.get("radar_domains") or {}
    for d in out:
        entry = domains.get(d, {}) if isinstance(domains, dict) else None
        queries = entry.get("github", []) if isinstance(entry, dict) else None
        if isinstance(queries, list) and all(isinstance(q, str) and q.strip() for q in queries):
            out[d]["github"] = [q.strip() for q in queries]
        else:
            problem(d, '配置 radar_domains 写得不对（每个领域要写成 {"github": ["搜索式"]}）')

    accounts_file = cfg.get("radar_x_accounts_file")
    if accounts_file is None:
        return out
    try:
        accounts = json.loads(Path(accounts_file).expanduser().read_text(encoding="utf-8-sig"))
        if not isinstance(accounts, dict):
            raise ValueError
    except (OSError, ValueError, TypeError, RuntimeError):
        for d in out:
            problem(d, "X 账号文件没有或读不了，这个领域没有 X 来源")
        return out
    for key, (d, group) in ACCOUNT_KEYS.items():
        names = accounts.get(key)
        if not isinstance(names, list):
            problem(d, f"X 账号文件里没有「{key}」的账号列表")
            continue
        for raw in names:
            name = raw.strip().lstrip("@") if isinstance(raw, str) else ""
            if not X_HANDLE_RE.fullmatch(name):
                problem(d, f"X 账号文件里「{key}」有非法账号名，已跳过")
                continue
            same = next((n for n in out[d]["accounts"] if n.lower() == name.lower()), name)
            out[d]["accounts"][same] = group or out[d]["accounts"].get(same)
    return out


def has_sources(src: dict) -> bool:
    return bool(src["github"] or src["accounts"])


# ---- 打分 ----

def weekly_gain(db: sqlite3.Connection, item_id: str, stars: int, created: str | None, *, day: str) -> tuple[int, bool]:
    """仓库近 7 天涨星 (数, 是不是估的)。GitHub 搜索只给总星数，按能拿到的最准的来：
    建库不到 7 天的总星数 → 本周榜上的数 → 自己每天记的快照（不足 7 天按天数折算）→ 建库以来的平均速度。
    """
    today = date.fromisoformat(day)
    try:
        age = max((today - _parse_iso(created).astimezone().date()).days, 1) if created else None
    except ValueError:
        age = None
    if age is not None and age < 7:
        return stars, False
    week = db.execute(
        "SELECT metric_value FROM board_entries WHERE board='github_weekly' AND item_id=? AND day BETWEEN ? AND ? "
        "ORDER BY day DESC LIMIT 1", (item_id, (today - timedelta(days=1)).isoformat(), day)).fetchone()
    if week is not None:
        return int(week["metric_value"]), False
    snap = db.execute(
        "SELECT day, stars FROM star_snapshots WHERE item_id=? AND day >= ? AND day < ? ORDER BY day LIMIT 1",
        (item_id, (today - timedelta(days=7)).isoformat(), day)).fetchone()
    if snap is not None:
        days = (today - date.fromisoformat(snap["day"])).days
        return max(round((stars - snap["stars"]) * 7 / days), 0), days != 7
    return (round(stars * 7 / age) if age else 0), True


def _log_share(value: float, full: float) -> float:
    return min(math.log1p(max(value, 0)) / math.log1p(full), 1.0)


def github_score(gain: int, stars: int) -> int:
    """0–100：近 7 天涨星占 75（2 万满分），总星数占 25（30 万满分），都按对数。"""
    return round(75 * _log_share(gain, 20_000) + 25 * _log_share(stars, 300_000))


def x_score(likes: int, ratio: float, age_hours: float) -> int:
    """0–100：点赞占 45（1 万满分）、比这个账号平时高多少占 30（8 倍满分）、新鲜度占 25（7 天归零）。"""
    fresh = 1 - min(max(age_hours, 0), X_DOMAIN_WINDOW_HOURS) / X_DOMAIN_WINDOW_HOURS
    return round(45 * _log_share(likes, 10_000) + 30 * _log_share(ratio, 8) + 25 * fresh)


def x_domain_items(posts: list[dict], group: str | None, *, now: datetime) -> list[dict]:
    """一个账号的帖子 → 领域候选：只留 7 天内、除了链接和 @ 还有文字的。"""
    base = _like_base(posts)
    out = []
    for p in posts:
        age = (now - _parse_iso(p["posted_at"])).total_seconds() / 3600 if p["posted_at"] else None
        words = _LINK_OR_MENTION_RE.sub("", " ".join((p["desc"] or "").split())).strip()  # 空行不算字数
        if age is None or age > X_DOMAIN_WINDOW_HOURS or len(words) < 10:
            continue
        out.append({**p, "group": group, "estimated": False, "score": x_score(p["likes"], p["likes"] / base, age)})
    return out


def rank_domains(found: dict[str, list[dict]], picked: dict[str, set[str]]) -> dict[str, list[dict]]:
    """各领域的候选按分数排好、去重、截到 15 条。

    同一条在几个领域都有：归到名次最靠前的那个。已经挑中的（picked）和分组保底的那条不丢、不受最低分限制。
    """
    ranked: dict[str, list[dict]] = {}
    must: dict[str, set[str]] = {}
    for d, items in found.items():
        items = sorted(items, key=lambda it: (-it["score"], -it["metric_value"], -it["metric_total"], it["id"]))
        first_grouped = next((it["id"] for it in items if it.get("group")), None)
        must[d] = picked.get(d, set()) | ({first_grouped} if first_grouped else set())
        ranked[d], posts = [], Counter()
        for it in items:
            who = it["source"] == "x" and it["handle"].lower()
            if it["id"] in must[d] or (it["score"] >= DOMAIN_MIN_SCORE and not (who and posts[who] >= POSTS_PER_ACCOUNT)):
                ranked[d].append(it)
                posts[who] += 1

    owner: dict[str, tuple] = {}
    for d, items in ranked.items():
        for i, it in enumerate(items):
            claim = (it["id"] not in must[d], i)
            if it["id"] not in owner or claim < owner[it["id"]][0]:
                owner[it["id"]] = (claim, d)

    out = {}
    for d, items in ranked.items():
        items = [it for it in items if owner[it["id"]][1] == d]
        firsts = [it for s in ("github", "x") for it in [i for i in items if i["source"] == s][:SOURCE_PLACES]]
        order = [*(it for it in items if it["id"] in must[d]), *firsts, *items]
        keep = set(list(dict.fromkeys(it["id"] for it in order))[:DOMAIN_CANDIDATES])
        out[d] = [it for it in items if it["id"] in keep]
    return out


def rule_shown(items: list[dict]) -> list[str]:
    """没挑之前页面上放哪些（按名次的 id）：过推荐门槛的，GitHub、X 各取自己名额内的前几条。

    有分组的保底 1 条，不受门槛限制；名额满了就顶掉同来源的最后一条。
    """
    good = [it for it in items if it["score"] >= RULE_MIN_SCORE
            and (it["source"] != "x" or it["metric_value"] >= RULE_MIN_LIKES)]
    by_source = {s: [it for it in good if it["source"] == s][:n] for s, n in SHOWN_BY_SOURCE.items()}
    grouped = next((it for it in items if it.get("group")), None)
    if grouped and not any(it.get("group") for its in by_source.values() for it in its):
        same = by_source[grouped["source"]]
        same[SHOWN_BY_SOURCE[grouped["source"]] - 1:] = [grouped]
    return [it["id"] for its in by_source.values() for it in its]


# ---- 存取 ----

def _domain_day(db: sqlite3.Connection, domain: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM domain_days WHERE domain=? ORDER BY day DESC LIMIT 1", (domain,)).fetchone()


def save_star_snapshots(db: sqlite3.Connection, day: str, stars: dict[str, int]) -> None:
    """一次记下搜到的全部仓库今天的总星数；没进过榜单和候选的只留 30 天，免得越积越多。"""
    with db:
        db.executemany("INSERT INTO star_snapshots(item_id, day, stars) VALUES(?, ?, ?) "
                       "ON CONFLICT(item_id, day) DO UPDATE SET stars=excluded.stars",
                       [(i, day, n) for i, n in stars.items()])
        db.execute("DELETE FROM star_snapshots WHERE day < ? AND item_id NOT IN (SELECT id FROM items)",
                   ((date.fromisoformat(day) - timedelta(days=STAR_KEEP_DAYS)).isoformat(),))


def stored_domain_items(db: sqlite3.Connection, domain: str) -> tuple[list[dict], str | None, set[str]]:
    """上次存的候选（抓取用的原始形状）、是哪天的、那天挑中了哪些。来源失败时拿来补。"""
    latest = _domain_day(db, domain)
    if latest is None:
        return [], None, set()
    rows = db.execute("SELECT i.*, e.metric_value, e.metric_total, e.score, e.grp, e.estimated, e.shown_rank "
                      "FROM domain_entries e JOIN items i ON i.id = e.item_id WHERE e.domain=? AND e.day=?",
                      (domain, latest["day"])).fetchall()
    keys = ("id", "source", "title", "author_name", "handle", "avatar_url", "url", "desc", "lang", "ai_related",
            "posted_at", "metric_value", "metric_total", "score")
    items = [{**{k: r[k] for k in keys}, "group": r["grp"], "estimated": bool(r["estimated"])} for r in rows]
    picked = {r["id"] for r in rows if r["shown_rank"] is not None} if latest["picked_at"] else set()
    return items, latest["day"], picked


def x_shown_before(db: sqlite3.Connection, day: str) -> set[str]:
    """day 之前在任何领域上过页面的 X 帖：推荐过就不再进候选。当天的不算，同一天重抓不会把自己去掉。"""
    return {r[0] for r in db.execute(
        "SELECT DISTINCT e.item_id FROM domain_entries e JOIN items i ON i.id = e.item_id "
        "WHERE i.source='x' AND e.shown_rank IS NOT NULL AND e.day < ?", (day,))}


def record_domain_failure(db: sqlite3.Connection, domain: str, error: str, *, started_at: str) -> None:
    with db:
        db.execute("INSERT INTO fetch_runs(board, started_at, ok, error) VALUES(?, ?, 0, ?)",
                   (f"domain:{domain}", started_at, error))


def save_domain_day(db: sqlite3.Connection, domain: str, day: str, items: list[dict], *, started_at: str,
                    note: str | None = None, error: str | None = None) -> None:
    """写一个领域一天的候选（顺序就是规则名次），记一条成功的 fetch_runs（error 是其中一部分没抓到的说明）。

    当天已经挑过的，名次和理由保留；在这个事务里重新读，抓取途中刚提交的也不丢（不在新候选里就补进来）。
    """
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT picked_at FROM domain_days WHERE domain=? AND day=?", (domain, day)).fetchone()
        picked_at = old["picked_at"] if old else None
        if picked_at:
            before, _, picked = stored_domain_items(db, domain)
            have = {it["id"] for it in items}
            missing = [it for it in before if it["id"] in picked and it["id"] not in have]
            if missing:
                items = rank_domains({domain: [*items, *missing]}, {domain: picked})[domain]
            shown = {r["item_id"]: (r["shown_rank"], r["pick_reason"]) for r in db.execute(
                "SELECT item_id, shown_rank, pick_reason FROM domain_entries WHERE domain=? AND day=?", (domain, day))}
        else:
            shown = {item_id: (n, None) for n, item_id in enumerate(rule_shown(items), start=1)}
        db.execute("DELETE FROM domain_entries WHERE domain=? AND day=?", (domain, day))
        for rank, it in enumerate(items, start=1):
            _upsert_item(db, it, day, keep_ai=True)
            db.execute(
                "INSERT INTO domain_entries(domain, day, item_id, rank, metric_value, metric_total, score, grp, estimated, "
                "shown_rank, pick_reason) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (domain, day, it["id"], rank, it["metric_value"], it["metric_total"], it["score"], it.get("group"),
                 int(it["estimated"]), *shown.get(it["id"], (None, None))))
        db.execute("INSERT OR REPLACE INTO domain_days(domain, day, picked_at, note) VALUES(?, ?, ?, ?)",
                   (domain, day, picked_at, note))
        db.execute("INSERT INTO fetch_runs(board, started_at, ok, error) VALUES(?, ?, 1, ?)",
                   (f"domain:{domain}", started_at, error))


def _source_rank(db: sqlite3.Connection, domain: str, day: str, item_id: str) -> int | None:
    """那天在页面上自己那一块（GitHub 或 X）里排第几；没上页面是 None。"""
    row = db.execute(
        "SELECT n FROM (SELECT e.item_id, ROW_NUMBER() OVER (PARTITION BY i.source ORDER BY e.shown_rank) AS n "
        "FROM domain_entries e JOIN items i ON i.id = e.item_id "
        "WHERE e.domain=? AND e.day=? AND e.shown_rank IS NOT NULL) WHERE item_id=?", (domain, day, item_id)).fetchone()
    return row["n"] if row else None


def _domain_items(db: sqlite3.Connection, domain: str, day: str, *, shown: bool = False, item_id: str | None = None,
                  include_deep_dive: bool = False) -> list[dict]:
    """某领域某天的条目：shown=True 是页面上的（GitHub 在前、X 在后，名次各算各的），否则是全部候选（按规则名次）。"""
    rows = db.execute(
        f"""
        SELECT i.*, e.rank AS rule_rank, e.shown_rank, e.metric_value, e.metric_total, e.score, e.grp, e.estimated,
               e.pick_reason
        FROM domain_entries e JOIN items i ON i.id = e.item_id
        WHERE e.domain=? AND e.day=? AND (? IS NULL OR e.item_id=?) {"AND e.shown_rank IS NOT NULL" if shown else ""}
        ORDER BY {"i.source='x', e.shown_rank" if shown else "e.rank"}
        """, (domain, day, item_id, item_id)).fetchall()
    out = []
    for r in rows:
        rank = (_source_rank(db, domain, day, r["id"]) if shown or item_id else None) or r["rule_rank"]
        it = _build_item(db, r, board=domain, day=day, rank=rank, metric_value=r["metric_value"],
                         metric_total=r["metric_total"], include_deep_dive=include_deep_dive)
        it["metric"]["estimated"] = bool(r["estimated"])
        it.update(domain=domain, score=r["score"], pick_reason=r["pick_reason"], group=r["grp"])
        out.append(it)
    return out


def _shown_count(db: sqlite3.Connection, domain: str, day: str) -> int:
    return db.execute("SELECT COUNT(shown_rank) FROM domain_entries WHERE domain=? AND day=?", (domain, day)).fetchone()[0]


def parse_day(day: str) -> str:
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day, re.ASCII):
            raise ValueError
        date.fromisoformat(day)
    except ValueError:
        raise ValidationError("day 要写成 YYYY-MM-DD") from None
    return day


def _top(domains: list[dict]) -> dict | None:
    firsts = [it for d in domains for it in d["items"] if it["rank"] == 1]  # 每个领域 GitHub、X 各自的第 1 名
    best = max(firsts, key=lambda it: it["score"], default=None)
    return {"domain": best["domain"], "id": best["id"]} if best else None


def _past_domains(db: sqlite3.Connection, day: str) -> dict:
    """某一天上过页的条目，形状和 get_domains 一样。抓取失败、过期只对今天有意义，这里一律不提；来源后来撤了也照样能翻到。"""
    domains = []
    for domain, name in DOMAINS:
        row = db.execute("SELECT picked_at FROM domain_days WHERE domain=? AND day=?", (domain, day)).fetchone()
        domains.append({"id": domain, "name": name, "picked": bool(row and row["picked_at"]), "note": None,
                        "items": _domain_items(db, domain, day, shown=True)})
    return {"date": day, "as_of": None, "stale": False, "top": _top(domains), "domains": domains}


def get_days(db: sqlite3.Connection, sources: dict[str, dict] | None = None, *, now: datetime | None = None) -> dict:
    """有内容的日期（新的在前）和那天上过页的总条数、没看的条数。已读记在条目上，看过一次每天都算。
    latest 是默认页的日期（和 get_domains 的 date 同一算法），那天一条没上页时不在 days 里。"""
    rows = db.execute(
        "SELECT e.day, COUNT(DISTINCT e.item_id) AS total, "
        "COUNT(DISTINCT CASE WHEN i.is_read=0 THEN e.item_id END) AS unread "
        "FROM domain_entries e JOIN items i ON i.id = e.item_id "
        "WHERE e.shown_rank IS NOT NULL GROUP BY e.day ORDER BY e.day DESC").fetchall()
    latest = max((r["day"] for domain, _ in DOMAINS
                  if (sources is None or has_sources(sources[domain])) and (r := _domain_day(db, domain))), default=None)
    return {"today": now_iso(now)[:10], "latest": latest, "days": [dict(r) for r in rows]}


def get_domains(db: sqlite3.Connection, sources: dict[str, dict], *, candidates: bool = False,
                day: str | None = None, now: datetime | None = None) -> dict:
    """7 个领域的推荐（candidates=True 时 items 换成全部候选）。sources 来自 load_domain_sources。
    给了 day 就是翻那一天上过页的。"""
    if day is not None:
        return _past_domains(db, parse_day(day))
    domains, days, runs = [], [], []
    for domain, name in DOMAINS:
        src = sources[domain]
        notes = [src["problem"]] if src["problem"] else []
        items: list[dict] = []
        picked = False
        if has_sources(src):
            latest = _domain_day(db, domain)
            if latest is not None:
                days.append(latest["day"])
                picked = latest["picked_at"] is not None
                items = _domain_items(db, domain, latest["day"], shown=not candidates)
            run = db.execute("SELECT ok FROM fetch_runs WHERE board=? ORDER BY started_at DESC, id DESC LIMIT 1",
                             (f"domain:{domain}",)).fetchone()
            ok = db.execute("SELECT MAX(started_at) FROM fetch_runs WHERE board=? AND ok=1",
                            (f"domain:{domain}",)).fetchone()[0]
            if ok:
                runs.append(ok)
            if run is None:
                notes.append("还没抓过")
            elif not run["ok"]:
                notes.append("抓取失败，显示的是上次的" if items else "抓取失败，还没有能显示的")
            else:
                if latest["note"]:
                    notes.append(latest["note"])
                shown = _shown_count(db, domain, latest["day"])  # 候选接口也按页面上的条数说
                if not shown:
                    notes.append("今天没有够格的")
                elif not picked and shown < sum(n for s, n in SHOWN_BY_SOURCE.items() if src["accounts" if s == "x" else s]):
                    notes.append(f"今天够格的只有 {shown} 条")
        elif not notes:
            notes.append(NO_SOURCES)
        domains.append({"id": domain, "name": name, "picked": picked, "note": "；".join(notes) or None, "items": items})
    as_of = max(runs, default=None)
    return {
        "date": max(days, default=None),
        "as_of": as_of,
        "stale": is_stale(as_of, now=now),
        "top": _top(domains),
        "domains": domains,
    }


def _validate_picks(payload) -> list[tuple[str, str]]:
    if not isinstance(payload, dict):
        raise ValidationError("请求体必须是 JSON 对象")
    picks = payload.get("picks")
    if set(payload) != {"picks"} or not isinstance(picks, list):
        raise ValidationError('请求体要写成 {"picks": [{"id": "…", "pick_reason": "…"}]}')
    out: dict[str, str] = {}
    for i, p in enumerate(picks):
        if not isinstance(p, dict) or set(p) - {"id", "pick_reason"}:
            raise ValidationError(f"picks[{i}] 只能有 id 和 pick_reason 两个字段")
        item_id, reason = p.get("id"), p.get("pick_reason")
        if not isinstance(item_id, str) or not item_id:
            raise ValidationError(f"picks[{i}].id 必须是条目 id")
        if any("\ud800" <= ch <= "\udfff" for ch in f"{item_id}{reason}"):
            raise ValidationError(f"picks[{i}] 里有写不进库的坏字符（比如半个 emoji），改掉再发")
        if item_id in out:
            raise ValidationError(f"picks 里 {item_id} 重复了")
        reason = reason.strip() if isinstance(reason, str) else ""
        if not MIN_REASON_LEN <= len(reason) <= MAX_REASON_LEN:
            raise ValidationError(f"picks[{i}].pick_reason 要 {MIN_REASON_LEN}–{MAX_REASON_LEN} 字（现在 {len(reason)} 字）")
        out[item_id] = reason
    return list(out.items())


def save_picks(db: sqlite3.Connection, domain: str, payload, *, now: datetime | None = None) -> None:
    """写某领域当天挑中的条目（顺序就是名次，GitHub、X 各算各的；整批替换上次挑的）；有一条不合规、哪边超名额都全不写。空列表 = 今天没有够格的。"""
    if domain not in DOMAIN_NAMES:
        raise NotFoundError(f"没有这个领域：{domain}")
    picks = _validate_picks(payload)
    with db:
        db.execute("BEGIN IMMEDIATE")
        latest = _domain_day(db, domain)
        if latest is None:
            raise ValidationError(f"{DOMAIN_NAMES[domain]}还没有候选，先抓一次")
        have = {r["id"]: r["source"] for r in db.execute(
            "SELECT i.id, i.source FROM domain_entries e JOIN items i ON i.id = e.item_id WHERE e.domain=? AND e.day=?",
            (domain, latest["day"]))}
        for item_id, _ in picks:
            if item_id not in have:
                raise ValidationError(f"{item_id} 不在{DOMAIN_NAMES[domain]} {latest['day']} 的候选里")
        count = Counter(have[item_id] for item_id, _ in picks)
        over = [f"{SOURCE_LABELS[s]} 最多 {n} 条，这次给了 {count[s]} 条" for s, n in SHOWN_BY_SOURCE.items() if count[s] > n]
        if over:
            raise ValidationError("；".join(over))
        db.execute("UPDATE domain_entries SET shown_rank=NULL, pick_reason=NULL WHERE domain=? AND day=?", (domain, latest["day"]))
        for rank, (item_id, reason) in enumerate(picks, start=1):
            db.execute("UPDATE domain_entries SET shown_rank=?, pick_reason=? WHERE domain=? AND day=? AND item_id=?",
                       (rank, reason, domain, latest["day"], item_id))
        db.execute("UPDATE domain_days SET picked_at=? WHERE domain=? AND day=?", (now_iso(now), domain, latest["day"]))
