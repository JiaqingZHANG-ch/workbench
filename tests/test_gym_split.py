"""五分化：健身页练哪天跟着日程里健身那一格走（01-每日/健身计划.md）。"""
import json
from datetime import date

import pytest

from workbench.config import Config
from workbench.gym import plan, store
from workbench.gym.rules import MUSCLES, load_demos, load_exercises, load_split, pick_day
from workbench.gym.store import SetLog
from workbench.schedule import gym_days

MON = date(2026, 11, 23)


def cfg_with(tmp_path, rows_by_day) -> Config:
    days = {d.isoformat(): {"rows": [["10:00", "12:00", t, "must"] for t in texts]} for d, texts in rows_by_day.items()}
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": days}), encoding="utf-8")
    return Config(f, tmp_path / "out", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def ids(r):
    return [p[s]["id"] for p in r["pairs"] for s in "ab" if p[s]]


def test_gym_days_skip_rows_that_only_mention_gym(tmp_path):
    cfg = cfg_with(tmp_path, {MON: ["健身：肩 + 三头 + 腹（递减组）", "自由时间：歇一会儿，收拾去健身房"],
                              date(2026, 11, 24): ["晚饭（今天不健身）"],
                              date(2026, 11, 25): ["健身（下午有空，必去）"]})
    assert gym_days(cfg, MON) == [(MON, "健身：肩 + 三头 + 腹（递减组）"), (date(2026, 11, 25), "健身（下午有空，必去）")]


@pytest.mark.parametrize("text,last,want", [
    ("健身：肩 + 三头 + 腹（递减组）", None, 4),
    ("健身：背+二头", None, 2),
    ("健身：腿", "d4", 3),
    ("健身：第 1 天", "d3", 1),
    ("健身：背 + 二头 + 肩强化", None, 5),
    ("健身（下午有空，必去）", "d4", 5),  # 没写部位：接着上次练到的那天
    ("健身（下午有空，必去）", "d5", 1),
    ("健身（下午有空，必去）", None, 1),
])
def test_pick_day(text, last, want):
    assert pick_day(text, last)["n"] == want


def test_today_follows_schedule_parts(tmp_path):
    cfg = cfg_with(tmp_path, {MON: ["健身：肩 + 三头 + 腹（递减组）"]})
    r = plan.next_session(cfg, store.connect(cfg.db_path), MON)
    assert r["kind"] == "d4" and r["title"] == "第 4 天 · 肩 + 三头 + 腹"
    assert ids(r) == ["seated_db_press", "db_lateral_raise", "reverse_pec_deck", "cable_pushdown",
                      "overhead_cable_extension", "cable_crunch", "cable_woodchop"]
    first = r["pairs"][0]["a"]
    assert (first["sets"], first["rep_low"], first["rep_high"]) == (4, 6, 10)
    assert "递减" in first["note"]
    assert first["primary"] == "front_delts" and "triceps" in first["secondary"]


def test_unnamed_row_continues_from_last_logged_day(tmp_path):
    cfg = cfg_with(tmp_path, {date(2026, 11, 25): ["健身（下午有空，必去）"]})
    db = store.connect(cfg.db_path)
    store.log_session(db, MON, "d4", False, [SetLog("seated_db_press", 1, 16, 8, False)])
    r = plan.next_session(cfg, db, date(2026, 11, 24))
    assert r["day"] == "2026-11-25" and r["kind"] == "d5"


def test_unnamed_row_picks_the_day_not_trained_longest(tmp_path):
    # 练了 1、2、3 又补了一次 1：该排没练过的第 4 天，不是「1 往后轮」的第 2 天
    cfg = cfg_with(tmp_path, {date(2026, 11, 27): ["健身（下午有空，必去）"]})
    db = store.connect(cfg.db_path)
    for i, k in enumerate(["d1", "d2", "d3", "d1"]):
        store.log_session(db, date(2026, 11, 22 + i), k, False, [SetLog("seated_db_press", 1, 16, 8, False)])
    r = plan.next_session(cfg, db, date(2026, 11, 26))
    assert r["rotation"]["next"] == "d4" and r["kind"] == "d4"


def test_pump_day_keeps_its_supersets(tmp_path):
    cfg = cfg_with(tmp_path, {MON: ["健身：背 + 二头 + 肩强化"]})
    r = plan.next_session(cfg, store.connect(cfg.db_path), MON)
    assert r["pairs"][2]["a"]["id"] == "straight_arm_pulldown" and r["pairs"][2]["b"]["id"] == "face_pull"
    # 同器械原则：所有超级组（len==2）两端必须使用同一类器械
    ex = load_exercises()
    for d in load_split()["days"]:
        for g in d["groups"]:
            if len(g) == 2:
                assert ex[g[0]["id"]].equipment == ex[g[1]["id"]].equipment, (d["n"], g)


def test_warmup_steps_have_text_and_video(tmp_path):
    cfg = cfg_with(tmp_path, {MON: ["健身：腿"]})
    r = plan.next_session(cfg, store.connect(cfg.db_path), MON)
    assert len(r["warmup"]) >= 3
    for s in r["warmup"]:
        assert s["name"] and s["cues"]
    assert r["warmup"][-1]["video"] == r["pairs"][0]["a"]["video"]  # 最后一步是第一个动作的轻重量组


def test_deload_halves_sets_and_drops_techniques(tmp_path, monkeypatch):
    monkeypatch.setattr(plan, "deload_next_week", lambda *a: True)
    cfg = cfg_with(tmp_path, {MON: ["健身：肩 + 三头 + 腹"]})
    db = store.connect(cfg.db_path)
    store.log_session(db, date(2026, 11, 16), "d4", False, [SetLog("db_curl", 1, 10, 10, False)])
    r = plan.next_session(cfg, db, MON)
    assert r["deload"] and r["pairs"][0]["a"]["sets"] == 2 and r["pairs"][0]["a"]["note"] == "减量周：不做技巧"


def test_unavailable_uses_alt_and_pain_skips_muscle(tmp_path):
    cfg = cfg_with(tmp_path, {MON: ["健身：肩 + 三头 + 腹"]})
    db = store.connect(cfg.db_path)
    store.mark_unavailable(db, "seated_db_press")
    assert ids(plan.next_session(cfg, db, MON))[0] == "machine_shoulder_press"
    for day in (date(2026, 11, 19), date(2026, 11, 20)):
        store.log_session(db, day, "d1", False, [SetLog("cable_pushdown", 1, 20, 10, True)])
    r = plan.next_session(cfg, db, MON)
    assert r["stopped_muscles"] == ["triceps"]
    assert "cable_pushdown" not in ids(r) and "overhead_cable_extension" not in ids(r)


def test_split_data_is_complete():
    ex, demos = load_exercises(), load_demos()
    days = load_split()["days"]
    assert [d["n"] for d in days] == [1, 2, 3, 4, 5]
    for d in days:
        for group in d["groups"]:
            assert 1 <= len(group) <= 2
            for it in group:
                assert it["id"] in ex and it["sets"] >= 1
                assert it.get("reps") or it.get("target"), it["id"]
    for e in ex.values():
        assert e.primary in MUSCLES and all(m in MUSCLES for m in e.secondary), e.id
    for s in load_split()["warmup"]:
        assert s["cues"]
    assert all(demos[e]["video"] for e in ex)
