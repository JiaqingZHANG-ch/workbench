from datetime import date

import pytest
from fastapi.testclient import TestClient

from workbench import api, log, progress
from workbench.config import Config
from workbench.gym import store


def _cfg(tmp_path):
    (tmp_path / "courses").mkdir(exist_ok=True)
    return Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses", tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def test_streak_counts_days_with_done_and_current_run(tmp_path):
    db = log.connect(tmp_path / "log.db")
    for d in ("2026-11-20", "2026-11-25", "2026-11-26", "2026-11-26", "2026-11-27"):
        log.add(db, "done", "x" + d + str(db.total_changes), date.fromisoformat(d))
    log.add(db, "question", "没懂", date(2026, 11, 24))  # 问题不算坚持
    s = progress.streak(db, date(2026, 11, 27), weeks=2)
    assert s["days"][0]["date"] == "2026-11-16"  # 从两周前的周一开始，格子按周对齐
    assert s["days"][-1] == {"date": "2026-11-27", "n": 1}
    assert {d["date"]: d["n"] for d in s["days"]}["2026-11-26"] == 2
    assert s["current"] == 3 and s["best"] == 3
    assert (s["this_week"], s["last_week"]) == (4, 1)  # 本周一到今天打勾几件 vs 上周同一段


def test_streak_today_not_yet_done_keeps_yesterdays_run(tmp_path):
    db = log.connect(tmp_path / "log.db")
    log.add(db, "done", "a", date(2026, 11, 26))
    assert progress.streak(db, date(2026, 11, 27))["current"] == 1


def test_gym_weeks_counts_sessions_per_monday(tmp_path):
    db = store.connect(tmp_path / "w.db")
    for d, k in (("2026-11-24", "d1"), ("2026-11-26", "d2"), ("2026-11-12", "d1")):
        store.save_session(db, date.fromisoformat(d), k, False, [store.SetLog("bench", 1, 40, 8, False)])
    w = progress.gym_weeks(db, date(2026, 11, 27), weeks=3)
    assert w == [{"week": "2026-11-09", "n": 1}, {"week": "2026-11-16", "n": 0}, {"week": "2026-11-23", "n": 2}]


def test_progress_api_has_no_health_after_apple_watch_removed(tmp_path, monkeypatch):
    # 11-28 用户取消了 Apple Watch 数据：收数接口和 progress 里的 health 一起去掉
    cfg = _cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    assert c.post("/api/health", json={"steps": 1234}).status_code in (404, 405)
    assert set(c.get("/api/progress").json()) == {"streak", "gym"}
