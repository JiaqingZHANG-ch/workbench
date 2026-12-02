# 编码课页面 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** 左侧栏「编码课」页面（课列表 + 一课：视频 → 讲解 → 先猜后看 → 实验 + AI 老师），先上 py01–py04。

**Architecture:** 新模块 `code_course.py` 读 `04-AI学习/编码课/` 课笔记（解析规矩仿 `lessons._parse_note`），进度存 `data/code-course.json`，过关追加 `AI学习课/学习记录.md`；新模块 `tutor.py` 用 `chat` 的 key 和 `MODEL` 调一次 Messages API；前端新页 `pages/code.js`，复用 `lesson.js` 导出的 `player`/`quiz` 和 `practice.js` 导出的实验卡。

**Spec:** `docs/superpowers/specs/2026-11-27-coding-course-page-design.md`

## Global Constraints

- 测试：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`
- 课 id `py01`…；实验 id `py01-1-…`；任务.md `课: py01`；课笔记目录默认 `Path(cfg.map_progress_json).parent / "编码课"`。
- 老师：`chat.MODEL`、`effort: low`、`betas=["server-side-fallback-2026-07-01"]`、`fallbacks="default"`；只在检查红时调；不贴完整答案。
- 不提交、不推送。

## Review Focus

1. 课笔记缺块 / JSON 坏 → 接口 422 带「缺哪块」，列表照样列（无简介）。
2. 没 key 或 API 失败 → 老师接口返回 `{"ok": false}`，页面只显示测试报错 + 一句「老师这次没连上」。
3. 先猜后看题干里有代码块 → 显示成代码。
4. 练习页不再列 `py`/`c` 开头的题；地图课页的「跟着做」不受影响。
5. 实验看过答案当天写绿也算这课的实验做过（过关）；记录里注明。

---

### Task 1: `code_course.py` + 接口
- [ ] 测试 `tests/test_code_course.py`：解析一课（各块、quiz 校验、缺块报错）、`list_all` 按编号排并带状态（`new`/`quiz`/`passed`、`redo`、实验数和做对数）、`quiz_passed` 写进度、全部实验做对 + 先猜后看过 → `passed` 追加一次学习记录。
- [ ] 实现 `list_all(cfg)`、`get(lid, cfg)`、`progress(lid, cfg, wrong=None, quiz=False)`；接口 `GET /api/code`、`GET /api/code/{lid}`、`POST /api/code/{lid}/progress {quiz: bool, wrong: []}`。
- [ ] 绿。

### Task 2: `tutor.py` + 接口
- [ ] 测试（假 client）：prompt 里有讲解、任务、代码、输出、次数；不调用时机由前端决定；没 key → `{"ok": false}`。
- [ ] 实现 `ask(pid, round, cfg, client=None) -> dict`；接口 `POST /api/practice/{pid}/tutor {round}`。
- [ ] 绿。

### Task 3: 前端
- [ ] `index.html` 侧栏加「编码课」；`app.js` 路由 `/code`、标题。
- [ ] `lesson.js` 导出 `player`、`quiz(l, onPass)`；`practice.js` 导出实验卡，过滤掉 py/c 题、去掉编码课那栏。
- [ ] `pages/code.js`：列表、一课；实验卡红了自动请老师；「看答案」记 peek。
- [ ] `golinks.js` 编码课 → `#/code`（改测试）。

### Task 4: 课和实验 py01–py04
- [ ] 找视频（章节或字幕对上概念）。
- [ ] 写 4 篇课笔记，逐课 `code_course.get` 校验。
- [ ] 12 个实验（py03 含原 c1-01，py04 含原 c1-02、c1-03），出题脚本逐题验三遍；删旧 c1-* 文件夹。

### Task 5: 收尾
- [ ] 浏览器走一遍（列表、一课、先猜后看、实验红 → 老师说话）。
- [ ] 全套测试；AGENTS.md「工作台读的文件」加一行；`给日程助手的话.md` 去处改「编码课」页；开发日志。
