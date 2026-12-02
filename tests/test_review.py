import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench import api
from workbench.config import Config
from workbench.review import Conflict, load_courses, toggle

FIX = Path(__file__).parent / "fixtures" / "courses"


@pytest.fixture
def cdir(tmp_path):
    d = tmp_path / "courses"
    shutil.copytree(FIX, d)
    return d


def test_parse_items_and_exam(cdir):
    jia = next(c for c in load_courses(cdir) if c.name == "甲课")
    assert str(jia.exam) == "2026-12-15"
    assert jia.exam_note == "闭卷，带计算器"
    assert [i.done for i in jia.items] == [True, False, False]
    assert jia.items[0].link == "第一章笔记"
    assert jia.items[1].link == "第二章笔记"
    assert jia.items[2].link is None
    assert jia.items[1].line_no == 8


def test_link_prefers_from_zero_review(tmp_path):
    (tmp_path / "乙课").mkdir()
    (tmp_path / "乙课" / "复习进度.md").write_text(
        "- [ ] Cours 1 → [[旧笔记]] → [[乙课｜从零复习 01｜开头]]\n- [ ] Cours 2 → [[旧笔记二]]\n", encoding="utf-8")
    yi = next(c for c in load_courses(tmp_path) if c.name == "乙课")
    assert [i.link for i in yi.items] == ["乙课｜从零复习 01｜开头", "旧笔记二"]


def test_sort_exam_first_none_last(cdir):
    (cdir / "丙课").mkdir()
    (cdir / "丙课" / "复习进度.md").write_text("---\n考试: 2026-12-01\n---\n- [ ] x\n", encoding="utf-8")
    assert [c.name for c in load_courses(cdir)] == ["丙课", "甲课", "乙课"]


def test_exam_comment_and_blank(cdir):
    yi = next(c for c in load_courses(cdir) if c.name == "乙课")
    assert yi.exam is None


@pytest.mark.parametrize("bom,nl", [(b"", b"\n"), (b"\xef\xbb\xbf", b"\r\n")])
def test_toggle_changes_one_char_only(cdir, bom, nl):
    p = cdir / "甲课" / "复习进度.md"
    body = p.read_bytes().replace(b"\n", nl)
    p.write_bytes(bom + body)
    before = p.read_bytes()
    toggle(cdir, p, 8, "第二章 [[第二章笔记]]", True)
    after = p.read_bytes()
    assert len(after) == len(before)
    diff = [(a, b) for a, b in zip(before, after) if a != b]
    assert diff == [(b" "[0], b"x"[0])]
    assert after.startswith(bom) and after.count(b"\r\n") == before.count(b"\r\n")


def test_toggle_conflict_when_line_changed(cdir):
    p = cdir / "甲课" / "复习进度.md"
    p.write_text("新插入一行\n" + p.read_text(encoding="utf-8"), encoding="utf-8")
    before = p.read_bytes()
    with pytest.raises(Conflict):
        toggle(cdir, p, 8, "第二章 [[第二章笔记]]", True)
    assert p.read_bytes() == before


def test_toggle_rejects_outside_path(cdir, tmp_path, monkeypatch):
    outside = tmp_path / "x.md"
    outside.write_text("- [ ] a\n", encoding="utf-8")
    other = tmp_path / "other"
    other.mkdir()
    (other / "复习进度.md").write_text("- [ ] a\n", encoding="utf-8")
    cfg = Config(Path("a"), Path("b"), Path("c"), cdir, Path("d"), "v", map_progress_json=cdir.parent / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    for bad in (str(cdir / ".." / "x.md"), str(other / "复习进度.md"), str(cdir / "甲课" / "别的.md")):
        r = c.post("/api/review/toggle", json={"path": bad, "line_no": 1, "text": "a", "done": True})
        assert r.status_code == 400
    assert outside.read_text(encoding="utf-8") == "- [ ] a\n"
    assert (other / "复习进度.md").read_text(encoding="utf-8") == "- [ ] a\n"


def test_api_review_and_toggle(cdir, monkeypatch):
    cfg = Config(Path("a"), Path("b"), Path("c"), cdir, Path("d"), "我的库", map_progress_json=cdir.parent / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    jia = next(x for x in c.get("/api/review").json() if x["name"] == "甲课")
    assert (jia["done"], jia["total"]) == (1, 3)
    assert jia["next"]["link"] == "第二章笔记"  # 笔记名：页面用它在工作台里打开（#/note），不再给 obsidian:// 链接
    it = jia["items"][1]
    body = {"path": jia["path"], "line_no": it["line_no"], "text": it["text"], "done": True}
    assert c.post("/api/review/toggle", json=body).status_code == 200
    assert c.post("/api/review/toggle", json={**body, "text": "旧的"}).status_code == 409


def test_load_weights_reads_table_and_skips_junk(tmp_path):
    from workbench.review import load_weights
    (tmp_path / "课程权重.md").write_text(
        "# 课程权重\n\n| 课程 | 代码 | 权重 | 资料在哪 |\n|---|---|---|---|\n"
        "| 并行与分布式编程 | SMINFO3A | 4 | 课程/并行 |\n| EGG 项目 | x | 4 | y |\n"
        "| 坏行 | 代码 | 很高 | z |\n| 基因学 | SMIIA3F3 | 1 |\n合计 37。\n", encoding="utf-8")
    w = load_weights(tmp_path)
    assert [(x["name"], x["weight"], x["project"]) for x in w] == [
        ("并行与分布式编程", 4.0, False), ("EGG 项目", 4.0, True), ("基因学", 1.0, False)]
    assert load_weights(tmp_path / "nope") == []


def test_one_gbk_file_does_not_break_the_others(cdir, monkeypatch):
    # 一份复习进度被存成 GBK：这一门读不出来，其它课照常显示；打勾这一门给清楚的提示，不是「路径不在课程目录下」
    (cdir / "坏课").mkdir()
    bad = cdir / "坏课" / "复习进度.md"
    bad.write_bytes("- [ ] 第一章\n".encode("gbk"))
    assert "甲课" in [c.name for c in load_courses(cdir)]
    cfg = Config(Path("a"), Path("b"), Path("c"), cdir, Path("d"), "我的库", map_progress_json=cdir.parent / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    assert c.get("/api/review").status_code == 200
    r = c.post("/api/review/toggle", json={"path": str(bad), "line_no": 1, "text": "第一章", "done": True})
    assert r.status_code == 422 and "UTF-8" in r.json()["detail"]


def test_toggle_locked_file_is_503(cdir, monkeypatch):
    cfg = Config(Path("a"), Path("b"), Path("c"), cdir, Path("d"), "我的库", map_progress_json=cdir.parent / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    c = TestClient(api.app)
    jia = next(x for x in c.get("/api/review").json() if x["name"] == "甲课")
    it = jia["items"][1]

    def locked(*a, **k):
        raise PermissionError("被占着")
    monkeypatch.setattr("workbench.review.os.replace", locked)
    r = c.post("/api/review/toggle", json={"path": jia["path"], "line_no": it["line_no"], "text": it["text"], "done": True})
    assert r.status_code == 503


def test_project_fields_status_line_and_notes(tmp_path):
    (tmp_path / "协作项目").mkdir()
    (tmp_path / "协作项目" / "复习进度.md").write_text(
        "---\n考试:\n状态: 我负责测试，还没开始\n下一步: 周末开会\n学习线: stock\n---\n"
        "- [ ] 留出测试段 → [[测试笔记]]\n\n## 相关笔记\n\n- [[项目总览]]\n- [[讲解]]\n", encoding="utf-8")
    p = next(c for c in load_courses(tmp_path) if c.name == "协作项目")
    assert (p.status, p.next_step, p.line) == ("我负责测试，还没开始", "周末开会", "stock")
    assert p.notes == ["项目总览", "讲解"]  # 清单行里的链接不算
    assert p.items[0].link == "测试笔记"
