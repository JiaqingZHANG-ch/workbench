import json

import pytest

from workbench import code_course as cc
from workbench import practice
from workbench.config import Config

NOTE = """---
id: py02
title: 变量
video: abc123
video_t: 90
video_title: Variables
video_ch: CS50
---
## 讲给十五岁的你
### 打个比方
变量像贴在盒子上的标签。

第二段。
## 电脑一步步怎么跑
| 行 | x |
|---|---|
| 1 | 3 |
## 常见的错
- 写成 3 = x → SyntaxError → 标签要在左边
## 法语关键词
- 变量（variable）
## 先猜后看
```json
[{"q": "打印什么？\\n```python\\nx = 3\\nprint(x)\\n```", "c": ["3", "x", "报错"], "a": 0, "e": "x 里装的是 3"},
 {"q": "b", "c": ["1", "2", "3"], "a": 1, "e": "e"},
 {"q": "c", "c": ["1", "2", "3"], "a": 2, "e": "e"}]
```
"""


def cfg(tmp_path):
    return Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V",
                  map_progress_json=tmp_path / "4" / "进度.json")


def put(tmp_path, lid="py02", text=NOTE, level="第1级"):
    d = tmp_path / "4" / "编码课" / level
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{lid}.md").write_text(text, encoding="utf-8")


def exp(i, lesson="py02", done=None, peeked=None):
    return {"id": f"{lesson}-{i}-x", "lesson": lesson, "done": done, "peeked": peeked, "redo": False, "title": f"实验 {i}"}


def test_get_parses_all_blocks(tmp_path):
    put(tmp_path)
    l = cc.get("py02", cfg(tmp_path), [exp(1)])
    assert l["title"] == "变量" and l["level"] == "第1级"
    assert l["video"] == {"yt": "abc123", "start": 90, "title": "Variables", "ch": "CS50"}
    assert l["teach"].startswith("### 打个比方") and "| 1 | 3 |" in l["trace"]
    assert l["errors"] == ["写成 3 = x → SyntaxError → 标签要在左边"] and l["words"] == ["变量（variable）"]
    assert len(l["quiz"]) == 3 and l["status"] == "new" and [x["id"] for x in l["exps"]] == ["py02-1-x"]


def test_missing_block_says_which(tmp_path):
    put(tmp_path, text=NOTE.replace("## 常见的错", "## 别的"))
    with pytest.raises(cc.BadNote, match="常见的错"):
        cc.get("py02", cfg(tmp_path), [])


def test_video_is_optional(tmp_path):
    put(tmp_path, text=NOTE.replace("video: abc123\n", ""))
    assert cc.get("py02", cfg(tmp_path), [])["video"] is None


def test_list_sorted_with_status_even_if_broken(tmp_path):
    put(tmp_path, "py10", NOTE.replace("py02", "py10"))
    put(tmp_path)
    put(tmp_path, "py03", "---\nid: py03\ntitle: 函数\n---\n还没写完")
    ls = cc.list_all(cfg(tmp_path), [exp(1, done="2026-11-27"), exp(2)])
    assert [x["id"] for x in ls] == ["py02", "py03", "py10"]
    assert ls[0]["about"] == "变量像贴在盒子上的标签。" and ls[0]["n_exp"] == 2 and ls[0]["n_done"] == 1
    assert ls[1]["title"] == "函数" and ls[1]["about"] == ""


def test_list_all_reads_min(tmp_path):
    put(tmp_path, text=NOTE.replace("id: py02\n", "id: py02\nmin: 45\n"))
    put(tmp_path, "py03", NOTE.replace("py02", "py03").replace("id: py03\n", "id: py03\nmin: 乱\n"))
    ls = cc.list_all(cfg(tmp_path), [])
    assert ls[0]["min"] == 45 and "min" not in ls[1]


def test_pass_needs_quiz_and_every_experiment(tmp_path):
    c = cfg(tmp_path)
    put(tmp_path)
    exps = [exp(1, done="2026-11-27"), exp(2)]
    assert cc.progress("py02", c, exps, quiz=True, wrong=[{"q": 1, "picked": 0}])["status"] == "quiz"
    rec = tmp_path / "4" / "AI学习课" / "学习记录.md"
    assert not rec.exists()
    exps[1]["done"], exps[1]["peeked"] = "2026-11-27", "2026-11-27"
    assert cc.progress("py02", c, exps)["status"] == "passed"
    text = rec.read_text(encoding="utf-8")
    assert "编码课 · 变量" in text and "我选了「1」，对的是「2」" in text and "实验 2" in text
    cc.progress("py02", c, exps)
    assert rec.read_text(encoding="utf-8").count("<!-- code:py02 -->") == 1  # 只记一次
    assert json.loads((tmp_path / "code-course.json").read_text(encoding="utf-8"))["py02"]["passed"]


def test_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    c = cfg(tmp_path)
    put(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: c)
    monkeypatch.setattr(practice, "PRACTICE_DEFAULT", tmp_path / "空")
    sent = []
    monkeypatch.setattr(api.events, "publish", sent.append)
    t = TestClient(api.app)
    assert t.get("/api/code").json()[0]["id"] == "py02"
    assert t.get("/api/code/py02").json()["quiz"][0]["a"] == 0
    assert t.get("/api/code/py99").status_code == 404
    assert t.post("/api/code/py02/progress", json={"quiz": True, "wrong": []}).json()["status"] == "passed"  # 没有实验：先猜后看过了就算
    assert "map" in sent  # 主页 AI 卡和学习路线要跟着刷新


def test_levels_in_number_order_with_plan_and_lessons(tmp_path):
    put(tmp_path)
    base = tmp_path / "4" / "编码课"
    (base / "第1级" / "_级.md").write_text("---\ntitle: Python 地基\ngoal: 能写小函数\n---\n- 变量\n- 函数\n", encoding="utf-8")
    for n in (2, 10):
        (base / f"第{n}级").mkdir()
    (base / "第10级" / "_级.md").write_text("---\ntitle: Agent\n---\n- 工具调用循环\n", encoding="utf-8")
    (base / "别的").mkdir()
    lv = cc.levels(cfg(tmp_path), [])
    assert [x["id"] for x in lv] == ["第1级", "第2级", "第10级"]
    assert lv[0]["title"] == "Python 地基" and lv[0]["goal"] == "能写小函数" and lv[0]["planned"] == ["变量", "函数"]
    assert [l["id"] for l in lv[0]["lessons"]] == ["py02"] and lv[0]["n_passed"] == 0
    assert lv[1]["title"] == "" and lv[1]["lessons"] == [] and lv[2]["planned"] == ["工具调用循环"]


def _two_levels(tmp_path):
    put(tmp_path)
    put(tmp_path, "py13", NOTE.replace("id: py02", "id: py13").replace("title: 变量", "title: 切片"), "第2级")
    base = tmp_path / "4" / "编码课"
    (base / "第1级" / "_级.md").write_text("---\ntitle: Python 地基\ngoal: 能写小函数\n---\n", encoding="utf-8")
    (base / "第2级" / "_级.md").write_text("---\ntitle: 装数据：字符串、列表\n---\n", encoding="utf-8")
    (base / "第3级").mkdir()  # 还没出课的级不上图
    c = cfg(tmp_path)
    (tmp_path / "code-course.json").write_text(json.dumps({"py02": {"quiz": "2026-11-28", "wrong": [{"q": 0, "picked": 1}], "passed": "2026-11-28"}}), encoding="utf-8")
    return c, [exp(1, done="2026-11-28"), exp(2, peeked="2026-11-28"), exp(1, "py13")]


def test_mirror_writes_progress_note_without_code(tmp_path):
    c, exps = _two_levels(tmp_path)
    assert cc.mirror(c, exps) is None
    text = (tmp_path / "4" / "编码课" / "编码课进度.md").read_text(encoding="utf-8")
    assert "过关 1 / 2 课，实验做对 1 / 3 个" in text and "正在学：第2级 py13 切片" in text
    assert "| py02 | 变量 | 过关 2026-11-28 | 1 / 2 | 实验 2 | 1 题 |" in text
    assert "| py13 | 切片 | 没开始 | 0 / 1 | — | — |" in text and "第3级" not in text


def test_log_tutor_appends_check_and_reply(tmp_path):
    c = cfg(tmp_path)
    task = {"lesson": "py02", "title": "打印 x"}
    assert cc.log_tutor(c, task, "py02-1-x", 1, "AssertionError: 要打印 4\n更多", "你觉得 x 里装着几？\n再看一眼。") is None
    cc.log_tutor(c, task, "py02-1-x", 2, "", "第二次")
    [p] = (tmp_path / "4" / "编码课" / "AI老师对话").glob("*｜AI老师对话.md")
    text = p.read_text(encoding="utf-8")
    assert text.startswith("---\ntags:\n  - 编码课") and text.count("# ") >= 1 and text.count("### ") == 2
    assert "py02 · 打印 x（第 1 次没过）" in text and "- 检查说：AssertionError: 要打印 4\n" in text
    assert "  > 你觉得 x 里装着几？\n  > 再看一眼。" in text and "（第 2 次没过）" in text


def test_brief_says_where_student_is(tmp_path):
    c, _ = _two_levels(tmp_path)
    assert cc.brief(c, "py02") == "已过关 1 课，最近过关的是 py02；这一课先猜后看第一次猜错 1 题"
    assert cc.brief(cfg(tmp_path / "空"), None) == "已过关 0 课，还没有过关的课"


def test_progress_does_not_overwrite_unreadable_state(tmp_path):
    # 进度文件坏了：这一课的进度不写，别的课的记录不被清空
    c = cfg(tmp_path)
    put(tmp_path)
    st = tmp_path / "code-course.json"
    st.write_text('{"py01": {"passed": "2026-11-20"', encoding="utf-8")
    with pytest.raises(ValueError):
        cc.progress("py02", c, [exp(1, done="2026-11-27")], quiz=True)
    assert st.read_text(encoding="utf-8") == '{"py01": {"passed": "2026-11-20"'


def test_mirror_skips_when_state_unreadable(tmp_path):
    c, exps = _two_levels(tmp_path)
    assert cc.mirror(c, exps) is None
    note = tmp_path / "4" / "编码课" / "编码课进度.md"
    before = note.read_text(encoding="utf-8")
    (tmp_path / "code-course.json").write_text("{", encoding="utf-8")
    reason = cc.mirror(c, exps)
    assert isinstance(reason, str) and reason
    assert note.read_text(encoding="utf-8") == before
