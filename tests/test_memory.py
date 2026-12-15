"""记忆文件（07-个人档案/AI记忆/）的读写：当场记住、替换旧条目、改动记录、一步撤销、开场读的上下文。"""
import json
from datetime import date

import pytest

from workbench import memory
from workbench.config import Config

D = date(2026, 11, 24)
RULES = "# 我的规则\n\n## 健身\n- 旧的（2026-11-18，对话）\n\n## 改过的\n"


def cfg_for(tmp_path, mem=True):
    return Config(tmp_path / "日程.json", tmp_path / "m.html", tmp_path / "c",
                  tmp_path / "data" / "w.db", "V", memory_dir=(tmp_path / "AI记忆") if mem else None, map_progress_json=tmp_path / "mp.json")


def write(cfg, name, text, raw=None):
    cfg.memory_dir.mkdir(parents=True, exist_ok=True)
    (cfg.memory_dir / name).write_bytes(raw if raw is not None else text.encode("utf-8"))


def read(cfg, name):
    return (cfg.memory_dir / name).read_text(encoding="utf-8-sig")


def live(cfg, name):
    return read(cfg, name).split("## 改过的")[0]


def test_remember_appends_to_section(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    out = memory.remember(cfg, "规则", "按当天的课和精力判断练不练", section="健身", today=D)
    assert out["new"] == "按当天的课和精力判断练不练" and out["old"] is None and out["section"] == "健身"
    body = live(cfg, "我的规则.md")
    assert "- 按当天的课和精力判断练不练（2026-11-24，对话）" in body
    assert body.index("旧的") < body.index("按当天")  # 加在这一节末尾


def test_replace_moves_old_to_history(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    out = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    assert out["old"] == "旧的"
    assert "旧的" not in live(cfg, "我的规则.md") and "- 新的（2026-11-24，对话）" in live(cfg, "我的规则.md")
    assert read(cfg, "我的规则.md").split("## 改过的")[1] == "\n"  # 不再写回文件末尾，进了归档
    assert "## 我的规则.md（2026-11-24 归档）\n- ~~旧的~~ → 2026-11-24 改成「新的」（原 2026-11-18，对话）\n" in read(cfg, "_历史归档.md")


def test_replace_missing_returns_error(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    assert memory.remember(cfg, "规则", "新的", section="健身", replaces="没有这条", today=D) == {"error": "找不到要替换的那条"}
    assert read(cfg, "我的规则.md") == RULES


def test_soul_is_read_only(tmp_path):
    cfg = cfg_for(tmp_path)
    assert memory.remember(cfg, "SOUL", "说话要凶", today=D) == {"error": "SOUL 只能你自己改"}


def test_unknown_file_is_error(tmp_path):
    assert "error" in memory.remember(cfg_for(tmp_path), "随便", "x", today=D)


def test_rule_needs_section(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    assert "error" in memory.remember(cfg, "规则", "x", today=D)


def test_missing_section_is_created_above_history(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "22:30 上床", section="作息", today=D)
    text = read(cfg, "我的规则.md")
    assert text.index("## 作息") < text.index("- 22:30 上床") < text.index("## 改过的")


def test_no_memory_dir_returns_error(tmp_path):
    assert memory.remember(cfg_for(tmp_path, mem=False), "USER", "x", today=D) == {"error": "还没设置记忆文件夹"}
    assert memory.context(cfg_for(tmp_path, mem=False)) == ""


def test_missing_file_is_created(tmp_path):
    cfg = cfg_for(tmp_path)
    out = memory.remember(cfg, "USER", "在 Caen 读 M2", today=D)
    assert out["section"] == "记下的"
    assert read(cfg, "USER.md") == "# USER\n\n## 记下的\n- 在 Caen 读 M2（2026-11-24，对话）\n"


def test_concurrent_edit_conflict(tmp_path, monkeypatch):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    real = memory._fresh

    def changed(p):  # 读完以后、写之前，用户在 Obsidian 里改了文件
        p.write_text(RULES + "- 用户刚加的\n", encoding="utf-8")
        return real(p)
    monkeypatch.setattr(memory, "_fresh", changed)
    assert memory.remember(cfg, "规则", "新的", section="健身", today=D) == {"error": "记忆文件刚被改过，请再说一次"}
    assert "用户刚加的" in read(cfg, "我的规则.md") and "新的" not in read(cfg, "我的规则.md")


def test_bom_and_crlf_preserved(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", None, raw=b"\xef\xbb\xbf" + RULES.replace("\n", "\r\n").encode("utf-8"))
    memory.remember(cfg, "规则", "新的", section="健身", today=D)
    raw = (cfg.memory_dir / "我的规则.md").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\n" not in raw.replace(b"\r\n", b"")
    assert "- 新的（2026-11-24，对话）" in raw.decode("utf-8-sig")


def test_change_is_logged(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    out = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", source="整理", today=D)
    ch = json.loads(read(cfg, "_状态.json"))["changes"][-1]
    assert ch["id"] == out["id"] and ch["file"] == "我的规则.md" and ch["section"] == "健身"
    assert ch["new"] == "新的" and ch["old"] == "旧的" and ch["source"] == "整理"
    assert ch["seen"] is False and ch["at"]


def test_ids_increase(tmp_path):
    cfg = cfg_for(tmp_path)
    a = memory.remember(cfg, "USER", "一", today=D)["id"]
    assert memory.remember(cfg, "USER", "二", today=D)["id"] == a + 1


def test_over_cap_flag(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "USER.md", "# USER\n\n## 记下的\n" + "- " + "很" * 3990 + "\n")
    out = memory.remember(cfg, "USER", "再加一句", today=D)
    assert out["over_cap"] is True and "再加一句" in read(cfg, "USER.md")
    assert memory.remember(cfg, "MEMORY", "短", today=D)["over_cap"] is False


def test_rejected_text_refused_for_dream_only(tmp_path):
    cfg = cfg_for(tmp_path)
    memory._save_state(cfg, {"changes": [], "rejected": ["你喜欢早起"], "next_id": 1})
    assert memory.remember(cfg, "USER", "你喜欢早起", source="整理", today=D) == {"error": "你否过这条"}
    assert "error" not in memory.remember(cfg, "USER", "你喜欢早起", source="对话", today=D)  # 用户自己说的照记


def test_undo_restores_previous(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    out = memory.undo_remember(cfg)
    assert out["file"] == "我的规则.md" and read(cfg, "我的规则.md") == RULES
    assert json.loads(read(cfg, "_状态.json"))["changes"] == []
    assert memory.undo_remember(cfg) == {"error": "没有可以撤销的记忆改动"}


def test_undo_refuses_after_hand_edit(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "新的", section="健身", today=D)
    (cfg.memory_dir / "我的规则.md").write_text(read(cfg, "我的规则.md") + "- 手改\n", encoding="utf-8")
    assert memory.undo_remember(cfg) == {"error": "记忆文件又被改过，没法撤销了"}


def test_context_skips_history_and_orders_files(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    write(cfg, "USER.md", "# USER\n- 在 Caen\n")
    write(cfg, "SOUL.md", "# SOUL\n- 说话短\n\n## 改过的\n- ~~啰嗦~~\n")
    ctx = memory.context(cfg)
    assert ctx.index("说话短") < ctx.index("在 Caen") < ctx.index("旧的")
    assert "啰嗦" not in ctx and "# SOUL.md" in ctx and "MEMORY.md" not in ctx  # 不存在的文件不出现


def test_context_adds_teaching_section(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "SOUL.md", "# SOUL\n- 说话短\n")
    assert "讲课口径" not in memory.context(cfg)  # 没配知识库就不带
    skill = tmp_path / "vault" / ".claude/skills/teaching/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: teaching\n---\n## 讲法\n- 编号小步\n\n## TP\n- 最小一格\n", encoding="utf-8")
    cfg.vault_dir = tmp_path / "vault"
    ctx = memory.context(cfg)
    assert "# 讲课口径\n- 编号小步" in ctx and "最小一格" not in ctx


def test_size_counts_live_part(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "SOUL.md", "abc\n## 改过的\n" + "x" * 100)
    s = memory.size(cfg)
    assert s["SOUL.md"] == len("abc\n") and s["total"] == s["SOUL.md"]


def test_cli_remember_prints_json(tmp_path, monkeypatch, capsys):
    cfg = cfg_for(tmp_path)
    monkeypatch.setattr(memory, "load_config", lambda: cfg)
    memory.main(["remember", "--file", "USER", "--text", "在 Caen", "--source", "整理"])
    out = json.loads(capsys.readouterr().out)
    assert out["new"] == "在 Caen" and "（" in read(cfg, "USER.md") and "整理" in read(cfg, "USER.md")


@pytest.mark.parametrize("bad", ["", "   ", "a\nb"])
def test_bad_text_rejected(tmp_path, bad):
    assert "error" in memory.remember(cfg_for(tmp_path), "USER", bad, today=D)


# ---- Task 2：「我记住了」卡片 ----

def test_unseen_lists_new_changes(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    items = memory.unseen(cfg)
    assert [(i["file"], i["section"], i["new"], i["old"]) for i in items] == [("我的规则.md", "健身", "新的", "旧的")]
    assert set(items[0]) == {"id", "file", "section", "new", "old"}


def test_answer_ok_marks_seen(tmp_path):
    cfg = cfg_for(tmp_path)
    cid = memory.remember(cfg, "USER", "在 Caen", today=D)["id"]
    assert memory.answer(cfg, cid, True) == {"ok": True}
    assert memory.unseen(cfg) == [] and "在 Caen" in read(cfg, "USER.md")


def test_answer_no_deletes_and_restores_old(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    cid = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)["id"]
    memory.answer(cfg, cid, False)
    text = read(cfg, "我的规则.md")
    assert "- 旧的（2026-11-18，对话）" in live(cfg, "我的规则.md") and "新的" not in text
    assert json.loads(read(cfg, "_状态.json"))["rejected"] == ["新的"] and memory.unseen(cfg) == []


def test_answer_no_plain_add_just_deletes(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    cid = memory.remember(cfg, "规则", "新的", section="健身", today=D)["id"]
    memory.answer(cfg, cid, False)
    assert read(cfg, "我的规则.md") == RULES


def test_answer_no_after_hand_delete_does_not_crash(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    cid = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)["id"]
    p = cfg.memory_dir / "我的规则.md"
    p.write_text(p.read_text(encoding="utf-8").replace("- 新的（2026-11-24，对话）\n", ""), encoding="utf-8")
    before = read(cfg, "我的规则.md")
    assert memory.answer(cfg, cid, False) == {"ok": True}
    assert read(cfg, "我的规则.md") == before  # 找不到新条目就不动文件（分不清是手删还是手改）
    assert "新的" in json.loads(read(cfg, "_状态.json"))["rejected"]


def test_answer_twice_is_idempotent(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    cid = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)["id"]
    memory.answer(cfg, cid, False)
    once = read(cfg, "我的规则.md")
    assert memory.answer(cfg, cid, False) == {"ok": True} and read(cfg, "我的规则.md") == once
    assert json.loads(read(cfg, "_状态.json"))["rejected"] == ["新的"]


def test_answer_unknown_raises_keyerror(tmp_path):
    with pytest.raises(KeyError):
        memory.answer(cfg_for(tmp_path), 99, True)


def test_api_memory_changes_roundtrip(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    cfg = cfg_for(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    assert c.get("/api/memory/changes").json() == {"items": []}
    cid = memory.remember(cfg, "USER", "在 Caen", today=D)["id"]
    assert [i["new"] for i in c.get("/api/memory/changes").json()["items"]] == ["在 Caen"]
    assert c.post(f"/api/memory/changes/{cid}", json={"ok": False}).json() == {"ok": True}
    assert c.get("/api/memory/changes").json() == {"items": []}
    assert c.post("/api/memory/changes/999", json={"ok": True}).status_code == 404


def test_api_memory_changes_without_dir(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    monkeypatch.setattr(api, "load_config", lambda: cfg_for(tmp_path, mem=False))
    assert TestClient(api.app).get("/api/memory/changes").json() == {"items": []}


# ---- Task 3：存下对话原文 ----

def test_save_turn_appends_jsonl(tmp_path):
    from datetime import datetime
    cfg = cfg_for(tmp_path)
    now = datetime(2026, 11, 24, 9, 30)
    memory.save_turn(cfg, "做完了", "记好了", [{"tool": "log_done"}], now)
    memory.save_turn(cfg, "再一句", "好", [], now)
    lines = (tmp_path / "data" / "chat" / "2026-11-24.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x)["user"] for x in lines] == ["做完了", "再一句"]
    assert json.loads(lines[0]) == {"at": "2026-11-24T09:30:00", "user": "做完了", "reply": "记好了", "actions": ["log_done"]}


def test_save_turn_swallows_oserror(tmp_path, monkeypatch):
    from datetime import datetime
    cfg = cfg_for(tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "chat").write_text("挡路的文件", encoding="utf-8")  # chat 不是文件夹：写不进去
    memory.save_turn(cfg, "x", "y", [], datetime(2026, 11, 24))  # 不抛


def test_recent_reads_latest_review_and_fresh_week(tmp_path):
    """对话助手开场读的「最近」：今天之前最近一天的属性区和「昨天回顾」，加上两周内的每周回顾。"""
    from types import SimpleNamespace
    d = tmp_path / "AI记忆"
    (d / "每日").mkdir(parents=True)
    (d / "每周").mkdir()
    (d / "每日" / "2026-11-22.md").write_text("# 2026-11-22\n## 昨天回顾\n- 旧的回顾\n", encoding="utf-8")
    (d / "每日" / "2026-11-23.md").write_text(
        "---\ndate: 2026-11-23\n练字: null\n---\n# 2026-11-23\n- 闲事（对话框）\n## 昨天回顾\n- 排了 7 件，勾了 3 件\n"
        "- 明天注意：EGG 讲稿挪过两次\n## 整理（11-24 清晨）\n- 别的\n", encoding="utf-8")
    (d / "每日" / "2026-11-25.md").write_text("# 2026-11-25\n## 昨天回顾\n- 今天以后的不读\n", encoding="utf-8")
    (d / "每周" / "2026-W47.md").write_text("# 2026-W47\n- 练字 2/7 天\n", encoding="utf-8")
    (d / "每周" / "2026-W40.md").write_text("# 2026-W40\n- 太旧\n", encoding="utf-8")
    out = memory.recent(SimpleNamespace(memory_dir=d), today=date(2026, 11, 24))
    assert "练字: null" in out and "EGG 讲稿挪过两次" in out
    assert "闲事" not in out and "别的" not in out and "旧的回顾" not in out and "今天以后" not in out
    assert "练字 2/7 天" in out and "太旧" not in out
    assert memory.recent(SimpleNamespace(memory_dir=None)) == ""


def test_same_entry_twice_is_written_once(tmp_path):
    # 记两次同一句会出两行，以后 replaces 就一直报「有两条」
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "早上先跑步", section="健身", today=D)
    out = memory.remember(cfg, "规则", "早上先跑步", section="健身", today=D)
    assert out.get("dup") is True and live(cfg, "我的规则.md").count("早上先跑步") == 1
    assert "error" not in memory.remember(cfg, "规则", "早上先拉伸", section="健身", replaces="早上先跑步", today=D)


def test_history_section_name_is_refused(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    assert "error" in memory.remember(cfg, "规则", "C", section="改过的", today=D)


def test_undo_says_what_it_undid(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "新的", section="健身", today=D, source="Claude Code")
    out = memory.undo_remember(cfg)
    assert out["undone"] == "新的" and out["source"] == "Claude Code"


def test_other_process_holding_lock_makes_remember_wait_then_give_up(tmp_path, monkeypatch):
    # 网页、MCP、memory-dream 三个进程会同时写：别的进程拿着锁时不写，免得出现同号或盖掉一行
    import os
    import time
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    monkeypatch.setattr(memory, "LOCK_WAIT", 0.2)
    lock = memory._lock_path(cfg)
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("别的进程", encoding="utf-8")
    assert "error" in memory.remember(cfg, "规则", "A", section="健身", today=D)
    assert "A（" not in read(cfg, "我的规则.md")
    old = time.time() - 60  # 进程崩了留下的旧锁：过期就接手
    os.utime(lock, (old, old))
    assert "error" not in memory.remember(cfg, "规则", "A", section="健身", today=D)
    assert not lock.exists()


def test_state_keeps_unseen_and_last_200_seen(tmp_path):
    # changes 只增不减：存的时候只留没看过的 + 最近 200 条看过的
    cfg = cfg_for(tmp_path)
    ch = [{"id": i, "seen": True} for i in range(300)] + [{"id": 5000, "seen": False}]
    ch.insert(3, {"id": 2, "seen": False})
    memory._save_state(cfg, {"next_id": 5001, "changes": ch, "rejected": []})
    got = json.loads(read(cfg, "_状态.json"))["changes"]
    assert len(got) == 202 and [c["id"] for c in got] == sorted(c["id"] for c in got)
    assert {2, 5000} <= {c["id"] for c in got if not c["seen"]} and got[-1]["id"] == 5000


def test_text_with_own_suffix_gets_one_suffix(tmp_path):
    # 12-12 指令审计：整理时把带「（日期，来源）」的整行原样传进来，写出来就有两个后缀
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    out = memory.remember(cfg, "规则", "练腿那天多喝水（2026-11-20，Claude Code）", section="健身", today=D)
    assert out["new"] == "练腿那天多喝水"
    body = live(cfg, "我的规则.md")
    assert "- 练腿那天多喝水（2026-11-24，对话）\n" in body.replace("\r\n", "\n")
    assert body.count("练腿那天多喝水") == 1


def test_only_writer_suffixes_are_stripped(tmp_path):
    # 用户原话本身以「（日期，别的字）」结尾时不能剥；整行带两层写入后缀时两层都剥
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    out = memory.remember(cfg, "规则", "CC3 考试（2027-01-08，示例课）", section="健身", today=D)
    assert out["new"] == "CC3 考试（2027-01-08，示例课）"
    out = memory.remember(cfg, "规则", "睡前不看手机（2026-11-20，对话）（2026-11-21，Claude Code）", section="健身", today=D)
    assert out["new"] == "睡前不看手机"
    out = memory.remember(cfg, "规则", f"早上不排健身（{D.isoformat()}，用户说早上排健身很烦）", section="健身", today=D)
    assert out["new"] == "早上不排健身"


def test_dash_prefix_and_multiline_before_cleanup(tmp_path):
    cfg = cfg_for(tmp_path)
    write(cfg, "我的规则.md", RULES)
    assert memory.remember(cfg, "规则", "- 晚饭后散步", section="健身", today=D)["new"] == "晚饭后散步"
    # 多行要在剥后缀之前就拒绝，不能被剥成合法的一行
    assert memory.remember(cfg, "规则", f"第一行\n（{D.isoformat()}，对话）", section="健身", today=D) == {"error": "一条只能写一行"}
    assert memory.remember(cfg, "规则", "- \n第一行", section="健身", today=D) == {"error": "一条只能写一行"}
