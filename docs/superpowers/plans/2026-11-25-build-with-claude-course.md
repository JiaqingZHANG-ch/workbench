# 「跟着 Claude 搭工作台」课程线 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 AI 学习路线里加一条新线「跟着 Claude 搭工作台」，上课页能显示必看视频和「跟着做」动手步骤，先备好 m1–m3。

**Architecture:** 新线就是 `04-AI学习/AI学习课/跟着Claude搭工作台/` 一个带 `_topic.md` 的文件夹，`lessons.with_topics` 自动认。代码只动三处：`lessons._parse_note` 多认一个可选小节 `## 跟着做`；`lessons.get` 给专题课从 frontmatter 读视频；`lesson.js` 把视频和步骤画成一块「跟着做」。

**Tech Stack:** Python 3 + FastAPI（`src/workbench/`），pytest，原生 JS（`web/pages/`），Obsidian 笔记。

**Spec:** `docs/superpowers/specs/2026-11-25-build-with-claude-course-design.md`

## Global Constraints

- 课格式照 `docs/superpowers/specs/2026-11-23-ai-lessons-meta-design.md`：讲给十岁的你 → mermaid 流程图 → AI 替你做了什么 / 常在哪跑偏 / 你要做的判断 → 4–6 道情景选择题（JSON `{"q","c","a","e"}`），另加 `## 跟着做`。
- 文件夹 `04-AI学习/AI学习课/跟着Claude搭工作台/`，`_topic.md`：`line: make`、`name: 跟着 Claude 搭工作台`、`short: 搭建过程`；课 id `m1`…`m15`。
- 「跟着做」：开头一段必看演示视频，下面一次两三步、十岁孩子能跟的动手步骤；在 `AI工作空间/项目/练习工作台/` 里做，不碰真工作台；写法通用，不写用户私人内容。
- 视频优先 Anthropic 官方 Claude Code 视频；每个链接写课时打开确认能看、内容对得上。
- 每课不写简历句子；能力清单只在 m15 出（这次不写 m15）。
- 课里例子只用真实记录：git 历史、`docs/superpowers/specs/`、`05-产品开发/开发日志/`。
- 动知识库前加载 `obsidian:obsidian-markdown`；改工作台 UI 前先跑 impeccable。
- 不往真数据库、真进度文件写假数据；浏览器验收用 stub fetch，不点会写东西的按钮。
- 推送要用户点头。`docs/handoff/` 不 `git add`。

## Review Focus

- 有 `## 跟着做` 但 frontmatter 没写视频的课：页面照样显示步骤，不报错（Task 1 测试 `test_follow_without_video`）。
- 旧课（w / b / p）没有 `## 跟着做`：解析结果 `follow` 为 `None`，页面和以前一样（Task 1 测试 `test_old_note_has_no_follow`）。
- frontmatter `video_t` 写成非数字：当 0 秒，不让整课打不开（Task 1 测试 `test_bad_video_start_is_zero`）。
- 「跟着做」里的编号步骤换行要原样显示，不挤成一段（Task 2 用 `white-space: pre-line`，浏览器里看）。
- m1…m15 在网状图里按数字排（m10 在 m9 后面）：`_num` 已经按数字排，Task 3 校验时看网上顺序。

---

### Task 1: 课文解析认「跟着做」和专题课视频

**Files:**
- Modify: `src/workbench/lessons.py`（`SECTIONS` 旁加可选小节；`_parse_note` 返回 `follow`；`get` 读 frontmatter 视频、返回 `follow`）
- Test: `tests/test_lessons.py`

**Interfaces:**
- Produces: `lessons.get(lid)` 多一个键 `follow: str | None`（`## 跟着做` 的原文，去掉首尾空白）。专题课的 `video` 从 frontmatter 取：`video`（YouTube id）、`video_t`（起始秒）、`video_title`、`video_ch`，组成和地图课一样的 `{"yt","start","seg","title","ch"}`（`seg` 为空串）；没写 `video` 时为 `None`。地图课（w）的 `video` 不变。

- [ ] **Step 1: 写失败测试**（放在专题文件夹里，照 `test_each_topic_lesson_is_its_own_node` 的建文件夹方式）

```python
def test_follow_and_frontmatter_video(cfg):
    # 专题课：frontmatter 写视频，正文多一节「跟着做」
    ...  # 建 跟着Claude搭工作台/_topic.md（line: make）和 m1.md
    l = lessons.get("m1", cfg)
    assert l["follow"] == "1. 打开练习文件夹\n2. 对 Claude 说：先问我问题"
    assert l["video"] == {"yt": "abc123", "start": 30, "seg": "", "title": "T", "ch": "Anthropic"}
    assert l["line"] == "make"

def test_follow_without_video(cfg):
    l = lessons.get("m1", cfg)  # 同上但 frontmatter 没有 video
    assert l["follow"] and l["video"] is None

def test_bad_video_start_is_zero(cfg):
    l = lessons.get("m1", cfg)  # video_t: 半分钟
    assert l["video"]["start"] == 0

def test_old_note_has_no_follow(cfg):
    put(cfg, note())
    assert lessons.get("w2d1", cfg)["follow"] is None
```

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_lessons.py -q`
Expected: 新的 4 个 FAIL（`KeyError: 'follow'`），旧的全过。

- [ ] **Step 3: 实现**

`_parse_note`：`## 跟着做` 不进 `SECTIONS`（不是必填），单独认成 `follow`。`get`：`raw is None` 时用 `n.get("video")` 等字段组 `video`，`video_t` 用 `int()`，失败就 0；返回值加 `"follow": n["follow"]`。

- [ ] **Step 4: 跑全部测试**

Run: `uv run pytest -q`
Expected: 全过（原来 342 passed, 8 xfailed，现在多 4 个 passed）。

- [ ] **Step 5: Commit**

```bash
git add src/workbench/lessons.py tests/test_lessons.py
git commit -m "feat(lessons): 专题课认「跟着做」小节和 frontmatter 里的视频"
```

### Task 2: 上课页画「跟着做」，网状图给新线配色

**Files:**
- Modify: `web/pages/lesson.js`（`render` 里插「跟着做」；`video()` 支持必看模式）
- Modify: `web/lesson.css`（`.ls-follow` 一块）
- Modify: `web/pages/map.js:42`（`COLOR` 加 `make`）

**Interfaces:**
- Consumes: Task 1 的 `l.follow`、`l.video`。

- [ ] **Step 1: 先跑 impeccable**：`impeccable context --target web/pages/lesson.js`，读 craft-floor，再动手。
- [ ] **Step 2: 实现**
  - `l.follow` 有值时，在「你要做的判断」后、过关题前加 `sec('跟着做')`：顶上是视频（必看：标题「先看这段视频」，不写「没时间就跳过」），下面是 `l.follow` 的段落，`.ls-follow p { white-space: pre-line }`。
  - `l.follow` 为空时照旧：有视频就放「有空再看视频」。
  - `COLOR.make` 用一个和现有八色区分得开的深色（如 `#B45309`），白底上看得清。
- [ ] **Step 3: 浏览器验收**：内置浏览器打开 `#/lesson?id=m1`，用 stub fetch 返回一课带 `follow` 和 `video` 的假数据（不写真数据），截图看：步骤换行正确、视频按钮在步骤上面、手机宽度 375 不横向滚动；再看一课没有 `follow` 的旧课样子不变。不点过关按钮。
- [ ] **Step 4: Commit**

```bash
git add web/pages/lesson.js web/lesson.css web/pages/map.js
git commit -m "feat(lesson-page): 跟着做一块，必看视频放在步骤上面"
```

### Task 3: 补开发日志，写新线和 m1–m3

**Files:**
- Modify: `U:/Obsidian/AI知识库/05-产品开发/开发日志/2026-11-25｜开发日志.md`
- Create: `U:/Obsidian/AI知识库/04-AI学习/AI学习课/跟着Claude搭工作台/_topic.md`、`m1.md`、`m2.md`、`m3.md`

- [ ] **Step 1: 加载 `obsidian:obsidian-markdown`**，读开发日志现有格式，补 11-25 的事：话筒自动发送、Revu 按钮返工、钩子误拦法语、/doctor 清理、清空 MEMORY.md、AI工作空间 挪出知识库。只写真发生的。
- [ ] **Step 2: 写 `_topic.md`**：frontmatter 照 Global Constraints；`about`、`can` 各一行；`link_m4_b*` 这类重叠指向等写到那几课再加（这次 m1–m3 不和工作台实战重叠就不加）。课笔记是程序读的：照现有 b1.md 的写法，frontmatter 只写 `id`、`title`、`video`、`video_t`、`video_title`、`video_ch`。
- [ ] **Step 3: 写 m1（先问清楚再动手）、m2（把聊的写下来：设计文档）、m3（把大活拆成小步：计划）**。例子分别取 `2026-11-22-workbench-design.md` 那次设计、它的 spec、`docs/superpowers/plans/` 里一份计划。m1 开头列跟学者要装的：Claude Code（付费）、Obsidian、superpowers 插件（必装）、impeccable（选装）。每课配一个视频：打开链接确认能看、讲的是同一件事，记下起始秒。
- [ ] **Step 4: 逐课校验**

Run（在工作台目录）: `uv run python -c "from workbench import lessons; [lessons.get(i) for i in ('m1','m2','m3')]; print('ok')"`
Expected: `ok`

- [ ] **Step 5: 网状图里看**：`uv run python -c "from workbench import lessons, ai_graph; ..."` 或打开 `/api/graph`（只读），确认多了 `make` 线、m1→m2→m3 连着。上课页打开 m1 看一眼（只看，不答题）。

### Task 4: 日程规则跟上

**Files:**
- Modify: `U:/Obsidian/AI知识库/07-个人档案/AI记忆/我的规则.md`
- Modify: `U:/Obsidian/AI知识库/01-每日/给日程助手的话.md`

- [ ] **Step 1:** 用 workbench `remember`（file 规则，section 学习与项目）：「② AI 学习路线（前线训练地图）」那条改成「② AI 学习：跟着 Claude 搭工作台，一天一课，看视频 + 动手做完才算（前线训练地图暂停、不删）」，旧原文给 `replaces`；再记一条「这条线要配必看视频和简化动手练习，不适用 AI 课不要实操」。MCP 连不上或 `replaces` 对不上，就加载 obsidian-markdown 直接改，旧条目挪进「改过的」。
- [ ] **Step 2:** `给日程助手的话.md` 末尾加一行 11-25 长期规则：从 11-26 起「② AI 学习」排「跟着 Claude 搭工作台」下一课（看视频 + 动手做），11-26 EGG 答辩那天放得下才排。
- [ ] **Step 3:** 读两份文件确认写进去了，格式没坏。

### Task 5: 收尾

- [ ] **Step 1:** `uv run pytest -q` 全过。
- [ ] **Step 2:** Commit spec 和 plan：

```bash
git add docs/superpowers/specs/2026-11-25-build-with-claude-course-design.md docs/superpowers/plans/2026-11-25-build-with-claude-course.md
git commit -m "docs: 跟着 Claude 搭工作台课程线的设计和计划"
```

- [ ] **Step 3:** 问用户要不要推送（ui-v4 → main）。`log_done` 记一笔。
