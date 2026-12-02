"""法语纠错复习：从纠错本挑出今天该复习的（1、3、7 天前那几天），都没有就给最近一天的。内容都是编的。"""
from contextlib import closing
from datetime import date

from workbench import french
from workbench.config import Config

NOTE = """---
tags:
  - 法语
---
# 法语纠错本

## 2026-11-18
- **a7** → **b7**：r7

## 2026-11-20
- **x** → **y**

## 2026-11-22
- **a3** → **b3**

## 2026-11-24
- **a1** → **b1**：r1
- 不是纠错的行
- **au-dessus**（想说「在下面」） → **en dessous**：r2
- **tu as besoin de…**（叫别人做事） → **il faut que tu…** / **tu dois…**：r3
"""


def cfg(tmp_path, text=NOTE):
    p = tmp_path / "07-个人档案" / "法语" / "法语纠错本.md"
    p.parent.mkdir(parents=True)
    p.write_text(text, encoding="utf-8")
    c = Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    c.vault_dir = tmp_path
    return c


def test_no_vault_or_no_file_gives_empty(tmp_path):
    c = Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    assert french._read(c) == {}
    c.vault_dir = tmp_path
    assert french._read(c) == {}


# ---- 11-26：按规则统计、每日错误率 ----
import json


def words(c, rows):
    (c.db_path.parent / "french-words.jsonl").write_text("".join(
        r if isinstance(r, str) else json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def rules_table(c, text):
    p = c.vault_dir / "07-个人档案" / "法语" / "法语规则表.md"
    p.write_text(text, encoding="utf-8")


def test_tags_are_read_and_stripped(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b**：r #règle/genre\n- **c** → **d**\n- **e** → **f** #règle/cet\n")
    items = french._read(c)["2026-11-24"]
    assert [(x["regle"], x["why"]) for x in items] == [("genre", "r"), (None, ""), ("cet", "")]


def test_items_under_time_heading_are_msg(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b**\n### 14:20\n- **c** → **d** #règle/genre\n")
    assert [x["msg"] for x in french._read(c)["2026-11-24"]] == [False, True]


DAILY = """## 2026-11-24
- **x** → **y** #règle/genre

## 2026-11-25
- **a** → **b** #règle/genre
- **c** → **d** #règle/cet
- **heures** → **erreurs** #règle/prononciation
"""


def test_daily_rate(tmp_path):
    c = cfg(tmp_path, DAILY)
    words(c, [{"date": "2026-11-23", "words": 50}, {"date": "2026-11-25", "words": 60}, {"date": "2026-11-25", "words": 40}])
    assert french.daily(c, date(2026, 11, 25), days=3) == [
        {"date": "2026-11-23", "fautes": 0, "mots": 50, "taux": 0.0},
        {"date": "2026-11-24", "fautes": 1, "mots": None, "taux": None},
        {"date": "2026-11-25", "fautes": 2, "mots": 100, "taux": 2.0}]


def test_bad_jsonl_line_is_skipped(tmp_path):
    c = cfg(tmp_path, DAILY)
    words(c, [{"date": "2026-11-25", "words": 60}, '{"date": "2026-11-25", "wor\n', {"date": "2026-11-25", "words": 40}])
    assert french.daily(c, date(2026, 11, 25), days=1)[0]["mots"] == 100


def test_stats_counts_weeks_and_rates(tmp_path):
    lines = {"2026-10-20": 1, "2026-11-02": 3, "2026-11-16": 1, "2026-11-25": 2}
    text = "".join(f"## {d}\n" + "".join(f"- **{d}-{i}** → **ok** #règle/genre\n" for i in range(n)) for d, n in lines.items())
    c = cfg(tmp_path, text + "- **heures** → **erreurs** #règle/prononciation\n")
    rules_table(c, "- #règle/genre：le genre des noms ｜ 名词阴阳性 ｜ noun gender\n")
    words(c, [{"date": "2026-11-25", "words": 150}, {"date": "2026-11-16", "words": 100}])
    s = french.stats(c, date(2026, 11, 28))
    g = next(r for r in s["rules"] if r["regle"] == "genre")
    assert (g["fr"], g["zh"], g["en"]) == ("le genre des noms", "名词阴阳性", "noun gender")
    assert g["total"] == 7 and g["weeks"] == [3, 0, 1, 2] and g["last"] == "2026-11-25"
    assert [x["faux"] for x in g["examples"]] == ["2026-11-25-1", "2026-11-25-0", "2026-11-16-0"]
    assert s["prononciation"] == 1
    assert s["rate7"] == 1.3          # 11-22..11-28：2 个错 / 150 词（发音那条不算）
    assert s["rate7_prev"] == 1.0     # 11-15..11-21：1 / 100
    assert all(r["regle"] != "prononciation" for r in s["rules"])


def test_unknown_rule_name_falls_back_to_slug(tmp_path):
    c = cfg(tmp_path, "## 2026-11-25\n- **a** → **b** #règle/cet\n")
    r = french.stats(c, date(2026, 11, 25))["rules"][0]
    assert (r["regle"], r["fr"], r["zh"], r["en"]) == ("cet", "cet", "cet", "cet")
    assert french.stats(c, date(2026, 11, 25))["rate7"] is None


# ---- 11-26：按规则间隔复习（1 → 3 → 7 → 14 → 30 天） ----
def one(c, today, slug="genre"):
    return next(r for r in french.stats(c, today)["rules"] if r["regle"] == slug)


def test_new_rule_due_day_after_error(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    r = one(c, date(2026, 11, 24))
    assert (r["level"], r["next"]) == (1, "2026-11-25")


def test_ok_moves_up_a_level(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    assert french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 25)) == [{"regle": "genre", "next": "2026-11-28"}]
    assert one(c, date(2026, 11, 25))["level"] == 3
    french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 28))
    assert (one(c, date(2026, 11, 28))["level"], one(c, date(2026, 11, 28))["next"]) == (7, "2026-12-05")


def test_fail_resets_to_one_day(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 25))
    assert french.record(c, [{"regle": "genre", "ok": False}], date(2026, 11, 28)) == [{"regle": "genre", "next": "2026-11-29"}]
    assert one(c, date(2026, 11, 28))["level"] == 1


def test_relapse_after_review_resets_but_same_day_does_not(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n## 2026-11-25\n- **c** → **d** #règle/genre\n")
    french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 25))
    assert one(c, date(2026, 11, 25))["level"] == 3          # 复习当天的错不算重犯
    c2 = cfg(tmp_path / "b", "## 2026-11-24\n- **a** → **b** #règle/genre\n## 2026-11-26\n- **c** → **d** #règle/genre\n")
    french.record(c2, [{"regle": "genre", "ok": True}], date(2026, 11, 25))
    r = one(c2, date(2026, 11, 26))
    assert (r["level"], r["next"]) == (1, "2026-11-27")


def test_extra_ok_changes_nothing_extra_fail_resets(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 25))
    french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 26), extra=True)
    assert (one(c, date(2026, 11, 26))["level"], one(c, date(2026, 11, 26))["next"]) == (3, "2026-11-28")
    french.record(c, [{"regle": "genre", "ok": False}], date(2026, 11, 26), extra=True)
    assert (one(c, date(2026, 11, 26))["level"], one(c, date(2026, 11, 26))["next"]) == (1, "2026-11-27")


def test_unknown_rule_is_rejected(tmp_path):
    import pytest
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    with pytest.raises(ValueError):
        french.record(c, [{"regle": "nope", "ok": True}], date(2026, 11, 25))


def _level(c, slug, idx, last):
    with closing(french._db(c)) as db, db:
        db.execute("INSERT OR REPLACE INTO rules VALUES(?,?,?)", (slug, idx, last))


def test_status(tmp_path):
    from contextlib import closing as _c  # noqa: F401
    text = ("## 2026-10-20\n- **a** → **b** #règle/acq\n- **a** → **b** #règle/sept\n"
            "## 2026-11-05\n- **a** → **b** #règle/baisse\n- **a** → **b** #règle/baisse\n"
            "## 2026-11-20\n- **a** → **b** #règle/baisse\n- **a** → **b** #règle/pareil\n")
    c = cfg(tmp_path, text)
    _level(c, "acq", 4, "2026-11-01")
    _level(c, "sept", 2, "2026-11-01")
    st = {r["regle"]: r["status"] for r in french.stats(c, date(2026, 11, 28))["rules"]}
    assert st == {"acq": "acquise", "sept": "en progrès", "baisse": "en progrès", "pareil": "à travailler"}


def test_due_writes_marker_and_record_removes_it(tmp_path):
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    mark = tmp_path / "french-session"
    assert [r["regle"] for r in french.due(c, date(2026, 11, 25))] == ["genre"]
    assert mark.exists()
    french.record(c, [{"regle": "genre", "ok": True}], date(2026, 11, 25))
    assert not mark.exists()
    assert french.due(c, date(2026, 11, 25)) == []


def test_nothing_due_leaves_no_marker_and_empty_record_clears_it(tmp_path):
    # 终审：用户不加练、或复习一半说停，标记不能留着让钩子 90 分钟不记错
    c = cfg(tmp_path, "## 2026-11-24\n- **a** → **b** #règle/genre\n")
    mark = tmp_path / "french-session"
    assert french.due(c, date(2026, 11, 24)) == [] and not mark.exists()
    french.due(c, date(2026, 11, 25))
    assert mark.exists()
    assert french.record(c, [], date(2026, 11, 25)) == [] and not mark.exists()


def test_truncated_utf8_does_not_break_reading(tmp_path):
    # 终审：写到一半断电，文件末尾半个汉字/重音字母，不能让整个接口 500
    c = cfg(tmp_path, NOTE2)
    msgs(c, [m("m0", "2026-11-25")])
    p = c.db_path.parent / "french-messages.jsonl"
    p.write_bytes(p.read_bytes() + '{"id": "m9", "original": "é'.encode("utf-8")[:-1])
    note = c.vault_dir / french.NOTE
    note.write_bytes(note.read_bytes() + "- **à**".encode("utf-8")[:-1])
    rules_table(c, "- #règle/genre：genre ｜ 阴阳性 ｜ gender\n")
    t = c.vault_dir / french.RULES
    t.write_bytes(t.read_bytes() + "阴".encode("utf-8")[:-1])
    assert [x["id"] for x in french.messages(c, date(2026, 11, 25))["messages"]] == ["m0"]
    assert french.stats(c, date(2026, 11, 25))["rules"][0]["zh"] == "阴阳性"


def test_due_limit_and_order(tmp_path):
    text = "## 2026-11-24\n" + "".join(f"- **a** → **b** #règle/r{i}\n" * i for i in range(1, 7))
    c = cfg(tmp_path, text)
    assert [r["regle"] for r in french.due(c, date(2026, 11, 25))] == ["r6", "r5", "r4", "r3", "r2"]


# ---- 11-26：按整段话复习 ----
def msgs(c, rows):
    (c.db_path.parent / "french-messages.jsonl").write_text("".join(
        r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def m(id, d, regle="genre"):
    return {"id": id, "date": d, "time": "14:20", "original": "o " + id, "naturel": "n", "tr": {},
            "fautes": [{"faux": "a", "correct": "b", "pourquoi": "p", "regle": regle}]}


NOTE2 = "## 2026-11-24\n### 14:20\n- **a** → **b**：p #règle/genre\n## 2026-11-25\n- **c** → **d** #règle/genre\n"


def test_messages_rounds_and_rule_count(tmp_path):
    c = cfg(tmp_path, NOTE2)
    msgs(c, [m("m1", "2026-11-24"), m("m3", "2026-11-22"), m("m2", "2026-11-23")])
    out = french.messages(c, date(2026, 11, 25))
    assert out["fallback"] is False
    assert [(x["id"], x["ago"]) for x in out["messages"]] == [("m1", 1), ("m2", 2), ("m3", 3)]
    assert out["messages"][0]["fautes"][0]["n"] == 2       # genre 在本子里一共 2 次
    assert out["messages"][0]["original"] == "o m1"


def test_message_seen_hides_until_next_round(tmp_path):
    c = cfg(tmp_path, NOTE2)
    msgs(c, [m("m1", "2026-11-24")])
    french.msg_seen(c, "m1", date(2026, 11, 25))
    assert french.messages(c, date(2026, 11, 26))["messages"] == []
    assert [x["id"] for x in french.messages(c, date(2026, 11, 27))["messages"]] == ["m1"]   # 第 3 天那轮


def test_messages_fallback_today_and_bad_line(tmp_path):
    c = cfg(tmp_path, NOTE2)
    msgs(c, [m("m0", "2026-11-25"), "{bad\n"])
    out = french.messages(c, date(2026, 11, 25))
    assert out["fallback"] is True and [x["id"] for x in out["messages"]] == ["m0"]
    assert french.messages(cfg(tmp_path / "e"), date(2026, 11, 25)) == {"messages": [], "fallback": False}


# ---- 11-26：接口和 MCP ----
def test_french_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    c = cfg(tmp_path, NOTE2)
    msgs(c, [m("m1", "2026-11-24")])
    monkeypatch.setattr(api, "load_config", lambda: c)
    t = TestClient(api.app)
    s = t.get("/api/french/stats").json()
    assert {"stats", "daily", "due"} <= s.keys() and len(s["daily"]) == 30 and s["stats"]["rules"][0]["regle"] == "genre"
    assert [x["id"] for x in t.get("/api/french/messages").json()["messages"]] == ["m1"]
    assert t.post("/api/french/msg-seen", json={"id": "m1"}).json() == {"ok": True}


def test_french_mcp_tools(tmp_path, monkeypatch):
    from workbench import mcp_server
    c = cfg(tmp_path, NOTE2)
    monkeypatch.setattr(mcp_server, "load_config", lambda: c)
    d = mcp_server.french_due()
    assert [r["regle"] for r in d["rules"]] == ["genre"] and (tmp_path / "french-session").exists()
    out = mcp_server.french_record([{"regle": "genre", "ok": True}])
    assert out["results"][0]["regle"] == "genre" and "next" in out["results"][0]
    assert mcp_server.french_due()["rules"] == [] and mcp_server.french_due()["top"]["regle"] == "genre"
    assert "error" in mcp_server.french_record([{"regle": "nope", "ok": True}])


def exprs(c, rows):
    import json
    c.db_path.with_name("french-expressions.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def e(id, d, t="08:00"):
    return {"id": id, "date": d, "time": t, "zh": "中 " + id, "fr": "fr " + id, "mots": []}


def test_expressions_due_like_messages(tmp_path):
    c = cfg(tmp_path)
    exprs(c, [e("old", "2026-11-10"), e("b", "2026-11-26"), e("t", "2026-11-27")])
    out = french.expressions(c, date(2026, 11, 27))
    assert out["fallback"] is False and [x["id"] for x in out["expressions"]] == ["b"]  # 今天的还不到第 1 天；两周前的不再给
    french.msg_seen(c, "b", date(2026, 11, 27))
    out = french.expressions(c, date(2026, 11, 27))
    assert out["fallback"] is True and [x["id"] for x in out["expressions"]] == ["t"]  # 没有到期的：先看今天的
    assert [x["id"] for x in french.expressions(c, date(2026, 11, 29))["expressions"]] == ["t", "b"]  # b 第 3 天、t 第 1 天又该复习


def test_seen_ticks_heading_in_note(tmp_path):
    c = cfg(tmp_path, NOTE2)
    msgs(c, [m("m1", "2026-11-24")])
    french.msg_seen(c, "m1", date(2026, 11, 25))
    french.msg_seen(c, "m1", date(2026, 11, 25))  # 同一天点两次只记一次
    french.msg_seen(c, "m1", date(2026, 11, 27))
    note = (tmp_path / french.NOTE).read_text(encoding="utf-8")
    assert "### 14:20 ✓ 11-25 ✓ 11-27\n" in note
    assert french.stats(c, date(2026, 11, 27))["rules"][0]["total"] == 2  # 打了勾照样读得懂
    # 中文说法：打在法语表达本那一段
    p = tmp_path / french.EXPR_NOTE
    p.write_text("# 法语表达本\n\n## 2026-11-26\n### 08:00\n- 中 b\n- **fr b**\n### 09:00\n- 别的\n", encoding="utf-8")
    exprs(c, [e("b", "2026-11-26")])
    french.msg_seen(c, "b", date(2026, 11, 27))
    assert p.read_text(encoding="utf-8").split("\n")[3:6] == ["### 08:00 ✓ 11-27", "- 中 b", "- **fr b**"]
    french.msg_seen(c, "nope", date(2026, 11, 27))  # 找不到那一段：只记数据库，不报错
