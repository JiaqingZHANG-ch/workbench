import pytest

from workbench.dayflow import classify, shift
from workbench.schedule_edit import Conflict

ROWS = [["07:36", "08:11", "出门 → 坐 07:42 的 12 路", "must"], ["08:30", "10:30", "CM 操作系统", "class"],
        ["19:30", "21:00", "IoT 滤波", "proj"], ["21:00", "21:45", "自由时间", "life"],
        ["21:45", "22:15", "看书 30 分钟", "must"], ["23:00", "", "睡觉", "life"]]


def test_classify():
    assert [classify(r) for r in ROWS] == ["fixed", "fixed", "proj", "free", "other", "fixed"]
    assert classify(["12:30", "13:30", "午饭", "life"]) == "meal"
    assert classify(["16:30", "18:30", "和朋友打电话", "flex"]) == "flex"
    assert classify(["16:30", "18:30", "坐 12 路", "life"], {"fixed": ["12 路"]}) == "fixed"
    assert classify(["23:00", "", "睡觉", "life"], {"fixed": ["12 路"], "free": None}) == "fixed"  # 只加词，默认词还在


def test_late_bus_moves_only_the_bus_and_stops_at_class():
    rows, pairs, over = shift(ROWS, "07:36", "出门 → 坐 07:42 的 12 路", 12)
    assert rows[0] == ["07:48", "08:23", "出门 → 坐 07:42 的 12 路", "must"]
    assert rows[1:] == ROWS[1:] and over == []
    assert pairs == [(ROWS[0], rows[0])]


def test_overrun_eats_free_time_first():
    rows, pairs, over = shift(ROWS, "19:30", "IoT 滤波", 30)
    assert rows[2] == ["20:00", "21:30", "IoT 滤波", "proj"]
    assert rows[3] == ["21:30", "21:45", "自由时间", "life"]  # 压到 15 分钟
    assert rows[4] == ROWS[4] and over == [] and len(pairs) == 2


def test_overrun_past_sleep_drops_habit_into_overflow():
    rows, pairs, over = shift(ROWS, "19:30", "IoT 滤波", 90)
    assert over == ["看书 30 分钟"]
    assert ["23:00", "", "睡觉", "life"] in rows and all(r[2] != "看书 30 分钟" for r in rows)
    assert ["22:30", "22:45", "自由时间", "life"] in rows
    assert (ROWS[4], None) in pairs


def test_project_past_class_moves_to_gap_after_it():
    rows = [["13:30", "14:30", "TP 统计", "proj"], ["14:30", "16:00", "IoT 写报告", "proj"],
            ["16:30", "18:30", "CM 概率论", "class"], ["18:30", "19:30", "晚饭", "life"], ["23:00", "", "睡觉", "life"]]
    out, pairs, over = shift(rows, "13:30", "TP 统计", 60)
    assert out[0] == ["14:30", "15:30", "TP 统计", "proj"]
    assert ["19:30", "21:00", "IoT 写报告", "proj"] in out and over == []  # 课后第一个够长的空档


def test_project_with_no_gap_goes_to_overflow_and_meal_stays():
    rows = [["11:30", "12:30", "IoT", "proj"], ["12:30", "13:15", "午饭", "life"], ["13:30", "17:30", "TD", "class"],
            ["17:30", "23:00", "复习", "must"], ["23:00", "", "睡觉", "life"]]
    out, pairs, over = shift(rows, "11:30", "IoT", 60)
    assert ["13:30", "14:15", "午饭", "life"] in out  # 吃饭照实重叠，不删不缩
    assert over == []
    out, pairs, over = shift([["20:30", "21:30", "IoT", "proj"], ["21:30", "22:30", "项目乙", "proj"],
                              ["23:00", "", "睡觉", "life"]], "20:30", "IoT", 60)
    assert over == ["项目乙"] and (["21:30", "22:30", "项目乙", "proj"], None) in pairs


def test_unknown_row_raises_conflict():
    with pytest.raises(Conflict):
        shift(ROWS, "09:30", "不存在", 10)


# ---- replan / undo：一次写入、只记一行、能撤销一步 ----
import json
from datetime import date

from workbench.dayflow import replan, undo

T = date(2026, 11, 23)
D = "2026-11-23"


def make(tmp_path):
    p = tmp_path / "日程.json"
    p.write_text(json.dumps({"updated": "x", "days": {D: {"head": "", "rows": ROWS}, "2026-11-24": {"head": "", "rows": []}}},
                            ensure_ascii=False), encoding="utf-8")
    (tmp_path / "给日程助手的话.md").write_text("# 给日程助手的话\n", encoding="utf-8")
    return p, tmp_path / "undo.json"


def day_rows(p):
    return json.loads(p.read_text(encoding="utf-8"))["days"][D]["rows"]


def notes(p):
    return (p.parent / "给日程助手的话.md").read_text(encoding="utf-8").splitlines()[1:]


def test_replan_push_writes_once_and_undo_restores(tmp_path):
    p, u = make(tmp_path)
    out = replan(p, day=D, push={"start": "19:30", "title": "IoT 滤波", "minutes": 30}, reason="代码卡住了", undo_path=u, today=T)
    assert day_rows(p)[2] == ["20:00", "21:30", "IoT 滤波", "proj"] and out["overflow"] == []
    assert len(out["pairs"]) == 2 and notes(p) == ["- 11-23（工作台改动）：" + out["note"]]
    assert "推后 30 分钟" in out["note"] and "代码卡住了" in out["note"]
    back = undo(p, u, today=T)
    assert day_rows(p) == ROWS and not u.exists() and len(notes(p)) == 2
    assert [(a, b) for a, b in back["pairs"]][0][1] in ROWS


def test_replan_ops_applies_all_with_one_note(tmp_path):
    p, u = make(tmp_path)
    out = replan(p, day=D, ops=[{"op": "delete", "start": "19:30", "title": "IoT 滤波"},
                                {"op": "add", "start": "19:30", "end": "20:30", "title": "早点歇", "kind": "life"}],
                 undo_path=u, today=T)
    assert ["19:30", "20:30", "早点歇", "life"] in day_rows(p) and all(r[2] != "IoT 滤波" for r in day_rows(p))
    assert len(notes(p)) == 1 and "改了 2 件" in out["note"]
    assert (ROWS[2], None) in out["pairs"] and (None, ["19:30", "20:30", "早点歇", "life"]) in out["pairs"]


def test_replan_refuses_when_file_changed_meanwhile(tmp_path, monkeypatch):
    p, u = make(tmp_path)
    import workbench.dayflow as df
    real = df.shift

    def sneaky(*a, **k):
        p.write_text(p.read_text(encoding="utf-8").replace("IoT 滤波", "IoT 滤波 "), encoding="utf-8")
        return real(*a, **k)
    monkeypatch.setattr(df, "shift", sneaky)
    before = p.read_bytes()
    with pytest.raises(Conflict):
        replan(p, day=D, push={"start": "19:30", "title": "IoT 滤波", "minutes": 30}, undo_path=u, today=T)
    assert p.read_bytes() != before and "20:00" not in p.read_text(encoding="utf-8") and not u.exists() and notes(p) == []


def test_undo_refuses_after_other_edit_and_bad_args(tmp_path):
    p, u = make(tmp_path)
    with pytest.raises(Conflict):
        undo(p, u, today=T)  # 没有可撤销的
    replan(p, day=D, push={"start": "19:30", "title": "IoT 滤波", "minutes": 30}, undo_path=u, today=T)
    replan(p, day=D, push={"start": "21:45", "title": "看书 30 分钟", "minutes": 5}, undo_path=tmp_path / "other.json", today=T)
    with pytest.raises(Conflict):
        undo(p, u, today=T)
    for bad in ({}, {"push": {"start": "20:00", "title": "IoT 滤波", "minutes": 1}, "ops": []}):
        with pytest.raises(ValueError):
            replan(p, day=D, undo_path=u, today=T, **bad)
    with pytest.raises(ValueError):
        replan(p, day="2026-12-01", ops=[], undo_path=u, today=T)


# ---- 审查后补的 ----
def test_habits_and_unknown_life_rows_are_not_dropped():
    rows = [["17:30", "18:00", "英语 30 分钟", "must"], ["18:00", "18:20", "书法 20 分钟", "must"],
            ["18:30", "19:30", "TD 统计", "class"], ["19:30", "20:30", "IoT", "proj"], ["20:30", "21:00", "洗澡", "life"],
            ["23:00", "", "睡觉", "life"]]
    out, pairs, over = shift(rows, "17:30", "英语 30 分钟", 30)
    assert over == [] and ["21:00", "21:20", "书法 20 分钟", "must"] in out  # 习惯挪到课后空档，不删
    out, pairs, over = shift(rows, "19:30", "IoT", 60)
    assert over == [] and ["21:30", "22:00", "洗澡", "life"] in out  # 认不出的生活行照实往后，不删


def test_named_row_cannot_run_past_midnight_and_minutes_must_be_positive():
    out, pairs, over = shift(ROWS, "21:45", "看书 30 分钟", 150)
    assert over == ["看书 30 分钟"] and all(r[1] <= "24:00" and (not r[1] or r[1] > r[0]) for r in out)
    with pytest.raises(ValueError):
        shift(ROWS, "19:30", "IoT 滤波", 0)


def test_empty_end_and_past_midnight_rows_are_barriers():
    rows = [["20:30", "21:30", "IoT", "proj"], ["21:30", "", "看情况", "flex"], ["23:30", "01:00", "夜读", "must"]]
    out, pairs, over = shift(rows, "20:30", "IoT", 30)
    assert ["21:30", "", "看情况", "flex"] in out and ["23:30", "01:00", "夜读", "must"] in out


def test_ops_note_says_what_changed(tmp_path):
    p, u = make(tmp_path)
    out = replan(p, day=D, ops=[{"op": "delete", "start": "19:30", "title": "IoT 滤波"},
                                {"op": "move", "start": "21:45", "title": "看书 30 分钟", "to_start": "20:30", "to_end": "21:00"}],
                 undo_path=u, today=T)
    assert "删掉「IoT 滤波」" in out["note"] and "「看书 30 分钟」21:45→20:30" in out["note"]


def test_undo_only_for_today_and_note_failure_keeps_undo(tmp_path, monkeypatch):
    p, u = make(tmp_path)
    replan(p, day=D, push={"start": "19:30", "title": "IoT 滤波", "minutes": 30}, undo_path=u, today=T)
    with pytest.raises(Conflict):
        undo(p, u, today=date(2026, 11, 24))  # 隔天不撤：日历那边已经是新的一天
    assert undo(p, u, today=T)["day"] == D
    import workbench.dayflow as df

    def locked(*a):
        raise PermissionError("被占用")
    monkeypatch.setattr(df, "_note", locked)
    out = replan(p, day=D, push={"start": "19:30", "title": "IoT 滤波", "minutes": 30}, undo_path=u, today=T)
    assert u.exists() and out["note"]  # 备注写不进去不影响改动和撤销


def test_get_ready_for_bed_row_is_not_the_sleep_time():
    # 周末日程里「收拾、准备睡觉」在睡觉前面：最晚能排到的是真正的睡觉，不是它
    rows = [["20:30", "21:05", "自由时间", "life"], ["21:05", "21:35", "看书 30 分钟", "must"],
            ["21:35", "22:00", "收拾、准备睡觉", "life"], ["22:00", "", "睡觉", "life"]]
    out, pairs, over = shift(rows, "21:05", "看书 30 分钟", 10)
    assert over == [] and ["21:15", "21:45", "看书 30 分钟", "must"] in out


def test_class_cannot_be_pushed():
    # 11-26 硬规则：课的时间和老师的课表一样，不能挪
    with pytest.raises(ValueError):
        shift(ROWS, "08:30", "CM 操作系统", 15)
