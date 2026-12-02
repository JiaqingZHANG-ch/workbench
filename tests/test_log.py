from datetime import date

import pytest

from workbench import log

D = date(2026, 11, 24)


def test_done_dedupes_and_undoes(tmp_path):
    db = log.connect(tmp_path / "log.db")
    a = log.add(db, "done", "模式识别  复习", D, start="14:00")
    assert log.add(db, "done", "模式识别 复习", D, start="14:00") == a  # 空白不同也算同一件
    log.add(db, "done", "模式识别 复习", D, start="16:00")  # 不同时段是另一件
    assert len(log.between(db, D, D)) == 2
    assert log.undo_done(db, D, "模式识别 复习", "14:00") == 1
    assert [r["start"] for r in log.between(db, D, D)] == ["16:00"]


def test_questions_open_and_resolve(tmp_path):
    db = log.connect(tmp_path / "log.db")
    q = log.add(db, "question", "单纯形法退化怎么办", D, course="约束与线性规划", source="claude")
    log.add(db, "question", "KNN 的 k 怎么选", D, course="模式识别")
    assert [r["title"] for r in log.open_questions(db, "约束与线性规划")] == ["单纯形法退化怎么办"]
    assert log.resolve(db, q) and len(log.open_questions(db)) == 1


def test_rejects_bad_kind_and_empty_title(tmp_path):
    db = log.connect(tmp_path / "log.db")
    with pytest.raises(ValueError):
        log.add(db, "note", "x", D)
    with pytest.raises(ValueError):
        log.add(db, "done", "   ", D)


def test_changes_are_kept_apart(tmp_path):
    db = log.connect(tmp_path / "log.db")
    for _ in range(2):  # 同样的改动每次都算一次，不去重
        log.add(db, "change", "今天按变化重排：从「EGG」起推后 30 分钟。", D, start="19:00", note="代码卡住了", source="chat")
    log.add(db, "change", "撤销了刚才的重排。", date(2026, 11, 20), source="web")
    log.add(db, "done", "EGG", D, start="19:00")
    got = log.changes(db, date(2026, 11, 20), D)
    assert [c["day"] for c in got] == ["2026-11-20", "2026-11-24", "2026-11-24"]
    assert got[1]["note"] == "代码卡住了" and got[1]["source"] == "chat"
    assert [r["kind"] for r in log.between(db, D, D)] == ["done"]  # 完成记录那边看不到改动
