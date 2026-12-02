"""减脂目标工程的规则（spec 2026-11-29「规则」「今天的四个环」）。数据都是编的，库都在 tmp_path。"""
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config
from workbench.gym import body, store

START = date(2026, 11, 29)  # 周日
GOAL = {"height_cm": 183, "age": 25, "sex": "male", "start_day": "2026-11-29", "start_kg": 90,
        "target_lo": 75, "target_hi": 80, "end_day": "2027-05-31", "bottle_ml": 500}


@pytest.fixture
def db(tmp_path):
    d = body.connect(tmp_path / "w.db")
    body.set_goal(d, GOAL)
    return d


def make_cfg(tmp_path, gym_today: date | None = None, vault=None) -> Config:
    days = {gym_today.isoformat(): {"rows": [["18:00", "19:30", "健身 · 胸", "x"]]}} if gym_today else {}
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"updated": "2026-11-29T06:00:00+01:00", "days": days}), encoding="utf-8")
    return Config(f, tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", vault_dir=vault, map_progress_json=tmp_path / "mp.json")


def daily(db, day, metric, value):
    with db:
        db.execute("INSERT OR REPLACE INTO health_daily VALUES(?,?,?)", (day.isoformat(), metric, value))


def test_goal_roundtrip_and_missing(tmp_path):
    d = body.connect(tmp_path / "x.db")
    assert body.get_goal(d) is None
    body.set_goal(d, {**GOAL, "start_day": START})  # pydantic 给的是 date，也收
    assert body.get_goal(d) == {**GOAL, "start_kg": 90.0, "height_cm": 183.0, "target_lo": 75.0, "target_hi": 80.0}
    body.set_goal(d, {**GOAL, "bottle_ml": 750})  # 只有一行，改目标是覆盖
    assert body.get_goal(d)["bottle_ml"] == 750


def test_plan_line_goes_to_mid_and_clamps():
    end = date(2027, 5, 31)
    assert body.expected_kg(GOAL, START) == 90
    assert body.expected_kg(GOAL, end) == pytest.approx(77.5)
    assert body.expected_kg(GOAL, START - timedelta(days=10)) == 90
    assert body.expected_kg(GOAL, end + timedelta(days=10)) == pytest.approx(77.5)
    even = {**GOAL, "end_day": "2027-05-30"}  # 182 天，正好一半是第 91 天
    assert body.expected_kg(even, START + timedelta(days=91)) == pytest.approx(83.75)


def test_bmr_uses_start_data():
    assert body.bmr(GOAL, 90) == 1923.75
    assert body.bmr({**GOAL, "sex": "female"}, 90) == 1923.75 - 166


def test_trend_needs_three_points_over_14_days():
    t = START + timedelta(days=28)
    assert body.trend([], t) is None
    assert body.trend([(t - timedelta(days=14), 90), (t, 89)], t) is None  # 只有两次
    assert body.trend([(t - timedelta(days=10), 90), (t - timedelta(days=5), 89.5), (t, 89)], t) is None  # 跨不到 14 天
    pts = [(t - timedelta(days=14), 90), (t - timedelta(days=7), 89.5), (t, 89)]
    assert body.trend(pts, t) == pytest.approx(0.5)
    old = [(t - timedelta(days=60), 100)]  # 28 天以前的不算
    assert body.trend(old + pts, t) == pytest.approx(0.5)


def test_status_three_states_and_nodata(tmp_path, db):
    cfg = make_cfg(tmp_path)
    t = START + timedelta(days=7)
    assert body.summary(db, cfg, t)["status"]["state"] == "nodata"
    exp = body.expected_kg(GOAL, t)
    for kg, state in ((exp + 0.4, "on"), (exp - 0.6, "ahead"), (exp + 0.6, "behind")):
        body.log_weight(db, t, round(kg, 1))
        assert body.summary(db, cfg, t)["status"]["state"] == state, kg


def test_latest_ignores_weights_before_goal_start(db):
    # 健康 App 补传来的旧体重（起点之前）不能当成「最新体重」，否则一设目标就显示「已减 −2 kg」
    body.log_weight(db, date(2026, 10, 30), 92, "health")
    assert body.latest_kg(db, body.get_goal(db)) == 90
    body.log_weight(db, START + timedelta(days=7), 89.4)
    assert body.latest_kg(db, body.get_goal(db)) == 89.4


def test_targets_without_watch(db):
    t = body.targets(db, body.get_goal(db), START)
    assert (t["kcal"], t["protein_g"], t["water_ml"], t["tdee"], t["basis"]) == (2400, 160, 2500, 2886, "estimate")
    assert t["adjust_total"] == 0 and "按一周练三次估" in t["reasons"][0]
    assert body.targets(db, body.get_goal(db), START, gym_day=True)["water_ml"] == 3000


def test_targets_with_watch_and_floor(db):
    for i in range(1, 5):  # 昨天往前 4 天有活动
        daily(db, START - timedelta(days=i), "active_kcal", 800)
    t = body.targets(db, body.get_goal(db), START)
    # Apple 的总消耗 = 静息 + 活动，不再乘 1.1：1923.75+800=2724，−500=2224→2200
    assert t["basis"] == "watch" and t["tdee"] == 2724 and t["kcal"] == 2200
    with db:
        db.execute("INSERT INTO body_adjust VALUES('2026-11-16','2026-11-16',-600,'x')")
    assert body.targets(db, body.get_goal(db), START)["kcal"] == 1950  # 下限：BMR 向上取到 50


def test_health_weight_never_overrides_manual(db):
    assert body.log_weight(db, START, 89.6) is True
    assert body.log_weight(db, START, 89.6) is False  # 一样的不算改
    assert body.log_weight(db, START, 88.0, "health") is False
    assert db.execute("SELECT kg, source FROM body_weight").fetchall() == [(89.6, "manual")]
    d2 = START + timedelta(days=1)
    assert body.log_weight(db, d2, 89.0, "health") is True
    assert body.log_weight(db, d2, 89.2) is True  # 手动的盖掉 health
    assert db.execute("SELECT kg, source FROM body_weight WHERE day=?", (d2.isoformat(),)).fetchone() == (89.2, "manual")


def _weigh(db, t, kgs):
    for i, kg in enumerate(kgs):  # 每周一次，最后一次是 t
        body.log_weight(db, t - timedelta(days=7 * (len(kgs) - 1 - i)), kg)


def test_adjust_slow_once_per_week(db):
    t = START + timedelta(days=20)  # 周六
    _weigh(db, t, [90, 90, 90])
    a = body.maybe_adjust(db, t)
    assert a["delta"] == -150 and "比计划慢" in a["reason"] and a["week"] == "2026-12-14"
    assert body.maybe_adjust(db, t + timedelta(days=1)) is None  # 同一周（周日）再称一次也不动
    assert body.targets(db, body.get_goal(db), t)["adjust_total"] == -150


def test_adjust_fast_and_limits(db):
    t = START + timedelta(days=21)
    _weigh(db, t, [90, 88.5, 87])  # 每周掉 1.5 kg > 87×1%
    with db:
        db.execute("INSERT INTO body_adjust VALUES('2026-12-07','2026-12-07',150,'x')")
    a = body.maybe_adjust(db, t)
    assert a["delta"] == 150 and "太快" in a["reason"]
    assert body.maybe_adjust(db, t + timedelta(days=7)) is None  # 累计已到 +300


def test_adjust_slow_stops_at_minus_600(db):
    t = START + timedelta(days=21)
    _weigh(db, t, [90, 90, 90])
    with db:
        db.execute("INSERT INTO body_adjust VALUES('2026-12-07','2026-12-07',-600,'x')")
    assert body.maybe_adjust(db, t) is None


def test_adjust_needs_goal_and_trend(tmp_path, db):
    assert body.maybe_adjust(db, START) is None  # 没称过
    assert body.maybe_adjust(body.connect(tmp_path / "empty.db"), START) is None  # 没目标


def test_water_add_and_undo(db):
    assert body.undo_water(db, START) == 0  # 当天没有也不报错
    assert body.add_water(db, START, 500) == 500
    assert body.add_water(db, START, 500) == 1000
    assert body.add_water(db, START + timedelta(days=1), 500) == 500
    assert body.undo_water(db, START) == 500


def test_rings_without_data(tmp_path, db):
    r = body.rings(db, make_cfg(tmp_path), body.get_goal(db), START)
    assert r["activity"]["done"] is None and r["sleep"]["done"] is None
    assert r["activity"]["target"] == 400 and r["sleep"]["target"] == 450
    assert r["training"] == {"value": 0, "target": 0, "done": True, "state": "rest"}
    assert r["water"] == {"value": 0, "target": 2500, "done": False, "state": "todo"}


def test_rings_with_data(tmp_path, db):
    cfg = make_cfg(tmp_path, gym_today=START)
    daily(db, START - timedelta(days=2), "move_goal", 500)
    daily(db, START, "active_kcal", 450)
    daily(db, START, "sleep_min", 430)
    r = body.rings(db, cfg, body.get_goal(db), START)
    assert r["training"]["state"] == "todo" and r["training"]["done"] is False
    assert r["activity"] == {"value": 450, "target": 500, "done": False, "state": "todo"}
    assert r["sleep"]["done"] is True and body.sleep_minutes(db, START) == 430
    assert r["water"]["target"] == 3000
    store.log_session(db, START, "d1", False, [])
    assert body.rings(db, cfg, body.get_goal(db), START)["training"]["done"] is False  # 12-01：记了组还没点结束
    store.finish(db, START)
    assert body.rings(db, cfg, body.get_goal(db), START)["training"]["done"] is True


def test_recompute_daily_from_samples_is_idempotent(db):
    rows = [("a", "steps", "2026-11-28T12:00:00+00:00", "2026-11-28T12:10:00+00:00", 3000),
            ("b", "steps", "2026-11-28T13:00:00+00:00", "2026-11-28T13:10:00+00:00", 2000),
            ("c", "sleep_min", "2026-11-28T23:30:00+00:00", "2026-11-29T06:30:00+00:00", 420),  # 归到醒来那天
            ("d", "resting_hr", "2026-11-28T12:00:00+00:00", "2026-11-28T12:00:00+00:00", 60),
            ("e", "resting_hr", "2026-11-28T14:00:00+00:00", "2026-11-28T14:00:00+00:00", 64)]
    with db:
        db.executemany("INSERT INTO health_samples VALUES(?,?,?,?,?)", rows)
    days = {date(2026, 11, 28), START}
    body.recompute_daily(db, days)
    body.recompute_daily(db, days)
    got = dict(((d, m), v) for d, m, v in db.execute("SELECT * FROM health_daily"))
    assert got == {("2026-11-28", "steps"): 5000, ("2026-11-28", "resting_hr"): 62, ("2026-11-29", "sleep_min"): 420}


def test_summary_without_goal_is_json(tmp_path):
    s = body.summary(body.connect(tmp_path / "w.db"), make_cfg(tmp_path), START)
    assert s["goal"] is None and s["weights"] == []
    json.dumps(s)


def test_summary_with_goal(tmp_path, db):
    body.log_weight(db, START + timedelta(days=7), 89.0)
    s = body.summary(db, make_cfg(tmp_path), START + timedelta(days=7))
    json.dumps(s)
    assert s["weights"] == [{"day": "2026-12-06", "kg": 89.0, "source": "manual"}]
    assert s["lost"] == 1.0 and s["progress"] == pytest.approx(0.08)
    assert s["plan"]["rate"] == pytest.approx(0.478, abs=0.001) and s["trend"] is None
    assert s["targets"]["protein_g"] == 160 and set(s["rings"]) == {"training", "activity", "sleep", "water"}
    assert s["adjusts"] == []


@pytest.fixture
def client(tmp_path, monkeypatch):
    v = tmp_path / "库"
    (v / ".obsidian").mkdir(parents=True)
    cfg = make_cfg(tmp_path, vault=v)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    return TestClient(api.app), v


def test_api_first_open_then_goal_weight_water(client):
    c, v = client
    s = c.get("/api/body")
    assert s.status_code == 200 and s.json()["goal"] is None
    assert c.post("/api/body/water").status_code == 400  # 没目标不知道一瓶多少
    assert c.put("/api/body/goal", json=GOAL).status_code == 200
    assert c.get("/api/body").json()["goal"]["start_kg"] == 90
    today = date.today().isoformat()
    assert c.post("/api/body/weight", json={"day": today, "kg": 89.4}).status_code == 200
    assert c.get("/api/body").json()["weights"][-1] == {"day": today, "kg": 89.4, "source": "manual"}
    note = v / "01-每日" / "健身记录" / f"{date.today():%Y-%m}｜健身记录.md"
    assert "89.4" in note.read_text(encoding="utf-8")
    assert c.post("/api/body/water/undo").json()["ml"] == 0
    assert c.post("/api/body/water").json()["ml"] == 500
    assert c.post("/api/body/water/undo").json()["ml"] == 0


@pytest.mark.parametrize("bad", [{"height_cm": 100}, {"age": 5}, {"start_kg": 300}, {"bottle_ml": 50},
                                 {"target_lo": 82}, {"end_day": "2026-11-29"}, {"sex": "x"}])
def test_api_goal_validation(client, bad):
    c, _ = client
    assert c.put("/api/body/goal", json={**GOAL, **bad}).status_code in (400, 422)
    assert c.get("/api/body").json()["goal"] is None


def test_api_weight_range(client):
    c, _ = client
    assert c.post("/api/body/weight", json={"day": "2026-11-29", "kg": 20}).status_code == 422
    assert c.post("/api/body/weight", json={"day": "2026-11-29", "kg": 251}).status_code == 422


# ---- 11-29 终审修复 ----
def test_api_goal_start_must_be_above_target_mid(client):
    c, _ = client
    for start in (77.5, 76):  # 正好在中间：进度除以 0；比中间轻：计划是反的
        r = c.put("/api/body/goal", json={**GOAL, "start_kg": start})
        assert r.status_code == 400 and r.json()["detail"] == "起点体重要比目标中间值重"
    assert c.get("/api/body").json()["goal"] is None


def test_summary_survives_bad_goal_rows(tmp_path, db):
    body.set_goal(db, {**GOAL, "start_kg": 77.5})  # 接口挡住了，但库里已有的旧行不能让 /api/body 报 500
    s = body.summary(db, make_cfg(tmp_path), START)
    assert s["progress"] == 0 and s["plan"]["rate"] == 0
    body.set_goal(db, {**GOAL, "end_day": GOAL["start_day"]})
    s = body.summary(db, make_cfg(tmp_path), START)
    assert s["plan"]["rate"] == 0 and s["plan"]["expected_today"] == 77.5


def test_overlapping_sleep_from_two_sources_is_merged(db):
    rows = [("w", "sleep_min", "2026-11-28T23:00:00+00:00", "2026-11-29T06:00:00+00:00", 420),   # Watch
            ("a", "sleep_min", "2026-11-28T23:30:00+00:00", "2026-11-29T06:30:00+00:00", 420),   # AutoSleep 同一晚
            ("n", "sleep_min", "2026-11-29T10:00:00+00:00", "2026-11-29T10:30:00+00:00", 30)]    # 早上补的一觉
    with db:
        db.executemany("INSERT INTO health_samples VALUES(?,?,?,?,?)", rows)
    day = body.sample_day("sleep_min", rows[0][2], rows[0][3])
    body.recompute_daily(db, {day})
    assert body.sleep_minutes(db, day) == 450 + 30


def test_recompute_daily_does_not_rewrite_unchanged_rows(db):
    with db:
        db.execute("INSERT INTO health_samples VALUES('a','steps','2026-11-28T12:00:00+00:00','2026-11-28T12:00:00+00:00',3000)")
    days = {body.sample_day("steps", "2026-11-28T12:00:00+00:00", "")}
    body.recompute_daily(db, days)
    before = db.total_changes
    body.recompute_daily(db, days)  # 重发没变：不碰库文件，免得页面跟着重画
    assert db.total_changes == before


def test_pre_goal_weights_do_not_drive_adjust_trend_or_chart(tmp_path, db):
    for n in (21, 14, 7):  # 设目标前 Apple 健康补传进来的、一直没变的体重
        body.log_weight(db, START - timedelta(days=n), 90.0, "health")
    t = START + timedelta(days=6)
    body.log_weight(db, t, 89.5)
    assert body.maybe_adjust(db, t) is None  # 以前：拿设目标前的平稳几周算出「比计划慢」，第一周就 −150
    s = body.summary(db, make_cfg(tmp_path), t)
    assert s["trend"] is None and [w["day"] for w in s["weights"]] == [t.isoformat()]


def test_api_weight_rejects_future_day(client):
    c, _ = client
    c.put("/api/body/goal", json=GOAL)
    r = c.post("/api/body/weight", json={"day": (date.today() + timedelta(days=1)).isoformat(), "kg": 70})
    assert r.status_code == 400 and r.json()["detail"] == "不能记以后的体重"
    assert c.get("/api/body").json()["weights"] == []


def test_new_start_day_clears_old_adjustments(db):
    with db:
        db.execute("INSERT INTO body_adjust VALUES('2026-12-07','2026-12-07',-450,'x')")
    body.set_goal(db, {**GOAL, "bottle_ml": 750})  # 起点没变：调整还算数
    assert db.execute("SELECT COUNT(*) FROM body_adjust").fetchone()[0] == 1
    body.set_goal(db, {**GOAL, "start_day": "2027-01-04", "end_day": "2027-06-30"})  # 重新开始：旧调整属于旧计划
    assert db.execute("SELECT COUNT(*) FROM body_adjust").fetchone()[0] == 0
