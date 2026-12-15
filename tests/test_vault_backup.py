import json
import logging
import zipfile
from datetime import date, timedelta

from workbench import vault_backup as vb


def make_vault(root):
    """造一个假知识库：有该备的、不该备的各一批。返回应该进全量层的 {相对路径: 内容}。"""
    keep = {
        "笔记.md": b"hello",
        "子/数据.json": b"{}",
        "白板.canvas": b"{}",
        "视图.base": b"x",
        "页面.html": b"<p>",
        "附件/文档.pdf": b"%PDF",
        "附件/图.png": b"\x89PNG",
        ".obsidian/app.json": b"{}",
    }
    drop = [
        ".obsidian/workspace.json", ".obsidian/workspace-mobile.json", ".obsidian/cache/c.md",
        ".trash/旧.md", ".claude/x.md", "a/node_modules/m.md", "a/__pycache__/m.md", ".venv/m.md",
        "录音.wav", "视频.MP4", "子/歌.mp3", "子/语音.m4a", "片.mov",
    ]
    for rel, data in keep.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    for rel in drop:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(b"no")
    return keep


def names(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        return set(zf.namelist())


def test_excludes_and_two_layers(tmp_path):
    vault, dest = tmp_path / "库", tmp_path / "备份"
    vault.mkdir()
    keep = make_vault(vault)
    made = vb.run(vault, dest, date(2027, 1, 1))
    assert [p.parent.name for p in made] == ["文字", "全量"]
    assert names(made[1]) == set(keep)  # 全量层：不该备的一个都没进
    assert names(made[0]) == {k for k in keep if k.rsplit(".", 1)[-1] in ("md", "json", "canvas", "base", "html")}
    assert vb.run(vault, dest, date(2027, 1, 1)) == []  # 同一天不重复


def test_big_files_skipped_and_logged_without_names(tmp_path, monkeypatch, caplog):
    vault, dest = tmp_path / "库", tmp_path / "备份"
    vault.mkdir()
    (vault / "机密文件名.md").write_bytes(b"x" * 20)
    (vault / "小.md").write_bytes(b"x")
    monkeypatch.setattr(vb, "MAX_BYTES", 10)
    with caplog.at_level(logging.INFO, logger=vb.log.name):
        made = vb.run(vault, dest, date(2027, 1, 1))
    assert names(made[0]) == {"小.md"}
    assert "超过 100 MB 没备：1 个" in caplog.text
    assert "机密文件名" not in caplog.text and "小.md" not in caplog.text


def test_retention_14_days_plus_8_sundays_and_4_fulls(tmp_path):
    vault, dest = tmp_path / "库", tmp_path / "备份"
    vault.mkdir()
    (vault / "a.md").write_text("a", encoding="utf-8")
    days = [date(2027, 1, 1) + timedelta(d) for d in range(100)]
    for d in days:
        vb.run(vault, dest, d)
    kept = sorted(date.fromisoformat(p.stem) for p in (dest / "文字").glob("*.zip"))
    sundays = [d for d in days if d.weekday() == 6]
    assert kept == sorted(set(days[-14:]) | set(sundays[-8:]))
    fulls = sorted(date.fromisoformat(p.stem) for p in (dest / "全量").glob("*.zip"))
    assert len(fulls) == 4 and all((b - a).days == 7 for a, b in zip(fulls, fulls[1:]))


def test_gap_does_not_wipe_old_backups(tmp_path):
    vault, dest = tmp_path / "库", tmp_path / "备份"
    vault.mkdir()
    (vault / "a.md").write_text("a", encoding="utf-8")
    for d in range(5):
        vb.run(vault, dest, date(2027, 1, 1) + timedelta(d))
    vb.run(vault, dest, date(2027, 6, 1))  # 电脑关了五个月
    assert len(list((dest / "文字").glob("*.zip"))) == 6


def test_missing_vault_skips_with_log_and_exit_0(tmp_path, monkeypatch, caplog):
    dest = tmp_path / "备份"
    assert vb.run(tmp_path / "没插U盘", dest) == []
    assert vb.run(None, dest) == []
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({
        "schedule_json": "s", "planner_out_dir": "p", "courses_dir": "c", "db_path": "d",
        "vault_name": "v", "vault_dir": str(tmp_path / "没插U盘"),
    }), encoding="utf-8")
    monkeypatch.setattr(vb, "DEST", dest)
    assert vb.main([str(cfg)]) == 0
    assert "跳过" in (dest / "备份日志.log").read_text(encoding="utf-8")
    assert not (dest / "文字").exists()


def test_restore_matches_original(tmp_path):
    vault, dest, out = tmp_path / "库", tmp_path / "备份", tmp_path / "还原"
    vault.mkdir()
    keep = make_vault(vault)
    full = vb.run(vault, dest, date(2027, 1, 1))[1]
    with zipfile.ZipFile(full) as zf:
        zf.extractall(out)
    restored = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert len(restored) == len(keep) and restored == keep
