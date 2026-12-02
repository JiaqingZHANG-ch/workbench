# 计划跟着人走 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 工作台对话框里说一句「我晚了 / 超时了 / 今晚不做了」，今天剩下的日程整段跟着变、手机 Google 日历一分钟内跟上、变动连同原因记下来，每周日提出最多 3 条「以后默认这样？」让用户点头。

**Architecture:** 新模块 `dayflow.py` 做「推后」和「一次改几件」（纯函数 + 一次原子写 `日程.json` + 一步撤销）；`gcal.py` 按「改前行 → 改后行」配对去改 Google 日历里带 `〔日程助手〕` 的事件；`log.db` 加 `change` 记录；`judgment.py` 每周从记录里出建议，批准的写进 `01-每日/日程规则.md`，对话框和清晨排程都读它。手机走 Tailscale（只写说明，不改代码）。

**Tech Stack:** Python 3.12、FastAPI、Anthropic SDK tool runner（`claude-opus-5-5`）、`google-api-python-client` + `google-auth-oauthlib`、vanilla ES modules、pytest。

**Spec:** `docs/superpowers/specs/2026-11-24-adaptive-day-design.md`

## Global Constraints

- 分支：从 `ui-v4` 开 `adaptive-day`；合并到 main 只听用户的话。
- 以 `01-每日/日程.json` 为准，第一期不调求解器。
- 只碰描述里带 `〔日程助手〕` 的日历事件；用户自己建的不碰。
- 删除日程行仍要先问用户；推后和改几件直接做、可撤销（一步）。
- 自由时间被压缩时最短留 15 分钟。
- 课（kind `class`）、通勤、睡觉是「固定事项」，推后不动它们（被点名推后的那一行除外）。
- 不责备：回复和页面里不出现「落后」「完成率」、不标红。
- 规则优先级：学校日历 > `给日程助手的话.md` > `日程规则.md` > `morning-replan` 第 7 条默认规则；8 小时睡眠、不新增用户没提过的任务这两条不能被规则改。
- 同类变动少于 3 次不提建议；每周最多 3 条；被拒过的不再提。
- 测试不碰真日历、不写真日程：Google 服务和 Claude 一律用假替身，路径用 `tmp_path`。
- 密钥、OAuth 凭据和令牌只放 `U:/Obsidian/AI工作空间/工具与运行环境/google-calendar/`，不进 git；AI 不读不写它们的内容。
- 装依赖、跑测试前先加载 `U:/Obsidian/AI工作空间/加载AI工作空间.ps1`。测试命令：`uv run pytest -q`（基线 199 passed, 8 xfailed）。
- 提交只 `git add` 明确路径，不加 `docs/handoff/`；提交信息末尾 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- UI 在 ui-v4 现有对话框样式上加，不重做页面。

## Review Focus

1. 读完 `日程.json` 到写回之间，清晨导出又改了文件 → 抛 Conflict，一行都不写（`dayflow` 的测试覆盖）。
2. 结束时间为空的行（「睡觉」）被推后路径碰到 → 当固定事项，不报错（`shift` 测试覆盖）。
3. 撤销时今天已经又被改过 → 拒绝撤销并说明，不覆盖新改动（`undo` 测试覆盖）。
4. 日历里同一时间有用户自建事件、或同时间不同标题的助手事件 → 只改标题和时间都对得上的那个助手事件；对不上就新建，不改别的（`gcal` 测试覆盖）。
5. Google 令牌过期 / 没授权 → 日程照改，工具结果里带一句中文原因，对话框照实说（`gcal` 与 `chat` 测试覆盖）。

---

### Task 1: `dayflow.shift`——推后的纯函数

**Files:**
- Create: `src/workbench/dayflow.py`
- Test: `tests/test_dayflow.py`

**Interfaces:**
- Produces: `classify(row: list) -> str`，返回 `"fixed" | "free" | "meal" | "flex" | "proj" | "other"`。
- Produces: `shift(rows: list[list], start: str, title: str, minutes: int) -> tuple[list[list], list[tuple[list | None, list | None]], list[str]]`，返回（新的当天 rows，按原顺序的改前→改后配对（没变的不列；被挪出今天的是 `(old, None)`），「今天放不下」的标题列表）。找不到 `start`+`title` 那一行抛 `schedule_edit.Conflict`。

规则（测试按这些写）：
- `classify`：kind `class` → fixed；标题含「睡觉」→ fixed；标题含 出门 / 6A / 6B / 回家 / 大巴 / 公交 → fixed；含 自由 / 放松 / 休息 / 歇 → free；含 早饭 / 午饭 / 晚饭 / 吃饭 → meal；kind `flex` → flex；kind `proj` → proj；其余 other（习惯、健身等）。关键词写成模块顶部常量。
- 被点名的那一行无论类型都推后 `minutes`（保持时长）。
- 之后的行按开始时间往后看，直到下一个 fixed 行（它的开始时间是界限 `limit`；没有就 24:00）：
  - 这一行开始时间 ≥ 前一行新的结束时间 → 不用再推，停止。
  - free：开始改成前一行新结束；剩下 ≥ 15 分钟就只压缩（结束不变）并停止；否则改成 15 分钟接着推。
  - 其他：开始改成前一行新结束，保持时长。
  - 新结束 > `limit` 时：proj 挪到 `limit` 之后第一个没有任何行覆盖、够长、且在「睡觉」之前的空档；没有就移出今天并进「放不下」。flex、free、other 移出今天并进「放不下」。meal 保留（照实重叠，不缩短）。
- 界限之后的行一律不动。结束时间为空的行不参与时长计算（只可能是 fixed）。

- [ ] **Step 1: 写失败的测试**

```python
from workbench.dayflow import classify, shift

ROWS = [["07:06", "07:41", "出门 → 坐 07:21 的 6B", "must"], ["08:00", "10:00", "CM 医学影像", "class"],
        ["19:00", "20:30", "EGG 滤波", "proj"], ["20:30", "21:15", "自由时间", "life"],
        ["21:15", "21:45", "看书 30 分钟", "must"], ["22:30", "", "睡觉", "life"]]

def test_classify():
    assert [classify(r) for r in ROWS] == ["fixed", "fixed", "proj", "free", "other", "fixed"]

def test_late_bus_moves_only_the_bus_and_stops_at_class():
    rows, pairs, over = shift(ROWS, "07:06", "出门 → 坐 07:21 的 6B", 12)
    assert rows[0] == ["07:18", "07:53", "出门 → 坐 07:21 的 6B", "must"]
    assert rows[1:] == ROWS[1:] and over == [] and len(pairs) == 1

def test_overrun_eats_free_time_first():
    rows, pairs, over = shift(ROWS, "19:00", "EGG 滤波", 30)
    assert rows[2] == ["19:30", "21:00", "EGG 滤波", "proj"]
    assert rows[3] == ["21:00", "21:15", "自由时间", "life"]   # 压到 15 分钟
    assert rows[4] == ROWS[4] and over == []

def test_overrun_past_sleep_drops_habit_into_overflow():
    rows, pairs, over = shift(ROWS, "19:00", "EGG 滤波", 90)
    assert over == ["看书 30 分钟"] and ["22:30", "", "睡觉", "life"] in rows
    assert (ROWS[4], None) in pairs
```

另加：找不到行抛 `Conflict`；proj 越界后挪进界限后的空档（造一个课后有空档的例子）；meal 越界保留。

- [ ] **Step 2: 跑测试看失败** — `uv run pytest tests/test_dayflow.py -q`，Expected: FAIL（`ModuleNotFoundError: workbench.dayflow`）。
- [ ] **Step 3: 实现 `classify`、`shift`**（时间用 `HH:MM` ↔ 分钟的两个小函数；返回的 rows 按开始时间排好）。
- [ ] **Step 4: 跑测试看通过** — Expected: PASS。
- [ ] **Step 5: 提交** — `git add src/workbench/dayflow.py tests/test_dayflow.py`，`feat: dayflow.shift 推后今天剩下的`。

### Task 2: 一次改几件、原子写、撤销

**Files:**
- Modify: `src/workbench/schedule_edit.py`（把 `edit()` 里按 op 改 `days` 的部分抽成 `apply`，`edit` 行为不变）
- Modify: `src/workbench/dayflow.py`
- Test: `tests/test_schedule_edit.py`（原有测试必须照过）、`tests/test_dayflow.py`

**Interfaces:**
- Consumes: Task 1 `shift`。
- Produces: `schedule_edit.apply(days: dict, op: dict) -> tuple[str, str, list | None, list | None]`（返回 说明那一句、改完落在哪天、改前行、改后行）；`edit()` 改成调它。
- Produces: `dayflow.replan(schedule_json: Path, *, day: str, push: dict | None = None, ops: list[dict] | None = None, reason: str | None = None, undo_path: Path, today: date | None = None) -> dict`。`push = {"start", "title", "minutes"}`，`ops` 是 `apply` 认的 op 列表（只能动 `day` 这一天，`delete` 也允许——删除要先问用户是对话层的规矩）。二者给且只给一个。返回 `{"rows", "pairs", "overflow", "note"}`。
- Produces: `dayflow.undo(schedule_json: Path, undo_path: Path, today: date | None = None) -> dict`，返回 `{"rows", "pairs", "note"}`；没有可撤销的或今天又被改过抛 `schedule_edit.Conflict("今天又被改过，没法撤销了")`。

行为：
- 读文件 → 改内存 → 写前比对原始字节（同 `edit` 的做法）→ 原子写 → 在 `给日程助手的话.md` 记**一行**：`今天按变化重排：<推后 N 分钟从「标题」起 | 改了 K 件>；原因：<reason 或省略>`。
- 写 `undo_path`（JSON：`day`、`before`、`after`）。`undo` 只在当天 rows 仍等于 `after` 时恢复 `before`，同样记一行「撤销了刚才的重排」，然后删掉 `undo_path`。
- `day` 不在日程里抛 `ValueError("日程里没有 <day> 这一天")`。

- [ ] **Step 1: 写失败的测试**：`replan` 推后后文件和备注各对；`ops` 两件一次写入只记一行备注；读后文件被改 → `Conflict` 且文件不变；`undo` 恢复；改过再 `undo` → `Conflict`；`push` 和 `ops` 都给或都不给 → `ValueError`。
- [ ] **Step 2: 跑** `uv run pytest tests/test_dayflow.py tests/test_schedule_edit.py -q` — Expected: 新测试 FAIL，旧的 PASS。
- [ ] **Step 3: 抽 `apply`，实现 `replan`、`undo`。**
- [ ] **Step 4: 跑同上** — Expected: 全 PASS。
- [ ] **Step 5: 提交** `feat: dayflow.replan 一次改几件和一步撤销`。

### Task 3: `change` 记录

**Files:**
- Modify: `src/workbench/log.py`
- Test: `tests/test_log.py`

**Interfaces:**
- Produces: `KINDS = ("done", "question", "change")`；`add(db, "change", title=<那句说明>, day, start=<被改那行的开始>, note=<原因 或 None>, source="chat"|"web")`（change 不去重）。
- Produces: `changes(db, start: date, end: date) -> list[dict]`。

- [ ] **Step 1: 测试**：记两条同样的 change 得两条；`changes` 只返回 change、按日期排；`recent_log` 不受影响。
- [ ] **Step 2: 跑** `uv run pytest tests/test_log.py -q` — Expected: FAIL。
- [ ] **Step 3: 实现。**
- [ ] **Step 4: 跑** — Expected: PASS。
- [ ] **Step 5: 提交** `feat: log 记 change`。

### Task 4: `gcal.py`——同步今天的 Google 日历

**Files:**
- Create: `src/workbench/gcal.py`、`tools/gcal_auth.py`
- Modify: `pyproject.toml`（`uv add google-api-python-client google-auth-oauthlib`）、`src/workbench/config.py`（`gcal_dir: Path | None = None`，`load_config` 转 Path）
- Test: `tests/test_gcal.py`

**Interfaces:**
- Consumes: Task 1/2 的 `pairs`（`(old_row | None, new_row | None)`）。
- Produces: `sync(day: str, pairs: list, descriptions: dict[str, str] | None = None, service=None, cfg=None) -> dict`，返回 `{"updated": n, "created": n, "deleted": n}` 或 `{"error": "<中文原因>"}`，从不抛异常。
- Produces: `service(cfg) -> Resource | None`：`gcal_dir/token.json` 不存在 → None（`sync` 返回 `{"error": "手机日历还没授权，照 docs/setup-phone.md 授权一次"}`）；刷新失败 → `{"error": "手机日历授权过期，照 docs/setup-phone.md 重新授权"}`。

规则：
- 时区 `Europe/Paris`；只列 `day` 当天、`primary` 日历的事件，只认描述含 `〔日程助手〕` 的。
- 找事件：开始时间 = 旧行开始，且标题（压空白后）= 旧行文字或「项目：」+旧行文字。都对不上就当没找到。
- `(old, new)` 找到 → `patch` 开始、结束、标题（描述和提醒不动）；没找到且 new 不该跳过 → 当新建。`(None, new)` → `insert`：标题、`colorId`（class 9，must 7，proj 10，flex 5，free 2，通勤和吃饭 8）、提醒（开始时 popup 0；通勤 10、class 15、must 和 proj 5 分钟提前）、描述 = `descriptions.get(new[2], "")` + `\n〔日程助手〕`。`(old, None)` 找到 → `delete`。
- 跳过：标题含 起床 / 洗漱 / 睡觉 的行；结束为空的行。
- `tools/gcal_auth.py`：用户自己跑，`InstalledAppFlow.from_client_secrets_file(gcal_dir/"credentials.json", ["https://www.googleapis.com/auth/calendar.events"])` → `run_local_server(port=0)` → 写 `token.json`。脚本不打印令牌内容。

- [ ] **Step 1: 测试**（假的 service：内存里一个事件表，记录 `patch/insert/delete` 调用）：推后一行 → 只 patch 那个助手事件、用户自建同时间事件不动；新行 → insert 带 `〔日程助手〕`、colorId、提醒；删除 → delete；没有 token → error 文案；service 抛 `RefreshError` → 过期文案。
- [ ] **Step 2: 跑** `uv run pytest tests/test_gcal.py -q` — Expected: FAIL。
- [ ] **Step 3: 装依赖并实现。**
- [ ] **Step 4: 跑** — Expected: PASS；全套 `uv run pytest -q` 仍全过。
- [ ] **Step 5: 提交** `feat: gcal 同步今天的手机日历`（含 `pyproject.toml`、`uv.lock`）。

### Task 5: 对话框工具 `replan_today` / `undo_replan`，旧的改动也记录和同步

**Files:**
- Modify: `src/workbench/mcp_server.py`、`src/workbench/chat.py`、`src/workbench/api.py`
- Test: `tests/test_mcp_tools.py`、`tests/test_chat.py`、`tests/test_api_smoke.py`

**Interfaces:**
- Consumes: `dayflow.replan/undo`、`log.add("change")`、`gcal.sync`。
- Produces（MCP 工具，也进 `chat.TOOLS`、`chat.WRITES`）：
  - `replan_today(reason: str | None = None, push_start: str | None = None, push_title: str | None = None, minutes: int | None = None, ops: list[dict] | None = None, descriptions: dict[str, str] | None = None) -> dict`：今天的日期用 `date.today()`；成功返回 `{"note", "moved": [..改后行的「HH:MM 标题」..], "overflow": [...], "calendar": <gcal.sync 结果>}`；错误返回 `{"error"}`。记一条 change（source `chat`），`events` 推 `schedule`。
  - `undo_replan() -> dict`：同样同步日历、记一条 change（title「撤销重排」）。
- `edit_schedule`（MCP）和 `POST /api/schedule/edit`：成功后记 change（source 分别 `chat`、`web`）；改的是今天就同步日历（API 里放后台线程，不拖慢页面）。
- 新 `POST /api/replan/undo` → `undo_replan()`，结果原样返回，`events.publish("schedule")`。
- `undo_path` 用 `Path(cfg.db_path).with_name("undo.json")`；日历用 `load_config().gcal_dir`。
- `chat.SYSTEM` 改：
  - 用户说晚了、超时、做完了、不想做了 → 直接 `replan_today`，不先问；回复一两句说挪了哪几件、哪件今天放不下，不用「落后」之类的词。
  - 删除仍先问。
  - `reason` 填用户原话里的原因，没说就不填、不追问。
  - 新加的行在 `descriptions` 里写两三句（做什么、做完的标志）。
  - 结果里 `calendar.error` 有值就照实说一句。
  - 去掉原来「动两件以上先列出来问『这样排行吗』」那段。
- `chat.reply` 每次把 `日程规则.md`（`schedule_json.parent / "日程规则.md"`，不存在就跳过）的全文作为第三段 system 文本带上，前面一句「用户批准过的排程规则（优先于你的默认做法，低于学校日历和给日程助手的话）：」。

- [ ] **Step 1: 测试**：MCP `replan_today` 推后后 `today()` 看到新时间、`recent_log` 有 change、假 gcal 收到 pairs；`undo_replan` 恢复；`edit_schedule` 记 change；`FakeClient` 调 `replan_today` 后 `actions` 里有它；`chat.reply` 的 system 里带上规则文件内容；`/api/replan/undo` 没东西可撤销时返回 `{"error"}`。gcal 在测试里 monkeypatch 成假的。
- [ ] **Step 2: 跑** `uv run pytest tests/test_mcp_tools.py tests/test_chat.py tests/test_api_smoke.py -q` — Expected: 新测试 FAIL。
- [ ] **Step 3: 实现。**
- [ ] **Step 4: 跑全套** `uv run pytest -q` — Expected: 全过。
- [ ] **Step 5: 提交** `feat: 对话框按变化重排今天、可撤销、同步日历`。

### Task 6: 对话框里显示重排结果和「撤销」

**Files:**
- Modify: `web/chat.js`、`web/style.css`（只追加）

**Interfaces:**
- Consumes: `/api/chat` 的 `actions` 里 `replan_today`、`undo_replan`；`POST /api/replan/undo`。

- `ACT.replan_today`：`a.result.error` → `没改成：…`；否则 `重排了：` + `moved` 用「、」连，`overflow` 非空再加一行 `今天放不下：…`，`calendar.error` 有值再加一行 `手机日历没同步上：…`。
- `ACT.undo_replan`：`撤销了刚才的重排`。
- 最近一条成功的 `replan_today` 那条回复下面放一个 `button.btn.ghost` 「撤销」；点了 POST `/api/replan/undo`，成功就在对话里加一条 assistant「撤销好了」（带 `actions: [{tool: 'undo_replan', …}]`），失败就加一条 error 消息（`error: true`，不发给 Claude）。按钮只出现在最后一次重排上，撤销后消失。
- 样式：沿用 `.msg small` 的样子；按钮至少 44px 高。

- [ ] **Step 1: 在浏览器里验证（无 JS 测试框架）**：本地服务，在 1440 和 375 宽打开对话框，用 `javascript_tool` 往 `sessionStorage['wb-chat']` 塞一条带 `replan_today` action 的假消息（**不调真接口**）刷新，确认三行文字、撤销按钮出现、无横向溢出、无控制台错误。不点撤销（会写真日程）。
- [ ] **Step 2: 提交** `feat: 对话框显示重排和撤销`。

### Task 7: 每周建议和 `日程规则.md`

**Files:**
- Create: `src/workbench/judgment.py`
- Modify: `src/workbench/api.py`、`web/chat.js`、`web/style.css`（追加）
- Test: `tests/test_judgment.py`

**Interfaces:**
- Consumes: `log.changes`、`log.between`（done）、`weekly.week_id`、`chat._key`。
- Produces: `generate(cfg, client=None, today: date | None = None) -> dict`：读近 28 天 change + done，调一次 Claude（`claude-opus-5-5`，结构化输出：`[{"text": str, "evidence": [YYYY-MM-DD, ...]}]`），丢掉 evidence 少于 3 个日期的、文本和已拒绝的相同的，最多留 3 条，写 `Path(cfg.db_path).with_name("suggestions.json")`：`{"week", "items": [{"id", "text", "evidence", "status": "new"}], "rejected": [text, ...]}`（`rejected` 跨周保留）。change 少于 3 条就不调 Claude，写空 items。
- Produces: `auto(cfg, today=None) -> dict`：今天是周日、且文件里不是这一周 → 后台生成一次（同 `weekly` 的线程 + 每进程每周只试一次）；返回 `{"state": "working"|"ready"|"none", "items": [status == "new" 的]}`。
- Produces: `answer(cfg, sid: str, ok: bool, today=None) -> dict`：ok → 在 `schedule_json.parent / "日程规则.md"` 末尾追加 `- YYYY-MM-DD：<text>`（文件不存在先写标题 `# 日程规则（用户批准过的）` 和一句说明：优先级在学校日历和给日程助手的话之后），status 改 `ok`；不 ok → status 改 `no`、text 进 `rejected`。找不到 id → `KeyError`。
- API：`GET /api/suggestions` → `auto`；`POST /api/suggestions/{sid}` body `{"ok": bool}` → `answer`，404 找不到。
- 提示词要点（写进模块常量）：只根据给的记录；同一类变动至少 3 天出现才提；每条一句话、问句结尾「以后默认这样？」；不提新任务；不责备。
- `chat.js`：打开对话框时 GET `/api/suggestions`，有 items 就在消息列表最上面放卡片「这周我注意到」+ 每条一句 + 「好」「不用」两个按钮；点了 POST，卡片里那条消失。

- [ ] **Step 1: 测试**（假 Claude 返回固定 JSON）：evidence 不足 3 的被丢；已拒绝的不再出现；change 少于 3 条不调 Claude；非周日 `auto` 不生成；`answer(ok)` 新建规则文件并追加、第二次只追加一行；`answer(no)` 进 rejected；API 404。
- [ ] **Step 2: 跑** `uv run pytest tests/test_judgment.py -q` — Expected: FAIL。
- [ ] **Step 3: 实现。**
- [ ] **Step 4: 跑全套** — Expected: 全过。浏览器里用假 `suggestions.json`（写在 `tmp` 配置下，**不写真 data/**）不现实时，改用 `javascript_tool` 拦截 `fetch('/api/suggestions')` 返回假数据看卡片样式，不点按钮。
- [ ] **Step 5: 提交** `feat: 每周从改动里提建议，点头才写进日程规则`。

### Task 8: 清晨排程读规则 + 用户自己做的两份说明

**Files:**
- Modify: `%USERPROFILE%\.claude\scheduled-tasks\morning-replan\SKILL.md`（仓库外，不提交）
- Create: `docs/setup-phone.md`

- `SKILL.md`：
  - 第 1 步读完 `给日程助手的话.md` 后加一句：再读 `01-每日/日程规则.md`（用户批准过的规则），按 Global Constraints 里的优先级用；能落到参数的（比如默认班次）写进当天 `data/in/YYYY-MM-DD.json`，`bus_to_campus` 里没有那班就加上。
  - 第 31 条「取最晚赶得上的那班」后面加：「日程规则.md 里有默认班次的，按规则」。
  - 「禁止」一节不动（这个文件只读）。
- `docs/setup-phone.md`，两节：
  1. 手机日历授权：
     - Google Cloud 新建项目 → 启用 Calendar API；
     - OAuth 同意屏幕选「外部」，加自己为测试用户，然后**发布为正式**（否则 7 天过期；会看到「未验证」提示，点继续）；
     - 建「桌面应用」凭据，下载成 `credentials.json`，放进 `AI工作空间/工具与运行环境/google-calendar/`；
     - 在工作台目录跑 `uv run python tools/gcal_auth.py`，浏览器里同意；
     - 在 `data/config.json` 加 `"gcal_dir"`；
     - 重启工作台。
  2. 手机打开工作台：
     - 电脑和 iPhone 装 Tailscale 并登录同一账号；
     - 电脑上跑 `tailscale serve --bg 8790`；
     - 手机打开 `tailscale serve status` 显示的 https 地址，加到主屏幕；
     - 电脑要开着；
     - 语音输入在 iPhone Safari 上不行时用键盘自带的听写。

- [ ] **Step 1: 改 SKILL.md、写说明。**
- [ ] **Step 2: 提交** `docs/setup-phone.md`：`docs: 手机日历授权和手机打开工作台的说明`。

### Task 9: 收尾

- [ ] 全套 `uv run pytest -q` 通过，记下数量。
- [ ] 浏览器 1440 / 1024 / 375 看对话框（重排结果、撤销按钮、建议卡），无横向溢出、无控制台错误；结束时视口恢复 desktop。
- [ ] 开发日志 `05-产品开发/开发日志/2026-11-24｜开发日志.md` 追加一节。
- [ ] `git push -u origin adaptive-day`（推送前问用户）。
