# 交错学习路线 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把编码课、AI 原理与编排、Agent/LLM 工程排成一条路线，工作台算出「下一步」，主页、日程、每天排程都跟着它走。

**Architecture:** 路线是库里的一份笔记 `04-AI学习/学习路线.md`（一行一步）。新模块 `route.py` 读它，结合编码课进度（`code_course`）和 AI 课进度（`lessons`）算出每一步完成没有、课写好没有、下一步是哪一步；`/api/route` 和 MCP 工具 `learning_route` 把结果给主页和清晨排程。

**Tech Stack:** Python 3 / FastAPI / pytest，前端原生 ES module，node 跑 golinks 测试。

**Spec:** `docs/superpowers/specs/2026-11-28-learning-route-design.md`

## Global Constraints

- 路线笔记只认两种行：`- code:<课号>` 和 `- ai:<课号>`，课号后面可以跟空格和说明文字；`## ` 小标题是段名；别的行都当说明。
- AI 这边只放 core（p1–p10）和 agent 线的 25 课（w14–w18 去掉 w16d5、w17d2、w18d3、w18d4、w18d5）。
- 课没写好（编码课找不到 pyNN.md；AI 课 `lessons.get` 抛 NotReady/BadNote）= 「待补」，算进总数但跳过，不当下一步。
- 编码课完成 = `code-course.json` 里这课 passed；AI 课完成 = `lessons._done(cfg).get(id)` 为真。
- 不改编码课和 AI 课已有的内容、格式、过关规则；不新开页面；网络球不动。
- 改库里程序读的文件（`给日程助手的话.md`、`学习路线.md`）前先加载 `obsidian:obsidian-markdown` 技能，保持程序认的格式。
- 测试命令：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`

## Review Focus

- 路线笔记不存在或读不了：`/api/route` 返回 `error` 一句中文，主页 AI 卡照旧显示原来的「正在学」，不报错。
- 同一课号在路线里写了两次：只算一次，结果里 `dup` 列出它（Task 1 测）。
- 所有课都完成了：`next` 为 None，主页显示「路线走完了」（Task 1、Task 4）。
- 路线里写了一个根本不存在的课号（打错字）：当「待补」列进 `missing`，不崩（Task 1 测）。
- 日程标题里括号中带课号（golinks 会先去掉括号再匹配别的）：课号要从原标题里取（Task 5 测）。

---

### Task 1: route.py 读路线、算进度

**Files:**
- Create: `src/workbench/route.py`
- Test: `tests/test_route.py`

**Interfaces:**
- Produces:
  - `FILE = "学习路线.md"`；`path(cfg) -> Path` = `Path(cfg.map_progress_json).parent / FILE`
  - `parse(text: str) -> list[dict]`：每步 `{"kind": "code"|"ai", "id": str, "section": str}`，按出现顺序，重复的只留第一个
  - `status(cfg, exps: list[dict]) -> dict`：`{"steps": [...], "done": int, "total": int, "next": dict|None, "missing": [id], "dup": [id]}`；每步多出 `title`、`done: bool`、`ready: bool`、`href`（编码课 `#/code?id=<id>`，AI 课 `#/lesson?id=<id>`）。文件不在时返回 `{"error": "还没有学习路线：…", "steps": [], "done": 0, "total": 0, "next": None, "missing": [], "dup": []}`
- Consumes: `code_course.list_all(cfg, exps)`（拿 id/title/status）；`lessons.get(lid, cfg)`、`lessons._done(cfg)`、`lessons.NotReady`、`lessons.BadNote`

- [ ] **Step 1: 写失败的测试** `tests/test_route.py`，用 `tests/test_code_course.py` 的 `cfg(tmp_path)` 写法和 monkeypatch：
  - `test_parse_reads_steps_sections_and_ignores_prose`：`"## 地基\n说明\n- code:py01 print\n- ai:p1\n## 后面\n- code:py02\n"` → `[{"kind":"code","id":"py01","section":"地基"}, {"kind":"ai","id":"p1","section":"地基"}, {"kind":"code","id":"py02","section":"后面"}]`
  - `test_parse_keeps_first_of_duplicates`：两行 `- code:py01` → 只一步
  - `test_status_next_skips_done_and_not_ready`：monkeypatch `code_course.list_all` 返回 py01 passed、py02 new；`lessons.get` 对 `p1` 抛 `NotReady`、对 `p2` 返回 `{"title": "上下文窗口"}`；`lessons._done` 返回 `{}`；路线 `py01, p1, p2, py02` → `done == 1`、`total == 4`、`next["id"] == "p2"`、`missing == ["p1"]`
  - `test_status_all_done_has_no_next`：全部完成 → `next is None`、`done == total`
  - `test_status_unknown_code_id_is_missing`：路线里 `py99`（list_all 里没有）→ 在 `missing`，不抛错
  - `test_status_dup_listed`：路线里 py01 写两次 → `dup == ["py01"]`、`total == 1`
  - `test_status_no_file_returns_error`：没写文件 → `"error" in out` 且 `out["next"] is None`
- [ ] **Step 2: 跑测试确认失败**：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_route.py`，Expected：`ModuleNotFoundError: workbench.route`
- [ ] **Step 3: 实现 `parse` 和 `status`**（`parse` 用正则 `^- (code|ai):(\S+)`；`dup` 由 `parse` 之外再扫一遍得到，或 `parse` 返回前顺手记，二选一）
- [ ] **Step 4: 跑测试确认通过**，Expected：7 passed
- [ ] **Step 5: 提交** `git add src/workbench/route.py tests/test_route.py && git commit -m "学习路线：route.py 读路线笔记、算每步完成没有和下一步"`

### Task 2: `/api/route` 和 MCP 工具 `learning_route`

**Files:**
- Modify: `src/workbench/api.py`（加在 `/api/code/{lid}/progress` 后面）
- Modify: `src/workbench/mcp_server.py`（加在 `learning_progress` 后面）
- Test: `tests/test_api_smoke.py`、`tests/test_mcp_tools.py`

**Interfaces:**
- Consumes: `route.status(cfg, exps)`（Task 1）；api.py 里现成的 `_exps()`
- Produces: `GET /api/route` → `route.status(load_config(), _exps())`，OSError 时 503「路线笔记暂时读不了」；MCP `learning_route() -> dict` 返回 `{"next": {"kind","id","title"}|None, "done", "total", "missing"}`，docstring 写明「清晨排程用：日程里那 1 小时写『学习路线：<title>（<id>）』」

- [ ] **Step 1: 写失败的测试**：smoke 里 `test_route_endpoint` monkeypatch `route.status` 返回固定 dict，`GET /api/route` 200 且原样返回；mcp 里 `test_learning_route_trims` 断言只返回 next/done/total/missing 四个键、next 只有 kind/id/title。照各自文件里现有测试的 client / monkeypatch 写法。
- [ ] **Step 2: 跑测试确认失败**（404 / AttributeError）
- [ ] **Step 3: 实现两处**
- [ ] **Step 4: 跑全部测试**，Expected：全绿
- [ ] **Step 5: 提交** `git commit -m "学习路线：/api/route 和 MCP learning_route"`

### Task 3: 课笔记写了 title 就用笔记的标题

**Files:**
- Modify: `src/workbench/lessons.py:139`（`get` 里的 `"title"`）
- Test: `tests/test_lessons.py`

**Interfaces:** `lessons.get(lid)["title"]` = 笔记属性区 `title`，没写才用地图标题（专题课照旧 `n.get("title", lid)`）。

- [ ] **Step 1: 写失败的测试** `test_note_title_overrides_map_title`：`note()` 的属性区加一行 `title: 先看报错的最后一行`，`lessons.get("w2d1", cfg)["title"] == "先看报错的最后一行"`；原 `test_get_merges_map_and_note` 不加 title 时仍是「先读最后一行」
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 改一行**：`n.get("title") or (raw["title"] if raw else lid)`
- [ ] **Step 4: 跑全部测试**，Expected：全绿
- [ ] **Step 5: 提交** `git commit -m "AI 课：笔记写了 title 就用笔记的标题（Agent 课只讲原理，地图标题是动手的话）"`

### Task 4: 排出 `学习路线.md`

**Files:**
- Create: `U:/Obsidian/AI知识库/04-AI学习/学习路线.md`（库里，不进 git）

**Interfaces:** Consumes Task 1 的格式和 `route.status`。

- [ ] **Step 1: 加载 `obsidian:obsidian-markdown` 技能**；拿编码课全部课号和标题（`GET /api/code`）、core p1–p10、agent 25 课的 id 和标题（`GET /api/ai-graph` 里 w14–w18 的 lessons）
- [ ] **Step 2: 写笔记**。开头一段大白话说明这是什么、怎么用（「工作台每天从第一个没完成的步往下走」）；然后分段，每段 `## ` 标题，一行一步、课号后跟标题。排法照 spec「目标 2」：
  - 地基：第 1–5 级，第 1 级后放 p1、第 2 级后放 p2、第 3 级后放 p3（不写代码也能懂的概念）
  - 笔试：第 6–7 级
  - 评测：w17 的 agent 课（w17d1、w17d3–d6）→ 第 8 级
  - RAG：p4、p5 → 第 9 级
  - Agent：w14、w15、w16（去掉 d5）、p6–p10、w18（d1、d2、d6）→ 第 10 级
  - 往上爬：第 11 级
- [ ] **Step 3: 校验**：`curl -s http://127.0.0.1:8790/api/route`（Task 2 要先重启 8790），Expected：`total` 约 141、`dup == []`、`missing` 只有还没写的 w 课、`next` 是第一个没过关的编码课
- [ ] **Step 4: 不提交**（库里的笔记，不在 workbench 仓库）

### Task 5: 主页显示路线下一步；日程弹窗链到那一课

**Files:**
- Modify: `web/pages/today.js`（`drawAI` 的「正在学」那块，`Promise.all` 里多取 `/api/route`）
- Modify: `web/home.css`（复用 `.ai-next` 的样式，只加路线进度那一小行）
- Modify: `web/golinks.js`、`tests/test_golinks.py`
- Modify: `web/i18n.js`、`web/i18n-en.js`（新文案）

**Interfaces:**
- Consumes: `/api/route`（Task 2）
- 主页：有 `next` 时 `.ai-next` 显示「学习路线 · 下一步」+ 标题（链接到 `next.href`）+「已走 {done} / {total} 步」；`next` 为 None 且没 error 显示「路线走完了」；有 error 或请求失败照旧显示原来的「正在学」
- golinks：标题含「学习路线」时，从**原标题**（不去括号）取课号：`/\b(py\d+)\b/` → `{href: '#/code?id=<id>', text: '去上这一课 →'}`；`/\b(p\d+|w\d+d\d+)\b/` → `{href: '#/lesson?id=<id>', text: '去上这一课 →'}`；都没有 → `#/code`

- [ ] **Step 1: 写失败的 golinks 测试**：
  - `test_route_code_lesson`：`["08:00","09:00","学习路线：找最大值（py12）","must"]` → hrefs 含 `#/code?id=py12`
  - `test_route_ai_lesson`：`…「学习路线：上下文窗口（p2）」…` → 含 `#/lesson?id=p2`；`（w17d3）` → `#/lesson?id=w17d3`
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 改 golinks.js**，再改 today.js 和 i18n（新文案：「学习路线 · 下一步」「已走 {} / {} 步」「路线走完了」「去上这一课 →」，法语 / 英语各一份，模板放进 TEMPLATES / EN_TPL）
- [ ] **Step 4: 跑全部测试**；`impeccable shot "http://127.0.0.1:8790/#/" --viewport 1440x900,390x844` 看 AI 卡，Expected：下一步和步数显示出来、不溢出
- [ ] **Step 5: 提交** `git commit -m "主页 AI 卡显示学习路线下一步；日程里『学习路线』链到那一课"`

### Task 6: 改排程规矩

**Files（库里，不进 git）:**
- `07-个人档案/AI记忆/我的规则.md`（用 MCP `remember`，旧条目原文给 `replaces`）
- `01-每日/给日程助手的话.md`（追加一行，格式照最后几行）

- [ ] **Step 1: `remember` 改「每天的习惯」第 34 行规则 ②**：「② AI 学习」改成「② 学习路线（编码课 + AI 原理 + Agent 工程排成一条路，04-AI学习/学习路线.md）：每天 1 小时，从下一步接着走；『跟着 Claude 搭工作台』先停在 m2（2026-11-28 用户定）」，其余①③④⑤原样保留
- [ ] **Step 2: `remember` 改第 69 行**「每天留 1 小时练编码能力和 AI 技能」→「每天留 1 小时走学习路线，早上 8:00 以后放（2026-11-28）」
- [ ] **Step 3: 追加给日程助手的话**：「- 11-28（长期规则）：每天那 1 小时改成走学习路线：排程前调 workbench 的 learning_route 工具拿下一步，日程里写『学习路线：<标题>（<课号>）（1 小时）』，弹窗会给去上这一课的链接；一节 AI 课约 20 分钟，做完接着走下一步。11-27 那条『编码课 40 分钟 + AI 学习 20 分钟、2027-01-15 后各 30 分钟』作废；『跟着 Claude 搭工作台』先停，不再排。」
- [ ] **Step 4: 核对**：读回两处，确认旧条目进了「改过的」、新行在文件末尾

### Task 7（之后，不在这次做）：补写 Agent 课

照 spec「怎么做 5」：路线走到第 7 级末尾前写好 w17 那 5 课；走到第 9 级末尾前写好 w14–w16、w18 那 20 课。写进 `AI学习课/第14周/`…`第18周/`，属性区写讲原理的 `title`，每课 `lessons.get` 校验。到时在主页 `missing` 里能看到还差哪些。
