# 健身目标工程 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`).

**Goal:** 健身页变成减脂目标工程：目标 + 每周体重 + 四个环 + 每天目标 + FreeReps 接收 Apple Watch 数据 + 自动调整。

**Architecture:** 规则全在 `src/workbench/gym/body.py`（纯函数 + SQLite 存取）；FreeReps 接收端是 `src/workbench/freereps.py` 的 APIRouter；页面在 `web/pages/gym.js`、`web/pages/today.js`。

**Tech Stack:** Python 3.14、FastAPI、SQLite、原生 ES 模块。

**Spec:** `docs/superpowers/specs/2026-11-29-fitness-goal-design.md`（所有数字、表结构、规则以它为准）

## Global Constraints

- 测试命令：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（先 dot-source `U:/Obsidian/AI工作空间/加载AI工作空间.ps1` 或直接用 .venv 的 python）。基线 492 passed。
- 测试一律用 tmp_path 里的临时库，绝不打开 `data/workbench.db` 写东西；也不写真的 Obsidian 库（vault_log 测试照现有测试的办法用临时 vault）。
- 不启动、不重启 8790（用户在用的进程）。要看页面就开 8791，配置指向临时副本库。
- 只用明确路径 `git add`；不 add `docs/handoff/`；提交信息末尾 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。分支 french-rules，不推送。
- 中文注释、中文错误信息（HTTPException detail 用中文），照现有代码风格。
- 没有数据就说没有数据，不编数字。

## Review Focus

1. FreeReps 重复发送同一批数据（补传、重试）→ 每天的步数、活动、睡眠不能翻倍。
2. 跨时区时间戳（`+0000` vs `+0100`）→ 归到本机本地日期，凌晨 0–1 点的睡眠不能归错天。
3. 第一次打开、没有目标、没有任何体重、没有任何 health 数据 → 页面和 `/api/body` 都不报错，显示「设目标」/「还没有数据」。
4. 一周内多次写入体重 → `maybe_adjust` 一周最多调一次；累计到界不再调。
5. 喝水撤销在当天没有记录时 → 不报 500，返回当前值。

---

### Task 1: body.py 规则与存取 + /api/body 接口

**Files:** Create `src/workbench/gym/body.py`、`tests/test_gym_body.py`；Modify `src/workbench/api.py`、`src/workbench/vault_log.py`（加 `weight(cfg, day, kg)`）、对应测试。

**Interfaces（Produces，后面任务要用）：**
- `connect(path) -> sqlite3.Connection`（建全部新表，含 health_daily、health_samples、health_workouts）
- `get_goal(db) -> dict | None`、`set_goal(db, goal: dict) -> None`
- `log_weight(db, day: date, kg: float, source: str = "manual") -> bool`（health 不覆盖同一天的 manual；返回是否改了）
- `add_water(db, day, ml) -> int`、`undo_water(db, day) -> int`（都返回当天总 ml）
- `expected_kg(goal, day) -> float`、`trend(weights, today) -> float | None`、`bmr(goal, kg) -> float`
- `targets(db, goal, today) -> dict`：`{kcal, protein_g, water_ml, tdee, basis: "watch"|"estimate", adjust_total, reasons: [str]}`
- `rings(db, cfg, goal, today) -> dict`：`{training, activity, sleep, water}`，每个 `{value, target, done: bool|None, state}`（`done=None` 表示没数据）
- `maybe_adjust(db, today) -> dict | None`
- `summary(db, cfg, today) -> dict`：`/api/body` 的完整返回（goal、weights、plan、status、trend、targets、rings、adjusts、lost、progress）
- `sleep_minutes(db, day) -> int | None`
- `recompute_daily(db, days: set[date]) -> None`（从 health_samples 重算 health_daily，给 Task 2 用）

- [ ] 照 spec「规则」一节写测试：计划线中点、状态三档、走势不够返回 None、BMR 用起点数据 = 1923.75、无 watch 时 kcal = round50(1923.75×1.5−500) = 2400、蛋白质 162→160、练的日子喝水 3000、manual 不被 health 覆盖、一周只调一次、累计限界、撤销空当天返回 0、四个环无数据时 done=None。
- [ ] 跑测试看它失败，再实现，再跑通。
- [ ] API：`GET /api/body`、`PUT /api/body/goal`、`POST /api/body/weight`、`POST /api/body/water`、`POST /api/body/water/undo`，校验范围（体重 30–250、身高 120–230、年龄 10–100、lo ≤ hi、end_day > start_day、bottle 100–2000），写完 `events.publish("gym")`；手动体重写 vault 副本并跑 `maybe_adjust`。API 测试照 `tests/test_api_smoke.py` 的写法。
- [ ] 全套测试通过，提交。

### Task 2: FreeReps 接收端

**Files:** Create `src/workbench/freereps.py`、`tests/test_freereps.py`、`docs/setup-freereps.md`；Modify `src/workbench/api.py`（一行 include_router）。

**Interfaces:** Consumes Task 1 的 `connect`、`log_weight(source="health")`、`recompute_daily`、`maybe_adjust`。

- [ ] 先读 FreeReps 源码确认字段（scratchpad 已有部分文件：`~/AppData/Local/Temp/claude/32a5d6882ad6316a/4392f091-02d1-43b9-8b8d-416d0ef1a4d1/scratchpad/freereps-src/`；其余用 `curl -s https://raw.githubusercontent.com/meltforce/freereps/HEAD/<path>` 读，尤其 `server/internal/ingest/health/*.go`、`server/cmd/freereps/main.go` 里 `/api/v1/me`、`/sync-state`、`/allowlist`、`/auth/methods` 的返回格式，以及 App 里 metric 名的完整表）。
- [ ] 测试：一份小 payload（两天步数样本、一晚睡眠阶段跨午夜、一个体重、一个 workout、一个 activity_summary）→ health_daily 对、体重进 body_weight(health)；同一份再发一次计数不变；`+0000` 时间归本地日；allowlist 只有 spec 列的六个是 true；未知类型算 skipped 不报错。
- [ ] 实现、跑通、写中文设置说明、提交。

### Task 3: 页面（健身页目标卡、今天卡、主页进度条、训练页 tired 提示）

**Files:** Modify `web/pages/gym.js`、`web/pages/today.js`、`web/pages/train.js`、`web/style.css`（或 home.css）、`web/i18n.js`、`web/i18n-en.js`。

**Interfaces:** Consumes `/api/body` 的 summary 结构、`/api/gym/next` 的 `tired`。

- [ ] 先读 `.impeccable/` 下的设计规范和 11-29 书桌方案的已实现样式，图按 dataviz 技能画（SVG、细线、悬停提示、无数据时显示说明）。
- [ ] 实现 spec「页面」一节；新文字补法语、英文。
- [ ] 在 8791 开一个指向临时副本库的实例，用 390×844 和 1366×900 看：无目标 → 设目标表单；有目标 + 两次体重 + 喝水；主页一屏放下；控制台无报错。验收完视口重置 desktop、preview_stop。
- [ ] 跑全套测试（i18n 测试会检查词条），提交。

### Task 4: 睡得差就轻一点 + MCP body

**Files:** Modify `src/workbench/gym/plan.py`、`src/workbench/mcp_server.py`、对应测试。

- [ ] 测试：今天 sleep_min=300 → `next_session` 有 tired、每项 sets 少 1（最少 1）、不上调重量；sleep_min=400 或无数据 → 没有 tired；不是今天的那节不受影响。`gym_overview` 返回含 `body`。
- [ ] 实现、跑通、提交。
