from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from workbench import api, freereps
from workbench.config import Config
from workbench.gym import body


def hk(*a) -> str:
    """本机时间 → FreeReps App 发来的 `yyyy-MM-dd HH:mm:ss Z`。"""
    return datetime(*a).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def bucket(t, qty):
    return {"date": t, "qty": qty, "source_bundle": "com.apple.health", "source_name": "Apple Health"}


def stage(sid, value, a, b):
    return {"id": sid, "type": "HKCategoryTypeIdentifierSleepAnalysis", "value": value, "value_label": "x",
            "start_date": a, "end_date": b, "source": "Apple Watch"}


PAYLOAD = {"data": {
    "metrics": [
        {"name": "step_count", "units": "count", "data": [
            bucket(hk(2026, 11, 27, 10), 3000), bucket(hk(2026, 11, 27, 15), 2000), bucket(hk(2026, 11, 28, 9), 4000)]},
        {"name": "active_energy", "units": "kcal", "data": [bucket(hk(2026, 11, 28, 12), 100)]},
        {"name": "resting_heart_rate", "units": "bpm", "data": [
            {"date": hk(2026, 11, 28, 8), "qty": 60, "source_uuid": "R1"},
            {"date": hk(2026, 11, 28, 20), "qty": 64, "source_uuid": "R2"}]},
        {"name": "weight_body_mass", "units": "kg", "data": [{"date": hk(2026, 11, 28, 7), "qty": 89.43, "source_uuid": "W1"}]},
        {"name": "heart_rate", "units": "bpm", "data": [{"date": hk(2026, 11, 28, 7), "Min": 50, "Avg": 60, "Max": 70}]},
    ],
    # 一晚跨午夜：第一段 core 在午夜前就结束了，也要归到醒来那天
    "category_samples": [
        stage("S0", 0, hk(2026, 11, 28, 23, 0), hk(2026, 11, 28, 23, 10)),   # 在床上，不算
        stage("S1", 3, hk(2026, 11, 28, 23, 10), hk(2026, 11, 28, 23, 50)),  # 40
        stage("S2", 4, hk(2026, 11, 28, 23, 50), hk(2026, 11, 29, 0, 40)),   # 50
        stage("S3", 2, hk(2026, 11, 29, 0, 40), hk(2026, 11, 29, 0, 50)),    # 醒着，不算
        stage("S4", 5, hk(2026, 11, 29, 0, 50), hk(2026, 11, 29, 7, 0)),     # 370
        {"id": "M1", "type": "HKCategoryTypeIdentifierMindfulSession", "value": 0,
         "start_date": hk(2026, 11, 28, 9), "end_date": hk(2026, 11, 28, 9, 10), "source": "x"},
    ],
    "workouts": [{"id": "WK1", "name": "Traditional Strength Training", "start": hk(2026, 11, 28, 18),
                  "end": hk(2026, 11, 28, 19), "duration": 3600, "activeEnergyBurned": {"qty": 300, "units": "kcal"},
                  "heartRate": {"min": {"qty": 90, "units": "bpm"}, "avg": {"qty": 120, "units": "bpm"},
                                "max": {"qty": 150, "units": "bpm"}}}],
    "activity_summaries": [{"date": "2026-11-28", "active_energy": 450, "active_energy_goal": 500, "exercise_time": 35,
                            "exercise_time_goal": 30, "stand_hours": 10, "stand_hours_goal": 12}],
    "ecg_recordings": [{"id": "E1", "classification": "Sinus Rhythm", "start_date": hk(2026, 11, 28, 9), "source": "x"}],
}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    cfg = Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(freereps, "load_config", lambda: cfg)
    c = TestClient(api.app)
    c.db_path = cfg.db_path
    return c


def test_every_visit_is_logged_next_to_the_db(client):
    # 排查「手机到底来没来过」只能靠这一行：App 没新数据时 ingest 也是空的
    client.get("/api/v1/version")
    client.post("/api/v1/ingest/", json={"data": {}})
    lines = (client.db_path.parent / "freereps.log").read_text(encoding="utf-8").splitlines()
    assert [l.split(" ", 1)[1] for l in lines] == ["GET /api/v1/version", "POST /api/v1/ingest/"]


def daily(path):
    db = body.connect(path)
    return {(d, m): v for d, m, v in db.execute("SELECT day, metric, value FROM health_daily")}


def test_ingest_payload_into_daily_weight_workout(client):
    r = client.post("/api/v1/ingest/", json=PAYLOAD, headers={"X-FreeReps-Client": "freereps-ios"})
    assert r.status_code == 200
    res = r.json()
    assert res["metrics_received"] == 8 and res["metrics_skipped"] == 2  # heart_rate 没开；ECG 收下不存
    assert res["workouts_inserted"] == 1 and res["category_samples_inserted"] == 3
    assert daily(client.db_path) == {
        ("2026-11-27", "steps"): 5000,
        ("2026-11-28", "steps"): 4000, ("2026-11-28", "resting_hr"): 62,
        ("2026-11-28", "active_kcal"): 450, ("2026-11-28", "move_goal"): 500, ("2026-11-28", "exercise_min"): 35,
        ("2026-11-29", "sleep_min"): 460,
    }
    db = body.connect(client.db_path)
    assert body.weights(db) == [(date(2026, 11, 28), 89.4, "health")]
    assert db.execute("SELECT id, name, duration_s, kcal, avg_hr FROM health_workouts").fetchall() == [
        ("WK1", "Traditional Strength Training", 3600, 300, 120)]


def test_resend_does_not_double(client):
    client.post("/api/v1/ingest/", json=PAYLOAD)
    first = daily(client.db_path)
    n = body.connect(client.db_path).execute("SELECT COUNT(*) FROM health_samples").fetchone()[0]
    res = client.post("/api/v1/ingest", json=PAYLOAD).json()  # 不带斜杠也收
    assert res["metrics_inserted"] == 0 and res["category_samples_inserted"] == 0
    assert daily(client.db_path) == first
    assert body.connect(client.db_path).execute("SELECT COUNT(*) FROM health_samples").fetchone()[0] == n
    # 这一小时后来走得更多：同一格重发是替换，不是再加一份
    again = {"data": {"metrics": [{"name": "step_count", "units": "count", "data": [bucket(hk(2026, 11, 28, 9), 4500)]}]}}
    assert client.post("/api/v1/ingest/", json=again).json()["metrics_inserted"] == 1
    assert daily(client.db_path)[("2026-11-28", "steps")] == 4500


def test_utc_timestamps_go_to_local_day(client):
    t = datetime(2026, 11, 28, 23, 30, tzinfo=timezone.utc)
    p = {"data": {"metrics": [{"name": "step_count", "units": "count", "data": [bucket("2026-11-28 23:30:00 +0000", 100)]}]}}
    client.post("/api/v1/ingest/", json=p)
    assert daily(client.db_path) == {(t.astimezone().date().isoformat(), "steps"): 100}


def test_health_weight_runs_adjust_and_skips_bad_points(client, monkeypatch):
    calls = []
    monkeypatch.setattr(body, "maybe_adjust", lambda db, today: calls.append(today))
    p = {"data": {"metrics": [{"name": "weight_body_mass", "units": "kg", "data": [
        {"date": hk(2026, 11, 28, 7), "qty": 90.0}, {"date": hk(2026, 11, 28, 21), "qty": 89.0},  # 同一天取最后一次
        {"date": "昨天", "qty": 88}, {"date": hk(2026, 11, 27, 7), "qty": 500}]}]}}
    res = client.post("/api/v1/ingest/", json=p).json()
    assert res["metrics_skipped"] == 2
    assert body.weights(body.connect(client.db_path)) == [(date(2026, 11, 28), 89.0, "health")]
    assert calls == [date.today()]
    client.post("/api/v1/ingest/", json=p)
    assert len(calls) == 1  # 没变就不再跑


def test_empty_and_unknown_payload_is_ok(client):
    assert client.post("/api/v1/ingest/", json={"data": {}}).json()["metrics_inserted"] == 0
    r = client.post("/api/v1/ingest/", json={"data": {"medications": [{"id": "x"}], "metrics": [{"name": "vo2_max", "data": [{}]}]}})
    assert r.status_code == 200 and r.json()["metrics_skipped"] == 2


def test_allowlist_only_six(client):
    got = client.get("/api/v1/allowlist").json()
    assert {e["metric_name"] for e in got if e["enabled"]} == {
        "weight_body_mass", "active_energy", "step_count", "resting_heart_rate", "apple_exercise_time", "sleep_analysis"}
    names = [e["metric_name"] for e in got]
    assert len(names) == len(set(names)) > 100 and "heart_rate" in names and "dietary_water" in names


def test_identity_endpoints(client):
    assert client.get("/auth/methods").status_code == 404  # App 据此知道不用登录
    assert client.get("/api/v1/version").json()["version"]
    me = client.get("/api/v1/me").json()
    assert me["display_name"] and me["auth_enabled"] is False


def rfc(s):
    assert "T" in s and (s.endswith("Z") or s[-6] in "+-"), s
    return datetime.fromisoformat(s)


def test_sync_state(client):
    empty = client.get("/api/v1/sync-state").json()
    assert empty["checkpoints"] == [] and rfc(empty["server_now"])
    client.post("/api/v1/ingest/", json=PAYLOAD)
    s = client.get("/api/v1/sync-state").json()
    cps = {(c["domain"], c.get("item", "")): c for c in s["checkpoints"]}
    assert set(cps) == {("metrics", "step_count"), ("metrics", "active_energy"), ("metrics", "resting_heart_rate"),
                        ("metrics", "weight_body_mass"), ("category_samples", ""), ("activity_summaries", ""), ("workouts", "")}
    assert rfc(cps[("metrics", "step_count")]["newest_sample"]) == datetime(2026, 11, 28, 9).astimezone()
    assert cps[("metrics", "step_count")]["row_count"] == 3 and cps[("activity_summaries", "")]["row_count"] == 1
    for c in s["checkpoints"]:
        rfc(c["newest_sample"])


# ---- 11-29 终审修复 ----
@pytest.mark.parametrize("data", [
    {"metrics": ["x"]}, {"metrics": {"name": "step_count"}}, {"metrics": [{"name": "step_count", "data": 5}]},
    {"category_samples": ["x"]}, {"category_samples": [stage("S", [1], hk(2026, 11, 28, 23), hk(2026, 11, 29, 6))]},
    {"activity_summaries": [{"date": "2026-11-28", "active_energy": "abc"}]}, {"ecg_recordings": 3}])
def test_malformed_payload_is_400_not_500(client, data):
    r = client.post("/api/v1/ingest/", json={"data": data})
    assert r.status_code == 400 and r.json()["detail"] == freereps.BAD
    assert daily(client.db_path) == {}


def test_non_finite_numbers_are_skipped(client):
    raw = ('{"data": {"metrics": [{"name": "step_count", "data": ['
           f'{{"date": "{hk(2026, 11, 28, 9)}", "qty": NaN}}, {{"date": "{hk(2026, 11, 28, 10)}", "qty": Infinity}},'
           f'{{"date": "{hk(2026, 11, 28, 11)}", "qty": 100}}]}}],'
           '"activity_summaries": [{"date": "2026-11-28", "active_energy": NaN, "exercise_time": 30}]}}')
    r = client.post("/api/v1/ingest/", content=raw, headers={"Content-Type": "application/json"})
    assert r.status_code == 200 and r.json()["metrics_skipped"] == 2
    assert daily(client.db_path) == {("2026-11-28", "steps"): 100, ("2026-11-28", "exercise_min"): 30}
    assert client.post("/api/v1/ingest/", json={"data": {"metrics": [  # 那天以后照样能收
        {"name": "step_count", "data": [bucket(hk(2026, 11, 28, 12), 50)]}]}}).status_code == 200


def test_daily_rows_are_rebuilt_in_the_same_transaction(client, monkeypatch):
    # 两个请求同时来时，B 不能在 A 读完样本、还没写汇总的空档里插进来（否则 A 会删掉 B 那一项）
    seen, real = [], body.recompute_daily
    monkeypatch.setattr(body, "recompute_daily", lambda db, days: (seen.append(db.in_transaction), real(db, days)))
    client.post("/api/v1/ingest/", json=PAYLOAD)
    assert seen == [True]
    assert daily(client.db_path)[("2026-11-28", "steps")] == 4000  # 事务确实提交了
