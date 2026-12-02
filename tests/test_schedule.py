import json
from datetime import date, datetime
from pathlib import Path

from workbench.config import Config
from workbench.schedule import gym_days, today_view, week_view

FIX = Path(__file__).parent / "fixtures"
D = datetime(2026, 11, 23, 9, 0)


def make_cfg(tmp_path, schedule=FIX / "日程.json", out=FIX / "out") -> Config:
    return Config(schedule, out, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", map_progress_json=tmp_path / "mp.json")


def test_reads_schedule_json(tmp_path):
    v = today_view(make_cfg(tmp_path), D)
    assert v["source"] == "schedule"
    assert len(v["rows"]) == 3
    assert v["next"][0] == "10:30"


def test_falls_back_to_solver_out(tmp_path):
    v = today_view(make_cfg(tmp_path, schedule=tmp_path / "none.json"), D)
    assert v["source"] == "solver"
    assert v["rows"][0][2] == "项目块"


def test_bad_json_says_so_instead_of_old_solver_rows(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    v = today_view(make_cfg(tmp_path, schedule=bad), D)
    assert v["rows"] == [] and v["source"] is None  # 坏了不悄悄换成排程器的旧输出
    assert "日程.json 读不出来" in v["error"]


def test_nothing_today(tmp_path):
    cfg = make_cfg(tmp_path, schedule=tmp_path / "none.json", out=tmp_path / "noout")
    v = today_view(cfg, D)
    assert v["rows"] == []
    assert v["error"] == "今天还没排，早上的定时任务跑完就有"


def test_stale_marks_planned_on(tmp_path):
    data = json.loads((FIX / "日程.json").read_text(encoding="utf-8"))
    data["updated"] = "2026-11-22T06:20:00+01:00"
    f = tmp_path / "s.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    assert today_view(make_cfg(tmp_path, schedule=f), D)["planned_on"] == "11-22"
    assert today_view(make_cfg(tmp_path), D)["planned_on"] is None


def test_next_after_last_row_is_none(tmp_path):
    assert today_view(make_cfg(tmp_path), datetime(2026, 11, 23, 23, 59))["next"] is None


def test_next_with_overlap(tmp_path):
    cfg = make_cfg(tmp_path)
    assert today_view(cfg, datetime(2026, 12, 1, 7, 0))["next"][2] == "通勤"
    assert today_view(cfg, datetime(2026, 12, 1, 7, 10))["next"][0] == "08:00"


def test_gym_days(tmp_path):
    assert gym_days(make_cfg(tmp_path), date(2026, 11, 23)) == [(date(2026, 11, 24), "健身 A"), (date(2026, 11, 26), "健身 B")]


def test_week_view_seven_days_with_gaps(tmp_path):
    w = week_view(make_cfg(tmp_path), date(2026, 11, 23))
    assert w["start"] == "2026-11-23"
    assert [d["date"] for d in w["days"]] == [f"2026-11-{x}" for x in range(23, 30)]
    assert len(w["days"][0]["rows"]) == 3 and w["days"][0]["source"] == "schedule"
    assert w["days"][2] == {"date": "2026-11-25", "head": "", "note": "", "rows": [], "source": None}


def test_week_view_no_schedule_file(tmp_path):
    cfg = make_cfg(tmp_path, schedule=tmp_path / "none.json", out=tmp_path / "noout")
    assert all(d["rows"] == [] for d in week_view(cfg, date(2026, 11, 23))["days"])


def test_bad_time_rows_are_skipped_not_500(tmp_path):
    # 清晨任务哪天写错一个时间（null、"9:00"、"20h00"）：跳过那一行，今天页照常能看
    f = tmp_path / "s.json"
    rows = [[None, "", "坏的", "flex"], ["9:00", "10:00", "少个 0", "flex"], ["20h00", "", "怪格式", "flex"],
            ["10:30", "11:00", "好的", "must"]]
    f.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": {"2026-11-23": {"rows": rows}}}), encoding="utf-8")
    v = today_view(make_cfg(tmp_path, schedule=f), D)
    assert [r[2] for r in v["rows"]] == ["好的"] and v["next"][2] == "好的"
