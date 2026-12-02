import json

from workbench import skills
from workbench.config import Config

CODE_NOTE = """---
id: {lid}
title: {title}
---
## 讲给十五岁的你
讲解内容。
## 电脑一步步怎么跑
| 行 | x |
|---|---|
| 1 | 1 |
## 常见的错
- 错例
## 法语关键词
- 词（mot）
## 先猜后看
```json
[{{"q": "a", "c": ["1", "2", "3"], "a": 0, "e": "e"}},
 {{"q": "b", "c": ["1", "2", "3"], "a": 1, "e": "e"}},
 {{"q": "c", "c": ["1", "2", "3"], "a": 2, "e": "e"}}]
```
"""

AI_NOTE = """---
id: {lid}
title: {title}
---
## 讲给十岁的你
讲解。
## 流程图
```mermaid
graph LR
A-->B
```
## AI 替你做了什么
说明。
## AI 常在哪跑偏
- 跑偏
## 你要做的判断
- 判断
## 过关题
```json
[{{"q": "1", "c": ["a", "b", "c"], "a": 0, "e": "e"}},
 {{"q": "2", "c": ["a", "b", "c"], "a": 0, "e": "e"}},
 {{"q": "3", "c": ["a", "b", "c"], "a": 0, "e": "e"}},
 {{"q": "4", "c": ["a", "b", "c"], "a": 0, "e": "e"}}]
```
"""


def _cfg(tmp_path, with_vault=True):
    courses = tmp_path / "02-课程"
    courses.mkdir(parents=True, exist_ok=True)
    return Config(
        schedule_json=tmp_path / "s.json",
        map_html=tmp_path / "m.html",
        courses_dir=courses,
        db_path=tmp_path / "w.db",
        vault_name="V",
        map_progress_json=tmp_path / "04-AI学习" / "前线训练地图进度.json",
        vault_dir=tmp_path if with_vault else None,
    )


def _put_code(tmp_path, lid, title, level="第1级"):
    d = tmp_path / "04-AI学习" / "编码课" / level
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{lid}.md").write_text(CODE_NOTE.format(lid=lid, title=title), encoding="utf-8")


def _put_ai(tmp_path, lid, title, topic="原理"):
    d = tmp_path / "04-AI学习" / "AI学习课" / topic
    d.mkdir(parents=True, exist_ok=True)
    (d / "_topic.md").write_text(f"---\nline: {topic}\nname: {topic}\n---\n", encoding="utf-8")
    (d / f"{lid}.md").write_text(AI_NOTE.format(lid=lid, title=title), encoding="utf-8")


def _set_ai_done(tmp_path, done: dict):
    p = tmp_path / "04-AI学习" / "前线训练地图进度.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"savedAt": "2026-11-30T00:00:00Z", "progress": {"done": done}}), encoding="utf-8")


def _set_code_state(tmp_path, state: dict):
    (tmp_path / "code-course.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def _put_route(tmp_path, text: str, checks: dict | None = None):
    p = tmp_path / "04-AI学习" / "学习路线.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    if checks is not None:
        (tmp_path / "route-checks.json").write_text(json.dumps(checks, ensure_ascii=False), encoding="utf-8")


def _put_review(tmp_path, course: str, lines: list[str], weights: str | None = None):
    d = tmp_path / "02-课程" / course
    d.mkdir(parents=True, exist_ok=True)
    (d / "复习进度.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if weights is not None:
        (tmp_path / "02-课程" / "课程权重.md").write_text(weights, encoding="utf-8")


def test_build_four_groups_in_order(tmp_path):
    c = _cfg(tmp_path)
    _put_code(tmp_path, "py01", "变量与赋值")
    _set_code_state(tmp_path, {"py01": {"quiz": "2026-11-28", "passed": "2026-11-28"}})
    _put_ai(tmp_path, "p1", "模型怎么回话")
    _set_ai_done(tmp_path, {"p1": True})
    _put_route(
        tmp_path,
        "## 第1周 ｜ 让模型跑起来 ｜ 2026-11-30\n- wf:w1-demo 跑通一次调用（60）\n",
        {"w1-demo": "2026-11-29"},
    )
    _put_review(tmp_path, "概率论", ["- [x] 01 贝叶斯决策", "- [ ] 02 线性分类"])

    text = skills.build(c, [])
    assert text.startswith("# 技能清单\n\n工作台自动生成，只用来看：学完一课、勾完一章就整份重写。")
    assert "Python 编码 1 课 · AI 原理与 Agent 1 课 · 学习路线 1 步 · 学校课程 1 章" in text
    heads = ["## Python 编码", "## AI 原理与 Agent 工程", "## 学习路线", "## 学校课程"]
    pos = [text.index(h) for h in heads]
    assert pos == sorted(pos)


def test_empty_group_says_none(tmp_path):
    c = _cfg(tmp_path)
    text = skills.build(c, [])
    assert "Python 编码 0 课 · AI 原理与 Agent 0 课 · 学习路线 0 步 · 学校课程 0 章" in text
    assert text.count("\n还没有\n") == 4 or text.rstrip().endswith("\n还没有")
    for h in ("## Python 编码", "## AI 原理与 Agent 工程", "## 学习路线", "## 学校课程"):
        seg = text.split(h, 1)[1].split("\n## ", 1)[0].strip()
        assert seg == "还没有"


def test_code_lesson_line(tmp_path):
    c = _cfg(tmp_path)
    _put_code(tmp_path, "py01", "变量和类型")
    _set_code_state(tmp_path, {"py01": {"quiz": "2026-11-28", "passed": "2026-11-28"}})
    exps = [
        {"id": "py01-1", "lesson": "py01", "done": "2026-11-28", "redo": False, "title": "实验1"},
        {"id": "py01-2", "lesson": "py01", "done": None, "redo": False, "title": "实验2"},
    ]
    text = skills.build(c, exps)
    assert "- 变量和类型 · py01 · 实验 py01-1 · 2026-11-28" in text


def test_ai_lesson_date_from_record(tmp_path):
    c = _cfg(tmp_path)
    _put_ai(tmp_path, "p11", "分词和采样温度")
    _put_ai(tmp_path, "p12", "嵌入向量")
    _set_ai_done(tmp_path, {"p11": True, "p12": True})
    rec = tmp_path / "04-AI学习" / "AI学习课" / "学习记录.md"
    rec.write_text(
        "# AI 学习记录\n\n<!-- lesson:p11 -->\n### 2026-11-29 · 第 2 周 · 分词\n- 学完能判断：温度越高越发散\n",
        encoding="utf-8",
    )
    text = skills.build(c, [])
    assert "- 分词和采样温度 · p11 · 2026-11-29" in text
    assert "- 嵌入向量 · p12 · —" in text


def test_route_skips_code_and_ai_steps(tmp_path):
    c = _cfg(tmp_path)
    _put_code(tmp_path, "py01", "变量")
    _set_code_state(tmp_path, {"py01": {"passed": "2026-11-28"}})
    _put_ai(tmp_path, "p1", "模型回话")
    _set_ai_done(tmp_path, {"p1": True})
    _put_route(
        tmp_path,
        "## 第1周 ｜ 跑通 ｜ 2026-11-30\n- code:py01\n- ai:p1\n- wf:w1-ollama 本地模型接 JSON（60）\n",
        {"w1-ollama": "2026-11-29"},
    )
    text = skills.build(c, [])
    route_sec = text.split("## 学习路线", 1)[1].split("\n## ", 1)[0]
    assert "- 本地模型接 JSON · 第 1 周 · 2026-11-29" in route_sec
    assert "py01" not in route_sec and "p1" not in route_sec


def test_review_strips_wikilinks(tmp_path):
    c = _cfg(tmp_path)
    _put_review(
        tmp_path,
        "数据库",
        [
            "- [x] [[数据库｜从零复习 01 宇宙|01 宇宙从哪来]]",
            "- [x] [[纯双链章节]]",
        ],
    )
    text = skills.build(c, [])
    assert "- 01 宇宙从哪来 · 数据库 · —" in text
    assert "- 纯双链章节 · 数据库 · —" in text
    assert "[[" not in text.split("## 学校课程", 1)[1]


def test_french_name_from_weight_code(tmp_path):
    c = _cfg(tmp_path)
    weights = (
        "| 课程 | 代码 | 权重 | 资料 |\n"
        "|---|---|---|---|\n"
        "| 计算机网络 | INFO303 Réseaux informatiques | 4 | 课程/网络 |\n"
        "| 市场调研项目 | 市场分析 / 市场预测 | 4 | 项目 |\n"
        "| 操作系统 | INFO302 | 3 | 课程/操作系统 |\n"
    )
    _put_review(tmp_path, "计算机网络", ["- [x] 01 TCP"], weights=weights)
    _put_review(tmp_path, "市场调研项目", ["- [x] 01 数据清洗"])
    _put_review(tmp_path, "操作系统", ["- [x] 01 进程"])
    text = skills.build(c, [])
    assert "### 计算机网络 Réseaux informatiques" in text
    assert "### 市场调研项目\n" in text
    assert "### 操作系统\n" in text


def test_order_newest_first_undated_last(tmp_path):
    c = _cfg(tmp_path)
    _put_ai(tmp_path, "p1", "最早课")
    _put_ai(tmp_path, "p2", "无日期一")
    _put_ai(tmp_path, "p3", "最新课")
    _put_ai(tmp_path, "p4", "无日期二")
    _set_ai_done(tmp_path, {"p1": True, "p2": True, "p3": True, "p4": True})
    rec = tmp_path / "04-AI学习" / "AI学习课" / "学习记录.md"
    rec.write_text(
        "<!-- lesson:p1 -->\n### 2026-11-20 · 第 1 周 · 最早课\n\n"
        "<!-- lesson:p3 -->\n### 2026-11-29 · 第 2 周 · 最新课\n",
        encoding="utf-8",
    )
    text = skills.build(c, [])
    sec = text.split("## AI 原理与 Agent 工程", 1)[1].split("\n## ", 1)[0]
    lines = [ln for ln in sec.splitlines() if ln.startswith("- ")]
    assert lines == [
        "- 最新课 · p3 · 2026-11-29",
        "- 最早课 · p1 · 2026-11-20",
        "- 无日期一 · p2 · —",
        "- 无日期二 · p4 · —",
    ]


def test_one_source_broken_others_still_written(tmp_path):
    c = _cfg(tmp_path)
    _put_code(tmp_path, "py01", "变量")
    _set_code_state(tmp_path, {"py01": {"passed": "2026-11-28"}})
    _put_ai(tmp_path, "p1", "模型")
    _set_ai_done(tmp_path, {"p1": True})
    _put_review(tmp_path, "概率论", ["- [x] 01 入门"])
    # 学习路线.md 不存在
    text = skills.build(c, [])
    assert "- 变量 · py01 · 2026-11-28" in text
    assert "- 模型 · p1 · —" in text
    assert "- 01 入门 · 概率论 · —" in text
    route_sec = text.split("## 学习路线", 1)[1].split("\n## ", 1)[0].strip()
    assert route_sec == "还没有"


def test_mirror_no_vault_dir_returns_reason(tmp_path):
    c = _cfg(tmp_path, with_vault=False)
    reason = skills.mirror(c, [])
    assert isinstance(reason, str) and reason
    assert not (tmp_path / skills.FILE).exists()


def test_mirror_null_skills_dir_means_vault_root(tmp_path):
    c = _cfg(tmp_path, with_vault=True)
    c.skills_dir = None  # config.json 里写了 null
    assert skills.mirror(c, []) is None
    assert (tmp_path / skills.FILE).is_file()


def test_mirror_unreadable_code_state_does_not_write(tmp_path):
    c = _cfg(tmp_path, with_vault=True)
    _put_code(tmp_path, "py01", "变量")
    _set_code_state(tmp_path, {"py01": {"passed": "2026-11-28"}})
    assert skills.mirror(c, []) is None
    out = tmp_path / skills.FILE
    before = out.read_text(encoding="utf-8")
    (tmp_path / "code-course.json").write_text("{", encoding="utf-8")
    reason = skills.mirror(c, [])
    assert isinstance(reason, str) and reason
    assert out.read_text(encoding="utf-8") == before
