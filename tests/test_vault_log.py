"""健身记录、没懂的问题实时抄进 Obsidian（数据库是正本，笔记只给人和 AI 看）。数据都是编的。"""
from datetime import date

from conftest import REAL_VAULT
from workbench import vault_log
from workbench.config import Config

DAY = date(2026, 11, 24)


def vault(tmp_path):
    v = tmp_path / "库"
    (v / ".obsidian").mkdir(parents=True)
    (v / "02-课程" / "操作系统").mkdir(parents=True)
    return v, Config(tmp_path / "日程.json", tmp_path / "m.html", v / "02-课程",
                     tmp_path / "data" / "w.db", "V", vault_dir=v, map_progress_json=tmp_path / "mp.json")


def test_gym_note_created_with_properties_then_appended(tmp_path):
    v, cfg = vault(tmp_path)
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 20.0, 8, False), ("incline_db_press", 20.0, 7, True)])
    vault_log.gym(cfg, DAY, "d1", [("machine_chest_press", 35.0, 10, False)])
    text = (v / "01-每日" / "健身记录" / "2026-11｜健身记录.md").read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 健身记录\nmonth: 2026-11\n---\n")
    assert "[[健身计划]]" in text
    assert "## 2026-11-24 · 推（胸 + 三头）" in text
    assert "- 上斜哑铃卧推：20kg×8, 20kg×7（疼）" in text
    assert text.count("## 2026-11-24") == 2  # 第二次记是另一节，第一节不动


def test_gym_note_never_raises_without_vault(tmp_path):
    # 没配 vault_dir 绝不能往上找到真库去写；真库的健身记录平时会有，只看它没被这次动过
    real = vault_log.Path(REAL_VAULT or tmp_path / "没有真库") / "01-每日/健身记录/2026-11｜健身记录.md"
    before = real.stat().st_mtime_ns if real.exists() else None
    cfg = Config(tmp_path / "日程.json", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    assert vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 20.0, 8, False)]) is not None  # 返回出错原因，不抛
    assert (real.stat().st_mtime_ns if real.exists() else None) == before


def test_question_appended_and_resolved_by_id(tmp_path):
    v, cfg = vault(tmp_path)
    vault_log.question(cfg, 7, "操作系统", "傅里叶变换为什么能去噪", "卡在频域滤波，CM3 第 12 页", DAY)
    vault_log.question(cfg, 8, "操作系统", "另一个问题", None, DAY)
    p = v / "02-课程" / "操作系统" / "操作系统｜没懂的问题.md"
    text = p.read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 没懂的问题\n")
    assert "- [ ] 傅里叶变换为什么能去噪（2026-11-24）｜卡在：卡在频域滤波，CM3 第 12 页 %%q:7%%" in text
    vault_log.resolve(cfg, 7, "操作系统")
    text = p.read_text(encoding="utf-8")
    assert "- [x] 傅里叶变换为什么能去噪" in text and "- [ ] 另一个问题（2026-11-24） %%q:8%%" in text


def test_question_skips_unknown_course_folder(tmp_path):
    v, cfg = vault(tmp_path)
    assert vault_log.question(cfg, 1, "不存在的课", "问题", None, DAY) is not None
    assert not (v / "02-课程" / "不存在的课").exists()  # 不替用户新建课程文件夹


def test_mcp_question_and_chat_gym_are_mirrored(tmp_path, monkeypatch):
    """接线：MCP 记问题、标弄懂，对话框记健身，都顺手抄进笔记。"""
    from workbench import chat, mcp_server
    v, cfg = vault(tmp_path)
    cfg.db_path.parent.mkdir(parents=True)
    monkeypatch.setattr(mcp_server, "load_config", lambda: cfg)
    monkeypatch.setattr(chat, "load_config", lambda: cfg)
    qid = mcp_server.log_question("操作系统", "为什么要归一化")["id"]
    p = v / "02-课程" / "操作系统" / "操作系统｜没懂的问题.md"
    assert f"- [ ] 为什么要归一化（{date.today().isoformat()}） %%q:{qid}%%" in p.read_text(encoding="utf-8")
    assert mcp_server.resolve_question(qid) == {"resolved": qid}
    assert "- [x] 为什么要归一化" in p.read_text(encoding="utf-8")
    assert "logged" in chat.log_gym("d1", [{"exercise": "上斜哑铃卧推", "weight": 22, "reps": 8}], day="2026-11-24")
    assert "- 上斜哑铃卧推：22kg×8" in (v / "01-每日" / "健身记录" / "2026-11｜健身记录.md").read_text(encoding="utf-8")


def test_saving_whole_session_again_replaces_its_section(tmp_path):
    # 网页存的是整节课：改了个重量再存，笔记里还是一节，是新的数字；别的日子、用户手写的不动
    v, cfg = vault(tmp_path)
    vault_log.gym(cfg, date(2026, 11, 23), "d5", [("cable_curl", 10.0, 12, False)])
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 20.0, 8, False)])  # 对话框先记了一组（追加）
    p = v / "01-每日" / "健身记录" / "2026-11｜健身记录.md"
    p.write_text(p.read_text(encoding="utf-8") + "我自己写的一句\n", encoding="utf-8")
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 22.0, 8, False), ("incline_db_press", 22.0, 7, False)], whole=True)
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 22.0, 9, False), ("incline_db_press", 22.0, 7, False)], whole=True)
    text = p.read_text(encoding="utf-8")
    assert text.count("## 2026-11-24") == 1 and "22kg×9, 22kg×7" in text and "20kg×8" not in text
    assert "## 2026-11-23" in text and "10kg×12" in text and "我自己写的一句" in text


def test_weight_note_one_line_per_day(tmp_path):
    v, cfg = vault(tmp_path)
    assert vault_log.weight(cfg, DAY, 84.7) is None
    assert vault_log.weight(cfg, DAY, 85.1) is None  # 同一天重称：换掉，不多一行
    text = (v / "01-每日" / "健身记录" / "2026-11｜健身记录.md").read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 健身记录\n")
    assert text.count("## 2026-11-24 · 称体重") == 1 and "- 85.1 kg" in text and "84.7" not in text


def test_weight_note_never_raises_without_vault(tmp_path):
    cfg = Config(tmp_path / "日程.json", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    assert vault_log.weight(cfg, DAY, 83.6) is not None


HAND = ["- 今天状态不错", "- 高位下拉下次试 45kg", "- [ ] 买护腕", "- 86.0 kg"]


def note_of(v):
    return v / "01-每日" / "健身记录" / "2026-11｜健身记录.md"


def test_handwritten_list_lines_right_below_a_section_survive(tmp_path):
    """紧跟在训练记录下面手写的「- 」行：换掉、删掉这一节都不能带走；程序自己写过的各种行都要认得，不留重复。"""
    v, cfg = vault(tmp_path)
    p = note_of(v)
    old = [("incline_db_press", 22.5, 8, False), ("incline_db_press", 22.5, 7, True), ("pull_up", 0.0, 6, False), ("no_such_move", 5.0, 5, False)]
    notes = ["计划：哑铃卧推 → 实际：上斜哑铃卧推", "跳过：引体向上（或辅助引体）"]
    assert vault_log.gym(cfg, DAY, "d1", old, deload=True, whole=True, notes=notes) is None
    text = p.read_text(encoding="utf-8")
    assert all(x in text for x in ("（减量）", "22.5kg×8, 22.5kg×7（疼）", "0kg×6", "- no_such_move：5kg×5", "计划：", "跳过："))
    p.write_text(text + "\n".join(HAND) + "\n", encoding="utf-8")
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 30.0, 5, False)], whole=True)
    text = p.read_text(encoding="utf-8")
    assert [x for x in text.split("\n") if x.startswith("- ")] == ["- 上斜哑铃卧推：30kg×5", *HAND]
    vault_log.gym(cfg, DAY, "d1", [], whole=True)  # 撤空：程序写的没了；手写的还在，标题留着才知道是哪天写的
    text = p.read_text(encoding="utf-8")
    assert [x for x in text.split("\n") if x.startswith("- ")] == HAND
    assert text.count("## 2026-11-24") == 1
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 31.0, 5, False)], whole=True)  # 又练了：回到同一节
    text = p.read_text(encoding="utf-8")
    assert text.count("## 2026-11-24") == 1 and "31kg×5" in text and all(x in text for x in HAND)


def test_handwritten_line_below_weight_survives_reweigh(tmp_path):
    v, cfg = vault(tmp_path)
    vault_log.weight(cfg, DAY, 84.7)
    p = note_of(v)
    p.write_text(p.read_text(encoding="utf-8") + "\n".join(HAND) + "\n", encoding="utf-8")
    vault_log.weight(cfg, DAY, 85.1)
    assert [x for x in p.read_text(encoding="utf-8").split("\n") if x.startswith("- ")] == ["- 85.1 kg", *HAND]


def test_emptied_section_keeps_its_title_over_a_handwritten_paragraph(tmp_path):
    v, cfg = vault(tmp_path)
    p = note_of(v)
    vault_log.gym(cfg, date(2026, 11, 23), "d5", [("cable_curl", 10.0, 12, False)])
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 20.0, 8, False)])
    p.write_text(p.read_text(encoding="utf-8") + "\n肩有点紧，下次多热身\n", encoding="utf-8")
    vault_log.gym(cfg, DAY, "d1", [], whole=True)
    text = p.read_text(encoding="utf-8")
    assert "20kg×8" not in text and text.index("## 2026-11-24") < text.index("肩有点紧")  # 不能挂到前一天那节下面
