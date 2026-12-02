"""12-01 用户：当天记了组不算练完，点了「结束训练」才算；轮换、训练环、本周次数都跟着这一处走（store.DONE）。"""
from datetime import date, timedelta

from workbench.gym import plan, store
from workbench.gym.store import SetLog
from test_gym_split import cfg_with

TUE = date(2026, 12, 1)
WED = TUE + timedelta(days=1)
SQ = [SetLog("smith_squat", i, 60, 12, False) for i in (1, 2, 3)]


def _setup(tmp_path):
    cfg = cfg_with(tmp_path, {TUE: ["健身：第 3 天 · 腿"], WED: ["健身（下午有空，必去）"]})
    db = store.connect(cfg.db_path)
    store.log_session(db, TUE - timedelta(days=1), "d2", False, [SetLog("pull_up", 1, 0, 8, False)])  # 昨天的：没点结束也算练过
    return cfg, db


def test_logged_but_not_finished_stays_on_today(tmp_path):
    cfg, db = _setup(tmp_path)
    store.log_session(db, TUE, "d3", False, SQ)
    r = plan.next_session(cfg, db, TUE)
    assert (r["day"], r["kind"]) == ("2026-12-01", "d3")
    assert r["open"]["n"] == 3 and r["open"]["logged"][0] == {"exercise_id": "smith_squat", "set_no": 1, "weight": 60, "reps": 12}
    assert r["week"]["done"] == 1  # 只有昨天那次
    assert r["rotation"] == {"last_done": "d2", "next": "d3"}
    assert r["week"]["days"][1]["state"] == "planned"
    assert plan.next_session(cfg, db, TUE, "d5")["kind"] == "d3"  # 没练完不能换一天


def test_finish_moves_rotation_to_next_day(tmp_path):
    cfg, db = _setup(tmp_path)
    store.log_session(db, TUE, "d3", False, SQ)
    assert store.finish(db, TUE) == 1
    r = plan.next_session(cfg, db, TUE)
    assert (r["day"], r["kind"], r["open"]) == ("2026-12-02", "d4", None)
    assert r["rotation"]["next"] == "d4" and r["week"]["days"][1]["state"] == "done"
    assert [(s["set_no"], s["reps"]) for s in r["saved"]["d3"]] == [(1, 12), (2, 12), (3, 12)]  # 别的设备结束了：训练页还查得到那几组
    store.finish(db, TUE, False)  # 撤销
    assert "saved" not in plan.next_session(cfg, db, TUE)  # 还开着的在 open 里
    assert plan.next_session(cfg, db, TUE)["kind"] == "d3"


def test_unfinished_yesterday_counts_as_done_today(tmp_path):
    cfg, db = _setup(tmp_path)
    store.log_session(db, TUE, "d3", False, SQ)
    assert plan.next_session(cfg, db, WED)["kind"] == "d4"  # 忘了点结束：第二天照样往后轮


def test_save_with_finish_and_chat_sets_kept(tmp_path):
    _, db = _setup(tmp_path)
    sid, _ = store.save_session(db, TUE, "d3", False, SQ[:2])
    assert store.open_today(db, TUE) == (sid, "d3")
    assert store.save_session(db, TUE, "d3", False, SQ[:2], finish=True) == (sid, True)  # 组没变、只点了结束：也算变了
    assert store.open_today(db, TUE) is None
    assert store.finish(db, WED) == 0  # 那天没记组：不改


def test_rotation_skips_a_day_trained_out_of_order(tmp_path):
    # 12-02 用户：周日跳着练了肩（d4），周一练腿（d3），只看上一次会把肩又排在周二；应排最久没练的那天
    cfg = cfg_with(tmp_path, {WED: ["健身（下午有空，必去）"]})
    db = store.connect(cfg.db_path)
    for d, k in [(TUE - timedelta(days=3), "d2"), (TUE - timedelta(days=2), "d4"), (TUE, "d3")]:
        store.log_session(db, d, k, False, [SetLog("pull_up", 1, 0, 8, False)])
    r = plan.next_session(cfg, db, WED)
    assert r["rotation"] == {"last_done": "d3", "next": "d5"} and r["kind"] == "d5"
