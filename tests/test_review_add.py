import shutil
from datetime import date
from pathlib import Path

import pytest

from workbench import review
from workbench.review import Conflict, add_items, load_courses

FIX = Path(__file__).parent / "fixtures" / "courses"


@pytest.fixture
def cdir(tmp_path):
    d = tmp_path / "courses"
    shutil.copytree(FIX, d)
    return d


def test_add_creates_file_with_front_matter(cdir):
    (cdir / "丙课").mkdir()
    assert add_items(cdir, "丙课", ["CM01 · Intro", "CM02"], date(2026, 12, 15)) == (2, 0, True)
    text = (cdir / "丙课" / review.FILENAME).read_text(encoding="utf-8")
    assert "考试: 2026-12-15" in text
    assert "- [ ] CM01 · Intro\n- [ ] CM02\n" in text
    c = next(c for c in load_courses(cdir) if c.name == "丙课")
    assert str(c.exam) == "2026-12-15" and [i.text for i in c.items] == ["CM01 · Intro", "CM02"]


@pytest.mark.parametrize("nl", [b"\n", b"\r\n"])
def test_add_appends_and_skips_duplicates(cdir, nl):
    p = cdir / "乙课" / review.FILENAME
    p.write_bytes(b"\xef\xbb\xbf---" + nl + b"---" + nl + "- [ ] CM01 · Intro".encode() + nl + "备注".encode() + nl)
    before = p.read_bytes()
    assert add_items(cdir, "乙课", ["  CM01 · Intro ", "CM02", "CM02"]) == (1, 2, False)
    after = p.read_bytes()
    # 新行插在最后一项后面，用同样的换行
    assert after == before.replace("备注".encode(), "- [ ] CM02".encode() + nl + "备注".encode())


def test_add_never_touches_ticked_lines(cdir):
    p = cdir / "乙课" / review.FILENAME
    p.write_bytes(b"- [x] A\n- [ ] B")  # 末尾没有换行
    add_items(cdir, "乙课", ["A", "C"])
    assert p.read_bytes() == b"- [x] A\n- [ ] B\n- [ ] C\n"


def test_add_keeps_existing_exam(cdir):
    p = cdir / "甲课" / review.FILENAME
    assert add_items(cdir, "甲课", ["第四章"], date(2027, 1, 1)) == (1, 0, False)
    c = next(c for c in load_courses(cdir) if c.name == "甲课")
    assert str(c.exam) == "2026-12-15" and "2027-01-01" not in p.read_text(encoding="utf-8")


def test_add_fills_blank_exam_without_removing_anything(cdir):
    p = cdir / "乙课" / review.FILENAME  # 考试:   # 不知道
    before = p.read_text(encoding="utf-8")
    assert add_items(cdir, "乙课", [], date(2027, 1, 1)) == (0, 0, True)
    after = p.read_text(encoding="utf-8")
    assert after == before.replace("考试:", "考试: 2027-01-01")
    assert str(next(c for c in load_courses(cdir) if c.name == "乙课").exam) == "2027-01-01"


@pytest.mark.parametrize("name", ["丁课", "..", "", "甲课/../乙课"])
def test_add_unknown_course_raises(cdir, name):
    with pytest.raises(ValueError, match="已有的课：.*甲课"):  # 报错里列出已有的课
        add_items(cdir, name, ["x"])
    assert not (cdir / "丁课").exists()


def test_add_conflict_when_file_changes(cdir, monkeypatch):
    p = cdir / "甲课" / review.FILENAME
    real = review._read
    calls = []

    def read_then_edit(path):
        out = real(path)
        if not calls:  # 第一次读完，别人改了文件
            p.write_text("别人改的\n", encoding="utf-8")
        calls.append(1)
        return out

    monkeypatch.setattr(review, "_read", read_then_edit)
    with pytest.raises(Conflict):
        add_items(cdir, "甲课", ["第四章"])
    assert p.read_text(encoding="utf-8") == "别人改的\n"


@pytest.mark.parametrize("fm", ["考试: 2026-12-15\n考试:\n", "考试:\n考试: 2026-12-15\n"])
def test_add_duplicate_exam_key_left_alone(cdir, fm):
    p = cdir / "乙课" / review.FILENAME
    p.write_text(f"---\n{fm}---\n- [ ] A\n", encoding="utf-8")
    assert add_items(cdir, "乙课", ["B"], date(2027, 1, 1)) == (1, 0, False)
    assert p.read_text(encoding="utf-8") == f"---\n{fm}---\n- [ ] A\n- [ ] B\n"


def test_add_junk_exam_value_not_written(cdir):
    p = cdir / "乙课" / review.FILENAME
    p.write_text("---\n考试: 一月中\n---\n", encoding="utf-8")
    assert add_items(cdir, "乙课", [], date(2027, 1, 1)) == (0, 0, False)
    assert p.read_text(encoding="utf-8") == "---\n考试: 一月中\n---\n"


def test_add_write_error_leaves_file_and_no_tmp(cdir, monkeypatch):
    p = cdir / "甲课" / review.FILENAME
    before = p.read_bytes()

    def locked(*a):
        raise PermissionError("被占着")

    monkeypatch.setattr(review.os, "replace", locked)
    with pytest.raises(OSError):
        add_items(cdir, "甲课", ["第四章"])
    assert p.read_bytes() == before and [x.name for x in p.parent.iterdir()] == [review.FILENAME]


def test_add_does_not_clobber_other_tmp(cdir):
    other = cdir / "甲课" / (review.FILENAME + ".tmp")  # 比如 toggle 正写到一半
    other.write_text("别人的", encoding="utf-8")
    add_items(cdir, "甲课", ["第四章"])
    assert other.read_text(encoding="utf-8") == "别人的"
