"""健身教练模型 W1：训练后反馈、准备度规则、计划快照、旋钮校验（docs/superpowers/specs/2026-12-12-gym-coach-w1-design.md）。"""
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config
from workbench.gym import body, coach, plan, store
from workbench.gym.store import SetLog


def d(n):
    return date(2026, 11, 23) + timedelta(days=n)


def make_cfg(tmp_path, gym_days) -> Config:
    days = {x.isoformat(): {"rows": [["18:00", "19:30", "健身", "x"]]} for x in gym_days}
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": days}), encoding="utf-8")
    return Config(f, tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def setup(tmp_path, today=d(7)):
    cfg = make_cfg(tmp_path, [today])
    db = body.connect(cfg.db_path)
    store.log_session(db, d(0), "d1", False, [SetLog("db_bench", i, 20, 10, False) for i in (1, 2, 3)])
    return cfg, db


def daily(db, day, metric, v):
    db.execute("INSERT OR REPLACE INTO health_daily VALUES(?,?,?)", (day.isoformat(), metric, v))


def items(r):
    return [x for p in r["pairs"] for x in (p["a"], p["b"]) if x]


# ---- 1. 训练后反馈 ----
def test_feedback_save_overwrite_and_due(tmp_path):
    cfg, db = setup(tmp_path)
    sid = store.log_session(db, d(6), "d2", False, [SetLog("db_bench", 1, 20, 10, False)])
    assert store.feedback_due(db, d(7)) == {"day": d(6).isoformat(), "kind": "d2"}  # 昨天练完（day < today 算完）
    store.save_feedback(db, sid, 8, "ok", "")
    store.save_feedback(db, sid, 9, "tired", "腿软")  # 再交一次覆盖
    assert store.last_feedback(db, d(7)) == {"day": d(6).isoformat(), "rpe": 9, "state": "tired", "note": "腿软"}
    assert store.feedback_due(db, d(7)) is None
    assert store.feedback_due(db, d(9)) is None  # 太久以前的不再追问


def test_feedback_api(tmp_path, monkeypatch):
    cfg, db = setup(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    assert c.post("/api/gym/feedback", json={"day": d(3).isoformat(), "state": "ok"}).status_code == 404
    assert c.post("/api/gym/feedback", json={"day": d(0).isoformat(), "state": "meh"}).status_code == 422
    assert c.post("/api/gym/feedback", json={"day": d(0).isoformat(), "rpe": 11, "state": "ok"}).status_code == 422
    assert c.post("/api/gym/feedback", json={"day": d(0).isoformat(), "rpe": 7, "state": "good", "note": "顺"}).status_code == 200
    assert store.last_feedback(db, d(1))["rpe"] == 7


# ---- 2. 准备度 ----
def test_tired_by_resting_hr(tmp_path):
    cfg, db = setup(tmp_path)
    for i in range(7):
        daily(db, d(i), "resting_hr", 60)
    daily(db, d(7), "resting_hr", 64)
    assert "tired" not in plan.next_session(cfg, db, d(7))
    daily(db, d(7), "resting_hr", 65)
    t = plan.next_session(cfg, db, d(7))["tired"]
    assert t["why"] == ["rhr"] and t["sleep_min"] is None and t["rest"] is False
    assert "静息心率 65" in t["reason"] and "每项少做一组" in t["reason"]


def test_resting_hr_needs_four_days_of_baseline(tmp_path):
    cfg, db = setup(tmp_path)
    for i in (4, 5, 6):
        daily(db, d(i), "resting_hr", 55)
    daily(db, d(7), "resting_hr", 70)
    assert "tired" not in plan.next_session(cfg, db, d(7))


def test_tired_by_feedback_and_only_recent(tmp_path):
    cfg, db = setup(tmp_path)
    sid = store.log_session(db, d(5), "d2", False, [SetLog("db_bench", 1, 20, 10, False)])
    store.save_feedback(db, sid, 9, "ok", "")
    assert plan.next_session(cfg, db, d(7))["tired"]["why"] == ["feedback"]
    cfg2 = make_cfg(tmp_path, [d(9)])
    assert "tired" not in plan.next_session(cfg2, db, d(9))  # 4 天前的反馈不算


def test_rest_after_two_bad_days_but_sleep_reason_unchanged(tmp_path):
    cfg, db = setup(tmp_path)
    daily(db, d(7), "sleep_min", 300)
    t = plan.next_session(cfg, db, d(7))["tired"]
    assert t["why"] == ["sleep"] and t["sleep_min"] == 300 and t["rest"] is False
    assert t["reason"] == "昨晚只睡了 5 小时 0 分，今天每项少做一组，重量不加"  # 原来的句子不变（i18n 靠它）
    daily(db, d(6), "sleep_min", 320)
    t = plan.next_session(cfg, db, d(7))["tired"]
    assert t["rest"] is True and "连续两天状态差" in t["reason"]


# ---- 3. 计划快照 ----
def test_snapshot_written_once(tmp_path):
    cfg, db = setup(tmp_path)
    nxt = plan.next_session(cfg, db, d(7))
    first = items(nxt)[0]
    plan.snapshot(cfg, db, d(7), nxt["kind"])
    plan.snapshot(cfg, db, d(7), nxt["kind"])
    rows = db.execute("SELECT day, kind, source, plan FROM plan_log").fetchall()
    assert len(rows) == 1 and rows[0][2] == "engine"
    snap = json.loads(rows[0][3])
    assert snap["items"][0] == {k: first[k] for k in ("id", "sets", "rep_low", "rep_high", "weight")}
    assert snap["deload"] is False and snap["tired"] == []


def test_log_api_snapshots_today_only(tmp_path, monkeypatch):
    import time_machine
    cfg, db = setup(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    with time_machine.travel(date(2026, 11, 30), tick=False):
        nxt = plan.next_session(cfg, db, d(7))
        s = [{"exercise_id": items(nxt)[0]["id"], "set_no": 1, "weight": 20, "reps": 10}]
        assert c.post("/api/gym/log", json={"day": d(6).isoformat(), "kind": "d2", "sets": s}).status_code == 200
        assert db.execute("SELECT COUNT(*) FROM plan_log").fetchone()[0] == 0  # 补记昨天的：没有当时的处方
        assert c.post("/api/gym/log", json={"day": d(7).isoformat(), "kind": nxt["kind"], "sets": s}).status_code == 200
        assert c.post("/api/gym/log", json={"day": d(7).isoformat(), "kind": nxt["kind"], "sets": s * 1}).status_code == 200
    assert db.execute("SELECT kind FROM plan_log").fetchall() == [(nxt["kind"],)]


# ---- 4. 旋钮 ----
def test_schema_is_json():
    s = json.loads(json.dumps(coach.SCHEMA))
    assert s["type"] == "object" and set(s["required"]) >= {"rationale"}


def _k(**kw):
    return {"drop_one_set": False, "deload_now": False, "priority": {}, "swaps": [], "rationale": "示例", "ask": None, **kw}


def test_type_errors_rejected(tmp_path):
    cfg, db = setup(tmp_path)
    for bad in ({**_k(), "weights": {}}, _k(priority={"wings": 1}), _k(priority={"chest": 2}),
                _k(rationale=""), _k(drop_one_set="yes"), {"rationale": "x"}):
        with pytest.raises(coach.KnobError):
            coach.plan(cfg, db, d(7), bad)


def test_swap_must_be_an_alt(tmp_path):
    cfg, db = setup(tmp_path)
    base = plan.next_session(cfg, db, d(7))
    x = next(x for x in items(base) if x["alts"])
    with pytest.raises(coach.KnobError):
        coach.plan(cfg, db, d(7), _k(swaps=[{"from": x["id"], "to": "nope"}]))
    with pytest.raises(coach.KnobError):
        coach.plan(cfg, db, d(7), _k(swaps=[{"from": "nope", "to": x["alts"][0]["id"]}]))
    r = coach.plan(cfg, db, d(7), _k(swaps=[{"from": x["id"], "to": x["alts"][0]["id"]}]))
    ids = [y["id"] for y in items(r)]
    assert x["alts"][0]["id"] in ids and x["id"] not in ids
    assert r["coach"]["rationale"] == "示例"


def test_priority_plus_minus_and_bounds(tmp_path):
    cfg, db = setup(tmp_path)
    base = plan.next_session(cfg, db, d(7))
    x = next(x for x in items(base) if x["sets"] <= 3)
    m = x["primary"]
    up = coach.plan(cfg, db, d(7), _k(priority={m: 1}))
    assert all(b["sets"] == a["sets"] + 1 for a, b in zip(items(base), items(up)) if a["primary"] == m)
    assert up["minutes"] >= base["minutes"]
    down = coach.plan(cfg, db, d(7), _k(priority={m: -1}))
    assert all(b["sets"] == max(1, a["sets"] - 1) for a, b in zip(items(base), items(down)) if a["primary"] == m)
    four = next((y for y in items(base) if y["sets"] >= 4), None)
    if four:
        with pytest.raises(coach.KnobError):
            coach.plan(cfg, db, d(7), _k(priority={four["primary"]: 1}))


def test_priority_capped_by_weekly_volume(tmp_path):
    cfg, db = setup(tmp_path)
    base = plan.next_session(cfg, db, d(7))
    x = next(x for x in items(base) if x["sets"] <= 3)
    for i in range(1, 7):  # 近 4 周堆满这块肌肉：周均早就超过 20 组；记在 d(0) 之前，轮转不变
        store.log_session(db, d(-i), "d1", False, [SetLog(x["id"], n, 20, 10, False) for n in range(1, 16)])
    with pytest.raises(coach.KnobError) as e:
        coach.plan(cfg, db, d(7), _k(priority={x["primary"]: 1}))
    assert "20" in str(e.value)


def test_drop_one_set_and_deload(tmp_path):
    cfg, db = setup(tmp_path)
    base = plan.next_session(cfg, db, d(7))
    r = coach.plan(cfg, db, d(7), _k(drop_one_set=True))
    assert [y["sets"] for y in items(r)] == [max(1, a["sets"] - 1) for a in items(base)]
    daily(db, d(7), "sleep_min", 300)  # 引擎已经降过：不再叠加
    tired = plan.next_session(cfg, db, d(7))
    assert [y["sets"] for y in items(coach.plan(cfg, db, d(7), _k(drop_one_set=True)))] == [y["sets"] for y in items(tired)]
    dl = coach.plan(cfg, db, d(7), _k(deload_now=True))
    assert dl["deload"] is True


def test_no_partial_apply_when_one_knob_is_bad(tmp_path):
    cfg, db = setup(tmp_path)
    with pytest.raises(coach.KnobError) as e:
        coach.plan(cfg, db, d(7), _k(drop_one_set=True, swaps=[{"from": "nope", "to": "nope2"}]))
    assert e.value.errors
