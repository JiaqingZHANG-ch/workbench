# 工作台连知识库（MCP + 实时数据）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude 通过 MCP 读到工作台的全部数据并能写复习清单；地图进度同步进知识库；页面在数据变化 2 秒内原地更新；切页 300 毫秒内出内容。

**Architecture:** 后端（FastAPI）新增地图进度读写、文件变化轮询和 SSE 事件流；新增一个 stdio MCP 服务，复用现有的 schedule / review / gym 模块；前端 `app.js` 订阅事件并让当前页静默重读；地图补丁加一段 `/*sync*/` 把 localStorage 和服务器文件对齐。

**Tech Stack:** Python 3.12、FastAPI、官方 `mcp` Python SDK（FastMCP，stdio）、原生 ES modules、Node（地图补丁脚本）。

**Spec:** `docs/superpowers/specs/2026-11-23-live-data-mcp-design.md`

## Global Constraints

- 只新增依赖 `mcp`；文件变化用标准库轮询修改时间，不加 `watchfiles`。
- 现有测试（83 passed、8 xfailed）必须照样通过；跑测试前 dot-source `U:\Obsidian\AI工作空间\加载AI工作空间.ps1`，并把 `%USERPROFILE%\AppData\Local\hermes\bin` 加进 PATH。
- 现有接口的行为和返回值不变；`load_config()` 默认仍按当前目录读 `data/config.json`。
- 新配置项 `map_progress_json`，没写时默认 `U:/Obsidian/AI知识库/17-AI学习/前线训练地图进度.json`。
- MCP 只读，唯一的写工具是 `write_review_checklist`：只追加、按去掉空白后的文字判重、绝不删除/改写/取消勾选已有行、`exam` 只在没有考试日期时写、写前比对整份文件内容，变了就报冲突。
- 地图进度合并：`done`、`dates`、`watch`、`tasked`、`wrong` 取并集；`picks`、`open` 按关卡取 `savedAt` 新的一边；`start` 取更早的；覆盖前备份成 `<文件名>.bak`（只留最近一份）；写入一律先写临时文件再 `os.replace`。
- 事件 kind 只有 `schedule`、`review`、`gym`、`map`；轮询间隔 2 秒。
- 实时更新走现有「每分钟刷新」的静默路径（`animate:false`），不重播入场动画；每分钟刷新保留作后备。
- 测试和验证一律用临时副本：不碰真实的 `复习进度.md`、`data/workbench.db`、地图进度文件；不用 8790 端口（用户在用）。
- 页面文字照现有规矩：不出现程序内部写法，失败说人话；`prefers-reduced-motion` 时动画全关；<1100px 一栏无横向滚动。

## Review Focus

1. **地图进度两边都改过**（两个浏览器，或断网后再连上）：合并后过了的关一个都不少，答错过的题一个都不少 → Task 1 的合并测试。
2. **服务器进度更新时地图启动刷新**：只刷新一次，不能无限循环；复习模式不触发保存 → Task 4 的验证。
3. **Claude 给已有清单追加**：已勾的行原样不动，重复的不加，用户同时在 Obsidian 改了文件时报冲突不硬写 → Task 3 的测试。
4. **断线和重连**：后端重启、睡眠唤醒后，事件流自动重连，同步胶囊照实显示，每分钟刷新继续兜底 → Task 2 的验证。
5. **MCP 从别的目录启动**：配置里的相对路径（`db_path: data/workbench.db`）照样指向工作台的数据 → Task 3 的测试。

---

### Task 1: 地图进度同步接口

**Files:**
- Modify: `src/workbench/config.py`（`map_progress_json: Path`，默认值见 Global Constraints）
- Create: `src/workbench/map_sync.py`
- Modify: `src/workbench/api.py`
- Test: `tests/test_map_sync.py`

**Interfaces:**
- Produces:
  - `map_sync.valid(progress: dict) -> bool`：照地图自己的形状校验（`start` 是 `YYYY-MM-DD` 字符串；`done`、`picks`、`open`、`wrong`、`dates`、`watch`、`tasked` 都是 dict，缺的当空 dict）。
  - `map_sync.merge(old: dict | None, new: dict) -> dict`：参数和返回都是文件格式 `{"savedAt", "progress", "summary"}`；规则见 Global Constraints；`summary` 取 `savedAt` 新的一边。
  - `map_sync.read(path) -> dict | None`、`map_sync.write(path, incoming) -> dict`（合并、备份、原子写，返回写入的内容）。
  - `GET /api/map/progress` → 文件内容或 404；`PUT /api/map/progress` → 400（结构不对）或 `{"savedAt": ...}`。

- [ ] **Step 1: 写失败的测试** `tests/test_map_sync.py`：
  - `test_merge_never_loses_done`：old `done={w1d1,w1d2}`，new `done={w1d3}` 且 savedAt 更新 → 结果 `done` 含 w1d1、w1d2、w1d3。
  - `test_merge_wrong_is_union`、`test_merge_picks_newer_side_per_day`、`test_merge_start_takes_earlier`。
  - `test_write_backs_up_and_is_atomic`：写两次后存在 `.bak`，内容是第一次的；目录里没有残留的临时文件。
  - `test_put_rejects_bad_shape`（`done` 是 list → 400）、`test_get_404_without_file`、`test_put_then_get_roundtrip`（用 `monkeypatch` 让 `load_config` 返回指向 `tmp_path` 的配置，照 `tests/test_map.py` 的写法）。
- [ ] **Step 2:** `uv run pytest tests/test_map_sync.py -q` → FAIL（模块不存在）。
- [ ] **Step 3:** 实现 `config.py` 默认值、`map_sync.py`、两个接口。
- [ ] **Step 4:** `uv run pytest -q` → 全部通过（新测试 + 原有 83）。
- [ ] **Step 5:** `git commit -m "feat: 地图进度同步接口（合并不丢关、备份、原子写）"`

### Task 2: 实时推送

**Files:**
- Create: `src/workbench/events.py`
- Modify: `src/workbench/api.py`（`/api/events`；打勾、记健身、存地图进度成功后 `publish`）
- Modify: `web/app.js`、`web/ui.js`（订阅、同步胶囊）、`web/pages/{today,calendar,review,gym}.js`（收到相关 kind 时静默重读）
- Test: `tests/test_events.py`

**Interfaces:**
- Consumes: Task 1 的 `cfg.map_progress_json`。
- Produces:
  - `events.snapshot(cfg) -> dict[str, tuple]`：每个 kind 一个签名（相关文件的路径 + 修改时间 + 大小；`review` 覆盖 `courses_dir/*/复习进度.md`，含新增和删除）。
  - `events.changed(old, new) -> set[str]`。
  - `events.publish(kind: str)`；`GET /api/events`：`text/event-stream`，每条 `data: {"kind": "..."}`，约 15 秒一次心跳注释行；服务启动后台任务每 2 秒 `snapshot` 一次。
  - 前端：`ui.js` 导出 `onLive(kinds: string[], fn)`，返回取消函数；页面在 `render` 里登记，切路由时由路由统一取消（和 `every()` 一样）。
- [ ] **Step 1: 失败的测试**：`test_snapshot_detects_review_edit`（改一份 `复习进度.md` → `changed` 含 `review`）、`test_snapshot_detects_new_course_file`、`test_snapshot_missing_files_ok`（文件都不存在也不报错）、`test_publish_reaches_subscriber`（订阅队列收到 kind）。
- [ ] **Step 2:** 跑测试 → FAIL。
- [ ] **Step 3:** 实现后端；前端：`app.js` 开 `EventSource('/api/events')`，断开后按退避自动重连；同步胶囊：连着显示「实时」，断了显示「已断开 · HH:MM 读取」；今天、日历收 `schedule`，复习收 `review`，健身收 `gym`，今天页的三张卡分别收 `review`、`gym`、`map`；都走现有静默刷新路径。
- [ ] **Step 4: 验证**（8791，临时副本）：改副本里的 `复习进度.md` 一行 → 复习页 2 秒内变、不重播动画；停掉再启动服务 → 胶囊显示断开再恢复；控制台无错。`uv run pytest -q` 通过。
- [ ] **Step 5:** `git commit -m "feat: 数据一变页面就跟着变（文件轮询 + SSE）"`

### Task 3: MCP 服务和复习清单写入

**Files:**
- Modify: `pyproject.toml`（依赖加 `mcp`）、`uv.lock`
- Modify: `src/workbench/review.py`（`add_items`）
- Create: `src/workbench/mcp_server.py`
- Modify: `U:/Obsidian/AI知识库/.mcp.json`（注册 `workbench`）
- Test: `tests/test_review_add.py`、`tests/test_mcp_tools.py`

**Interfaces:**
- Consumes: `today_view`、`week_view`、`load_courses`、`plan.next_session`、`plan.volume`、`store.connect`/`store.history`/`store.sessions_between`、Task 1 的 `map_sync.read`。
- Produces:
  - `review.add_items(courses_dir, course: str, items: list[str], exam: date | None = None) -> tuple[int, int]`（新增数、跳过数）；课程文件夹不存在 → `ValueError`；写前整份内容变了 → `Conflict`。
  - `mcp_server.py`：启动时 `os.chdir` 到仓库根目录（`Path(__file__).parents[2]`），这样 `data/config.json` 和配置里的相对路径都对；工具 `today`、`week`、`gym_overview`、`gym_history(exercise_id=None, days=28)`、`learning_progress`、`review_status(course=None)`、`write_review_checklist(course, items, exam=None)`，每个都有中文说明；健身数据库用只读方式打开（`sqlite3` 的 `mode=ro` URI）。
  - `.mcp.json`：`{"mcpServers": {"workbench": {"command": "uv", "args": ["run", "--directory", "U:/Obsidian/AI工作空间/项目/workbench", "python", "-m", "workbench.mcp_server"]}}}`（如果 `uv` 不在 Claude 的 PATH 上，用完整路径）。
- [ ] **Step 1: 失败的测试**：
  - `test_add_creates_file_with_front_matter`（含 `考试: 2026-12-15`，每条 `- [ ] 文字`）
  - `test_add_appends_and_skips_duplicates`（`"  CM01 · Intro "` 与已有 `CM01 · Intro` 视为重复）
  - `test_add_never_touches_ticked_lines`（已有 `- [x] A` 原样保留，字节不变）
  - `test_add_keeps_existing_exam`、`test_add_unknown_course_raises`、`test_add_conflict_when_file_changes`（在读和写之间改文件 → `Conflict`，文件是被改后的样子）
  - `test_mcp_tools_shapes`：在临时配置上直接调用每个工具函数，断言返回的键；`test_mcp_runs_from_other_cwd`（从 `tmp_path` 启动也能找到配置）。
- [ ] **Step 2:** 跑测试 → FAIL。
- [ ] **Step 3:** 实现；写 `.mcp.json`。
- [ ] **Step 4: 验证**：用 `mcp` SDK 的 stdio 客户端写一个临时脚本（放 scratch，不提交），列出工具并调用每个只读工具，结果写进报告；`write_review_checklist` 只对临时副本调用。`uv run pytest -q` 通过。
- [ ] **Step 5:** `git commit -m "feat: 工作台 MCP 服务（读数据 + 写复习清单）"`（`.mcp.json` 不在这个仓库里，单独说明改了什么）

### Task 4: 地图补丁接上同步

**Files:**
- Modify: `U:/Obsidian/AI工作空间/临时文件/trainmap/界面补丁/apply-ui.cjs`、`ui.js`、`验证.cjs`、`说明.md`、`报告.md`
- 输出：重新生成 `~/Desktop/前线训练地图-新界面.html`（原件不动）

**Interfaces:**
- Consumes: Task 1 的 `GET/PUT /api/map/progress` 和文件格式。
- Produces: 补丁段 `/*sync*/`：
  - 启动：`GET`；服务器 `savedAt` 比本地 `jiaqing-fde-map-v1:savedAt` 新 → 写 localStorage、记 `sessionStorage` 标记、`location.reload()` 一次；有标记就不再刷新；服务器 404 或本地更新 → `PUT` 本地。
  - 保存：在已找到的进度保存处之后，防抖约 1 秒 `PUT {savedAt, progress, summary}`，同时更新本地 `savedAt`；失败静默，下次再试。
  - `summary`：当前周/天和标题、已完成天数 / 156、经验和等级、弱项（关卡 id、题号、中文概念或题目文字）、最近完成的关卡和日期；拿不到文字的弱项只给 id 和题号。
  - `file://` 打开时不同步。
- [ ] **Step 1:** 在 `apply-ui.cjs` 里加 `/*sync*/`，幂等。
- [ ] **Step 2: 验证**：起一个临时工作台服务（8791，临时目录的 `data/config.json`：`map_html` 指向临时输出，`map_progress_json` 指向临时文件），用 `验证.cjs` 的方式在无头 Edge 里：
  - 播种本地进度 → 打开 → 服务器文件出现且 `progress` 一致；
  - 过一关 → 1 秒后文件更新、`summary` 有新关卡；
  - 另一个干净的浏览器配置打开 → 拿到同样的进度、只刷新一次；
  - 两边各过不同的关后再同步 → 两关都在；
  - 复习模式作答 → 文件不变。
  原有 51 项检查照样通过；控制台 0 错误。
- [ ] **Step 3:** 更新 `说明.md`（重跑顺序）和 `报告.md`。

### Task 5: 提速

**Files:**
- Modify: `web/style.css`、`web/index.html`、`web/ui.js`（如需）

- [ ] **Step 1: 先量**：在浏览器里量「切页到主要内容可见」的时间（Performance API 或在 `route()` 里打点），五个页面各量 3 次，记下来。
- [ ] **Step 2:** 入场动画 ≤ 350 毫秒、依次出现间隔 ≤ 40 毫秒、关键帧去掉 `filter: blur`；Google Fonts 加 `preconnect`，确认 `display=swap`；数据到了就显示，不等字体。如果量出来玻璃模糊是瓶颈，减少叠在一起的玻璃层，外观不变。
- [ ] **Step 3: 再量**，五个页面都 ≤ 300 毫秒；前后数字写进报告。截图和上一版对照，样子不变。
- [ ] **Step 4:** `git commit -m "perf: 入场动画缩短、字体预连接，切页 300 毫秒内出内容"`

---

## 全部任务之后

1. 整体评审（最强模型），一轮修复，再复查修复。
2. 上线（需要用户在场的步骤先说明，不擅自做）：重启 8790 上的工作台服务让新接口生效；在用户的 Edge 里打开地图，确认进度上传到 `前线训练地图进度.json`、和浏览器里一致；在这个知识库里新开 Claude Code，确认 `workbench` MCP 能连上，用三个问题验收：「我这周健身练了几次」「地图做到哪了、弱项有哪些」「给某门课补一份复习清单」（最后一个只在用户同意时对真实笔记做）。
