"""每日整理（动态助理名单、Antigravity 双格式与映射、截断保原话）与 tools/learning_check.py 测试。
全部使用 tmp_path 假数据，不触碰真实目录与个人数据。"""
import hashlib
import importlib.util
import json
import os
import random
import sqlite3
import string
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from workbench import memory_digest as md
from workbench.config import Config

DAY = date(2026, 11, 23)
REPO_ROOT = Path(__file__).resolve().parents[1]


def cfg_for(tmp_path: Path) -> Config:
    return Config(
        tmp_path / "日程.json",
        tmp_path / "m.html",
        tmp_path / "c",
        tmp_path / "data" / "w.db",
        "V",
        map_progress_json=tmp_path / "mp.json",
        vault_dir="D:/Notes/Vault/库库",  # 会话目录名就是 D--Notes-Vault---
    )


def ts(h: int, m: int = 0, d: date = DAY) -> str:
    local = datetime(d.year, d.month, d.day, h, m).astimezone()
    return local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def epoch_sec(h: int, m: int = 0, d: date = DAY) -> int:
    local = datetime(d.year, d.month, d.day, h, m).astimezone()
    return int(local.astimezone(timezone.utc).timestamp())


def _pb_varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _pb_bytes(field_no: int, data: bytes) -> bytes:
    return _pb_varint((field_no << 3) | 2) + _pb_varint(len(data)) + data


def _pb_int(field_no: int, val: int) -> bytes:
    return _pb_varint((field_no << 3) | 0) + _pb_varint(val)


def make_agy_db(db_path: Path, steps: list[tuple[int, int, str]]) -> Path:
    """构造假 conversations/<uuid>.db：(step_type, unix_sec, text)。14=USER_INPUT, 15=PLANNER_RESPONSE。"""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path)
    db.execute(
        "CREATE TABLE steps (idx INTEGER PRIMARY KEY, step_type INTEGER, status INTEGER, "
        "has_subtrajectory INTEGER, metadata BLOB, step_payload BLOB)"
    )
    for idx, (stype, sec, text) in enumerate(steps):
        ts_msg = _pb_int(1, sec)
        meta = _pb_bytes(1, ts_msg)
        if stype == 14:
            payload = _pb_bytes(19, _pb_bytes(2, text.encode("utf-8")))
        else:
            payload = _pb_bytes(20, _pb_bytes(1, text.encode("utf-8")))
        db.execute(
            "INSERT INTO steps (idx, step_type, status, has_subtrajectory, metadata, step_payload) "
            "VALUES (?, ?, 3, 0, ?, ?)",
            (idx, stype, meta, payload),
        )
    db.commit()
    db.close()
    return db_path


def make_domain_db(orca_dir: Path, records: list[tuple[str, str]]) -> Path:
    """构造假 agent-session-domain.db：(session_id, launch_directory)。"""
    db_path = orca_dir / "agent-session-domain.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path)
    db.execute("CREATE TABLE IF NOT EXISTS agent_session_records (session_id TEXT PRIMARY KEY, record_json TEXT)")
    for sid, launch_dir in records:
        rec = {"sessionId": sid, "provider": "antigravity", "launchDirectory": launch_dir}
        db.execute(
            "INSERT OR REPLACE INTO agent_session_records (session_id, record_json) VALUES (?, ?)",
            (sid, json.dumps(rec, ensure_ascii=False)),
        )
    db.commit()
    db.close()
    return db_path


def make_claude_session(projects: Path, folder: str, name: str, records: list[dict]) -> Path:
    d = projects / folder
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    return p


def orca_user(text: str, t: str) -> dict:
    return {"type": "user", "timestamp": t, "entrypoint": "orca", "message": {"role": "user", "content": text}}


def claude_reply(text: str, t: str) -> dict:
    return {
        "type": "assistant",
        "timestamp": t,
        "message": {"role": "assistant", "content": [{"type": "text", "text": text}]},
    }


def agy_in(text: str, t: str) -> dict:
    return {
        "step_index": 0,
        "source": "USER_EXPLICIT",
        "type": "USER_INPUT",
        "status": "DONE",
        "created_at": t,
        "content": f"<USER_REQUEST>\n{text}\n</USER_REQUEST>",
    }


def agy_out(text: str, t: str) -> dict:
    return {
        "source": "MODEL",
        "type": "PLANNER_RESPONSE",
        "status": "DONE",
        "created_at": t,
        "content": text,
    }


def load_learning_check():
    script = REPO_ROOT / "tools" / "learning_check.py"
    assert script.is_file(), f"缺少脚本：{script}"
    spec = importlib.util.spec_from_file_location("learning_check", script)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["learning_check"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_dynamic_bot_roster_reads_bot_json_and_soul_fallback(tmp_path):
    """新增假 bot 目录能被动态识别：优先 bot.json name，否则取 SOUL.md 第一行 # 标题。"""
    bots = tmp_path / "bots"
    (bots / "alpha").mkdir(parents=True)
    (bots / "alpha" / "bot.json").write_text(json.dumps({"name": "新甲助理"}, ensure_ascii=False), encoding="utf-8")
    (bots / "alpha" / "SOUL.md").write_text("# 标题不应覆盖json\n", encoding="utf-8")

    (bots / "beta").mkdir(parents=True)
    (bots / "beta" / "SOUL.md").write_text("# 新乙助理\n说明正文\n", encoding="utf-8")

    (bots / "gamma").mkdir(parents=True)
    (bots / "gamma" / "bot.json").write_text(json.dumps({"name": "静默助理"}, ensure_ascii=False), encoding="utf-8")

    prefix = "FAKE-BOTS-"
    make_claude_session(tmp_path / "projects", prefix + "alpha", "s1", [orca_user("甲助理你好", ts(9))])
    make_claude_session(tmp_path / "projects", prefix + "beta", "s2", [orca_user("乙助理你好", ts(10))])

    assert hasattr(md, "load_bots"), "memory_digest 应提供 load_bots 动态读名单"
    roster = md.load_bots(bots)
    assert roster == {"alpha": "新甲助理", "beta": "新乙助理", "gamma": "静默助理"}

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    assert "### 新甲助理" in bot_sec and "甲助理你好" in bot_sec
    assert "### 新乙助理" in bot_sec and "乙助理你好" in bot_sec
    assert "- 静默助理：当天无主人消息" in bot_sec


def test_agy_dual_formats_and_domain_db_mapping(tmp_path):
    """Antigravity 的 transcript.jsonl 与 conversations/*.db 都能解析出主人消息，并按 domain db 映射到助理。"""
    bots = tmp_path / "bots"
    (bots / "tutor").mkdir(parents=True)
    (bots / "tutor" / "bot.json").write_text(json.dumps({"name": "假导师助理"}, ensure_ascii=False), encoding="utf-8")
    (bots / "media").mkdir(parents=True)
    (bots / "media" / "bot.json").write_text(json.dumps({"name": "假自媒体助理"}, ensure_ascii=False), encoding="utf-8")

    orca = tmp_path / "orca"
    agy = orca / "agy-sessions"

    sid_tutor = "11111111-2222-3333-4444-555555555555"
    sid_media = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    h_tutor = hashlib.sha256(sid_tutor.encode()).hexdigest()[:32]
    h_media = hashlib.sha256(sid_media.encode()).hexdigest()[:32]
    make_domain_db(orca, [(sid_tutor, str(bots / "tutor")), (sid_media, str(bots / "media"))])

    # 格式 1：transcript.jsonl（含首条代理邮件不被整段丢弃，但单条邮件过滤掉）
    tr_dir = agy / h_tutor / "brain" / "conv-tutor-1" / ".system_generated" / "logs"
    tr_dir.mkdir(parents=True)
    (tr_dir / "transcript.jsonl").write_text(
        "\n".join(
            json.dumps(r, ensure_ascii=False)
            for r in [
                agy_in("[Agent mail. From a worker]\n──── From: STRUCTWORKER_x ────\n[Payload: {}]", ts(8)),
                agy_in("这是来自 transcript 的主人提问", ts(9)),
                agy_out("这是导师回复", ts(9, 1)),
                agy_in("The saved chat history below provides context\n旧上下文", ts(9, 2)),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # 格式 2：仅 conversations/*.db（没有 transcript.jsonl）
    make_agy_db(
        agy / h_media / "conversations" / "conv-media-1.db",
        [
            (14, epoch_sec(10, 0), "──── From: ORCA:SIDE-CHAT ────\n[Payload: {}]"),
            (14, epoch_sec(10, 5), "这是来自 sqlite db 的主人消息"),
            (15, epoch_sec(10, 6), "这是自媒体回复"),
            (14, epoch_sec(10, 7), "The saved chat history below provides context\n忽略"),
        ],
    )

    # 无映射记录的普通 Antigravity 会话：留在 Antigravity 节，标前 8 位，不猜助理
    make_agy_db(
        agy / ("f" * 32) / "conversations" / "abcd1234-9999.db",
        [(14, epoch_sec(11, 0), "普通工作区消息"), (15, epoch_sec(11, 1), "普通回复")],
    )

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", agy=agy, bots_dir=bots)
    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    agy_sec = out.split("## Antigravity 会话（Orca）\n")[1].split("\n## ")[0]

    assert "### 假导师助理" in bot_sec and "这是来自 transcript 的主人提问" in bot_sec
    assert "### 假自媒体助理" in bot_sec and "这是来自 sqlite db 的主人消息" in bot_sec
    assert "STRUCTWORKER" not in bot_sec and "旧上下文" not in bot_sec and "忽略" not in bot_sec

    assert "### Antigravity abcd1234" in agy_sec and "普通工作区消息" in agy_sec
    assert "假导师助理" not in agy_sec and "假自媒体助理" not in agy_sec


def test_truncation_drops_replies_first_and_keeps_200_chars_per_owner_message(tmp_path):
    """超预算时先丢助理回复，并保证每个助理的每条主人消息至少保住前 200 字。"""
    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    marks = []
    for b in range(4):
        name = f"测试助理{b}"
        (bots / f"b{b}").mkdir(parents=True)
        (bots / f"b{b}" / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
        recs = []
        for m in range(10):
            tag = f"主{b}条{m}开头"
            body_head = tag + ("甲" * (200 - len(tag)))
            full_msg = body_head + ("尾" * 400)
            marks.append(body_head)
            recs.append(orca_user(full_msg, ts(9 + b, m)))
            recs.append(claude_reply(f"助理回复标记{b}_{m}" + ("回" * 280), ts(9 + b, m)))
        make_claude_session(tmp_path / "projects", prefix + f"b{b}", "s1", recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]

    # 1. 助理回复应先被丢弃
    assert "助理回复标记" not in bot_sec
    # 2. 全部 4 个助理、每条主人消息的前 200 字都必须在
    for b in range(4):
        assert f"### 测试助理{b}" in bot_sec
    for head in marks:
        assert head in bot_sec


def test_learning_check_detects_recorded_and_unrecorded_and_redacts_secrets(tmp_path):
    """learning_check 对已记、未记各一条给出准确结果，对无消息助理给空列表，并遮罩密钥。"""
    lc = load_learning_check()

    bots = tmp_path / "bots"
    (bots / "dev").mkdir(parents=True)
    (bots / "dev" / "bot.json").write_text(json.dumps({"name": "开发假助理"}, ensure_ascii=False), encoding="utf-8")
    (bots / "dev" / "MEMORY.md").write_text(
        "# Memory\n\n- 2026-11-23：交付前必须先跑自动化验证再汇报结论\n", encoding="utf-8"
    )
    (bots / "dev" / "memory").mkdir()
    (bots / "dev" / "skills").mkdir()

    (bots / "idle").mkdir(parents=True)
    (bots / "idle" / "bot.json").write_text(json.dumps({"name": "空闲假助理"}, ensure_ascii=False), encoding="utf-8")

    prefix = "FAKE-BOTS-"
    make_claude_session(
        tmp_path / "projects",
        prefix + "dev",
        "s1",
        [
            orca_user("不对，交付前必须先跑自动化验证再汇报结论，令牌 sk-ant-api03-abcdefghijklmnopqrstuv 别漏", ts(9, 10)),
            orca_user("不行，周报表格里的日期格式要统一成四位年份斜杠月日", ts(10, 20)),
            orca_user("今天天气真不错，聊个闲天", ts(11, 0)),
        ],
    )

    res = lc.check_day(
        DAY,
        projects=tmp_path / "projects",
        agy=tmp_path / "agy",
        bots_dir=bots,
        bots_prefix=prefix,
    )
    assert res["day"] == "2026-11-23"
    assert res["assistants"]["空闲假助理"] == []

    items = res["assistants"]["开发假助理"]
    assert len(items) == 2

    recorded = [x for x in items if "自动化验证" in x["原话"]][0]
    assert recorded["助理"] == "开发假助理"
    assert recorded["时间"] == "09:10"
    assert recorded["记了没"] is True
    assert "MEMORY.md:3" in recorded["命中"]
    assert "sk-ant" not in recorded["原话"] and "〔已遮住〕" in recorded["原话"]

    missed = [x for x in items if "周报表格" in x["原话"]][0]
    assert missed["时间"] == "10:20"
    assert missed["记了没"] is False
    assert missed["命中"] == []


def test_cap_directly_drops_ai_replies_and_keeps_200_chars():
    """直接调用 _cap 处理超长对话节时，同样先丢 AI 回复并保住每条主人消息前 200 字。"""
    head_a = "第一条开头" + ("甲" * 195)
    head_b = "第二条开头" + ("乙" * 195)
    raw = (
        "### 假助理 · 09:00\n"
        f"- 用户：{head_a}{'尾' * 300}\n"
        f"  AI：{'回复甲' * 100}\n"
        f"- 用户：{head_b}{'尾' * 300}\n"
        f"  AI：{'回复乙' * 100}"
    )
    capped = md._cap(raw, 450)
    assert "回复甲" not in capped and "回复乙" not in capped
    assert head_a in capped and head_b in capped


def test_learning_check_cli_json_supports_agy_and_skills_grep(tmp_path, capsys):
    """learning_check CLI --json 复用 Antigravity 解析并能在 memory/ 与 skills/ 命中行号。"""
    lc = load_learning_check()
    bots = tmp_path / "bots"
    (bots / "coach").mkdir(parents=True)
    (bots / "coach" / "bot.json").write_text(json.dumps({"name": "教练假助理"}, ensure_ascii=False), encoding="utf-8")
    (bots / "coach" / "skills" / "demo").mkdir(parents=True)
    (bots / "coach" / "skills" / "demo" / "SKILL.md").write_text(
        "# Demo\n不要在复盘里直接替用户写完整代码\n", encoding="utf-8"
    )

    orca = tmp_path / "orca"
    agy = orca / "agy-sessions"
    sid = "99999999-8888-7777-6666-555555555555"
    h = hashlib.sha256(sid.encode()).hexdigest()[:32]
    make_domain_db(orca, [(sid, str(bots / "coach"))])
    make_agy_db(
        agy / h / "conversations" / "conv-coach-1.db",
        [(14, epoch_sec(14, 15), "我说过，不要在复盘里直接替用户写完整代码")],
    )

    rc = lc.main(["--day", "2026-11-23", "--json", "--bots", str(bots), "--projects", str(tmp_path / "p"), "--agy", str(agy)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    items = payload["assistants"]["教练假助理"]
    assert len(items) == 1
    assert items[0]["时间"] == "14:15"
    assert items[0]["记了没"] is True
    assert "skills/demo/SKILL.md:2" in items[0]["命中"]


def test_single_oversized_session_capped_without_dropping_other_sessions_replies(tmp_path):
    """严重 1：单会话保底(<上限)超长时，只截这个会话到 <= PER_SESSION + 小余量，别的会话回复仍在。"""
    big_recs = []
    for i in range(10):
        big_recs.append(orca_user(f"大话{i}" + ("甲" * 1450), ts(9, i)))
        big_recs.append(claude_reply(f"大回复{i}" + ("回" * 200), ts(9, i)))
    make_claude_session(tmp_path / "projects", "D--Notes-Vault---", "s0_big", big_recs)

    for k in range(1, 10):
        make_claude_session(
            tmp_path / "projects",
            "D--Notes-Vault---",
            f"s{k}_small",
            [orca_user(f"小问{k}", ts(10, k)), claude_reply(f"小回复{k}", ts(10, k))],
        )

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects")
    sec = out.split("## Claude Code 会话\n")[1].split("\n## ")[0]
    blocks = [b for b in sec.split("\n\n") if b.startswith("### ")]
    assert len(blocks) == 10

    big_blk = [b for b in blocks if "大话0" in b][0]
    assert len(big_blk) <= md.PER_SESSION + 200
    assert "大回复0" not in big_blk
    for i in range(10):
        assert f"大话{i}" + ("甲" * (md.MIN_USER_MSG - len(f"大话{i}"))) in big_blk

    for k in range(1, 10):
        assert f"小问{k}" in sec and f"AI：小回复{k}" in sec


def test_extreme_volume_enforces_hard_total_cap_with_exact_omitted_count(tmp_path):
    """严重 2：极端量下 digest 总长 <= TOTAL，轮流保住最新若干条(每条前 200 字)，另有 N 条省略且 N 对得上。"""
    import re

    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    for b in range(6):
        (bots / f"b{b}").mkdir(parents=True)
        (bots / f"b{b}" / "bot.json").write_text(json.dumps({"name": f"极端助理{b}"}, ensure_ascii=False), encoding="utf-8")
        recs = []
        for m in range(40):
            tag = f"助{b}条{m:02d}"
            recs.append(orca_user(tag + ("乙" * 1400), ts(8 + (m // 60), m % 60)))
            recs.append(claude_reply("复" * 200, ts(8 + (m // 60), m % 60)))
        make_claude_session(tmp_path / "projects", prefix + f"b{b}", "s1", recs)

    for s in range(6):
        recs = [orca_user(f"库{s}条{m:02d}" + ("丙" * 1400), ts(10 + (m // 60), m % 60)) for m in range(40)]
        make_claude_session(tmp_path / "projects", "D--Notes-Vault---", f"kb{s}", recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    assert len(out) <= md.TOTAL
    assert "## 学习记录" in out and "## AI老师对话" in out

    omitted_re = re.compile(r"另有 (\d+) 条主人消息省略（用 tools/learning_check\.py 或原始会话查）")
    for sec_name, expected_total in (("Orca 助理会话", 240), ("Claude Code 会话", 240)):
        sec = out.split(f"## {sec_name}\n")[1].split("\n## ")[0]
        m = omitted_re.search(sec)
        assert m is not None, f"{sec_name} 缺少省略条数说明"
        kept = sum(1 for ln in sec.splitlines() if ln.startswith("- 用户："))
        assert kept + int(m.group(1)) == expected_total
        assert kept > 0

    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    for b in range(6):
        assert f"### 极端助理{b}" in bot_sec
        head = f"助{b}条39" + ("乙" * (md.MIN_USER_MSG - len(f"助{b}条39")))
        assert head in bot_sec  # 轮流保住每个助理最新的那条前 200 字


def test_agy_db_text_column_and_corrupt_or_locked_db_counted(tmp_path):
    """一般 3：TEXT 列的 conversations db 不崩；损坏或打不开的库在输出里被计数。"""
    agy = tmp_path / "agy"

    # 1. TEXT 列（非 BLOB）的 conversations db 不应抛 TypeError
    text_db = agy / ("1" * 32) / "conversations" / "textcol-1.db"
    text_db.parent.mkdir(parents=True)
    db = sqlite3.connect(text_db)
    db.execute("CREATE TABLE steps (idx INTEGER, step_type INTEGER, metadata TEXT, step_payload TEXT)")
    db.execute("INSERT INTO steps VALUES (0, 14, 'not-bytes-meta', 'not-bytes-payload')")
    db.execute("INSERT INTO steps VALUES (1, 15, 'not-bytes-meta', 'not-bytes-reply')")
    db.commit()
    db.close()

    # 2. 2 个损坏的库（不是合法 SQLite）+ 1 个正常库
    for idx in range(2):
        bad_db = agy / (f"{idx + 2}" * 32) / "conversations" / f"corrupt-{idx}.db"
        bad_db.parent.mkdir(parents=True)
        bad_db.write_bytes(b"not a valid sqlite database file at all")

    make_agy_db(
        agy / ("9" * 32) / "conversations" / "good1234-ok.db",
        [(14, epoch_sec(11, 0), "正常库的对话"), (15, epoch_sec(11, 1), "正常回复")],
    )

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", agy=agy)
    agy_sec = out.split("## Antigravity 会话（Orca）\n")[1].split("\n## ")[0]
    assert "正常库的对话" in agy_sec
    assert "读不了 2 个会话库" in agy_sec


def _fill_all_fixed_sections(monkeypatch) -> None:
    """用 monkeypatch 把 7 个固定节都填到接近各自 CAPS 上限（全部是假数据）。"""
    def _lines(tag: str, cap: int) -> str:
        unit = f"- {tag}：" + ("固" * 70) + "\n"
        return (unit * ((cap - 20) // len(unit) + 1))[: cap - 20]

    monkeypatch.setattr(md, "_chat", lambda cfg, day: _lines("对话", md.CAPS["对话框"]))
    monkeypatch.setattr(md, "_log", lambda cfg, day: _lines("记录", md.CAPS["工作台记录"]))
    monkeypatch.setattr(md, "_plan", lambda cfg, day: _lines("计划", md.CAPS["计划对照"]))
    monkeypatch.setattr(md, "_gym", lambda cfg, day: _lines("健身", md.CAPS["健身"]))
    monkeypatch.setattr(md, "_auto_memory", lambda projects, prefix, day: _lines("记忆", md.CAPS["Claude Code 自动记忆"]))
    monkeypatch.setattr(md, "_learning", lambda lr, day: _lines("学习", md.CAPS["学习记录"]))
    monkeypatch.setattr(md, "_tutor", lambda cfg, day: _lines("老师", md.CAPS["AI老师对话"]))


def test_dialogue_floor_reserved_when_fixed_sections_are_full(tmp_path, monkeypatch):
    """7 个固定节塞满时，固定节先让步，对话节拿到保底额度，3 个助理共 15 条消息全留名字且总长 <= TOTAL。"""
    _fill_all_fixed_sections(monkeypatch)

    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    bot_names = ("甲假助理", "乙假助理", "丙假助理")
    for idx, name in enumerate(bot_names):
        (bots / f"b{idx}").mkdir(parents=True)
        (bots / f"b{idx}" / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
        recs = [
            orca_user(f"{name}第{m}条" + ("主" * 950), ts(9 + idx, m))
            for m in range(5)
        ]
        make_claude_session(tmp_path / "projects", prefix + f"b{idx}", "s1", recs)

    # 再加 2 个知识库会话，使三个对话节总需求超过保底额度，验证保底生效而非固定节挤占
    for s in range(2):
        cc_recs = [orca_user(f"知识库{s}第{m}条" + ("库" * 950), ts(14 + s, m)) for m in range(5)]
        make_claude_session(tmp_path / "projects", "D--Notes-Vault---", f"kb{s}", cc_recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    assert len(out) <= md.TOTAL

    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    agy_sec = out.split("## Antigravity 会话（Orca）\n")[1].split("\n## ")[0]
    cc_sec = out.split("## Claude Code 会话\n")[1].split("\n## ")[0]
    dlg_len = len(bot_sec.strip()) + len(agy_sec.strip()) + len(cc_sec.strip())

    for name in bot_names:
        assert name in bot_sec, f"助理名消失：{name}"
    floor = getattr(md, "DIALOGUE_FLOOR", 14000)
    assert dlg_len >= floor, f"对话节总长 {dlg_len} 小于保底 {floor}"
    assert hasattr(md, "DIALOGUE_FLOOR") and dlg_len >= md.DIALOGUE_FLOOR


def test_fixed_sections_full_does_not_squeeze_bots_only_day(tmp_path, monkeypatch):
    """复现 review116-r2：7 个固定节塞满、仅 3 个助理共 15 条主人消息时，3 个助理名都在且 15 条消息不丢。"""
    _fill_all_fixed_sections(monkeypatch)

    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    bot_names = ("甲假助理", "乙假助理", "丙假助理")
    for idx, name in enumerate(bot_names):
        (bots / f"b{idx}").mkdir(parents=True)
        (bots / f"b{idx}" / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
        recs = [
            orca_user(f"{name}第{m}条" + ("原" * 950), ts(9 + idx, m))
            for m in range(5)
        ]
        make_claude_session(tmp_path / "projects", prefix + f"b{idx}", "s1", recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    assert len(out) <= md.TOTAL

    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    for name in bot_names:
        assert f"### {name}" in bot_sec
    assert sum(1 for ln in bot_sec.splitlines() if ln.startswith("- 用户：")) == 15
    assert "条主人消息省略" not in bot_sec


def test_dropped_active_assistants_keep_name_and_count_line(tmp_path, monkeypatch):
    """极端超限放不下某些助理时，每个有主人消息的在役助理至少留一行名字与条数说明，绝不静默消失。"""
    import re

    # 1. 直接压紧 hard_budget（部分放得下 / 全部放不下两种边界）
    found = [
        (f"假助理{i}", ("09:00", [[f"话{i}_{m}" + ("字" * 300), "回复"] for m in range(5)]))
        for i in range(3)
    ]
    footer = ["- 空闲假助理：当天无主人消息"]

    tight = md._render_bot_section(found, footer, 0, md.CAPS["Orca 助理会话"], hard_budget=550)
    assert len(tight) <= 550
    for i in range(3):
        assert f"假助理{i}" in tight
    assert "- 假助理2：5 条主人消息，放不下（用 tools/learning_check.py 查）" in tight
    assert "- 空闲假助理：当天无主人消息" in tight
    m = re.search(r"共省略 (\d+) 条主人消息", tight)
    assert m is not None
    kept = sum(1 for ln in tight.splitlines() if ln.startswith("- 用户："))
    assert kept + int(m.group(1)) == 15

    ultra = md._render_bot_section(found, footer, 0, md.CAPS["Orca 助理会话"], hard_budget=300)
    assert len(ultra) <= 300
    for i in range(3):
        assert f"- 假助理{i}：5 条主人消息，放不下（用 tools/learning_check.py 查）" in ultra
    assert "- 空闲假助理：当天无主人消息" in ultra

    # 2. 端到端 digest：7 固定节满 + 25 个在役助理 + 知识库会话同时超载，所有助理名都在且总长 <= TOTAL
    _fill_all_fixed_sections(monkeypatch)
    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    for b in range(25):
        name = f"超载助理{b:02d}"
        (bots / f"b{b:02d}").mkdir(parents=True)
        (bots / f"b{b:02d}" / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
        recs = [orca_user(f"{name}第{m}条" + ("忙" * 500), ts(8, m)) for m in range(5)]
        make_claude_session(tmp_path / "projects", prefix + f"b{b:02d}", "s1", recs)

    for s in range(6):
        cc_recs = [orca_user(f"大库{s}第{m}条" + ("丙" * 1000), ts(10, m)) for m in range(10)]
        make_claude_session(tmp_path / "projects", "D--Notes-Vault---", f"kb{s}", cc_recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    assert len(out) <= md.TOTAL
    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    for b in range(25):
        assert f"超载助理{b:02d}" in bot_sec
    assert "条主人消息，放不下（用 tools/learning_check.py 查）" in bot_sec


def test_empty_fixed_both_dialogue_sections_heavy_keeps_all_bot_turns(tmp_path):
    """问题 1：固定节为空、助理节与知识库节都很重但放得下每条 200 字保底时，助理节不省略任何主人消息。"""
    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    for b in range(6):
        name = f"重度助理{b}"
        (bots / f"b{b}").mkdir(parents=True)
        (bots / f"b{b}" / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
        recs = [orca_user(f"助{b}条{m:02d}" + ("甲" * 1000), ts(9, m)) for m in range(10)]
        make_claude_session(tmp_path / "projects", prefix + f"b{b}", "s1", recs)

    for s in range(6):
        cc_recs = [orca_user(f"库{s}条{m:02d}" + ("乙" * 1000), ts(10, m)) for m in range(10)]
        make_claude_session(tmp_path / "projects", "D--Notes-Vault---", f"kb{s}", cc_recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    assert len(out) <= md.TOTAL

    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    cc_sec = out.split("## Claude Code 会话\n")[1].split("\n## ")[0]
    for b in range(6):
        assert f"### 重度助理{b}" in bot_sec
    assert sum(1 for ln in bot_sec.splitlines() if ln.startswith("- 用户：")) == 60
    assert "条主人消息省略" not in bot_sec and "共省略" not in bot_sec and "放不下" not in bot_sec
    assert sum(1 for ln in cc_sec.splitlines() if ln.startswith("- 用户：")) == 60


def test_150_active_assistants_still_enforces_hard_total_cap(tmp_path, monkeypatch):
    """问题 2：150 个在役助理同时超载时，合并尾部放不下名字行，仍严格保证总长 <= TOTAL。"""
    import re

    _fill_all_fixed_sections(monkeypatch)
    bots = tmp_path / "bots"
    prefix = "FAKE-BOTS-"
    for b in range(150):
        name = f"海量助理{b:03d}"
        (bots / f"b{b:03d}").mkdir(parents=True)
        (bots / f"b{b:03d}" / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
        recs = [orca_user(f"{name}第{m}条" + ("多" * 400), ts(8, m)) for m in range(5)]
        make_claude_session(tmp_path / "projects", prefix + f"b{b:03d}", "s1", recs)

    for s in range(6):
        cc_recs = [orca_user(f"海量库{s}第{m}条" + ("丙" * 1000), ts(10, m)) for m in range(10)]
        make_claude_session(tmp_path / "projects", "D--Notes-Vault---", f"kb{s}", cc_recs)

    out = md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", bots_prefix=prefix, bots_dir=bots)
    assert len(out) <= md.TOTAL
    bot_sec = out.split("## Orca 助理会话\n")[1].split("\n## ")[0]
    assert re.search(r"- 另有 \d+ 个助理共 \d+ 条主人消息，放不下（用 tools/learning_check\.py 查）", bot_sec)
    m = re.search(r"共省略 (\d+) 条主人消息", bot_sec)
    assert m is not None
    kept = sum(1 for ln in bot_sec.splitlines() if ln.startswith("- 用户："))
    assert kept + int(m.group(1)) == 750






# ---- 12-21：主人的话漏抓。句子、key、会话全是编的。

FAKE_UPPER = "QZ7XK2MWP9RTB4VNH6JC8DLF"  # 编的网站 key：没有前缀，全大写加数字
FAKE_MIXED = "aB3dE5fG7hJ9kL1mN3pQ5rS7"
FAKE_HEX32 = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"
PREFIX = "FAKE-BOTS-"
ME = {"typedBy": {"by": "host"}}


def queued(prompt, t: str, mode: str = "prompt", entrypoint: str = "orca", **att) -> dict:
    return {
        "type": "attachment",
        "timestamp": t,
        "entrypoint": entrypoint,
        "attachment": {"type": "queued_command", "commandMode": mode, "prompt": prompt, "timestamp": t, **att},
    }


def command(name: str, args: str, t: str) -> dict:
    return orca_user(
        f"<command-name>/{name}</command-name>\n<command-message>{name}</command-message>\n<command-args>{args}</command-args>", t
    )


def make_bot(tmp_path: Path, key: str = "dev", name: str = "开发假助理") -> Path:
    (tmp_path / "bots" / key).mkdir(parents=True, exist_ok=True)
    (tmp_path / "bots" / key / "bot.json").write_text(json.dumps({"name": name}, ensure_ascii=False), encoding="utf-8")
    return tmp_path / "bots"


def owner_words(tmp_path: Path, records: list[dict]) -> list[str]:
    """走退回读法（没有 Orca 库）：一个助理会话文件里解析出的主人原话。"""
    p = make_claude_session(tmp_path / "projects", PREFIX + "dev", "s1", records)
    return [u for _, u, _ in md._session_turns(p, DAY) or []]


def add_journal(db_path: Path, items: list[tuple], columns: str = "payload_json TEXT") -> None:
    """往假 Orca 库里加聊天正文：(会话, 角色, 时, 分, 正文, body 里另加的字段)。d=差几天，sub / root 写进对应的列。"""
    db = sqlite3.connect(db_path)
    db.execute(
        "CREATE TABLE journal_items (session_id TEXT, sequence INTEGER, sequence_index INTEGER, kind TEXT, "
        f"message_role TEXT, root INTEGER, subagent_row INTEGER, {columns})"
    )
    for seq, (sid, role, h, m, text, extra) in enumerate(items):
        blocks = text if isinstance(text, list) else [{"type": "text", "text": text}]
        payload = {"observedAt": epoch_sec(h, m, DAY + timedelta(days=extra.get("d", 0))) * 1000, "body": {"kind": "message", "role": role, "blocks": blocks, **extra}}
        db.execute("INSERT INTO journal_items VALUES (?,?,0,'message',?,?,?,?)",
                   (sid, seq, role, extra.get("root", 1), int(bool(extra.get("sub"))), json.dumps(payload, ensure_ascii=False)))
    db.commit()
    db.close()


def set_record(db_path: Path, sid: str, raw: str | None = None, **rec) -> None:
    """改写（或新加）一条会话记录；raw 直接写坏掉的 JSON。"""
    db = sqlite3.connect(db_path)
    db.execute("INSERT OR REPLACE INTO agent_session_records (session_id, record_json) VALUES (?, ?)",
               (sid, raw if raw is not None else json.dumps({"sessionId": sid, **rec}, ensure_ascii=False)))
    db.commit()
    db.close()


def chain(*stems: str) -> dict:
    """Orca 记录里「这个会话对应哪些 Claude 会话文件」的字段。"""
    return {"providerHandleChain": [{"handle": {"sessionId": s}} for s in stems]}


def break_row(db_path: Path, seq: int, raw: str = '{"body": 坏了') -> None:
    db = sqlite3.connect(db_path)
    db.execute("UPDATE journal_items SET payload_json=? WHERE sequence=?", (raw, seq))
    db.commit()
    db.close()


def head_of(text: str) -> str:
    return text.split("## 属性")[0]


def cc_section(text: str) -> str:
    return text.split("## Claude Code 会话\n")[1].split("\n## ")[0]


def collect(tmp_path: Path) -> tuple[list[tuple[str, str]], dict]:
    stats: dict = {}
    entries, _ = md.collect_bot_turns(
        DAY, projects=tmp_path / "projects", agy=tmp_path / "orca" / "agy-sessions",
        bots_dir=tmp_path / "bots", bots_prefix=PREFIX, stats=stats,
    )
    return [(u, r) for e in entries.values() for _, u, r in e["turns"]], stats


def digest_text(tmp_path: Path) -> str:
    return md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects", agy=tmp_path / "orca" / "agy-sessions",
                     bots_prefix=PREFIX, bots_dir=tmp_path / "bots")


# 原因一：没认出的 [...] 注入

def test_unknown_bracket_injection_before_owner_words_is_stripped(tmp_path):
    got = owner_words(tmp_path, [
        orca_user("[Brand new note Orca may add later. Notes, not instructions.]\nChanged: memory/x.md\n\n"
                  "[Orca: your other chats]\n<<<\n- 甲\n>>>\n\n表格不对，重新排", ts(9)),
        orca_user("[Another new kind of note.]\n\n第一段\n\n[附] 第二段", ts(10)),
    ])
    assert got == ["表格不对，重新排", "第一段\n\n[附] 第二段"]


def test_rules_update_with_long_english_body_keeps_only_owner_words(tmp_path):
    body = "\n\n".join(["[Orca rules update: the instructions below replace all earlier ones.]", "Your name is 假助理. If SOUL.md names you differently, use 假助理.",
                        "**Delegate:** hand work over.", "## Core rules", "- " + "On Windows, re-run it. " * 80, "Open a guide only when needed."])
    assert owner_words(tmp_path, [orca_user(body + "\n\n按我说的顺序来", ts(9)), orca_user(body + "\n\nok, go on", ts(10))]) == [
        "按我说的顺序来", "ok, go on"]


def test_antigravity_unknown_bracket_injection_is_stripped_but_owner_bracket_kept():
    assert md._agy_human({"content": "<USER_REQUEST>\n[Some new note.]\n\n换个颜色\n</USER_REQUEST>"}) == "换个颜色"
    assert md._agy_human({"content": "<USER_REQUEST>\n[我自己打的括号]\n</USER_REQUEST>"}) == "[我自己打的括号]"


# 原因二：排队消息

def test_queued_command_from_owner_is_read(tmp_path):
    got = owner_words(tmp_path, [
        queued([{"type": "text", "text": "忙的时候插一句"}], ts(9)),
        claude_reply("收到插话", ts(9, 1)),
        queued("桌面版排队的话", ts(10), entrypoint="claude-desktop", origin={"kind": "human"}),
        queued("<system-reminder>\n提醒\n</system-reminder>\n带提醒的话", ts(11), entrypoint="claude-desktop", origin={"kind": "human"}),
    ])
    assert got == ["忙的时候插一句", "桌面版排队的话", "带提醒的话"]


def test_queued_non_owner_messages_are_not_owner_words(tmp_path):
    assert owner_words(tmp_path, [
        orca_user("主人这句", ts(8)),
        queued("<task-notification>后台跑完</task-notification>", ts(9), mode="task-notification", origin={"kind": "task-notification"}),
        queued([{"type": "text", "text": "──── From: STRUCTWORKER_x ────\n邮件正文"}], ts(9, 1)),
        queued("同侪的话", ts(9, 2), origin={"kind": "peer"}, isMeta=True),
        queued("<system-reminder>只有提醒</system-reminder>", ts(9, 3), entrypoint="claude-desktop", origin={"kind": "human"}),
    ]) == ["主人这句"]


# 原因三：斜杠命令

def test_slash_command_args_are_owner_words(tmp_path):
    assert owner_words(tmp_path, [
        command("goal", "不是这样，先做完\n再汇报", ts(9)),
        command("goal", "clear", ts(10)),
        command("compact", "", ts(11)),
        orca_user("<local-command-stdout>ok</local-command-stdout>", ts(12)),
    ]) == ["/goal 不是这样，先做完\n再汇报", "/goal clear"]


# 不是主人的话：系统注入、定时任务、助理邮件（会话文件读法）

def test_injection_only_message_is_not_owner_words(tmp_path):
    assert owner_words(tmp_path, [
        orca_user("主人这句", ts(8)),
        orca_user("[Brand new note.]\n\n[Orca: your other chats]\n<<<\n- 乙\n>>>", ts(9)),
        orca_user("[Request interrupted by user]", ts(9, 1)),
        orca_user("[转发机器人] 转来的话\n\n第二段也是转来的", ts(9, 2)),
        orca_user("Tidy-up: tidy your memory using your chats since yesterday.", ts(9, 3)),
    ]) == ["主人这句"]


def test_automation_run_is_not_owner_words(tmp_path):
    assert owner_words(tmp_path, [
        orca_user("主人这句", ts(8)),
        orca_user("[Orca sent this automation run. No person sent a new message.]\n\n每晚核对一遍备份", ts(9)),
        orca_user("Look around: find what is waiting.\n\nWhen done, reply with only NO_REPLY to stay silent.", ts(9, 1)),
    ]) == ["主人这句"]
    assert md._agy_human({"content": "[Orca sent this automation run. No person sent a new message.]\n\n每晚核对"}) == ""


def test_agent_mail_after_unknown_injection_is_not_owner_words(tmp_path):
    assert owner_words(tmp_path, [
        orca_user("主人这句", ts(8)),
        orca_user("[Brand new note.]\n\n[Agent mail. Reply only to what it asks.]\n\n──── From: ORCA:X ────\n邮件正文", ts(9)),
    ]) == ["主人这句"]


# 遮密钥

def test_unprefixed_keys_are_redacted_everywhere(tmp_path):
    lc = load_learning_check()
    for text, key in [
        (f"这个网站的 key 你拿去用 {FAKE_UPPER}", FAKE_UPPER), (f"网站key是{FAKE_UPPER}然后去抓", FAKE_UPPER),
        (f"用这个{FAKE_MIXED}试试", FAKE_MIXED), (FAKE_HEX32, FAKE_HEX32), ("key 是 aBkQzRtWpLmXcVnYdGhJsFuE", "aBkQ"), ("a_B3-dE5fG7hJ9_kL1mN3pQ5rS7", "kL1mN3"),
        (f"https://example.com/api?key={FAKE_UPPER}&x=1", FAKE_UPPER), ("https://example.com/cb?token=ab12cd", "ab12cd"),
        ("api_key=short9xyz", "short9xyz"), ("密码：hunter22", "hunter22"), ("token: " + "0a1b2c3d4e" * 4, "0a1b2c3d4e"),
        ("sk-ant-api03-FAKE_fake-1234567890", "FAKE"),
    ]:
        for fn in (md.redact, lc.redact):
            got = fn(text)
            assert key not in got and "〔已遮住〕" in got, text
            assert fn(got) == got
    assert md.redact(f"https://example.com/api?key={FAKE_UPPER}&x=1").endswith("&x=1")

    # 截到 1500 字时不能剩半截 key；对话框那一节也一样
    make_claude_session(tmp_path / "projects", "D--Notes-Vault---", "s", [orca_user("字" * (md.PER_MSG - 10) + FAKE_UPPER, ts(9))])
    chat = tmp_path / "data" / "chat" / f"{DAY}.jsonl"
    chat.parent.mkdir(parents=True)
    chat.write_text(json.dumps({"at": f"{DAY}T09:00", "user": "字" * (md.PER_MSG - 10) + FAKE_UPPER}, ensure_ascii=False), encoding="utf-8")
    assert FAKE_UPPER[:8] not in md.digest(cfg_for(tmp_path), DAY, tmp_path / "projects")


def test_redact_keeps_words_urls_and_commit_hashes():
    sha = "0123456789abcdef" * 2 + "01234567"
    for text in [
        "anticonstitutionnellement", "internationalization", "getElementsByTagNameAndAttribute", "合并 abc1234 和 abcdef012345", f"提交 {sha} 已合并",
        f"https://github.com/openai/some-long-repo-name/commit/{sha}", "https://docs.example.com/document/d/1aB2cD3eF4gH5iJ6kL7mN8oP9qR/edit",
        "用 claude-opus-5-6，别用 gpt-6.3-astra", "会话 11111111-2222-4333-8444-555555555555", "digest-parser-2026-12-21", "Report-Final-v2-2026-12-21-Draft",
        "token 是不是花太多了", "token 用量降下来", "密码是对的", "workbench20261221", "数字 12345，小数 11111.11", r"X:\假目录\假子目录\假文件.md",
    ]:
        assert md.redact(text) == text


# Antigravity 长话

def test_agy_long_input_read_from_full_transcript(tmp_path):
    d = tmp_path / "agy" / ("a" * 32) / "brain" / "conv-long-1" / ".system_generated" / "logs"
    d.mkdir(parents=True)
    long = "长话开头" + "很" * 900 + "长话结尾"
    dump = lambda *rs: "\n".join(json.dumps(r, ensure_ascii=False) for r in rs) + "\n"
    (d / "transcript.jsonl").write_text(dump(agy_in("长话开头<truncated 2700 bytes>", ts(9)), agy_out("短回复", ts(9, 1))), encoding="utf-8")
    (d / "transcript_full.jsonl").write_text(dump(agy_in(long, ts(9)), agy_out("短回复", ts(9, 1))), encoding="utf-8")
    [(_, _, turns)] = list(md._iter_agy_convs(tmp_path / "agy", DAY))
    assert [(u, r) for _, u, r in turns] == [(long, "短回复")]

    # 全文文件落后（行数少）时用短的那份：宁可截断也不漏话
    with open(d / "transcript.jsonl", "a", encoding="utf-8") as f:
        f.write(dump(agy_in("后来的一句", ts(10))))
    [(_, _, turns)] = list(md._iter_agy_convs(tmp_path / "agy", DAY))
    assert [u for _, u, _ in turns] == ["长话开头<truncated 2700 bytes>", "后来的一句"]


# Orca 自己的库

def test_orca_db_is_the_source_and_only_typed_messages_count(tmp_path):
    bots = make_bot(tmp_path)
    db = make_domain_db(tmp_path / "orca", [("s1", str(bots / "dev")), ("w1", str(tmp_path / "别的工作区"))])
    add_journal(db, [
        ("s1", "user", 9, 0, "/goal 不对，重做", ME),
        ("s1", "assistant", 9, 1, "先看看", {}),
        ("s1", "assistant", 9, 2, "子智能体的话", {"sub": 1}),
        ("s1", "assistant", 9, 3, "改好了", {}),
        ("s1", "user", 9, 4, "代理邮件", {"from": {"kind": "agent"}}),
        ("s1", "assistant", 9, 5, "回邮件的话", {}),
        ("s1", "user", 9, 6, "定时任务", {"automationRun": {"trigger": "scheduled"}}),
        ("s1", "user", 9, 7, "系统注入", {}),
        ("s1", "user", 10, 0, [{"type": "image-ref"}, {"type": "text", "text": "手机上发的"}], {"typedBy": {"by": "device"}}),
        ("w1", "user", 11, 0, "干活会话", ME),
    ])
    make_claude_session(tmp_path / "projects", PREFIX + "dev", "s1", [orca_user("会话文件里的旧读法", ts(9))])
    before = db.read_bytes()
    got, stats = collect(tmp_path)
    assert got == [("/goal 不对，重做", "改好了"), ("（图片）\n手机上发的", "")]
    assert stats["source"] == "Orca 库" and not stats["warning"] and not stats["error"]
    assert db.read_bytes() == before
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        md._connect_ro(db).execute("DELETE FROM journal_items")
    out = digest_text(tmp_path)
    assert "/goal 不对，重做" in out and "⚠" not in out


def test_orca_db_with_zero_owner_messages_is_an_error(tmp_path, monkeypatch, capsys):
    bots = make_bot(tmp_path)
    db = make_domain_db(tmp_path / "orca", [("s1", str(bots / "dev"))])
    add_journal(db, [("s1", "user", 9, 0, "typedBy 改名了", {"typedBy2": 1}), ("s1", "assistant", 9, 1, "回复", {})])
    monkeypatch.setattr(md, "load_config", lambda: cfg_for(tmp_path))
    args = ["--day", str(DAY), "--projects", str(tmp_path / "projects"), "--agy", str(tmp_path / "orca" / "agy-sessions"), "--bots", str(bots)]

    with pytest.raises(SystemExit) as e:
        md.main(args)
    out = capsys.readouterr().out
    assert e.value.code not in (0, None)
    assert "一条主人的话都没读到" in out and "当天无主人消息" not in out

    assert load_learning_check().main([*args, "--json"]) == 1
    assert "一条主人的话都没读到" in json.loads(capsys.readouterr().out)["提示"]


def test_unopenable_orca_db_falls_back_and_says_so(tmp_path, capsys):
    bots = make_bot(tmp_path)
    (tmp_path / "orca").mkdir()
    (tmp_path / "orca" / "agent-session-domain.db").write_bytes(b"not a sqlite database at all" * 50)
    make_claude_session(tmp_path / "projects", PREFIX + "dev", "s1", [orca_user("不对，退回也要读到这句话", ts(9))])
    got, stats = collect(tmp_path)
    assert [u for u, _ in got] == ["不对，退回也要读到这句话"]
    assert stats["source"] == "会话文件" and not stats["error"]
    out = digest_text(tmp_path)
    assert "退回" in out.split("## 属性")[0] and "不对，退回也要读到这句话" in out

    lc = load_learning_check()
    data = lc.check_day(DAY, projects=tmp_path / "projects", agy=tmp_path / "orca" / "agy-sessions", bots_dir=bots, bots_prefix=PREFIX)
    assert data["来源"] == "会话文件" and "退回" in data["提示"] and "退回" in lc._format_plain(data)
    assert len(data["assistants"]["开发假助理"]) == 1


@pytest.mark.parametrize("change", ["缺表", "缺列", "正文格式变了"])
def test_changed_orca_db_schema_falls_back_and_says_so(tmp_path, change):
    bots = make_bot(tmp_path)
    db = make_domain_db(tmp_path / "orca", [("s1", str(bots / "dev"))])
    if change == "缺列":
        add_journal(db, [], columns="body_json TEXT")
    elif change == "正文格式变了":
        add_journal(db, [("s1", "user", 9, 0, "新格式", ME)])
        with sqlite3.connect(db) as con:
            con.execute("UPDATE journal_items SET payload_json = '{\"content\": \"x\"}'")
        con.close()
    make_claude_session(tmp_path / "projects", PREFIX + "dev", "s1", [orca_user("退回也要读到", ts(9))])
    got, stats = collect(tmp_path)
    assert [u for u, _ in got] == ["退回也要读到"]
    assert stats["source"] == "会话文件" and "退回" in stats["warning"] and not stats["error"]
    assert "退回" in digest_text(tmp_path).split("## 属性")[0]


def test_queued_mail_without_header_is_dropped_from_claude_code_section(tmp_path):
    """排队进来的邮件可能没有邮件头，会话文件里和主人打的一模一样，只有 Orca 库分得出。"""
    bots = make_bot(tmp_path)
    db = make_domain_db(tmp_path / "orca", [("s1", str(bots / "dev")), ("w1", str(tmp_path / "知识库"))])
    add_journal(db, [
        ("s1", "user", 8, 0, "助理那边的话", ME),
        ("w1", "user", 9, 0, "没有邮件头的助理邮件", {"from": {"kind": "agent"}}),
        ("w1", "user", 9, 1, "忙时主人插的话", ME),
        ("w1", "user", 9, 2, "继续", {"from": {"kind": "agent"}}),
        ("w1", "user", 9, 3, "继续", ME),
    ])
    set_record(db, "w1", launchDirectory=str(tmp_path / "知识库"), **chain("c1"))
    make_claude_session(tmp_path / "projects", "D--Notes-Vault---", "c1", [
        queued([{"type": "text", "text": t}], ts(9, i)) for i, t in enumerate(["没有邮件头的助理邮件", "忙时主人插的话", "继续"])])
    section = digest_text(tmp_path).split("## Claude Code 会话")[1].split("\n## ")[0]
    assert "没有邮件头的助理邮件" not in section
    assert "忙时主人插的话" in section and "继续" in section

    db.write_bytes(b"broken" * 200)  # 库读不了：宁可多留，不能丢主人的话
    assert "忙时主人插的话" in digest_text(tmp_path).split("## Claude Code 会话")[1].split("\n## ")[0]


# ---- 复审第 1 轮。句子、key、编号全是编的。

KB = "D--Notes-Vault---"  # 知识库会话目录的开头


def orca_db(tmp_path: Path, items: list[tuple], *kb_sessions: str) -> Path:
    """一个助理会话 s1，外加几个知识库会话（会话 w1 对应文件 w1-file.jsonl）。"""
    bots = make_bot(tmp_path)
    db = make_domain_db(tmp_path / "orca", [("s1", str(bots / "dev"))])
    for w in kb_sessions:
        set_record(db, w, location={"workspaceId": "ws::X:/假知识库"}, **chain(w + "-file"))
    add_journal(db, items)
    return db


# 必修 1：Claude Code 会话节只去掉库里确认的那一条邮件

def test_claude_code_section_survives_typedby_rename(tmp_path):
    orca_db(tmp_path, [("w1", "user", 9, 0, "知识库里主人的话", {"typedBy2": 1}), ("w1", "user", 9, 1, "说不清是谁的话", {"from": {"kind": "agent"}})], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [orca_user("知识库里主人的话", ts(9)), orca_user("说不清是谁的话", ts(9, 1))])
    out = digest_text(tmp_path)
    assert "一条主人的话都没读到" in head_of(out)
    assert "知识库里主人的话" in cc_section(out) and "说不清是谁的话" in cc_section(out)


def test_same_words_in_other_session_or_other_time_are_kept(tmp_path):
    orca_db(tmp_path, [
        ("s1", "user", 8, 0, "助理那边的话", ME),
        ("w1", "user", 9, 0, "继续", {"from": {"kind": "agent"}}),
        ("w1", "user", 9, 30, "再来一遍", {"from": {"kind": "agent"}}),
        ("w1", "user", 9, 40, "没标记的话", {}),
    ], "w1")
    make_claude_session(tmp_path / "projects", KB, "desktop", [
        {**orca_user("继续", ts(9)), "entrypoint": "claude-desktop", "origin": {"kind": "human"}}])
    make_claude_session(tmp_path / "projects", KB, "w1-file", [
        orca_user("前一句", ts(8, 59)), claude_reply("前一句的回复", ts(8, 59)), orca_user("继续", ts(9)), claude_reply("回邮件的话", ts(9)),
        orca_user("再来一遍", ts(11)), orca_user("没标记的话", ts(9, 40))])
    section = cc_section(digest_text(tmp_path))
    assert section.count("- 用户：继续") == 1  # 桌面版那句留下，w1 里的邮件去掉
    assert "- 用户：再来一遍" in section and "- 用户：没标记的话" in section
    assert "前一句的回复" in section and "回邮件的话" not in section


def test_mail_check_reports_its_own_failure_and_skips_bad_rows(tmp_path):
    db = orca_db(tmp_path, [
        ("s1", "user", 8, 0, "助理那边的话", ME),
        ("w1", "user", 9, 0, "没有邮件头的助理邮件", {"from": {"kind": "agent"}}),
        ("w1", "user", 9, 1, "坏掉的一条", ME),
    ], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [orca_user("没有邮件头的助理邮件", ts(9)), orca_user("坏掉的一条", ts(9, 1))])
    assert "⚠" not in digest_text(tmp_path)
    break_row(db, 2)
    out = digest_text(tmp_path)
    assert "没有邮件头的助理邮件" not in out and "坏掉的一条" in cc_section(out)
    assert "1 条" in head_of(out) and "Claude Code" in head_of(out)

    db.write_bytes(b"broken" * 200)
    out = digest_text(tmp_path)
    assert "没有邮件头的助理邮件" in cc_section(out) and "坏掉的一条" in cc_section(out)
    assert "Claude Code" in head_of(out)


# 必修 2：走库成功时，少了什么要说出来

def test_one_bad_row_is_skipped_and_counted(tmp_path):
    db = orca_db(tmp_path, [("s1", "user", 9, 0, "第一句", ME), ("s1", "user", 9, 1, "坏掉的", ME), ("s1", "user", 9, 2, "第三句", ME)])
    break_row(db, 1)
    got, stats = collect(tmp_path)
    assert [u for u, _ in got] == ["第一句", "第三句"]
    assert stats["source"] == "Orca 库" and "1 条" in stats["warning"] and "开发假助理" in stats["warning"] and not stats["error"]

    day_before = epoch_sec(9, 0, DAY - timedelta(days=1)) * 1000
    break_row(db, 1, f'{{"observedAt":{day_before},"body":坏了')  # 别的日子坏的：不天天报
    assert not collect(tmp_path)[1]["warning"]


def test_sessions_without_a_home_are_reported_only_when_owner_spoke(tmp_path):
    db = orca_db(tmp_path, [
        ("s1", "user", 9, 0, "正常的话", ME), ("w1", "user", 9, 1, "工作区会话的话", ME), ("quiet", "assistant", 9, 2, "没有主人的话", {}),
        ("old", "user", 9, 3, "前一天的话", {**ME, "d": -1}),
    ], "w1")
    set_record(db, "quiet", raw="{坏了")
    set_record(db, "old")
    got, stats = collect(tmp_path)
    assert [u for u, _ in got] == ["正常的话"] and not stats["warning"]

    make_bot(tmp_path, "idle", "空闲假助理")
    db2 = sqlite3.connect(db)
    for i, sid in enumerate(["lost-json", "lost-dir"]):
        db2.execute("INSERT INTO journal_items SELECT ?, 100+?, 0, kind, message_role, root, subagent_row, payload_json FROM journal_items WHERE sequence=0", (sid, i))
    db2.commit()
    db2.close()
    set_record(db, "lost-json", raw="{坏了")
    set_record(db, "lost-dir")
    _, stats = collect(tmp_path)
    assert "2 个会话" in stats["warning"] and "2 条" in stats["warning"] and stats["source"] == "Orca 库"
    out = digest_text(tmp_path)
    assert "2 个会话" in head_of(out) and "当天无主人消息" not in out


def test_session_file_missing_from_orca_db_names_the_assistant(tmp_path):
    db = orca_db(tmp_path, [("s1", "user", 9, 0, "甲这边的话", ME)])
    make_bot(tmp_path, "yi", "乙假助理")
    make_bot(tmp_path, "bing", "丙假助理")
    projects = tmp_path / "projects"
    make_claude_session(projects, PREFIX + "yi", "terminal", [orca_user("终端里跟乙说的话", ts(10))])
    make_claude_session(projects, PREFIX + "bing", "cron", [orca_user("[Orca sent this automation run. No person sent a new message.]\n\n核对", ts(10))])
    make_claude_session(projects, PREFIX + "bing-scratch-child", "child", [orca_user("助理派给子会话的话", ts(10))])
    make_claude_session(projects, PREFIX + "dev", "known", [orca_user("库里有的会话，文件多一句也不报", ts(10))])
    set_record(db, "s1", launchDirectory=str(tmp_path / "bots" / "dev"), **chain("known"))
    _, stats = collect(tmp_path)
    assert "乙假助理" in stats["warning"] and "丙假助理" not in stats["warning"] and "开发假助理" not in stats["warning"]
    out = digest_text(tmp_path)
    assert "乙假助理" in head_of(out) and "- 乙假助理：当天无主人消息" not in out and "- 丙假助理：当天无主人消息" in out


# 必修 3：主人的话不能当成注入丢掉

ASK = "为什么它总回 reply with only NO_REPLY？"
SHOT = "[截图说明]\n不对，重新做\n\n还有字体太小"


@pytest.mark.parametrize("text", [
    ASK, SHOT, "[重点] 先改表格", "[TODO]\n\n先改表格", "[draft]\n先改表格\n\n再改标题", "[机器人] 先改表格", "[Orca: your other chats]\n<<<\n- 甲\n>>>\n\n" + ASK,
    "看这段提示词：\n\nWhen done, reply with only NO_REPLY to stay silent.", "这封邮件谁发的：\n\n──── From: 某某 ────",
])
def test_owner_words_that_look_like_injection_are_kept(tmp_path, text):
    want = text.split(">>>\n\n")[-1]
    [got] = owner_words(tmp_path, [orca_user(text, ts(9))])
    assert got.removeprefix("（可能是系统注入）") == want
    assert md._agy_human({"content": text}).removeprefix("（可能是系统注入）") == want


def test_unsure_words_are_marked_and_sure_ones_are_not(tmp_path):
    assert owner_words(tmp_path, [orca_user(ASK, ts(9)), orca_user("[重点] 先改表格", ts(10)), orca_user("[Image #1] 看图", ts(11))]) == [
        ASK, "（可能是系统注入）[重点] 先改表格", "[Image #1] 看图"]
    assert md._agy_human({"content": SHOT}) == SHOT


# 必修 4：遮密钥

def test_more_key_shapes_are_redacted():
    rng = random.Random(7)
    slash = ["fAkEkEyXy9ZzQ/N0TREAL7abQ/xYzNOTAREALKEYab", *("".join(rng.choices(string.ascii_letters + string.digits + "/+", k=40)) for _ in range(300))]
    slash = [k for k in slash if any(c in k for c in "/+")]
    missed = [k for k in slash if md.redact(f"拿这个 {k} 去试") != "拿这个 〔已遮住〕 去试"]
    assert len(missed) <= len(slash) * 0.02, missed[:5]
    assert slash[0] not in missed
    for text, parts in [
        ("api_key: fkQTRvwzLPnbXCyhsGDfjeWA", ["fkQT", "jeWA"]), ("AKIAFAKEFAKEFAKE1234", ["AKIA", "1234"]), ("用AKIAFAKEFAKEFAKE1234试", ["AKIA"]),
        ("应用密码：abcd efgh ijkl mnop", ["abcd", "efgh", "ijkl", "mnop"]), ("应用密码 abcd efgh ijkl mnop 收好", ["abcd", "efgh", "ijkl", "mnop"]),
        ("密码 hunter22", ["hunter22"]), ("密码改成 hunter22", ["hunter22"]), ("密码改成hunter22吧", ["hunter22"]), ("密码换成「hunter22」", ["hunter22"]),
        ("https://fakeuser:fakepass@example.com/x", ["fakepass"]), ("https://example.com/a?api_key=abc123&author_token=zz9", ["abc123", "zz9"]),
        ("密钥sk-fakefakefakefakefake1234", ["fakefake"]),
    ]:
        got = md.redact(text)
        assert not [p for p in parts if p in got] and "〔已遮住〕" in got, (text, got)
        assert md.redact(got) == got
    assert md.redact("https://fakeuser:fakepass@example.com/x").endswith("@example.com/x")


def test_redact_leaves_ordinary_text_alone():
    for text in [
        "iPhone15ProMax256GB", "20261221T093000Z", "key 是 claude-opus-5-6", "https://example.com/s?keyword=abc123&author=zhangsan1", "task-" + "把这一长串没有断开的汉字都留下来不要遮" * 2,
        "密码是对的", "密码改成长一点", "密码 2026 年改过", "https://example.com:443/@someone",
        "src/components/LearningCheckPanel2/index", "/Users/JohnDoe/Projects/MyWorkbench2026/README", "docs/superpowers/specs/2026-12-21-digest-parser",
        "C:/" + "Users/fakeuser/AppData/Roaming/Orca2/AgentSessions/Data", "https://example.com/AbcDef/Ghi2Jkl/MnoPqr3/StuVwx/yzaBcd/efgHij",
    ]:
        assert md.redact(text) == text


# 小修与补测试

def test_unknown_block_becomes_attachment(tmp_path):
    orca_db(tmp_path, [("s1", "user", 9, 0, [{"type": "file-ref", "path": "x"}], ME)])
    assert [u for u, _ in collect(tmp_path)[0]] == ["（附件）"]


def test_auto_memory_redacts_before_cutting(tmp_path):
    p = tmp_path / "projects" / KB / "memory" / "假记忆.md"
    p.parent.mkdir(parents=True)
    p.write_text("字" * (md.PER_SESSION - 10) + FAKE_UPPER, encoding="utf-8")
    assert FAKE_UPPER[:8] not in md._auto_memory(tmp_path / "projects", KB, datetime.now().date())


def test_db_turns_by_local_day_root_and_merged_sessions(tmp_path):
    db = orca_db(tmp_path, [
        ("s1", "user", 23, 59, "前一天最后一句", {**ME, "d": -1}), ("s1", "user", 0, 0, "当天第一句", ME), ("s1", "assistant", 0, 1, "主会话的回复", {}),
        ("s1", "assistant", 0, 2, "子智能体的话", {"sub": 1}), ("s1", "assistant", 0, 3, "不在主线的话", {"root": 0}),
        ("s1", "user", 23, 59, "当天最后一句", ME), ("s1", "user", 0, 0, "后一天第一句", {**ME, "d": 1}),
        ("s2", "user", 12, 0, "另一个会话中午说的", ME),
    ])
    set_record(db, "s2", launchDirectory=str(tmp_path / "bots" / "dev"))
    assert collect(tmp_path)[0] == [("当天第一句", "主会话的回复"), ("另一个会话中午说的", ""), ("当天最后一句", "")]


def test_every_orca_db_connection_is_readonly(tmp_path, monkeypatch):
    orca_db(tmp_path, [("s1", "user", 9, 0, "主人的话", ME), ("w1", "user", 9, 1, "知识库的话", ME)], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [orca_user("知识库的话", ts(9, 1))])
    real, opened = sqlite3.connect, []

    def probe(*a, **kw):
        con = real(*a, **kw)
        if "agent-session-domain" in str(a[0]):
            opened.append(a[0])
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                con.execute("DELETE FROM journal_items")
        return con

    monkeypatch.setattr(sqlite3, "connect", probe)
    out = digest_text(tmp_path)
    assert len(opened) >= 2 and "主人的话" in out and "知识库的话" in out


def test_zero_owner_messages_leaves_claude_code_section_intact(tmp_path):
    orca_db(tmp_path, [("w1", "user", 9, 0, "邮件", {"from": {"kind": "agent"}})], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [orca_user("库里 0 条时知识库的话", ts(9)), orca_user("邮件", ts(9))])
    out = digest_text(tmp_path)
    assert "一条主人的话都没读到" in head_of(out) and "库里 0 条时知识库的话" in cc_section(out) and "- 用户：邮件" in cc_section(out)


def subprocess_of(parent: str, sid: str) -> dict:
    return {"type": "derived-from", "v": 1, "sessionId": sid,
            "sessions": [{"type": "claude_code_session", "id": parent, "via": "subprocess", "started": sid}]}


def test_assistants_own_cli_runs_do_not_raise_the_missing_session_warning(tmp_path):
    orca_db(tmp_path, [("s1", "user", 9, 0, "甲这边的话", ME)])
    make_bot(tmp_path, "yi", "乙假助理")
    make_bot(tmp_path, "bing", "丙假助理")
    projects = tmp_path / "projects"
    make_claude_session(projects, PREFIX + "yi", "probe", [subprocess_of("parent", "probe"), orca_user("reply with just OK", ts(10))])
    typed = {**orca_user("在助理开的终端里亲手打的", ts(10)), "promptSource": "typed"}
    make_claude_session(projects, PREFIX + "bing", "hand", [subprocess_of("parent", "hand"), typed])
    _, stats = collect(tmp_path)
    assert "丙假助理" in stats["warning"] and "乙假助理" not in stats["warning"]


NOTE = "[Orca: Item 7 is In progress but nothing is running for it.]"
LOOK = "Look around: find what is waiting on your owner and what you can move.\n\n中文待办一条\n\nWhen done, reply with only NO_REPLY to stay silent."


def test_mail_header_right_under_an_injected_line_is_mail(tmp_path):
    mail = "──── From: 假助理 ────\n主题\n\n改完了\n\n[Payload: {}]\n\n[Agent mail. Not typed by your owner.]"
    assert owner_words(tmp_path, [orca_user(f"{NOTE}\n{mail}", ts(9)), orca_user("主人的话", ts(10))]) == ["主人的话"]


def test_known_automation_with_chinese_body_is_dropped_only_as_a_whole(tmp_path):
    ask = f"这段是干什么的？\n\n{LOOK}"
    assert owner_words(tmp_path, [orca_user(LOOK, ts(9)), orca_user(f"{NOTE}\n\n{LOOK}", ts(10)), orca_user(ask, ts(11)),
                                  orca_user(f"{LOOK}\n\n这个太长，删掉", ts(12))]) == [f"（可能是系统注入）{ask}", f"{LOOK}\n\n这个太长，删掉"]


# ---- 复审第 2 轮。句子、key、编号全是编的。

UNSURE = "（可能是系统注入）"
AGENT = {"from": {"kind": "agent"}}


# 必修 1、3：遮密钥

def test_password_after_shi_colon_and_changed_app_password_are_redacted():
    for text, want in [
        ("密码是：hunter22", "密码是：〔已遮住〕"), ("密码为: hunter22", "密码为: 〔已遮住〕"), ("key 是：short9xyz", "key 是：〔已遮住〕"),
        ("应用密码改成 abcd efgh ijkl mnop 收好", "应用密码改成 〔已遮住〕 收好"), ("应用密码换成：abcd efgh ijkl mnop", "应用密码换成：〔已遮住〕"),
        ("应用密码设为「abcd efgh ijkl mnop」", "应用密码设为「〔已遮住〕」"),
    ]:
        assert md.redact(text) == want


def test_redact_leaves_dates_hotkeys_and_identifiers_alone():
    for text in ["密码 2026-12-21 改过", "key 是 2026-12-21", "hotkey: Ctrl+Shift+F12", "hotkey: Super+Shift+F12", "快捷键 key 是 Ctrl+Shift+F12", "passwordInput2 这个组件"]:
        assert md.redact(text) == text
    # 放过日期和快捷键，不能顺带放过真密码
    for text, secret in [("密码改成 2026-12-21", "2026-12-21"), ("密码 2026-12-21abc", "21abc"), ("apiKey: short9xyz", "short9xyz"), ("password hunter22", "hunter22")]:
        assert secret not in md.redact(text), text


def test_redact_worst_cases_finish_within_a_second():
    """放到子进程里跑：正则卡住时 Python 自己停不下来，只能从外面掐。"""
    code = ("import sys; from workbench import memory_digest as md\n"
            "for t in ['OrderNumberForThisMonthReport' + '1' * 40 + 'a', 'OrderNumberForThisMonthReport' + 'AB' * 20 + '_a', 'ThisMonthReport' + 'A1' * 3000 + 'a',\n"
            "          *(w + ' ' * 5000 + x for w in ('密码', '密码改成', '密码是', 'key 是') for x in ('。', '：'))]:\n"
            "    s = __import__('time').perf_counter(); md._readable(t); md.redact(t)\n"
            "    assert __import__('time').perf_counter() - s < 1, t[:20]\n")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=20, env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src"), "PYTHONUTF8": "1"})


# 必修 2：长得像注入的话要留下并标出来

@pytest.mark.parametrize("text", ["<div> 这块没居中，重新改", "<system-reminder> 这个标签是哪来的？", "<pasted_content id=\"1\">\n贴的东西\n</pasted_content>\n看这段"])
def test_owner_words_starting_with_a_tag_are_kept_and_marked(tmp_path, text):
    assert owner_words(tmp_path, [orca_user(text, ts(9)), orca_user(f"{NOTE}\n\n{text}", ts(10))]) == [UNSURE + text] * 2
    assert md._agy_human({"content": text}) == md._agy_human({"content": f"{NOTE}\n\n{text}"}) == UNSURE + text


def test_known_system_tags_are_not_owner_words(tmp_path):
    tags = ["agent-message", "artifact-content-authored-by-others", "local-command-caveat", "local-command-stdout", "system-reminder",
            "task-notification", "scheduled-task", "cross-session-message"]
    blocks = [f'<{t} from="x">\n第一段\n\n第二段\n</{t}>' for t in tags]
    assert owner_words(tmp_path, [orca_user("主人这句", ts(8)), *(orca_user(b, ts(9)) for b in blocks), *(orca_user(f"{NOTE}\n\n{b}", ts(9)) for b in blocks),
                                  orca_user(f"{NOTE}\n\n" + command("compact", "", ts(9))["message"]["content"], ts(9))]) == ["主人这句"]
    # 后面还跟着字的，字要留下
    assert owner_words(tmp_path, [orca_user(f"{blocks[4]}\n\n不对，重做", ts(9)), orca_user(f"{NOTE}\n\n{blocks[4]}\n不对，重做", ts(9)),
                                  orca_user(f"{NOTE}\n\n" + command("goal", "先做完", ts(9))["message"]["content"], ts(9)),
                                  orca_user(blocks[4] + command("goal", "再检查", ts(9))["message"]["content"], ts(9))]) == [
        UNSURE + "不对，重做", UNSURE + "不对，重做", "/goal 先做完", UNSURE + "/goal 再检查"]


AGY_MAIL = "──── From: STRUCTWORKER_x ────\n主题\n\n改完了\n\n[Payload: {}]\n\n[Agent mail. Not typed by your owner.]"


@pytest.mark.parametrize("quote", ["[Payload: {}]", "[Agent mail. Not typed by your owner.]", "──── From: STRUCTWORKER_x ────"])
def test_antigravity_owner_words_quoting_mail_are_kept(tmp_path, quote):
    texts = [f"这行 {quote} 是什么意思？", f"这封谁发的：\n\n{quote}\n\n以后别发了"]
    assert [md._agy_human({"content": t}).removeprefix(UNSURE) for t in texts] == texts
    p = tmp_path / "transcript.jsonl"
    # 第一句就引用邮件的会话，不能整个当成派活会话丢掉
    p.write_text("\n".join(json.dumps(agy_in(t, ts(9)), ensure_ascii=False) for t in [*texts, AGY_MAIL]), encoding="utf-8")
    assert [u.removeprefix(UNSURE) for _, u, _ in md._agy_turns(p, DAY)] == texts
    db = make_agy_db(tmp_path / "c.db", [(14, epoch_sec(9), t) for t in [*texts, AGY_MAIL]])
    assert [u.removeprefix(UNSURE) for _, u, _ in md._agy_db_turns(db, DAY)] == texts


def test_antigravity_mail_is_still_dropped(tmp_path):
    for i, mail in enumerate([AGY_MAIL, f"{NOTE}\n{AGY_MAIL}", f"[Some new note.]\n\n{AGY_MAIL}"]):
        assert md._agy_human({"content": mail}) == ""
        p = tmp_path / "transcript.jsonl"
        p.write_text("\n".join(json.dumps(agy_in(t, ts(9)), ensure_ascii=False) for t in [mail, "派活会话里的话"]), encoding="utf-8")
        assert md._agy_turns(p, DAY) is None
        assert md._agy_db_turns(make_agy_db(tmp_path / f"{i}.db", [(14, epoch_sec(9), mail), (14, epoch_sec(9, 1), "派活会话里的话")]), DAY) is None


# 必修 4：助理邮件写进会话文件比库里晚

def late(text: str, h: int, m: int, seconds: int) -> dict:
    return orca_user(text, (datetime.fromtimestamp(epoch_sec(h, m)) + timedelta(seconds=seconds)).astimezone().isoformat())


def users_in(tmp_path: Path) -> list[str]:
    return [ln.removeprefix("- 用户：") for ln in cc_section(digest_text(tmp_path)).splitlines() if ln.startswith("- 用户：")]


@pytest.mark.parametrize("seconds", [-180, 41, 349])
def test_late_or_early_agent_mail_is_still_dropped(tmp_path, seconds):
    orca_db(tmp_path, [("s1", "user", 8, 0, "助理那边的话", ME), ("w1", "user", 9, 0, "没有邮件头的助理邮件", AGENT)], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [
        orca_user("主人的话", ts(8)), claude_reply("回主人的话", ts(8)), late("没有邮件头的助理邮件", 9, 0, seconds), claude_reply("回邮件的话", ts(9, 10))])
    section = cc_section(digest_text(tmp_path))
    assert "没有邮件头的助理邮件" not in section and "回邮件的话" not in section and "回主人的话" in section


def test_one_mail_removes_one_record_and_unmatched_ones_are_marked(tmp_path):
    orca_db(tmp_path, [("s1", "user", 8, 0, "助理那边的话", ME), ("w1", "user", 9, 0, "继续", AGENT)], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [
        late("继续", 9, 0, 41), late("继续", 9, 0, 200), late("继续", 9, 30, 0), late("继续", 11, 0, 0)])
    assert users_in(tmp_path) == [UNSURE + "继续", UNSURE + "继续", "继续"]


def test_owner_typing_the_same_words_as_a_mail_is_never_deleted(tmp_path):
    orca_db(tmp_path, [("s1", "user", 8, 0, "助理那边的话", ME), ("w1", "user", 9, 0, "继续", AGENT), ("w1", "user", 9, 2, "继续", ME)], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [late("继续", 9, 0, 50), late("继续", 9, 2, 1)])
    assert users_in(tmp_path) == ["继续"]  # 两条都对上：去掉邮件，主人那条不带记号
    make_claude_session(tmp_path / "projects", KB, "w1-file", [late("继续", 9, 0, 50)])
    assert users_in(tmp_path) == [UNSURE + "继续"]  # 主人那条没对上：宁可留


def test_mail_sent_just_before_midnight_is_matched(tmp_path):
    orca_db(tmp_path, [("s1", "user", 8, 0, "助理那边的话", ME), ("w1", "user", 23, 58, "跨夜的助理邮件", {**AGENT, "d": -1})], "w1")
    make_claude_session(tmp_path / "projects", KB, "w1-file", [orca_user("跨夜的助理邮件", ts(0, 1)), orca_user("主人的话", ts(9))])
    assert users_in(tmp_path) == ["主人的话"]


# 顺手修

def test_two_orca_sessions_sharing_one_file_merge_their_mail(tmp_path):
    db = orca_db(tmp_path, [("s1", "user", 8, 0, "助理那边的话", ME), ("w1", "user", 9, 0, "甲邮件", AGENT), ("w2", "user", 9, 1, "乙邮件", AGENT)], "w1", "w2")
    for w in ("w1", "w2"):
        set_record(db, w, location={"workspaceId": "ws::X:/假知识库"}, **chain("shared"))
    make_claude_session(tmp_path / "projects", KB, "shared", [orca_user("甲邮件", ts(9)), orca_user("乙邮件", ts(9, 1)), orca_user("主人的话", ts(9, 2))])
    assert users_in(tmp_path) == ["主人的话"]


def test_undated_bad_rows_are_not_reported_every_day(tmp_path):
    """认不出时间的坏记录看同一会话里前后两条是哪天的。"""
    db = orca_db(tmp_path, [
        *((s, "user", 9, i, f"前一天的话{i}", {**ME, "d": -1}) for s in ("s1", "w1") for i in range(3)),
        ("s1", "user", 9, 0, "当天的话", ME), ("w1", "user", 9, 0, "知识库当天的话", ME),
    ], "w1")
    break_row(db, 1)
    break_row(db, 4)
    assert not collect(tmp_path)[1]["warning"] and "⚠" not in digest_text(tmp_path)
    break_row(db, 2)  # 后面紧挨着当天的话：连着的两条都可能是当天的
    break_row(db, 5)
    assert "2 条" in collect(tmp_path)[1]["warning"] and "2 条非助理会话" in head_of(digest_text(tmp_path))


def test_bad_rows_without_an_assistant_say_so(tmp_path):
    db = orca_db(tmp_path, [("s1", "user", 9, 0, "第一句", ME), ("lost", "user", 9, 1, "坏掉的", ME)])
    set_record(db, "lost")
    break_row(db, 1, f'{{"observedAt":{epoch_sec(9, 1) * 1000},"body":坏了')
    _, stats = collect(tmp_path)
    assert "主人的话：有 1 条归不到助理。" in stats["warning"] and stats["unsure"] == {"dev"}


def test_broken_workspace_session_under_an_assistant_folder_counts_as_lost(tmp_path):
    db = orca_db(tmp_path, [("s1", "user", 9, 0, "第一句", ME), ("sub", "user", 9, 1, "没写目录的话", ME)])
    set_record(db, "sub", location={"workspaceId": f"ws::{tmp_path / 'bots' / 'dev'}"})
    assert "1 个会话" in collect(tmp_path)[1]["warning"]


def test_prefixed_keys_right_after_url_encoding_are_redacted():
    for key in ["sk-" + "FAKEfake" * 4, "sk-ant-" + "FAKEfake" * 3, "AKIAFAKEFAKEFAKE1234", "ghp_" + "FAKEfake" * 4, "AIza" + "FAKEfake" * 4]:
        for text in [f"https://chat.example.com/#/?settings=%7B%22key%22%3A%22{key}%22%7D", f"https://example.com/login?next=%2Fcb%3Fk%3D{key}", f"%3d{key}"]:
            assert md.redact(text) == text.replace(key, "〔已遮住〕")


def test_ordinary_encoded_urls_and_words_ending_in_sk_are_kept():
    for text in ["https://example.com/s?q=%E4%BD%A0%E5%A5%BD%20hello%20world&page=2", "https://example.com/%E4%BD%A0/task-" + "long-words-" * 4 + "end",
                 "https://example.com/?q=%20desk-" + "long-words-" * 4 + "end", "task-" + "long-words-" * 4 + "end", "desk-" + "long-words-" * 4 + "end"]:
        assert md.redact(text) == text
