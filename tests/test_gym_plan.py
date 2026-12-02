import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config
from workbench.gym import plan, store
from workbench.gym.rules import load_exercises
from workbench.gym.store import SetLog

MON = date(2026, 11, 23)  # 周一


def make_cfg(tmp_path, gym_days) -> Config:
    days = {d.isoformat(): {"rows": [["18:00", "19:30", "健身", "x"]]} for d in gym_days}
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": days}), encoding="utf-8")
    return Config(f, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def d(n):
    return date(2026, 11, 23 + n)


def test_next_session_counts_week(tmp_path):
    cfg = make_cfg(tmp_path, [d(0), d(2), d(4)])
    db = store.connect(cfg.db_path)
    store.log_session(db, d(0), "full_A", False, [SetLog("db_bench", 1, 20, 10, False)])
    r = plan.next_session(cfg, db, d(1))
    assert r["day"] == d(2).isoformat()
    assert r["kind"] == "d1"  # 日程只写了「健身」、上次也不是五分化的记录：从第 1 天开始
    assert (r["week"]["n"], r["week"]["done"]) == (3, 1)
    assert r["warmup"][0]["name"]


def test_no_gym_day_left(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    r = plan.next_session(cfg, db, d(3))
    assert r["day"] is None and r["pairs"] == []


def test_unavailable_substituted(tmp_path):
    cfg = make_cfg(tmp_path, [d(0), d(2)])
    db = store.connect(cfg.db_path)

    def ids():
        r = plan.next_session(cfg, db, d(0))
        return [p[s]["id"] for p in r["pairs"] for s in "ab" if p[s]]
    assert "machine_chest_press" in ids() and "db_bench" not in ids()
    store.mark_unavailable(db, "machine_chest_press")
    assert "machine_chest_press" not in ids() and "db_bench" in ids()


def test_weight_follows_history(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    first = plan.next_session(cfg, db, d(0))
    assert first["pairs"][0]["a"]["weight"] is None
    ex = first["pairs"][0]["a"]["id"]
    store.log_session(db, date(2026, 11, 16), "full_A", False, [SetLog(ex, 1, 40, 8, False)])
    r = plan.next_session(cfg, db, d(0))
    got = next(p[s] for p in r["pairs"] for s in "ab" if p[s] and p[s]["id"] == ex)
    assert got["weight"] == 40  # 默认规则：没满上限不加重


def test_volume_fractional(tmp_path):
    db = store.connect(tmp_path / "w.db")
    store.log_session(db, d(0), "full_A", False, [SetLog("db_bench", i, 20, 10, False) for i in (1, 2, 3)])
    v = plan.volume(db, d(0))
    assert v["chest"] == 3 and v["triceps"] == 1.5 and v["back"] == 0


@pytest.fixture
def client(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, [d(0)])
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    return TestClient(api.app)


@pytest.mark.parametrize("w,reps,ex", [(-1, 10, "db_bench"), (20, 101, "db_bench"), (20, 10, "nope")])
def test_log_validation(client, w, reps, ex):
    body = {"day": "2026-11-23", "kind": "d1", "deload": False,
            "sets": [{"exercise_id": ex, "set_no": 1, "weight": w, "reps": reps, "pain": False}]}
    assert client.post("/api/gym/log", json=body).status_code == 400
    assert client.post("/api/gym/unavailable", json={"exercise_id": "nope"}).status_code == 400


def test_log_ok(client):
    body = {"day": "2026-11-23", "kind": "d1", "deload": False,
            "sets": [{"exercise_id": "db_bench", "set_no": 1, "weight": 20, "reps": 10, "pain": False}]}
    assert client.post("/api/gym/log", json=body).status_code == 200
    assert "chest" in client.get("/api/gym/volume").json()
    assert client.post("/api/gym/log", json={**body, "kind": "full_A"}).status_code == 422


def test_only_bodyweight_takes_zero_kg(client):
    """训练页照 /api/gym/exercises 的器材判断能不能填 0，要和存的时候一样。"""
    moves = client.get("/api/gym/exercises").json()
    assert moves["db_bench"] == {"zh": "哑铃卧推", "fr": moves["db_bench"]["fr"], "equipment": "dumbbell"}
    for i in ("db_bench", "lat_pulldown", "smith_squat", "pull_up"):
        body = {"day": "2026-11-23", "kind": "d1", "sets": [{"exercise_id": i, "set_no": 1, "weight": 0, "reps": 10}]}
        assert client.post("/api/gym/log", json=body).status_code == (200 if moves[i]["equipment"] == "bodyweight" else 400), i


# ---- fix round 1 ----
def test_log_rejects_zero_weight_and_empty_sets(client):
    def post(sets):
        return client.post("/api/gym/log", json={"day": "2026-11-23", "kind": "d1", "deload": False, "sets": sets})
    s = lambda ex, w: {"exercise_id": ex, "set_no": 1, "weight": w, "reps": 10, "pain": False}
    assert post([s("db_bench", 0)]).status_code == 400
    assert post([]).status_code == 400
    assert post([s("hanging_knee_raise", 0)]).status_code == 200  # 自重动作可以是 0
    r = client.post("/api/gym/log", content='{"day":"2026-11-23","kind":"d1","sets":[{"exercise_id":"db_bench",'
                    '"set_no":1,"weight":Infinity,"reps":5}]}', headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_next_load_zero_weight_history_is_first_time():
    from workbench.gym.progress import next_load
    from workbench.gym.rules import Exercise, Prescription
    e = Exercise("t", "t", "t", "chest", [], "h_push", "machine", "compound", False, 5.0, "t")
    h = [[SetLog("t", 1, 0, 12, False)]] * 2
    r = next_load(e, Prescription("t", 3, 8, 12, 2), h, None)
    assert r.weight is None


def seed(db, day, ex_ids, reps=10, pain=False, kind="full_A"):
    store.log_session(db, day, kind, False, [SetLog(e, 1, 20, reps, pain) for e in ex_ids])


def week(n):  # n 周前的周一
    return MON + timedelta(days=7 * n)


def test_deload_after_six_trained_weeks_and_reset(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    for w in range(-6, 0):
        seed(db, week(w), ["db_bench"])
    assert plan.next_session(cfg, db, d(0))["deload"] is True
    cfg2 = make_cfg(tmp_path, [d(0)])
    cfg2.db_path = tmp_path / "b.db"
    db2 = store.connect(cfg2.db_path)
    for w in (-6, -5, -4, -2, -1):  # -3 周是空周：连续数从上周数到 -2 就停（2 周）
        seed(db2, week(w), ["db_bench"])
    assert plan.next_session(cfg2, db2, d(0))["deload"] is False


def test_empty_last_week_is_not_followed_by_deload(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    assert plan.next_session(cfg, db, d(0))["deload"] is False
    seed(db, week(-2), ["db_bench"])
    assert plan.next_session(cfg, db, d(0))["deload"] is False  # D7: 空周本身是减量周


@pytest.mark.parametrize("reps,want", [(5, True), (10, False)])
def test_d5_count_as_of_last_sunday(tmp_path, reps, want):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    for day in (week(-1), week(-1) + timedelta(days=1)):
        seed(db, day, ["db_bench", "lat_pulldown", "seated_cable_row"], reps=reps)
    assert plan.next_session(cfg, db, d(0))["deload"] is want


def test_pain_twice_avoids_muscle_once_keeps_it(tmp_path):
    from workbench.gym.rules import load_exercises
    ex = load_exercises()

    def chest(r):
        return [p[s]["id"] for p in r["pairs"] for s in "ab" if p[s] and ex[p[s]["id"]].primary == "chest"]
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    seed(db, d(-3), ["db_bench"], pain=True)
    assert chest(plan.next_session(cfg, db, d(0)))  # 只痛一次：还在
    seed(db, d(-2), ["db_bench"], pain=True)
    r = plan.next_session(cfg, db, d(0))
    assert chest(r) == [] and r["stopped_muscles"] == ["chest"]


# ---- final fix: deload 与进阶、痛停恢复 ----
def _ids(r):
    return [p[s]["id"] for p in r["pairs"] for s in "ab" if p[s]]


EX = load_exercises()


def _by_id(r):
    return {p[s]["id"]: p[s] for p in r["pairs"] for s in "ab" if p[s]}


def test_deload_week_does_not_add_weight(tmp_path, monkeypatch):
    # 在这一个测试里把 D1 判断临时换成"总是加重"，才看得出减量周有没有把它挡掉
    monkeypatch.setattr("workbench.gym.progress.should_add_weight", lambda *a: True)
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    ids = list(load_exercises())  # 全部动作都有历史，不管这次排到哪几个
    for w in (-2, -1):  # 只练两周：不减量，应该加重
        seed(db, week(w), ids, reps=20)  # 20 次：不低于任何动作在计划里的下限
    r = plan.next_session(cfg, db, d(0))
    loaded = lambda r: [x for x in _by_id(r).values() if EX[x["id"]].equipment != "bodyweight"]  # 自重动作不给加重
    assert r["deload"] is False and all(x["weight"] > 20 for x in loaded(r))
    db2 = store.connect(tmp_path / "b.db")
    for w in range(-6, 0):  # 练满六周：减量周，重量不变
        seed(db2, week(w), ids, reps=20)
    r = plan.next_session(cfg, db2, d(0))
    assert r["deload"] is True
    assert all(x["weight"] == 20 and "减量" in x["reason"] for x in loaded(r))


def test_deload_session_is_not_next_weeks_reference(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    ex = _ids(plan.next_session(cfg, db, d(0)))[0]
    store.log_session(db, week(-2), "full_A", False, [SetLog(ex, 1, 30, 8, False)])
    store.log_session(db, week(-1), "full_A", True, [SetLog(ex, 1, 50, 10, False)])
    r = plan.next_session(cfg, db, d(0))
    assert r["deload"] is False
    assert _by_id(r)[ex]["weight"] == 30  # 不是减量周那次的 50


def test_weeks_trained_resets_after_deload_week(tmp_path):
    db = store.connect(tmp_path / "w.db")
    for w in range(-5, 1):
        seed(db, week(w), ["db_bench"])
    assert plan._weeks_trained(db, week(1)) == 6
    store.log_session(db, week(1), "full_A", True, [SetLog("db_bench", 1, 20, 10, False)])  # 减量周
    assert plan._weeks_trained(db, week(2)) == 0


def test_no_second_deload_right_after_d5_deload(tmp_path):
    cfg = make_cfg(tmp_path, [week(2), week(3)])
    db = store.connect(cfg.db_path)
    three = ["db_bench", "lat_pulldown", "seated_cable_row"]
    for w in (0, 1):
        seed(db, week(w), three, reps=5)  # 连续两周都低于下限：D5 触发的那种记录
    assert plan.next_session(cfg, db, week(2))["deload"] is True
    store.log_session(db, week(2), "full_A", True, [SetLog(e, 1, 20, 5, False) for e in three])
    assert plan.next_session(cfg, db, week(3))["deload"] is False


def test_resume_clears_older_pain(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    seed(db, d(-4), ["db_bench"], pain=True)
    seed(db, d(-3), ["db_bench"], pain=True)
    assert plan.next_session(cfg, db, d(0))["stopped_muscles"] == ["chest"]
    store.resume(db, "chest", d(-2))
    assert plan.next_session(cfg, db, d(0))["stopped_muscles"] == []
    seed(db, d(-1), ["db_bench"], pain=True)  # 恢复之后又痛：重新从一次算起
    assert plan.next_session(cfg, db, d(0))["stopped_muscles"] == []
    seed(db, d(-1), ["db_bench"], pain=True)
    assert plan.next_session(cfg, db, d(0))["stopped_muscles"] == ["chest"]


def test_resume_endpoint(client):
    assert client.post("/api/gym/resume", json={"muscle": "nope"}).status_code == 400
    assert client.post("/api/gym/resume", json={"muscle": "chest"}).status_code == 200
    assert store.resumed(api._gym_db()) == {"chest": date.today().isoformat()}


def test_every_exercise_has_demo_cues_and_photos():
    from pathlib import Path
    from workbench.gym.rules import load_demos, load_exercises
    demos, web = load_demos(), Path(__file__).resolve().parents[1] / "web" / "img" / "ex"
    for eid in load_exercises():
        assert len(demos[eid]["cues"]) == 3, eid
        assert all((web / f"{eid}-{i}.jpg").is_file() for i in (0, 1)), eid


def test_demo_videos_are_valid_youtube_ids():
    import re
    from workbench.gym.rules import load_demos
    for eid, demo in load_demos().items():
        v = demo.get("video")
        if v is None:
            continue
        assert re.fullmatch(r"[A-Za-z0-9_-]{11}", v["yt"]), eid
        assert isinstance(v["start"], int) and not isinstance(v["start"], bool) and v["start"] >= 0, eid


# ---- 11-26 器械被占时现场换：每个动作带几个同部位的替代，替代也有自己的重量建议 ----
def test_each_item_offers_same_muscle_alternatives(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    r = plan.next_session(cfg, db, d(0))
    for x in _by_id(r).values():
        alts = x["alts"]
        assert all(a["primary"] == x["primary"] and a["id"] != x["id"] for a in alts)
        assert all(a["equipment"] for a in alts)  # 换动作时按器材分组
        assert all(a["sets"] == x["sets"] and "alts" not in a for a in alts)
    chest = next(x for x in _by_id(r).values() if x["primary"] == "chest")
    assert chest["alts"], "胸有好几个动作，至少给一个替代"


def test_alternatives_carry_own_weight_and_skip_unavailable(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    store.log_session(db, date(2026, 11, 16), "full_A", False, [SetLog("db_bench", 1, 22, 8, False)])  # 8 次：没到上限，不加重
    alts = lambda: [a for x in _by_id(plan.next_session(cfg, db, d(0))).values() for a in x["alts"]]
    assert {a["weight"] for a in alts() if a["id"] == "db_bench"} == {22}
    store.mark_unavailable(db, "db_bench")
    assert "db_bench" not in [a["id"] for a in alts()]


def test_d5_uses_split_rep_floor(tmp_path):
    # 计划给的是 [6,10]：做 7 次在范围里，不算没到下限（以前拿复合动作默认的 8 比，误判成要减量）
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    for w in (-2, -1):
        seed(db, week(w), ["incline_db_press", "pull_up", "smith_squat"], reps=7)
    assert plan.next_session(cfg, db, d(0))["deload"] is False


def test_d5_ignores_exercises_not_trained_last_week(tmp_path):
    # 很久以前换过、之后再没练的替代动作，旧的失败记录不该一直算进去
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    for w in (-4, -3):
        seed(db, week(w), ["db_bench", "lat_pulldown", "seated_cable_row"], reps=5)
    seed(db, week(-2), ["machine_chest_press"])
    seed(db, week(-1), ["machine_chest_press"])
    assert plan.next_session(cfg, db, d(0))["deload"] is False


# ---- 11-29 计划能改：换一天练、换动作列出同部位全部、估时间、计划和实际不一样时记清楚 ----
def test_kind_override_trains_that_day(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    r = plan.next_session(cfg, db, d(0), kind="d3")
    assert r["kind"] == "d3" and "腿" in r["title"]
    assert [x["kind"] for x in r["days"]] == ["d1", "d2", "d3", "d4", "d5"]
    assert plan.next_session(cfg, db, d(0))["kind"] == "d1"  # 不传就照日程轮
    r = plan.next_session(cfg, db, d(3), kind="d2")  # 这周没排了也能自己选一天，就今天练
    assert r["day"] == d(3).isoformat() and r["kind"] == "d2"
    assert plan.next_session(cfg, db, d(3))["day"] is None


def test_alts_list_every_same_muscle_exercise_practiced_first(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    ex = load_exercises()
    for k in ("d1", "d2", "d3", "d4", "d5"):
        r = plan.next_session(cfg, db, d(0), kind=k)
        planned = set(_by_id(r))
        for x in _by_id(r).values():
            want = {e.id for e in ex.values() if e.primary == x["primary"] and e.id != x["id"] and e.id not in planned}
            assert {a["id"] for a in x["alts"]} == want, (k, x["id"])
    # 练过的排前面（有自己的重量），哪怕它不是店里的「备选」
    r = plan.next_session(cfg, db, d(0), kind="d5")
    x = next(x for x in _by_id(r).values() if len(x["alts"]) >= 2)
    last = x["alts"][-1]["id"]
    store.log_session(db, date(2026, 11, 16), "d5", False, [SetLog(last, 1, 30, 8, False)])
    x2 = _by_id(plan.next_session(cfg, db, d(0), kind="d5"))[x["id"]]
    assert x2["alts"][0]["id"] == last and x2["alts"][0]["weight"] == 30


def test_pairs_carry_minutes_estimate(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    r = plan.next_session(cfg, db, d(0), kind="d5")
    assert all(p["min"] > 0 for p in r["pairs"])
    solo = next(p for p in r["pairs"] if not p["b"])
    duo = next(p for p in r["pairs"] if p["b"])
    assert duo["min"] / max(duo["a"]["sets"], duo["b"]["sets"]) > solo["min"] / solo["a"]["sets"]  # 超级组一轮更久
    assert r["minutes"] == plan.WARMUP_MIN + sum(p["min"] for p in r["pairs"])


def test_next_api_kind(client):
    assert client.get("/api/gym/next?kind=d9").status_code == 400
    assert client.get("/api/gym/next?kind=d2").json()["kind"] == "d2"


def test_log_with_swap_and_skip_writes_plan_vs_actual(tmp_path, monkeypatch):
    v = tmp_path / "库"
    (v / ".obsidian").mkdir(parents=True)
    cfg = Config(tmp_path / "s.json", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", vault_dir=v, map_progress_json=tmp_path / "mp.json")
    (tmp_path / "s.json").write_text(json.dumps({"updated": "x", "days": {}}), encoding="utf-8")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    body = {"day": "2026-11-23", "kind": "d1", "sets": [{"exercise_id": "db_bench", "set_no": 1, "weight": 20, "reps": 10}],
            "swaps": [{"planned": "incline_db_press", "actual": "db_bench"}], "skipped": ["cable_fly"]}
    assert c.post("/api/gym/log", json=body).status_code == 200
    text = (v / "01-每日" / "健身记录" / "2026-11｜健身记录.md").read_text(encoding="utf-8")
    assert "计划：上斜哑铃卧推 → 实际：哑铃卧推" in text and "跳过：龙门架夹胸" in text
    bad = {**body, "swaps": [{"planned": "nope", "actual": "db_bench"}]}
    assert c.post("/api/gym/log", json=bad).status_code == 400


def _tired_db(tmp_path, sleep):
    from workbench.gym import body
    cfg = make_cfg(tmp_path, [d(1)])
    db = body.connect(cfg.db_path)
    store.log_session(db, d(0), "d1", False, [SetLog("db_bench", i, 20, 10, False) for i in (1, 2, 3)])
    if sleep is not None:
        db.execute("INSERT INTO health_daily VALUES(?,?,?)", (d(1).isoformat(), "sleep_min", sleep))
    return cfg, db


def _items(r):
    return [x for p in r["pairs"] for x in (p["a"], p["b"]) if x]


def test_tired_when_slept_little(tmp_path):
    cfg, db = _tired_db(tmp_path, None)
    base = plan.next_session(cfg, db, d(1))
    assert "tired" not in base
    db.execute("INSERT INTO health_daily VALUES(?,?,?)", (d(1).isoformat(), "sleep_min", 300))
    r = plan.next_session(cfg, db, d(1))
    assert r["tired"]["sleep_min"] == 300 and "5 小时 0 分" in r["tired"]["reason"]
    for a, b in zip(_items(base), _items(r)):
        assert b["sets"] == max(1, a["sets"] - 1)
        if a["weight"] is not None:
            assert b["weight"] <= a["weight"]
    assert r["minutes"] <= base["minutes"]


def test_not_tired_when_enough_sleep_or_not_today(tmp_path):
    cfg, db = _tired_db(tmp_path, 400)
    assert "tired" not in plan.next_session(cfg, db, d(1))
    db.execute("UPDATE health_daily SET value=300")
    assert "tired" not in plan.next_session(cfg, db, d(0))  # 今天 d(0) 没有睡眠数据，下一节是 d(1) 不是今天


def test_tired_cap_also_changes_the_reason(tmp_path):
    from workbench.gym import body
    cfg = make_cfg(tmp_path, [d(1)])
    db = body.connect(cfg.db_path)
    store.log_session(db, d(0), "d1", False, [SetLog("one_arm_db_row", i, 30, 15, False) for i in (1, 2, 3)])  # 做满：下一节 d2 会加重
    base = {x["id"]: x for x in _items(plan.next_session(cfg, db, d(1)))}
    db.execute("INSERT INTO health_daily VALUES(?,?,?)", (d(1).isoformat(), "sleep_min", 300))
    capped = [x for x in _items(plan.next_session(cfg, db, d(1))) if x["weight"] != base[x["id"]]["weight"]]
    assert capped and all(x["reason"] == "睡得少：重量不加" for x in capped)  # 不能重量没加、旁边还写「加 2.5 kg」


def test_week_days_strip(tmp_path):
    cfg = make_cfg(tmp_path, [d(3), d(5)])
    db = store.connect(cfg.db_path)
    store.log_session(db, d(1), "d3", False, [SetLog("db_bench", 1, 20, 10, False)])
    r = plan.next_session(cfg, db, d(3))
    days = r["week"]["days"]
    assert len(days) == 7 and r["week"]["done"] == 1
    assert days[1] == {"day": d(1).isoformat(), "kind": "d3", "state": "done"}
    assert [x["state"] for x in days] == ["rest", "done", "rest", "planned", "rest", "planned", "rest"]
    assert days[3]["kind"] == r["kind"] == "d4"
    assert days[5]["kind"] == "d5"
    assert all(x["kind"] is None for x in days if x["state"] == "rest")


def test_week_days_today_done_is_not_planned(tmp_path):
    cfg = make_cfg(tmp_path, [d(3), d(5)])
    db = store.connect(cfg.db_path)
    store.log_session(db, d(3), "d3", False, [SetLog("db_bench", 1, 20, 10, False)])
    store.finish(db, d(3))  # 12-01：点了结束训练才算今天练完
    days = plan.next_session(cfg, db, d(3))["week"]["days"]
    assert days[3]["state"] == "done" and days[5]["state"] == "planned"


def test_week_days_without_future_still_present(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    days = plan.next_session(cfg, db, d(3))["week"]["days"]
    assert len(days) == 7


def test_week_days_forced_kind_keeps_today_done(tmp_path):
    cfg = make_cfg(tmp_path, [d(0)])
    db = store.connect(cfg.db_path)
    store.log_session(db, d(3), "d3", False, [SetLog("db_bench", 1, 20, 10, False)])
    store.finish(db, d(3))
    days = plan.next_session(cfg, db, d(3), kind="d2")["week"]["days"]
    assert days[3] == {"day": d(3).isoformat(), "kind": "d3", "state": "done"}
