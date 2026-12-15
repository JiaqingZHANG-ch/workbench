"""「改过的」历史改写进同目录 _历史归档.md：新写入走归档、撤销能回滚（包括迁移前留在文件里的旧格式）、
一次性迁移脚本幂等、size / doctor / memory_digest 照常。全是临时目录里的假文件。"""
import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

from workbench import doctor, memory, memory_digest
from workbench.config import Config

D = date(2026, 11, 24)
OLD_ARCHIVE = "# AI 记忆历史归档\n\n## 我的规则.md（2026-11-01 归档）\n- ~~很早的~~ → 2026-11-01 改成「早的」（原 ?，?）\n"
RULES = "# 我的规则\n\n## 健身\n- 旧的（2026-11-18，对话）\n- 别的（2026-11-18，对话）\n"
HIST = "- ~~更旧~~ → 2026-11-20 改成「旧的」（原 2026-11-01，对话）"
LEGACY_LINE = "- ~~旧的~~ → 2026-11-23 改成「新的」（原 2026-11-18，对话）"


def _tool():
    path = Path(__file__).resolve().parents[1] / "tools" / "migrate_memory_history.py"
    spec = importlib.util.spec_from_file_location("workbench_tools_migrate", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cfg_for(tmp_path):
    return Config(tmp_path / "日程.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c",
                  tmp_path / "data" / "w.db", "V", memory_dir=tmp_path / "AI记忆", map_progress_json=tmp_path / "mp.json")


def put(cfg, name, text):
    cfg.memory_dir.mkdir(parents=True, exist_ok=True)
    (cfg.memory_dir / name).write_text(text, encoding="utf-8", newline="")


def read(cfg, name):
    return (cfg.memory_dir / name).read_text(encoding="utf-8-sig")


def test_replace_appends_to_archive_keeps_old_content(tmp_path):
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    assert read(cfg, "我的规则.md") == RULES.replace("- 旧的（2026-11-18，对话）", "- 新的（2026-11-24，对话）")
    arch = read(cfg, "_历史归档.md")
    assert arch.startswith(OLD_ARCHIVE)
    assert arch.endswith("\n## 我的规则.md（2026-11-24 归档）\n- ~~旧的~~ → 2026-11-24 改成「新的」（原 2026-11-18，对话）\n")
    memory.remember(cfg, "规则", "新的2", section="健身", replaces="别的", today=D)  # 同一天同一个文件：接在同一节下面
    assert read(cfg, "_历史归档.md").count("## 我的规则.md（2026-11-24 归档）") == 1


def test_archive_created_when_missing_and_crlf_bom_kept(tmp_path):
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES)
    memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    assert read(cfg, "_历史归档.md").startswith("# AI 记忆历史归档\n\n## 我的规则.md（2026-11-24 归档）\n- ~~旧的~~")
    p = cfg.memory_dir / "_历史归档.md"
    p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes().replace(b"\n", b"\r\n"))
    memory.remember(cfg, "规则", "新的2", section="健身", replaces="别的", today=D)
    raw = p.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\n" not in raw.replace(b"\r\n", b"")


def test_legacy_history_section_still_works(tmp_path):
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES + "\n## 改过的\n" + HIST + "\n")
    memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    memory.remember(cfg, "规则", "跑步", section="有氧", today=D)  # 新节建在旧「改过的」前面
    text = read(cfg, "我的规则.md")
    assert text.split("## 改过的")[1] == "\n" + HIST + "\n"  # 老历史原样留着，没再往里加
    assert text.index("- 跑步") < text.index("## 改过的")
    assert "改成「新的」" in read(cfg, "_历史归档.md")
    assert memory.size(cfg)["我的规则.md"] == len(text.split("## 改过的")[0])


def test_answer_no_removes_archive_line(tmp_path):
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    cid = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)["id"]
    assert memory.answer(cfg, cid, False) == {"ok": True}
    assert read(cfg, "我的规则.md") == RULES
    arch = read(cfg, "_历史归档.md")
    assert arch.startswith(OLD_ARCHIVE) and "改成「新的」" not in arch


def test_undo_removes_archive_line(tmp_path):
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    assert memory.undo_remember(cfg)["undone"] == "新的"
    assert read(cfg, "我的规则.md") == RULES and "改成「新的」" not in read(cfg, "_历史归档.md")


def test_archive_write_failure_rolls_back_archive(tmp_path, monkeypatch):
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    real = memory._write_atomic

    def boom(p, text, bom):
        if Path(p).name == "我的规则.md":
            raise OSError("磁盘满")
        real(p, text, bom)
    monkeypatch.setattr(memory, "_write_atomic", boom)
    assert "error" in memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)
    assert read(cfg, "_历史归档.md") == OLD_ARCHIVE and read(cfg, "我的规则.md") == RULES


def _legacy_change(cfg):
    """迁移前的旧格式：新条目在节里、旧条目的历史行在文件末尾「改过的」里，_状态.json 记着这次改动。"""
    put(cfg, "我的规则.md", RULES.replace("- 旧的（2026-11-18，对话）", "- 新的（2026-11-23，对话）")
        + "\n## 改过的\n" + HIST + "\n" + LEGACY_LINE + "\n")
    put(cfg, "_状态.json", json.dumps({"next_id": 2, "rejected": [], "changes": [{
        "id": 1, "at": "2026-11-23T10:00:00", "file": "我的规则.md", "section": "健身", "new": "新的", "old": "旧的",
        "old_line": "- 旧的（2026-11-18，对话）", "old_section": "健身", "source": "对话", "seen": False, "rejected": False}]},
        ensure_ascii=False))


def test_answer_no_legacy_before_migration(tmp_path):
    cfg = cfg_for(tmp_path)
    _legacy_change(cfg)
    memory.answer(cfg, 1, False)
    assert read(cfg, "我的规则.md") == RULES + "\n## 改过的\n" + HIST + "\n"


def test_answer_no_legacy_after_migration(tmp_path):
    cfg = cfg_for(tmp_path)
    _legacy_change(cfg)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    _tool().migrate(cfg.memory_dir, apply=True, today=D)
    assert LEGACY_LINE in read(cfg, "_历史归档.md")
    memory.answer(cfg, 1, False)
    assert read(cfg, "我的规则.md") == RULES
    arch = read(cfg, "_历史归档.md")
    assert LEGACY_LINE not in arch and HIST in arch and arch.startswith(OLD_ARCHIVE)


def test_migrate_dry_run_apply_and_idempotent(tmp_path):
    cfg = cfg_for(tmp_path)
    tool = _tool()
    live = "# MEMORY\n\n## 记下的\n- 一条（2026-11-18，对话）\n"
    put(cfg, "MEMORY.md", live + "\n## 改过的\n\n" + HIST + "\n\n")
    put(cfg, "USER.md", "# USER\n- 只有现行（2026-11-18，对话）\n")
    put(cfg, "我的规则.md", RULES + "\n## 改过的\n")  # 空的历史节：删标题，不往归档写空节
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    snap = {p.name: p.read_bytes() for p in cfg.memory_dir.iterdir()}
    rows = tool.migrate(cfg.memory_dir, today=D)
    assert {p.name: p.read_bytes() for p in cfg.memory_dir.iterdir()} == snap  # dry-run 不写
    assert dict((n, (a, b)) for n, a, b in rows) == {
        "MEMORY.md": (len(snap["MEMORY.md"]), len(live.encode())), "USER.md": (len(snap["USER.md"]),) * 2,
        "我的规则.md": (len(snap["我的规则.md"]), len(RULES.encode()))}
    tool.migrate(cfg.memory_dir, apply=True, today=D)
    want = OLD_ARCHIVE + "\n## MEMORY.md（2026-11-24 归档）\n" + HIST + "\n"
    assert read(cfg, "MEMORY.md") == live and read(cfg, "我的规则.md") == RULES and read(cfg, "_历史归档.md") == want
    tool.migrate(cfg.memory_dir, apply=True, today=D)  # 再跑一次：什么都不变
    assert read(cfg, "_历史归档.md") == want and read(cfg, "MEMORY.md") == live
    put(cfg, "MEMORY.md", live + "\n## 改过的\n" + HIST + "\n")  # 上次归档写成、原文件没写成
    tool.migrate(cfg.memory_dir, apply=True, today=D)
    assert read(cfg, "_历史归档.md") == want and read(cfg, "MEMORY.md") == live


def test_size_doctor_digest_after_migration(tmp_path):
    cfg = cfg_for(tmp_path)
    for name in ("USER.md", "MEMORY.md", "我的规则.md"):
        put(cfg, name, f"# {name}\n- 一条（2026-11-18，对话）\n\n## 改过的\n{HIST}\n")
    put(cfg, "SOUL.md", "# SOUL\n- 说话短\n")
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    _tool().migrate(cfg.memory_dir, apply=True, today=D)
    sizes = memory.size(cfg)
    assert sizes["MEMORY.md"] == len("# MEMORY.md\n- 一条（2026-11-18，对话）\n") and "_历史归档.md" not in sizes
    assert "改成" not in memory.context(cfg)
    assert doctor._memory(cfg).startswith("4 份")
    assert "以下是 2026-11-24" in memory_digest.digest(cfg, D, tmp_path / "projects")


def test_undo_old_format_undo_file(tmp_path):
    """升级前留下的 memory_undo.json 没有 archived：照样撤销，不碰归档。"""
    cfg = cfg_for(tmp_path)
    after = RULES.replace("- 旧的（2026-11-18，对话）", "- 新的（2026-11-23，对话）") + "\n## 改过的\n" + LEGACY_LINE + "\n"
    put(cfg, "我的规则.md", after)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    u = memory._undo_path(cfg)
    u.parent.mkdir(parents=True, exist_ok=True)
    u.write_text(json.dumps({"path": str(cfg.memory_dir / "我的规则.md"), "before": RULES, "after": after, "bom": False,
                             "change_id": 1}, ensure_ascii=False), encoding="utf-8")
    assert "error" not in memory.undo_remember(cfg)
    assert read(cfg, "我的规则.md") == RULES and read(cfg, "_历史归档.md") == OLD_ARCHIVE


def test_answer_no_legacy_in_file_leaves_same_text_in_archive(tmp_path):
    """旧记录的历史行还在文件「改过的」里，12-07 手工归档里碰巧有一模一样的行：只删文件里的。"""
    cfg = cfg_for(tmp_path)
    _legacy_change(cfg)
    arch = OLD_ARCHIVE + LEGACY_LINE + "\n"
    put(cfg, "_历史归档.md", arch)
    memory.answer(cfg, 1, False)
    assert read(cfg, "我的规则.md") == RULES + "\n## 改过的\n" + HIST + "\n" and read(cfg, "_历史归档.md") == arch


def test_answer_no_legacy_needs_matching_old_date(tmp_path):
    """旧记录回退匹配要对上「原 日期，来源」：同样旧→新、但原日期不同的那行不删。"""
    cfg = cfg_for(tmp_path)
    _legacy_change(cfg)
    other = LEGACY_LINE.replace("原 2026-11-18", "原 2026-10-01")
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    _tool().migrate(cfg.memory_dir, apply=True, today=D)
    p = cfg.memory_dir / "_历史归档.md"
    p.write_text(read(cfg, "_历史归档.md") + other + "\n", encoding="utf-8")  # 排在后面：只按「最后一条」会删错
    memory.answer(cfg, 1, False)
    arch = read(cfg, "_历史归档.md")
    assert LEGACY_LINE not in arch and other in arch


def test_answer_no_drops_only_own_line_and_empty_heading(tmp_path):
    """同一行文字也出现在别的文件那节、更早的手工归档节里：只删这次新开那节里的，删空了连标题一起去掉。"""
    cfg = cfg_for(tmp_path)
    put(cfg, "我的规则.md", RULES)
    line = "- ~~旧的~~ → 2026-11-24 改成「新的」（原 2026-11-18，对话）"
    arch = (f"# AI 记忆历史归档\n\n## 我的规则.md（2026-11-01 归档）\n{line}\n\n"
            f"## MEMORY.md（2026-11-24 归档）\n{line}\n")
    put(cfg, "_历史归档.md", arch)
    cid = memory.remember(cfg, "规则", "新的", section="健身", replaces="旧的", today=D)["id"]
    assert read(cfg, "_历史归档.md").count(line) == 3
    memory.answer(cfg, cid, False)
    assert read(cfg, "_历史归档.md") == arch


def test_migrate_skips_soul(tmp_path):
    cfg = cfg_for(tmp_path)
    soul = "# SOUL\n- 说话短\n\n## 改过的\n- ~~啰嗦~~\n"
    put(cfg, "SOUL.md", soul)
    assert _tool().migrate(cfg.memory_dir, apply=True, today=D) == []
    assert read(cfg, "SOUL.md") == soul and not (cfg.memory_dir / "_历史归档.md").exists()


def test_migrate_dedup_only_within_own_sections(tmp_path):
    """USER 的历史行碰巧在 MEMORY 那节里、或只是别的行的子串：照样追加，不丢。"""
    cfg = cfg_for(tmp_path)
    put(cfg, "USER.md", "# USER\n- 一条\n\n## 改过的\n- ~~a~~\n")
    arch = "# AI 记忆历史归档\n\n## MEMORY.md（2026-11-01 归档）\n- ~~a~~\n\n## USER.md（2026-11-01 归档）\n- ~~a~~ 还有\n"
    put(cfg, "_历史归档.md", arch)
    _tool().migrate(cfg.memory_dir, apply=True, today=D)
    assert read(cfg, "_历史归档.md") == arch + "\n## USER.md（2026-11-24 归档）\n- ~~a~~\n"
    assert read(cfg, "USER.md") == "# USER\n- 一条\n"


def test_migrate_file_changed_meanwhile_or_write_fails(tmp_path, monkeypatch):
    cfg = cfg_for(tmp_path)
    tool = _tool()
    user = "# USER\n- 一条\n\n## 改过的\n- ~~a~~\n"
    put(cfg, "USER.md", user)
    put(cfg, "_历史归档.md", OLD_ARCHIVE)
    monkeypatch.setattr(memory, "_fresh", lambda p: b"changed")
    assert tool.migrate(cfg.memory_dir, apply=True, today=D) == [("USER.md", len(user.encode()), None)]
    assert read(cfg, "USER.md") == user and read(cfg, "_历史归档.md") == OLD_ARCHIVE
    monkeypatch.undo()

    def boom(p, text, bom):
        raise OSError("U 盘拔了")
    monkeypatch.setattr(tool, "_write_atomic", boom)
    with pytest.raises(OSError):
        tool.migrate(cfg.memory_dir, apply=True, today=D)
    assert read(cfg, "USER.md") == user and read(cfg, "_历史归档.md") == OLD_ARCHIVE
