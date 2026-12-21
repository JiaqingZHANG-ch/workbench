"""测试 tools/seed_radar_test.py：只允许写入临时目录下的非 radar.db 测试库、绝不删文件；带不带 --x-populated 都造得出数据。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "seed_radar_test.py"

_spec = importlib.util.spec_from_file_location("seed_radar_test", SCRIPT)
assert _spec and _spec.loader
seed_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_mod)


def test_rejects_repo_other_worktree_arbitrary_and_temp_radar_db(tmp_path):
    temp_root = Path(tempfile.gettempdir()).resolve()
    forbidden = [
        ROOT / "data" / "radar.db",
        ROOT / "data" / "radar_test.db",
        ROOT.parent / "other-worktree" / "data" / "radar.db",
        ROOT.parent / "other-worktree" / "data" / "radar_test.db",
        Path("C:/arbitrary_test_dir/radar_test.db"),
        Path("C:/Windows/Temp/outside_radar_test.db") if not str(Path("C:/Windows/Temp").resolve()).lower().startswith(str(temp_root).lower()) else Path("C:/outside_dir/radar_test.db"),
        temp_root / "radar.db",
        temp_root / "sub" / "RADAR.DB",
        temp_root,
        temp_root / ".." / "escape_radar_test.db",
    ]
    for p in forbidden:
        with pytest.raises(SystemExit):
            seed_mod._guard_db_path(p)
        with pytest.raises(SystemExit):
            seed_mod._guard_db_path(p, force=True)


def test_allows_new_temp_file_and_requires_force_for_existing():
    temp_root = Path(tempfile.gettempdir()).resolve()
    with tempfile.TemporaryDirectory(dir=temp_root, prefix="radar-guard-test-") as td:
        fresh = Path(td) / "radar_test_new.db"
        assert seed_mod._guard_db_path(fresh) == fresh.resolve()

        existing = Path(td) / "radar_test_existing.db"
        existing.write_bytes(b"keep-me")
        with pytest.raises(SystemExit):
            seed_mod._guard_db_path(existing)
        assert existing.exists() and existing.read_bytes() == b"keep-me"

        # 显式传 force 才允许覆盖临时目录下的非 radar.db 文件
        assert seed_mod._guard_db_path(existing, force=True) == existing.resolve()


def test_script_has_no_unlink_call():
    src = SCRIPT.read_text(encoding="utf-8")
    assert ".unlink(" not in src
    assert "os.remove(" not in src


def _mock_item(item_id: str, source: str, url: str) -> dict:
    return {
        "id": item_id, "source": source, "title": item_id, "url": url, "one_liner": "测试用一句话", "tags": [],
        "metric": {"value": 100, "total": 1000}, "rank_prev": None, "streak_days": 1, "spark": [10, 20],
    }


@pytest.mark.parametrize("x_populated", [False, True])
def test_seed_builds_db_with_and_without_x(tmp_path, x_populated):
    github = [_mock_item(f"gh:{name}", "github", f"https://github.com/{name}")
              for name in ("Bndrwe/bob", "walidboulanouar/freefall")]
    mock = tmp_path / "mock.json"
    mock.write_text(json.dumps({
        "boards": {
            "github_daily": {"items": github},
            "github_weekly": {"items": github},
            "x_hot": {"items": [_mock_item("x:1", "x", "https://x.com/example/status/1")]},
        },
        "details": {"gh:Bndrwe/bob": {
            "tldr": "测试", "sections": [{"key": "pain", "title": "痛点", "md": "测试"}],
            "how_steps": [{"title": "第一步", "text": "测试"}], "links": [],
        }},
    }), encoding="utf-8")
    db_path = tmp_path / "radar_test.db"

    seed_mod.seed(db_path, mock, x_populated=x_populated)

    db = seed_mod.radar.connect(db_path)
    try:
        runs = [tuple(r) for r in db.execute("SELECT ok, error FROM fetch_runs WHERE board='x_hot'")]
        counts = {b: len(seed_mod.radar.get_board(db, b)["items"]) for b in seed_mod.radar.BOARDS}
    finally:
        db.close()
    # 失败文字和正式抓取没配账号名单时记的一样（见 test_radar.py 的 reports_not_configured）
    assert runs == ([(1, None)] if x_populated else [(0, "没配置 radar_x_handles")])
    assert counts == {"github_daily": 11, "github_weekly": 11, "x_hot": 1 if x_populated else 0}
