"""12-01 全面检修时修掉的几处：各留一条测试，别再退回去。"""
from datetime import date
from types import SimpleNamespace

import pytest

from workbench import map_sync, practice, route
from workbench.gym import store
from workbench.gym.store import SetLog


def test_practice_record_refuses_corrupt_file(tmp_path):
    cfg = SimpleNamespace(db_path=tmp_path / "workbench.db")
    assert practice.record(cfg) == {}  # 还没有文件：空的
    (tmp_path / "practice.json").write_text("{坏了", encoding="utf-8")
    with pytest.raises(ValueError):  # 读坏了要抛，不能当空的再写回、盖掉所有做对记录
        practice.record(cfg)


def test_web_save_keeps_sets_logged_from_chat(tmp_path):
    db = store.connect(tmp_path / "w.db")
    d = date(2026, 12, 1)
    sid = store.log_session(db, d, "d1", False, [SetLog("incline_db_press", 1, 30, 8, False)])  # 对话框记的
    sid2, changed = store.save_session(db, d, "d1", False, [SetLog("cable_fly", 1, 15, 12, False)])  # 网页只交了夹胸
    assert sid2 == sid and changed
    assert {s.exercise_id for s in store.session_sets(db, sid)} == {"incline_db_press", "cable_fly"}
    assert store.save_session(db, d, "d1", False, [SetLog("cable_fly", 1, 15, 12, False)]) == (sid, False)  # 重存不算变


def test_route_skips_week_head_with_impossible_date():
    weeks, _, _ = route._scan("## 第1周 ｜ 开头 ｜ 2026-12-01\n- code:py01\n## 第2周 ｜ 写错 ｜ 2026-02-30\n- code:py02\n")
    assert [w["start"] for w in weeks] == ["2026-12-01"]


def test_map_merge_without_start():
    old = {"savedAt": "2026-11-20T10:00:00+00:00", "progress": {"done": {"a": True}}}
    new = {"savedAt": "2026-11-21T10:00:00+00:00", "progress": {"done": {"b": True}}}
    m = map_sync.merge(old, new)  # 以前两边都没 start 时 min() 抛 ValueError
    assert m["progress"]["start"] is None and m["progress"]["done"] == {"a": True, "b": True}
