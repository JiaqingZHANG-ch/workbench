"""12-22 两个旧问题的后端：撤销的组在数据库和 Obsidian 里都没有；补存昨天不搅乱今天。"""
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config
from workbench.gym import plan, store
from workbench.gym.store import SetLog

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)


@pytest.fixture
def app(tmp_path, monkeypatch):
    v = tmp_path / "库"
    (v / ".obsidian").mkdir(parents=True)
    cfg = Config(tmp_path / "s.json", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", vault_dir=v, map_progress_json=tmp_path / "mp.json")
    (tmp_path / "s.json").write_text(json.dumps({"updated": "x", "days": {}}), encoding="utf-8")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    note = v / "01-每日" / "健身记录" / f"{TODAY:%Y-%m}｜健身记录.md"
    return TestClient(api.app), store.connect(cfg.db_path), note, cfg


def rows(*reps, ex="lat_pulldown"):
    return [{"exercise_id": ex, "set_no": i, "weight": 40, "reps": r} for i, r in enumerate(reps, 1)]


def log(c, sets, day=TODAY, kind="d2", **more):
    return c.post("/api/gym/log", json={"day": day.isoformat(), "kind": kind, "sets": sets, **more})


def test_undo_last_set_leaves_nothing_in_db_or_note(app):
    c, db, note, _ = app
    note.parent.mkdir(parents=True)
    note.write_text("# 我的笔记\n\n手写的一行\n", encoding="utf-8")
    assert log(c, rows(10)).status_code == 200
    assert "高位下拉" in note.read_text(encoding="utf-8")
    assert log(c, [], cleared=["lat_pulldown"], seen=rows(10)).status_code == 200
    assert db.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0  # 空的一节会被当成练过，轮转就错了
    assert note.read_text(encoding="utf-8").rstrip("\n") == "# 我的笔记\n\n手写的一行"
    assert log(c, []).status_code == 400  # 什么都没交还是不收


def test_undo_keeps_other_sets_and_restores_next_weight(app):
    c, db, note, cfg = app
    old, row = TODAY - timedelta(days=7), "seated_cable_row"
    kg = lambda: next(p["a"]["weight"] for p in plan.next_session(cfg, db, TODAY + timedelta(days=1), "d2")["pairs"] if p["a"]["id"] == row)  # noqa: E731
    log(c, rows(10, 10, 10, ex=row), day=old)
    want = kg()
    log(c, rows(8, ex="db_curl"))
    wrong = [{**rows(12, ex=row)[0], "weight": 65}]
    log(c, wrong)
    assert kg() != want  # 记错的那组确实会带偏建议
    assert log(c, [], cleared=[row], seen=wrong).status_code == 200
    assert [s.exercise_id for s in store.session_sets(db, store.sessions_on(db, TODAY)[0][0])] == ["db_curl"]
    text = note.read_text(encoding="utf-8")
    assert "65kg" not in text and "哑铃弯举" in text
    assert kg() == want  # 撤掉的那组不影响下次建议


def test_undo_refused_when_another_device_logged_meanwhile(app):
    c, db, _, _ = app
    log(c, rows(10))
    log(c, rows(10, 9))  # 别的设备
    assert log(c, [], cleared=["lat_pulldown"], seen=rows(10)).status_code == 409
    assert [s.reps for s in store.session_sets(db, store.sessions_on(db, TODAY)[0][0])] == [10, 9]
    assert log(c, rows(9), seen=rows(10, 9)).status_code == 200


def test_day_endpoint_gives_that_day_only(app):
    c, _, _, _ = app
    log(c, rows(10, 9), day=YESTERDAY)
    log(c, rows(7), kind="d3")
    r = c.get("/api/gym/day", params={"day": YESTERDAY.isoformat()}).json()
    assert r == {"on": YESTERDAY.isoformat(), "deload": False, "saved": {"d2": rows(10, 9)}}
    assert c.get("/api/gym/day?day=x").status_code == 422


def test_emptied_session_id_can_be_reused_safely(app):
    c, db, _, _ = app
    log(c, rows(10))
    sid = store.sessions_on(db, TODAY)[0][0]
    store.save_feedback(db, sid, 9, "tired")
    with db:
        store.add_coach_edit(db, None, "d2", {"msg": 1, "why": "x"})
    log(c, [], cleared=["lat_pulldown"], seen=rows(10))
    log(c, rows(8))
    new = store.sessions_on(db, TODAY)[0][0]
    assert new == sid  # SQLite 会把删掉的最大号再用一次
    assert db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 0  # 旧反馈不挂到新的一节上
    assert store.coach_edit(db, TODAY, TODAY, "d2", new)  # 改动给「下一次」：撤空的那节不算一次


def test_saving_yesterday_late_does_not_use_up_todays_coach_edit(app):
    c, db, _, _ = app
    log(c, rows(10), day=TODAY - timedelta(days=5), kind="d1")
    with db:
        store.add_coach_edit(db, None, "d2", {"msg": 1, "why": "x"})  # 今天早上教练改了下一次 d2
    log(c, rows(10), day=YESTERDAY)
    assert store.coach_edit(db, TODAY, TODAY, "d2", None) and store.coach_edited(db, TODAY)
    log(c, rows(10))
    store.finish(db, TODAY)
    assert store.coach_edit(db, TODAY, TODAY, "d2", None) is None  # 今天练完才算用掉


def test_saving_yesterday_late_keeps_today_open(app):
    c, db, _, cfg = app
    log(c, rows(8, ex="smith_squat"), kind="d3")
    log(c, rows(10, 9), day=YESTERDAY)
    r = plan.next_session(cfg, db, TODAY)
    assert (r["day"], r["kind"], r["open"]["n"]) == (TODAY.isoformat(), "d3", 1)
    assert r["rotation"]["last_done"] == "d2"
