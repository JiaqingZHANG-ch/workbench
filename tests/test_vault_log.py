"""健身记录、没懂的问题实时抄进 Obsidian（数据库是正本，笔记只给人和 AI 看）。数据都是编的。"""
from datetime import date

from workbench import vault_log
from workbench.config import Config

DAY = date(2026, 11, 24)


def vault(tmp_path):
    v = tmp_path / "库"
    (v / ".obsidian").mkdir(parents=True)
    (v / "02-课程" / "医学影像").mkdir(parents=True)
    return v, Config(tmp_path / "日程.json", tmp_path / "out", tmp_path / "m.html", v / "02-课程",
                     tmp_path / "data" / "w.db", "V", vault_dir=v, map_progress_json=tmp_path / "mp.json")


def test_gym_note_created_with_properties_then_appended(tmp_path):
    v, cfg = vault(tmp_path)
    vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 20.0, 8, False), ("incline_db_press", 20.0, 7, True)])
    vault_log.gym(cfg, DAY, "d1", [("machine_chest_press", 35.0, 10, False)])
    text = (v / "01-每日" / "健身记录" / "2026-11｜健身记录.md").read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 健身记录\nmonth: 2026-11\n---\n")
    assert "[[健身计划]]" in text
    assert "## 2026-11-24 · 少胸 + 肩 + 三头" in text
    assert "- 上斜哑铃卧推：20kg×8, 20kg×7（疼）" in text
    assert text.count("## 2026-11-24") == 2  # 第二次记是另一节，第一节不动


def test_gym_note_never_raises_without_vault(tmp_path):
    # 没配 vault_dir 绝不能往上找到真库去写；真库的健身记录平时会有，只看它没被这次动过
    real = vault_log.Path("U:/Obsidian/AI知识库/01-每日/健身记录/2026-11｜健身记录.md")
    before = real.stat().st_mtime_ns if real.exists() else None
    cfg = Config(tmp_path / "日程.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    assert vault_log.gym(cfg, DAY, "d1", [("incline_db_press", 20.0, 8, False)]) is not None  # 返回出错原因，不抛
    assert (real.stat().st_mtime_ns if real.exists() else None) == before


def test_question_appended_and_resolved_by_id(tmp_path):
    v, cfg = vault(tmp_path)
    vault_log.question(cfg, 7, "医学影像", "傅里叶变换为什么能去噪", "卡在频域滤波，CM3 第 12 页", DAY)
    vault_log.question(cfg, 8, "医学影像", "另一个问题", None, DAY)
    p = v / "02-课程" / "医学影像" / "医学影像｜没懂的问题.md"
    text = p.read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 没懂的问题\n")
    assert "- [ ] 傅里叶变换为什么能去噪（2026-11-24）｜卡在：卡在频域滤波，CM3 第 12 页 %%q:7%%" in text
    vault_log.resolve(cfg, 7, "医学影像")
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
    qid = mcp_server.log_question("医学影像", "为什么要归一化")["id"]
    p = v / "02-课程" / "医学影像" / "医学影像｜没懂的问题.md"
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
    assert vault_log.weight(cfg, DAY, 89.4) is None
    assert vault_log.weight(cfg, DAY, 89.2) is None  # 同一天重称：换掉，不多一行
    text = (v / "01-每日" / "健身记录" / "2026-11｜健身记录.md").read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 健身记录\n")
    assert text.count("## 2026-11-24 · 称体重") == 1 and "- 89.2 kg" in text and "89.4" not in text


def test_weight_note_never_raises_without_vault(tmp_path):
    cfg = Config(tmp_path / "日程.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    assert vault_log.weight(cfg, DAY, 89.4) is not None
