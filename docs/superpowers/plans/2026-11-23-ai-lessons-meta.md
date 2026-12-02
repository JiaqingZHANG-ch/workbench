# AI 学习课换角度 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 工作台里新增上课页：每课讲解+流程图+跑偏与判断+点选过关，过关写进 Obsidian 学习记录；网状图加「工作台实战」线。

**Architecture:** 新模块 `lessons.py` 读桌面地图里的原始课（复用 `ai_graph` 的抽取）和 Obsidian 里的课笔记，校验后给 `/api/lesson/{id}`；过关先追加学习记录再经 `map_sync.write` 标进度。前端新页 `pages/lesson.js`，mermaid 本地静态文件按需加载。

**Tech Stack:** FastAPI、pytest、原生 ES module、mermaid（vendored）。

**Spec:** `docs/superpowers/specs/2026-11-23-ai-lessons-meta-design.md`

## Global Constraints

- 桌面地图 HTML 只读；课笔记目录 = `map_progress_json.parent / "AI学习课"`（即 `17-AI学习/AI学习课/`），学习记录 = 该目录下 `学习记录.md`。
- 笔记块标题固定：`## 讲给十岁的你`、`## 流程图`、`## AI 替你做了什么`、`## AI 常在哪跑偏`、`## 你要做的判断`、`## 过关题`。
- 过关题 4–6 道，每道 `{"q","c","a","e"}`，`c` 3–4 个，`0 <= a < len(c)`。
- 没有打字题、没有实操；页面深色、无 backdrop-filter、无循环动画，窄屏可用。
- 错误提示用中文、说清下一步。测试只用 tmp 目录，不碰真实知识库和进度文件。

## Review Focus

- 学习记录文件被占用（`OSError`）→ 503，进度不变（Task 1 测）。
- 同一课过关两次 → 记录只一段，进度仍是过关（Task 1 测）。
- 笔记 frontmatter id 与文件名不符、题 `a` 越界、缺块 → 422 带原因（Task 1 测）。
- 地图里没有这个 id、笔记目录不存在 → 404（Task 1 测）。
- 工作台实战目录不存在 → 图和原来一样（Task 4 测）。

---

### Task 1: `lessons.py` 读课、校验、过关

**Files:** Create `src/workbench/lessons.py`, `tests/test_lessons.py`; Modify `src/workbench/ai_graph.py`（抽出 `raw_lessons(html) -> list[dict]`，`parse` 改用它）

**Interfaces — Produces:**
- `ai_graph.raw_lessons(html: str) -> list[dict]`（原始课对象；读不出抛 `GraphError`）
- `lessons.NotReady(Exception)`、`lessons.BadNote(Exception)`
- `lessons.notes_dir(cfg) -> Path`
- `lessons.get(lid: str, cfg=None) -> dict`：`{id, week, title, line, video: {yt, start, seg, title, ch} | None, kid, flow, ai_does, drifts: [str], judge: [str], quiz: [...], done: bool}`
- `lessons.passed(lid: str, wrong: list[dict], cfg=None) -> dict`：`wrong` 每项 `{"q": 题号, "picked": 选项号}`；返回 `{"id", "recorded": bool}`；记录写不进抛 `OSError`

- [ ] 测试：`get` 合并地图字段与笔记各块；笔记不存在 → `NotReady`；id 不符 / `a` 越界 / 缺 `## 过关题` → `BadNote`；`passed` 两次 → 记录里 `<!-- lesson:w2d3 -->` 只出现一次、进度 `done["w2d3"] is True`；记录文件写入抛 `OSError` 时进度文件不变。
- [ ] 实现：笔记用 `rglob(f"{lid}.md")` 找；frontmatter 用简单 `---` 切分 + `key: value`；块按 `## ` 切；流程图取 ```` ```mermaid ```` 里的源码，题取 ```` ```json ````；记录段落含日期、课名、「学完能判断」（`judge[0]`）、第一次答错的题原文和所选项原文。
- [ ] 跑 `uv run pytest -q tests/test_lessons.py tests/test_ai_graph.py`，全过；提交。

### Task 2: API 与助手

**Files:** Modify `src/workbench/api.py`, `src/workbench/chat.py`; Test `tests/test_lessons.py`

- [ ] `GET /api/lesson/{lid}`：`NotReady` → 404「这一课还没备好：在 Claude 里说『备第 N 周的课』」；`BadNote` → 422 原因；地图读不了 → 503。
- [ ] `POST /api/lesson/{lid}/pass` body `{"wrong": [{"q": int, "picked": int}]}`：`OSError` → 503「学习记录暂时写不进，等一下再点过关」；成功后 `events.publish("map")`。
- [ ] `chat.SYSTEM` 加：「问到用户会什么、学到哪、哪里容易判断错，先 read_note 读 17-AI学习/AI学习课/学习记录.md」。
- [ ] 测 404/422/200 三条；提交。

### Task 3: 上课页 + 网状图接上

**Files:** Create `web/pages/lesson.js`, `web/lesson.css`, `web/vendor/mermaid.min.js`; Modify `web/app.js`（`'/lesson': 'lesson'`，`TITLES.lesson='上课'`，`body.map` 也作用于 lesson，返回链接回 `map`），`web/pages/map.js`（「去学这一课」→ `#/lesson?id=<下一课或第一课>`，包含哪几课每行可点进对应课；去掉「打开训练地图」按钮）

- [ ] 页面顺序：标题与「第 N 周 · 技能线」→ 讲给十岁的你 → 流程图（mermaid 深色主题渲染失败就显示源码）→ AI 替你做了什么 / 常在哪跑偏 / 你要做的判断 → 「有空再看」按钮点开 iframe（`youtube-nocookie.com/embed/<yt>?start=<start>&rel=0`）+ `seg` → 过关题一次一道：点选即判，显示 `e`；错题排到队尾重答；全对后 POST pass，显示「过关了，已记进学习记录」和「下一课」链接。
- [ ] 404/422/503 原样显示提示；已过关的课顶部显示「已过关」，仍可做题但不再 POST。
- [ ] 浏览器验证桌面 1440 与 375：无横向溢出、无控制台错误；提交。

### Task 4: 工作台实战线

**Files:** Modify `src/workbench/ai_graph.py`（`load(path, notes=None)` 并入 `AI学习课/工作台实战/_topic.md` 和 `b*.md`），`src/workbench/api.py`（传入笔记目录），`lessons.py`（`b` 开头的课骨架从笔记 frontmatter 取 `title`，无视频）；Test `tests/test_ai_graph.py`

- [ ] 测试：目录不存在 → 图不变；存在 → 多一条线 `bench`、一个节点 `bench`、`lessons_total` 加上课数、`relate` 边按 `_topic.md` 的 `relate: w5,w17` 连。
- [ ] 缓存键加上笔记目录里这些文件的 mtime；提交。

### Task 5: 写课（会话内容活，不是代码）

- [ ] 第 2、3 周 12 课笔记 + 工作台实战 `_topic.md` 和 b1–b6，按规格标准写；每写完一批跑 `lessons.get` 全部校验通过。
- [ ] 第 1 周已过的课：以进度文件 `done` 为准，一次性往学习记录补段，标「旧版过关，没有答题记录」。
- [ ] 知识库 `CLAUDE.md` 加一句读学习记录的规则。

### Task 6: 收尾

- [ ] `uv run pytest -q` 全过；重启 8790；浏览器走一遍：网状图 → 一课 → 做题过关 → 记录里多一段 → 网状图变亮（用 tmp 配置或在真实课上由用户自己过关，不替用户点真实过关）。
- [ ] 提交、推 ui-v4。
