import json
from datetime import date

import pytest

from workbench.schedule_edit import Conflict, edit

T = date(2026, 11, 23)


def make(tmp_path):
    p = tmp_path / "日程.json"
    p.write_text(json.dumps({"updated": "2026-11-23T06:00:00+01:00", "days": {
        "2026-11-23": {"head": "", "rows": [["08:00", "10:00", "CM 医学影像", "class"], ["14:00", "15:00", "复习  模式识别", "proj"],
                                            ["22:30", "", "睡觉", "life"]]},
        "2026-11-24": {"head": "", "rows": [["09:00", "10:00", "英语", "must"]]}}}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "给日程助手的话.md").write_text("# 给日程助手的话\n\n- 11-15：旧的一行\n", encoding="utf-8")
    return p


def rows(p, d):
    return json.loads(p.read_text(encoding="utf-8"))["days"][d]["rows"]


def test_move_to_other_day_sorts_and_leaves_note(tmp_path):
    p = make(tmp_path)
    edit(p, {"op": "move", "day": "2026-11-23", "start": "14:00", "title": "复习 模式识别",
             "to_day": "2026-11-24", "to_start": "08:00", "to_end": "09:30"}, T)
    assert [r[0] for r in rows(p, "2026-11-23")] == ["08:00", "22:30"]
    assert rows(p, "2026-11-24")[0] == ["08:00", "09:30", "复习  模式识别", "proj"]
    notes = (tmp_path / "给日程助手的话.md").read_text(encoding="utf-8")
    assert notes.startswith("# 给日程助手的话\n\n- 11-15：旧的一行\n")  # 原来的一字不动，只在末尾加
    assert notes.endswith("- 11-23（工作台改动）：把周一 11-23 14:00–15:00「复习  模式识别」挪到周二 11-24 08:00–09:30，按这个时间排。\n")


def test_add_update_delete(tmp_path):
    p = make(tmp_path)
    edit(p, {"op": "add", "day": "2026-11-23", "start": "16:00", "end": "17:00", "title": "R Markdown 练习", "kind": "proj"}, T)
    edit(p, {"op": "update", "day": "2026-11-23", "start": "16:00", "title": "R Markdown 练习", "new_title": "R Markdown TP2"}, T)
    assert ["16:00", "17:00", "R Markdown TP2", "proj"] in rows(p, "2026-11-23")
    edit(p, {"op": "delete", "day": "2026-11-23", "start": "16:00", "title": "R Markdown TP2"}, T)
    assert len(rows(p, "2026-11-23")) == 3
    assert (tmp_path / "给日程助手的话.md").read_text(encoding="utf-8").count("工作台改动") == 3


def test_sleep_row_keeps_empty_end_when_moved(tmp_path):
    p = make(tmp_path)
    edit(p, {"op": "move", "day": "2026-11-23", "start": "22:30", "title": "睡觉", "to_start": "22:00", "to_end": ""}, T)
    assert ["22:00", "", "睡觉", "life"] in rows(p, "2026-11-23")


@pytest.mark.parametrize("op", [
    {"op": "move", "day": "2026-11-23", "start": "14:00", "title": "别的事", "to_start": "15:00", "to_end": "16:00"},
    {"op": "delete", "day": "2026-11-23", "start": "09:00", "title": "CM 医学影像"},
])
def test_missing_row_is_conflict_and_nothing_written(tmp_path, op):
    p = make(tmp_path)
    before = p.read_bytes()
    with pytest.raises(Conflict):
        edit(p, op, T)
    assert p.read_bytes() == before
    assert "工作台改动" not in (tmp_path / "给日程助手的话.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("op", [
    {"op": "add", "day": "2026-11-23", "start": "16:00", "end": "15:00", "title": "x"},
    {"op": "add", "day": "2026-11-23", "start": "25:00", "end": "26:00", "title": "x"},
    {"op": "add", "day": "2026-11-23", "start": "16:00", "end": "17:00", "title": " "},
    {"op": "add", "day": "2026-11-23", "start": "16:00", "end": "17:00", "title": "x", "kind": "bad"},
    {"op": "add", "day": "2026-12-01", "start": "16:00", "end": "17:00", "title": "x"},
    {"op": "move", "day": "2026-11-23", "start": "14:00", "title": "复习 模式识别", "to_day": "2026-12-01", "to_start": "08:00", "to_end": "09:00"},
    {"op": "rename", "day": "2026-11-23"},
    # 用户 11-26：课的时间是老师定的，硬规则，不能挪、不能删、不能改成别的类型
    {"op": "move", "day": "2026-11-23", "start": "08:00", "title": "CM 医学影像", "to_start": "10:00", "to_end": "12:00"},
    {"op": "delete", "day": "2026-11-23", "start": "08:00", "title": "CM 医学影像"},
    {"op": "update", "day": "2026-11-23", "start": "08:00", "title": "CM 医学影像", "kind": "proj"},
])
def test_rejects_bad_input(tmp_path, op):
    p = make(tmp_path)
    with pytest.raises(ValueError):
        edit(p, op, T)


def test_note_failure_does_not_make_edit_look_failed(tmp_path, monkeypatch):
    # 日程已经写进去了，备注写不进去不能报「写不了」：用户再点一次就会多加一行
    import workbench.schedule_edit as se
    p = make(tmp_path)

    def locked(*a):
        raise PermissionError("被占用")
    monkeypatch.setattr(se, "_note", locked)
    out = edit(p, {"op": "add", "day": "2026-11-24", "start": "11:00", "end": "12:00", "title": "跑步"}, T)
    assert out["note"] and any(r[2] == "跑步" for r in rows(p, "2026-11-24"))
