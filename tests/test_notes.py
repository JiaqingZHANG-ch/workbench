from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench import api, notes
from workbench.config import Config


@pytest.fixture
def vault(tmp_path):
    v = tmp_path / "库"
    (v / "02-课程" / "甲课" / "从零复习").mkdir(parents=True)
    (v / "02-课程" / "甲课" / "从零复习" / "甲课｜从零复习 01｜开头.md").write_text("# 开头\n正文 ![[图/p1.webp]]\n", encoding="utf-8")
    (v / "02-课程" / "甲课" / "图").mkdir()
    (v / "02-课程" / "甲课" / "图" / "p1.webp").write_bytes(b"RIFF")
    (v / "05-产品开发").mkdir()
    (v / "05-产品开发" / "设计稿.md").write_text("设计", encoding="utf-8")
    (v / "07-个人档案" / "财务").mkdir(parents=True)
    (v / "07-个人档案" / "财务" / "账.md").write_text("私人", encoding="utf-8")
    (v / "07-个人档案" / "财务" / "账.png").write_bytes(b"x")
    (tmp_path / "库外.md").write_text("外面", encoding="utf-8")
    return v


def cfg(v, vault_dir=True):
    return Config(Path("a"), Path("b"), Path("c"), v / "02-课程", Path("d"), "库", vault_dir=v if vault_dir else None, map_progress_json=v.parent / "mp.json")


def test_finds_course_note_by_name(vault):
    out = notes.read_note(cfg(vault), "甲课｜从零复习 01｜开头")
    assert out == {"name": "甲课｜从零复习 01｜开头", "course": "甲课", "text": "# 开头\n正文 ![[图/p1.webp]]\n"}


def test_finds_note_elsewhere_in_vault_but_not_private(vault):
    assert notes.read_note(cfg(vault), "设计稿")["course"] is None
    assert notes.read_note(cfg(vault, vault_dir=False), "设计稿") is None  # 没配知识库根目录：只找课程文件夹
    for bad in ("账", "07-个人档案/财务/账", "../库外", "../../库外"):
        assert notes.read_note(cfg(vault), bad) is None, bad


def test_images_by_path_or_name_only(vault):
    c = cfg(vault)
    want = vault / "02-课程" / "甲课" / "图" / "p1.webp"
    assert notes.find_file(c, "02-课程/甲课/图/p1.webp") == want.resolve()
    assert notes.find_file(c, "p1.webp") == want.resolve()
    assert notes.find_file(c, "07-个人档案/财务/账.png") is None
    assert notes.find_file(c, "账.png") is None
    assert notes.find_file(c, "02-课程/甲课/从零复习/甲课｜从零复习 01｜开头.md") is None  # 只给图片


def test_api(vault, monkeypatch):
    monkeypatch.setattr(api, "load_config", lambda: cfg(vault))
    c = TestClient(api.app)
    r = c.get("/api/note", params={"n": "甲课｜从零复习 01｜开头"})
    assert r.status_code == 200 and r.json()["course"] == "甲课"
    assert c.get("/api/note", params={"n": "没有这篇"}).status_code == 404
    r = c.get("/api/note/file", params={"p": "p1.webp"})
    assert r.status_code == 200 and r.content == b"RIFF" and "script-src 'none'" in r.headers["content-security-policy"]
    assert c.get("/api/note/file", params={"p": "账.png"}).status_code == 404


def test_folder_with_one_note_opens_that_note(vault):
    # 日程里写的是文件夹（「做往年真题（02-课程/甲课/从零复习/）」），文件夹里只有一篇笔记就打开它
    assert notes.read_note(cfg(vault), "02-课程/甲课/从零复习/")["name"] == "甲课｜从零复习 01｜开头"
    (vault / "02-课程" / "甲课" / "从零复习" / "第二篇.md").write_text("二", encoding="utf-8")
    assert notes.read_note(cfg(vault), "02-课程/甲课/从零复习") is None  # 两篇就不猜
    for bad in ("07-个人档案/财务", "../库外", "02-课程/../07-个人档案/财务"):
        assert notes.read_note(cfg(vault), bad) is None, bad
