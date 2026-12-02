---
类型: 计划
领域: AI应用开发
系列: AI从0开发
创建日期: 2026-11-22
状态: 待用户审阅
---

# 个人工作台 第一版 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 一个本地网页工作台（127.0.0.1:8790）：首页显示今天的计划和下一件事、FDE 地图进度、各课复习进度、下次训练；附地图页、复习页、健身页。

**Architecture:** FastAPI 后端只读现有排程结果（`09-每日复盘/日程.json`，由 `morning-replan` 调一个确定性的 Node 导出脚本生成）、读写 vault 里的 `复习进度.md`、用 SQLite 存训练记录；健身的组数和重量全部由纯函数规则算。前端是无构建步骤的纯 HTML + 原生 JS。

**Tech Stack:** Python 3.12、uv、FastAPI、uvicorn、标准库 sqlite3、pytest、httpx（测试用）；Node 22（只给导出脚本用，无依赖）。

**Spec:** `17-AI学习/AI应用开发与FDE实战/AI从0开发/个人工作台/2026-11-22｜设计｜个人工作台.md`（已批准）。健身规则编号 A1–E4 指 `调研/2026-11-22｜调研｜增肌超级组训练规则.md` 的规则表。

## Global Constraints

- 项目根：`U:\Obsidian\AI工作空间\项目\workbench\`，本地 git，**不加远程**，不推 GitHub。
- 只监听 `127.0.0.1`，端口 `8790`。
- 个人数据全在 `data/`（gitignore）：`data/config.json`、`data/workbench.db`、地图进度备份。代码和 `config.example.json` 里不写死用户的课名、时间、地址。
- `workbench.ps1` 必须是 **UTF-8 with BOM**；开头照 Wayfinder：`$ws = Join-Path $PSScriptRoot '..\..\加载AI工作空间.ps1'; if (Test-Path -LiteralPath $ws) { . $ws }`。
- 第一版不调用任何大模型；健身的数字只由 `gym/rules.py`、`gym/progress.py` 算（E4）。
- 健身页底部固定文案：「这不是医疗建议。哪里刺痛或关节痛就停，连续两次同一处痛请看医生或理疗师。」
- 改 vault 里的 Markdown：只改目标那一个字符或那一个字段；读用 `utf-8-sig`，写回时保留原来有没有 BOM、保留原换行符；先写临时文件再 `os.replace`。
- 改 `morning-replan` 的 SKILL.md 前，先复制成同目录 `SKILL.before-workbench.md`。
- 用 Edit/Write 工具写含反斜杠的 Python/正则源码，不用 bash heredoc（本机已知会吃掉反斜杠）。

## Review Focus

1. `日程.json` 不存在、是昨天的、或 JSON 坏了 → 首页不崩：退回 `planner/data/out/`，再不行显示「今天还没排」；不是今天排的标「这是 M-D 排的」。（Task 1）
2. 用户在 Obsidian 里刚改过 `复习进度.md`（行号变了）时在工作台打勾 → 返回 409「文件刚被改过，请刷新」，文件不动。（Task 3）
3. 打勾请求里的路径不在课程目录下（`..\` 之类）→ 400，不写任何文件。（Task 3）
4. 某动作第一次做、没有历史；或用户刚标了「店里没有」→ 当次换成替代动作，替代也没有就换同肌群另一个，没有就去掉这一对。（Task 6、7）
5. 现在已经过了今天最后一行 → 「下一件」显示「今天没有了」；行有重叠（如通勤时听英语）时取开始时间在「现在」之后最早的一行。（Task 1）

---

## 文件结构

```
workbench/
  pyproject.toml            依赖 fastapi uvicorn；dev: pytest httpx
  workbench.ps1             一键启动（BOM）
  config.example.json       配置样例（通用路径占位）
  .gitignore                data/  .venv/  __pycache__/
  src/workbench/
    __main__.py             uvicorn 启动 127.0.0.1:8790
    config.py               读 data/config.json
    schedule.py             今天 / 下一件 / 本周健身日
    review.py               复习进度.md 解析与打勾
    api.py                  FastAPI 路由 + 静态文件 + /map/
    gym/exercises.json      动作库（通用数据）
    gym/rules.py            分化、配对、组数（A、B、C）
    gym/progress.py         下次重量、减量、疼痛（D、E）
    gym/store.py            SQLite 训练记录
    gym/plan.py             把以上拼成「下次训练」
  web/index.html  web/app.js  web/style.css   首页 + 复习 + 健身（hash 路由 #/ #/review #/gym #/map）
  tools/export_schedule.mjs 两周日程表.html → 日程.json
  tests/                    pytest；tests/fixtures/ 里只放合成数据
```

---

### Task 1: 项目骨架 + 今天的计划

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `config.example.json`, `workbench.ps1`, `src/workbench/{__init__,__main__,config,schedule,api}.py`, `web/index.html`（只有「今天」卡，占位）
- Test: `tests/test_schedule.py`, `tests/fixtures/日程.json`, `tests/fixtures/out/2026-11-23.json`

**Interfaces:**
- Produces:
  - `Config`（dataclass）：`schedule_json: Path, planner_out_dir: Path, map_html: Path, courses_dir: Path, db_path: Path, vault_name: str, session_minutes: int = 90`；`load_config(path: Path = Path("data/config.json")) -> Config`
  - `Row = tuple[str, str, str, str]`（开始, 结束, 文字, 类型）
  - `Day`（dataclass）：`date: date, head: str, note: str, rows: list[Row], source: Literal["schedule", "solver"]`
  - `load_day(cfg: Config, day: date) -> tuple[Day | None, datetime | None]`（第二项是 `日程.json` 的 `updated`，solver 来源时为 None）
  - `today_view(cfg: Config, now: datetime) -> dict`：`{"date": "2026-11-23", "source": ..., "planned_on": "11-22" | None, "rows": [...], "next": Row | None, "error": str | None}`
  - `gym_days(cfg: Config, week_start: date) -> list[date]`：本周一到周日里有「健身」行的日期
  - `GET /api/today`
- `日程.json` 格式（本计划定，略改设计：日期键用完整 ISO，免跨年问题）：`{"updated": "2026-11-23T06:20:00+01:00", "days": {"2026-11-23": {"head": "", "note": "", "rows": [["08:00","10:00","TP1 …","class"], …]}}}`

- [ ] **Step 1: 写失败的测试** `tests/test_schedule.py`：
  - `test_reads_schedule_json`：fixture 里 2026-11-23 有 3 行 → `today_view(cfg, datetime(2026,11,23,9,0))["source"] == "schedule"`，`next` 是 10:30 那行。
  - `test_falls_back_to_solver_out`：`schedule_json` 指向不存在的文件 → `source == "solver"`；solver 行里文字为 null 的项目块显示成 `"项目块"`。
  - `test_bad_json_no_crash`：`schedule_json` 写入 `"{oops"` → 不抛异常，退回 solver。
  - `test_nothing_today`：两边都没有 → `rows == []`，`error == "今天还没排，早上的定时任务跑完就有"`。
  - `test_stale_marks_planned_on`：`updated` 是 2026-11-22 → `planned_on == "11-22"`；是今天 → `None`。
  - `test_next_after_last_row_is_none`：now = 23:59 → `next is None`。
  - `test_next_with_overlap`：07:06–07:41 通勤与 07:06–07:36 英语、08:00 上课，now=07:00 → `next` 是开始 07:06 的第一行；now=07:10 → 08:00 那行。
  - `test_gym_days`：fixture 本周有两天文字含「健身」→ 返回这两天。
- [ ] **Step 2:** `uv run pytest tests/test_schedule.py -v` → FAIL（模块不存在）。
- [ ] **Step 3:** 实现 `config.py`、`schedule.py`。`load_day` 先读 `schedule_json`（任何异常 → 当没有），再读 `planner_out_dir/YYYY-MM-DD.json`（rows 取前 4 项，文字 null → `"项目块"`）。
- [ ] **Step 4:** 实现 `api.py`（`app = FastAPI()`，`GET /api/today` 调 `today_view(load_config(), datetime.now().astimezone())`，`/` 挂 `web/` 静态目录）、`__main__.py`（`uvicorn.run(app, host="127.0.0.1", port=8790)`）、`workbench.ps1`（加载工作空间 → `uv run python -m workbench` → `Start-Process http://127.0.0.1:8790`）。`web/index.html` 先只 fetch `/api/today` 列出行。
- [ ] **Step 5:** `uv run pytest -v` → PASS。手动：建 `data/config.json`（真实路径），跑 `.\workbench.ps1`，浏览器里看到今天（此时多半是 solver 来源）。
- [ ] **Step 6:** `git init`；commit `feat: 骨架 + 今天的计划`。

### Task 2: 导出脚本 + 接进 morning-replan

**Files:**
- Create: `tools/export_schedule.mjs`, `tests/fixtures/两周日程表-合成.html`, `tests/test_export.py`
- Modify: `%USERPROFILE%\.claude\scheduled-tasks\morning-replan\SKILL.md`（先备份）

**Interfaces:**
- Produces: 命令 `node tools/export_schedule.mjs <两周日程表.html> <日程.json> [--days 7] [--today YYYY-MM-DD]`，写 Task 1 定的格式；退出码 0 成功，非 0 时不覆盖旧文件。
- 做法：取出 HTML 里的 `<script>` 文本，用 `node:vm` 在一个假 `document`/`window` 上下文里跑（假对象用 Proxy：任何属性返回自身、可调用，吞掉渲染代码），脚本末尾追加 `;globalThis.__x = {Y, T, D, R2, R: typeof R !== "undefined" ? R : {}}` 取数据。某一天的行按页面自己的优先级取：`R2[k]` → `R[k]` → `D` 里这天的条目配 `T[条目.t]`；行里的 `null` 文字（项目块）换成该天 `p1/p2/p3` 的 `h`；`...GO` 这类展开在跑脚本时已经展开好了。年份用 `Y`。如果页面里能找到它自己的「取某天」函数，优先直接调用它，和页面显示保持一致。

- [ ] **Step 1: 写失败的测试** `tests/test_export.py`（subprocess 调 node）：合成 HTML 里有 `T.A`、`D`（含一个周末条目 `t:"E"`）、`R2`（含 `...GO` 展开和一个 null 项目块）以及一段会碰 `document.getElementById(...).innerHTML` 的渲染代码。断言：R2 的那天行数和顺序对、null 被换成 `p1.h`；只有 D 的那天用了 `T.E`；输出键是 `YYYY-MM-DD`；`updated` 是带时区的 ISO；输入文件不存在时退出码非 0、旧输出文件不变。
- [ ] **Step 2:** `uv run pytest tests/test_export.py -v` → FAIL。
- [ ] **Step 3:** 实现 `export_schedule.mjs`。
- [ ] **Step 4:** PASS。再对真文件跑一次：`node tools/export_schedule.mjs "U:\Obsidian\AI知识库\09-每日复盘\两周日程表.html" "U:\Obsidian\AI知识库\09-每日复盘\日程.json"`，把今天那天和网页上显示的逐行对一遍（在浏览器打开网页对照）。对不上就修，直到一致。
- [ ] **Step 5:** 备份并修改 morning-replan 的 SKILL.md：在「更新两周日程表」那一步之后加一步：「运行 `node "U:\Obsidian\AI工作空间\项目\workbench\tools\export_schedule.mjs" "<两周日程表.html>" "U:\Obsidian\AI知识库\09-每日复盘\日程.json"`；手排的日子也要跑；失败就在结果里写一句，不影响其他步骤。」并在「禁止」一节允许写 `09-每日复盘/日程.json`。
- [ ] **Step 6:** 首页刷新，`source == "schedule"`。commit `feat: 导出 7 天日程给工作台`。

### Task 3: 复习进度的读与打勾

**Files:**
- Create: `src/workbench/review.py`, `tests/test_review.py`, `tests/fixtures/courses/甲课/复习进度.md`, `tests/fixtures/courses/乙课/复习进度.md`
- Modify: `src/workbench/api.py`

**Interfaces:**
- Produces:
  - `Item`（dataclass）：`line_no: int, done: bool, text: str, link: str | None`（`[[目标]]` 或 `[[目标|别名]]` 里的目标）
  - `Course`（dataclass）：`name: str`（文件夹名）, `path: Path, exam: date | None, exam_note: str, items: list[Item]`
  - `load_courses(courses_dir: Path) -> list[Course]`：`courses_dir/*/复习进度.md`；按考试日期升序，没日期的在后，同类按名字
  - `class Conflict(Exception)`；`toggle(courses_dir: Path, path: Path, line_no: int, expected_text: str, done: bool) -> None`
  - `GET /api/review` → `[{name, exam, days_left, exam_note, done, total, next: {text, link_url} | None, items: [...], path}]`；`link_url = "obsidian://open?vault=<vault_name>&file=<urlencoded 目标>"`
  - `POST /api/review/toggle` body `{path, line_no, text, done}` → 200 / 400（路径越界）/ 409（Conflict）
- front matter 只认 `key: value` 行，`#` 之后是注释；`考试` 为空或不是 `YYYY-MM-DD` → `None`。不用 yaml 库。

- [ ] **Step 1: 写失败的测试**：
  - `test_parse_items_and_exam`：甲课 3 条（1 条勾）、考试 2026-12-15 → `done=1, total=3`，`items[0].link` 是 wiki 目标。
  - `test_sort_exam_first_none_last`。
  - `test_toggle_changes_one_char_only`：勾选第 2 条后，文件字节和原来只差那一个字符；原文件带 BOM、`\r\n` 换行时都保留。
  - `test_toggle_conflict_when_line_changed`：先往文件开头插一行再按旧行号勾 → `Conflict`，文件不变。
  - `test_toggle_rejects_outside_path`：API 传 `..\..\x.md` 或另一个目录的绝对路径 → 400，没有文件被写。
  - `test_exam_comment_and_blank`：`考试:   # 不知道` → `None`。
- [ ] **Step 2:** FAIL。
- [ ] **Step 3:** 实现 `review.py`；路径检查用 `path.resolve().is_relative_to(courses_dir.resolve())` 且文件名必须是 `复习进度.md`。
- [ ] **Step 4:** 接 API。PASS。
- [ ] **Step 5:** commit `feat: 复习进度读与打勾`。

### Task 4: 生成各课复习进度初稿（数据任务，不进仓库代码）

**Files:**
- Create（vault 里，**已存在就跳过，不覆盖**）：`U:\Obsidian\AI知识库\18-专业学习\课程\<课名>\复习进度.md`，9 门
- 一次性脚本放 scratchpad，不进仓库

- [ ] **Step 1:** 读 `U:\Obsidian\AI工作空间\救驾学习助手\.coach\config.json` 拿课程代码 ↔ Moodle 课程 id；读最近一天的 `.coach\raw\daily\<日期>\modules_<id>.json`，列出每门课 Moodle 上的 Cours / TD / TP 章节（以老师原件为准）。
- [ ] **Step 2:** 把 Moodle 课程对到 `18-专业学习\课程\` 下的 9 个中文文件夹（对不上的列出来问用户，不猜）。
- [ ] **Step 3:** 每门写一份：front matter `考试:` 留空、`考试说明:` 留空；每个章节一行 `- [ ] <章节名>`；该课 `预习和复习汇总\` 里文件名能明显对上的章节，后面加 ` → [[笔记名]]`。
- [ ] **Step 4:** 工作台复习页能列出 9 门。把清单发给用户：哪些课不考请删掉文件或告诉我；知道考试日期的告诉我填上。

### Task 5: FDE 地图嵌入与进度迁移

**Files:**
- Modify: `src/workbench/api.py`、`web/index.html`、`web/app.js`
- Test: `tests/test_map.py`

**Interfaces:**
- Produces: `GET /map/` → `FileResponse(cfg.map_html)`，文件不存在 → 404 文案「地图文件找不到：<路径>」；前端 `#/map` 页是全屏 `<iframe src="/map/">`；`mapProgress(): {done: number, start: string} | null` 读 `localStorage["jiaqing-fde-map-v1"]`（JSON，`done` 是对象，数它的键；`start` 字符串）。键名放在 `config.json` 的 `map_storage_key`，`config.example.json` 里给占位。
- 注意：`Config` 加字段 `map_storage_key: str`，由 `/api/config/public` 返回给前端（只返回这一项和 `vault_name`）。

- [ ] **Step 1: 失败的测试**：`/map/` 返回 200 且 `content-type` 是 html；文件不存在返回 404 和那句文案；`/api/config/public` 只有两个键。
- [ ] **Step 2–4:** 实现，PASS，commit `feat: 地图嵌入`。
- [ ] **Step 5（和用户一起做）:** 在桌面原文件里点地图的「导出」，把 JSON 另存一份到 `data/map-backup-YYYY-MM-DD.json`；在 `http://127.0.0.1:8790/#/map` 里点「导入」选这份文件；核对首页地图卡的完成数 = 原页面上的完成数。对不上就停下来查，不要清空任何一边。

### Task 6: 健身规则——分化、配对、组数

**Files:**
- Create: `src/workbench/gym/__init__.py`, `gym/exercises.json`, `gym/rules.py`, `tests/test_gym_rules.py`

**Interfaces:**
- 肌群固定为：`chest, back, side_delts, biceps, triceps, quads, hamstrings, glutes, calves, abs`。
- `exercises.json`：`[{"id": "db_bench", "zh": "哑铃卧推", "fr": "Développé couché haltères", "primary": "chest", "secondary": ["triceps"], "pattern": "h_push", "equipment": "dumbbell", "kind": "compound" | "isolation" | "small", "lower": false, "step_kg": 2.0, "alt": "machine_chest_press"}]`，20–25 个，覆盖每个肌群至少 2 个，`pattern` 取 `h_push h_pull v_push v_pull elbow_flex elbow_ext knee_ext knee_flex squat hinge lunge lateral_raise calf core`。按 Basic-Fit 常见器械选（哑铃、史密斯、龙门架、固定器械），杠铃深蹲架的动作都要有不用杠铃的 `alt`。
- Produces:
  - `Exercise`（dataclass，字段同 JSON）；`load_exercises() -> dict[str, Exercise]`
  - `split_for(n: int, week_index: int) -> list[str]`：A1–A6 + 设计 5.4：`0 → []`；`1 → ["full_A"]`；`2 → ["full_A","full_B"]`；`3 →` 偶数周 `["full_A","full_B","full_A"]`、奇数周 `["full_B","full_A","full_B"]`；`n≥4 →` `["upper","lower"]` 交替共 n 个
  - `sets_per_session(muscle: str, kinds: list[str], weekly_target: int = 12, weekly_cap: int = 20) -> int`：该肌群本周被练次数 t = kinds 里覆盖它的次数；`clamp(round(weekly_target / t), 3, 8)`，且 `× t ≤ weekly_cap`；`full_*` 覆盖全部肌群，`upper` 覆盖 `chest back side_delts biceps triceps abs`，`lower` 覆盖 `quads hamstrings glutes calves abs`
  - `pair_allowed(a: Exercise, b: Exercise) -> bool`：B2 允许表 + B3 禁止表（同 primary 禁；两个都属于 `squat/hinge/lunge` 禁；`hinge` 配 `h_pull`（俯身划船）禁；`hinge` 配 `v_pull` 禁）
  - `Prescription`（dataclass）：`exercise_id: str, sets: int, rep_low: int, rep_high: int, rir: int`；`Pair`：`a: Prescription, b: Prescription | None`
  - `build_session(kind: str, kinds_this_week: list[str], ex: dict[str, Exercise], unavailable: set[str], avoid_muscles: set[str], minutes: int, deload: bool, variant: int) -> list[Pair]`
- 定的数（来自 C1、C2、B6、D6）：复合 8–12 次 RIR 2；孤立 10–15 RIR 1；small 12–20 RIR 1；每动作 2–4 组；一轮 3.25 分钟，可用轮数 `floor((minutes - 20) / 3.25)`（热身 15 + 收尾 5）；超了先去掉 `isolation`/`small` 的对，从组数最多的肌群开始减；deload → 每个 sets 减半（向上取整，至少 1）、rir = 4；先复合后孤立（B4）。`full_A` 与 `full_B` 用不同的动作（`variant` 选同肌群的第 1 / 第 2 个动作）。

- [ ] **Step 1: 失败的测试**：
  - `test_split_table`：n=0..6 的输出逐个断言（含 n=3 奇偶周、n=5 = U/L/U/L/U）。
  - `test_sets_full_body_n2`：`sets_per_session("chest", ["full_A","full_B"]) == 6`；n=3 → 4；n=1 → 8。
  - `test_weekly_cap`：n=6 上下交替时，任何肌群 `sets × t ≤ 20`。
  - `test_forbidden_pairs`：深蹲+硬拉、深蹲+罗马尼亚硬拉、深蹲+弓步、硬拉+俯身划船、硬拉+引体、两个胸部动作 → False；卧推+划船、弯举+下压 → True。
  - `test_session_fits_time`：`minutes=90` 时总轮数 ≤ 21；`minutes=60` 时 ≤ 12，且去掉的是孤立动作。
  - `test_compound_first`：每次课第一对的 a 是 `compound`。
  - `test_deload_halves_sets_rir4`。
  - `test_unavailable_uses_alt`：标了 `db_bench` 没有 → 出现它的 `alt`；alt 也没有 → 同 primary 的另一个；都没有 → 去掉这一对（不报错）。
  - `test_avoid_muscle_removed`：`avoid_muscles={"chest"}` → 没有 primary 是 chest 的动作。
  - `test_every_exercise_has_valid_alt_and_pattern`：动作库自检。
- [ ] **Step 2:** FAIL。
- [ ] **Step 3:** 写 `exercises.json` 和 `rules.py`。配对做法：本次课选出的动作按 compound → isolation → small 排，逐个找第一个 `pair_allowed` 的伙伴，找不到就单做（`b=None`）。
- [ ] **Step 4:** PASS。commit `feat: 健身分化与超级组规则`。

### Task 7: 健身记录与下次重量

**Files:**
- Create: `src/workbench/gym/store.py`, `gym/progress.py`, `tests/test_gym_progress.py`, `tests/test_gym_store.py`

**Interfaces:**
- Consumes: Task 6 的 `Exercise`、`Prescription`。
- Produces:
  - SQLite 表：`sessions(id INTEGER PK, day TEXT, kind TEXT, deload INTEGER)`，`sets(session_id, exercise_id, set_no, weight REAL, reps INTEGER, pain INTEGER)`，`unavailable(exercise_id TEXT PK)`
  - `SetLog`（dataclass）：`exercise_id: str, set_no: int, weight: float, reps: int, pain: bool`
  - `store.connect(path: Path) -> sqlite3.Connection`（建表）；`log_session(db, day: date, kind: str, deload: bool, sets: list[SetLog]) -> int`；`history(db, exercise_id: str, limit: int = 3) -> list[list[SetLog]]`（最近在前，每项是一次课的各组）；`mark_unavailable(db, exercise_id: str) -> None`；`unavailable(db) -> set[str]`；`sessions_between(db, start: date, end: date) -> list[tuple[date, str, bool]]`；`first_day(db) -> date | None`
  - `Load`（dataclass）：`weight: float | None, rep_low: int, rep_high: int, reason: str`
  - `progress.next_load(ex: Exercise, rx: Prescription, hist: list[list[SetLog]], days_since_last_any: int | None) -> Load`
  - `progress.deload_next_week(weeks_trained: int, d5_count_this_week: int, n_this_week: int) -> bool`
  - `progress.pain_stop_muscles(db_hist_by_muscle: dict[str, list[bool]]) -> set[str]`（每肌群最近两次课是否标痛）
- 定的数（D1–D7、A1、E3）：
  - 没历史 → `weight=None`，reason「第一次：选一个能做到 {rep_high} 次、还留 2 次力气的重量」。
  - D1：上次**每组** reps ≥ rep_high → 加重；加量 = `max(step_kg, 上次重量 × (0.05 if lower else 0.025))`，向上取到 `step_kg` 的整数倍；reason「上次每组都做满 {rep_high} 次，加 {x} kg」。
  - D4：`step_kg / 上次重量 > 0.10` 且未到 rep_high+3 → 不加重，`rep_high += 3`，reason 说明。
  - D3：没全满 → 同重量，reason「同重量，争取比上次多做 1 次」。
  - D5：最近 2 次课都有某组 reps < rep_low → 重量 × 0.9 向下取到 step 倍数。
  - A1：`days_since_last_any ≥ 14` → 在上面结果上再 × 0.9。
  - D6/D7：`weeks_trained` 每满 6（6、12、…）或 `d5_count_this_week ≥ 3` → True；`n_this_week == 0` 的周算减量周、计数清零（`weeks_trained` 由 plan 层从 0 周之后重算）。
  - E3：某肌群最近两次课都有 pain → 进 stop 集合。
- **Learn by Doing（留给用户，约 8 行）**：`next_load` 里 D1 / D3 那两个分支（「全满就加重，否则同重量」）先写 `TODO(human)`，测试先写好；实施时停下来请用户写这一段，再接着做 D4、D5。

- [ ] **Step 1: 失败的测试**：
  - `test_first_time_no_weight`。
  - `test_all_sets_hit_top_adds_upper_2_5pct_or_step`：40 kg、step 2 → 加 2（因为 1 < 2）；100 kg 上肢、step 2.5 → 加 2.5；100 kg 下肢、step 2.5 → 加 5。
  - `test_not_all_top_same_weight`。
  - `test_big_step_widens_range`：8 kg 哑铃、step 2（25%）→ 不加重、rep_high +3。
  - `test_two_fails_drop_10pct`：两次课都有组低于 rep_low，50 kg、step 2.5 → 45。
  - `test_long_break_minus_10pct`。
  - `test_deload_every_6_weeks_and_on_3_fails`；`test_zero_week_counts_as_deload`。
  - `test_pain_two_sessions_stops_muscle`；一次不停。
  - `test_store_roundtrip`：记一次课再 `history` 读回顺序正确；`unavailable` 持久。
- [ ] **Step 2:** FAIL。
- [ ] **Step 3:** 实现 `store.py`、`progress.py`（D1/D3 分支留 `TODO(human)` 请用户写）。
- [ ] **Step 4:** PASS。commit `feat: 训练记录与渐进规则`。

### Task 8: 健身页 + 下次训练

**Files:**
- Create: `src/workbench/gym/plan.py`, `tests/test_gym_plan.py`
- Modify: `src/workbench/api.py`、`web/app.js`、`web/index.html`、`web/style.css`

**Interfaces:**
- Consumes: Task 1 `gym_days`、Task 6 `split_for/build_session/load_exercises`、Task 7 全部。
- Produces:
  - `plan.next_session(cfg: Config, db, today: date) -> dict`：`{"day": "2026-11-25" | None, "kind": "full_B", "deload": false, "warmup": "...", "pairs": [{"a": {"id","zh","fr","sets","rep_low","rep_high","rir","weight","reason"}, "b": {...} | null}], "stopped_muscles": [...], "week": {"n": 2, "done": 1}}`
    - 本周 n = 本周已练次数（`sessions_between`）+ 今天及以后 `gym_days` 里的天数；第几次课 = 本周已练次数，取 `split_for(n, week_index)[i]`；`week_index` = 从 `first_day` 起的周序号（没有记录时 0）。
    - 没有以后的健身日 → `day=None`，显示「这周没有排健身」。
  - `GET /api/gym/next`；`POST /api/gym/log` body `{day, kind, deload, sets: [{exercise_id, set_no, weight, reps, pain}]}`（weight ≥ 0、reps 0–100、exercise_id 在动作库里，否则 400）；`POST /api/gym/unavailable {exercise_id}`；`GET /api/gym/volume` → 最近 4 周每肌群直接组 + 0.5 × 连带组（A8）。
- 页面：下次训练卡（每对超级组一行：A + B、组数、次数区间、建议重量和 reason）；「开始记录」把当次课展开成每组一格（重量、次数、疼痛勾）；每个动作旁「店里没有」按钮；最近 4 周组数小表；底部固定安全文案（Global Constraints）。

- [ ] **Step 1: 失败的测试**：
  - `test_next_session_counts_week`：本周日程有 3 个健身日、已练 1 次 → `kind` 是 `split_for(3, w)[1]`。
  - `test_no_gym_day_left`。
  - `test_log_validation`：负重量、reps 101、未知动作 → 400。
  - `test_volume_fractional`：一次卧推 3 组 → chest 3、triceps 1.5。
- [ ] **Step 2–4:** 实现，PASS。浏览器里走一遍：看下次训练 → 记录一次 → 下次重量按规则变化 → 标「店里没有」后换成替代。
- [ ] **Step 5:** commit `feat: 健身页`。

### Task 9: 首页合成

**Files:**
- Modify: `web/index.html`、`web/app.js`、`web/style.css`、`src/workbench/api.py`（复习页 `#/review`）

**Interfaces:**
- Consumes: `/api/today`、`/api/review`、`/api/gym/next`、`/api/config/public` + `mapProgress()`。
- 首页四张卡，布局照设计 5.1：今天（过去的行折叠）+ 下一件；期末（按考试日期，`?天` 显示「日期未定」，进度 `done/total`，点卡进 `#/review`）；FDE 地图（已完成 N 项，点进 `#/map`）；健身（本周 n 次、下次日期和类型，点进 `#/gym`）。每 60 秒刷新今天卡。任何一张卡的接口失败只让那张卡显示错误，别的照常。
- 复习页：每门课一张卡，章节列表可勾（调 toggle；409 时弹「文件刚被改过，已刷新」并重新拉取），「下一条」带 Obsidian 链接。
- 样式：系统字体、浅色、卡片留白，不开 UI 打磨轮。

- [ ] **Step 1:** 写 `tests/test_api_smoke.py`：`/`、`/api/today`、`/api/review`、`/api/gym/next` 都 200。
- [ ] **Step 2–3:** 实现，PASS。
- [ ] **Step 4:** 浏览器验证：四张卡都有内容；停掉某个数据（临时改坏 `日程.json` 路径）只有今天卡报错；手机宽度不横向滚动。截图给用户。
- [ ] **Step 5:** commit `feat: 首页合成`。

### Task 10: morning-replan 排复习 + 填考试日期

**Files:**
- Modify: `%USERPROFILE%\.claude\scheduled-tasks\morning-replan\SKILL.md`（Task 2 已备份）

- [ ] **Step 1:** 在 SKILL.md 第 1 步后加：读 `U:\Obsidian\AI知识库\18-专业学习\课程\*\复习进度.md`。有 `考试:` 日期且还有没勾章节的课，在 `planner/data/tasks.json` 里加或更新任务「复习 <课名>」：`remaining_min` = 没勾章节数 × 60，`deadline` = 考试前一天。离考试 ≤7 天：复习排在项目块前面；更早：EGG、股市等项目优先，复习排剩下的空档（用户 11-22 定）。
- [ ] **Step 2:** 在第 3 步（读学校日历）后加：看到期末考试，把日期写进对应课 `复习进度.md` 的 `考试:` 字段，只改这一个字段，已有日期且不同就在结果里提一句而不是直接覆盖。
- [ ] **Step 3:** 「禁止」一节放宽：允许写 `planner/data/tasks.json` 里「复习 …」任务、各 `复习进度.md` 的 `考试:` 字段。
- [ ] **Step 4:** 用 `tests/fixtures` 之外的真实数据手动检查一次：给一门课临时填一个 5 天后的考试日期，问用户能否手动触发一次 morning-replan（它会照常改日历），或者等明早自然运行后核对：tasks.json 里有复习任务、日程里出现复习块、`日程.json` 同步。核对完把临时日期改回。
- [ ] **Step 5:** 在设计文档 front matter 写「第一版完成（日期）」；workbench 仓库 commit `docs: 第一版完成`。
