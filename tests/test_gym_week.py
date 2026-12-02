"""健身页（11-30 D2 改版）：近 7 天的睡眠、步数、活动给周图用；动作示意图每个动作都有。数据都是编的，库在 tmp_path。"""
import json
import re
from datetime import date
from pathlib import Path

from workbench.gym import body
from workbench.gym.rules import load_demos, load_exercises

TODAY = date(2027, 2, 14)


def test_week_is_last_seven_days_oldest_first_with_gaps(tmp_path):
    db = body.connect(tmp_path / "w.db")
    with db:
        db.executemany("INSERT INTO health_daily VALUES(?,?,?)", [
            ("2027-02-08", "steps", 8000), ("2027-02-12", "sleep_min", 420.4), ("2027-02-14", "sleep_min", 450),
            ("2027-02-14", "active_kcal", 600.2), ("2027-02-07", "steps", 1000)])  # 7 日在 7 天外
    w = body.seven_days(db, TODAY)
    assert [x["day"] for x in w] == [f"2027-02-{d:02}" for d in range(8, 15)]
    assert w[0] == {"day": "2027-02-08", "sleep_min": None, "steps": 8000, "active_kcal": None}
    assert w[4]["sleep_min"] == 420 and w[6] == {"day": "2027-02-14", "sleep_min": 450, "steps": None, "active_kcal": 600}


def test_summary_has_week_even_without_goal(tmp_path):
    s = body.summary(body.connect(tmp_path / "w.db"), None, TODAY)
    assert s["goal"] is None and len(s["week"]) == 7 and all(x["sleep_min"] is None for x in s["week"])
    json.dumps(s)


def test_every_exercise_has_line_art():
    web = Path(__file__).resolve().parents[1] / "web" / "img" / "ex"
    demos = load_demos()
    for eid in load_exercises():
        svg = (web / f"{eid}.svg").read_text(encoding="utf-8")
        assert "<script" not in svg and not re.search(r"\son\w+=", svg), eid
        assert demos[eid]["art"], eid  # 记下出自 Open-Exercise-Art 的哪张
