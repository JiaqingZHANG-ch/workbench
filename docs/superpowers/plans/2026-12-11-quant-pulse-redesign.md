# 量化页「实时脉搏」重做 · 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把量化页「实时脉搏」页签换成小样 v3 的版式（左大卡曲线 + 右排行 + 底下一排账户卡），曲线用后端算的 TWR；健康卡内容挪进「成交明细」抽屉，风险×收益象限挪到「策略擂台」。

**Architecture:** 后端 `quant.py` 给每个 MT5 账户加 `twr`、`color`、`short`、`stopped` 四个字段（TWR 从整条曲线算、按 `since` 截尾）。前端新建 `web/pages/quant-pulse.js`：上半是不碰 DOM 的纯函数（换范围归零、今天涨跌、刻度、轮询合并），用 `node --test` 测；下半是 `mountPulse()`，把小样的手画 SVG、扫看、键盘、ARIA 搬进来。`quant.js` 只负责挂载、轮询和抽屉。

**Tech Stack:** Python 3 + FastAPI + pytest（后端）；原生 ES module + 手画 SVG，无新依赖（前端）；Node 22 内置 `node:test`（前端纯函数测试）。

**Spec:** `docs/superpowers/specs/2026-12-11-quant-page-design.md`（12-11 用户已批，含「原来的东西去哪」那张表）。小样：`U:/Obsidian/AI工作空间/项目/workbench/docs/mockups/2026-12-11-quant/index.html`（不进 git，worktree 里没有，用这个绝对路径读）；TWR 原型在同目录 `export.py` 的 `twr()`。

## Global Constraints

- **开工前提**：另一个会话的 quant 文件（`src/workbench/quant.py`、`tests/test_quant.py`、`web/pages/quant.js`、`web/quant.css`、`web/vendor/`、`quant-config.example.json`）提交以后，从那个提交开新 worktree（`U:/Obsidian/AI工作空间/Orca工作区/` 下）。开工时 `git status` 里它们还是 `??`，就停下问用户，不在主工作区上叠改。
- worktree 里没有 `data/`：只把主仓库的 `data/quant-config.json` 复制进 worktree 的 `data/`（不要整个 data 目录联接过去，页面会发写请求）。开发实例：在 worktree 根目录 `uv run uvicorn workbench.api:app --port 8794`，不碰 8790 真服务。
- 颜色、圆角、阴影、字体、玻璃、动效用 `DESIGN.md` 的值：canvas `#FAFAFB`、card `#FFF`、well `#F4F4F6`；ink `#0A0A0A` / `#4E4F55` / `#6B6C73`；涨 `#137347`、跌 `#C51D2B`；卡片阴影 `0 1px 2px rgba(10,10,10,.03),0 6px 24px rgba(10,10,10,.035)`，圆角 24；玻璃 `rgba(255,255,255,.62)` + `blur(20px) saturate(1.6)`；缓动 `cubic-bezier(.23,1,.32,1)`。
- 玻璃只给两样：时间范围分段控件、扫看时的时间胶囊。大卡、账户卡、排行是白底，**不能**用 quant.css 现有的 `.card`（它带 backdrop-filter）。
- 新样式写在 `web/quant.css` 末尾一节，选择器以 `.qx` 开头，类名加 `p-` 前缀防撞名。不新增 CSS 文件（`index.html` 有别人的未提交改动）。
- 键盘操作不放动画；`prefers-reduced-motion` 下所有过渡为 0；`prefers-reduced-transparency` / `prefers-contrast: more` 下玻璃换白底深边框；悬停效果只在 `(hover:hover) and (pointer:fine)` 下。
- 仓库公开：测试、注释、示例配置里只用示例账户 id（`acc_a` 这类）和示例钱数；现有 `test_real_account_ids_never_in_code` 必须继续过。真账户的颜色、短名、停用原因只写进本机 `data/quant-config.json`。
- 不加依赖；页面上不放任何会改 MT5 账户的按钮。
- 每个任务末尾的 commit 只提交到 worktree 分支；不 push、不跑 `tools/publish.sh`（发布另外问用户）。

## Review Focus

1. **范围里没有点**（「今天」刚过 0 点还没新心跳、新账户 `twr` 为空）：大数字和胶囊显示「这段时间还没有数据」，不显示 `0.00%`，不报错。小样的 `view()` 在这里会给 `now: 0`，属于编造数字。→ Task 2 `rebase` 测试 + Task 4 手动检查。
2. **已停账户拖住轮询**：已停账户的最后一个点很旧，现在的 `since = min(所有账户最后一分钟)` 会让每 8 秒都拉回几小时的尾巴。→ Task 2 `pollSince` 只看没停的账户，有测试。
3. **两次轮询之间断线**：断线标记 `null` 在新尾巴的第一个点之前，截尾时丢掉它，曲线就会把停机时段连成直线。→ Task 1 `twr_tail` 带上前一个 `null`，Task 2 `mergeTwr` 保留它，都有测试。
4. **手机矮屏在工作台外壳里**：小样是独立整页量过的；真页面多了顶栏、底部标签栏、`q-bar`、页签行，375×667 留给大卡的高度少了约 200px。→ Task 4 的验收就是 `check_one_screen` 七种尺寸，以及下面写好的让位顺序。
5. **切到别的页签**：`.fit` 锁一屏只能在「实时脉搏」上，否则资金地图、16 年体检会被截断；在别的页签时缩放窗口，回到脉搏时曲线不能是 0 宽。→ Task 4 手动步骤。

---

### Task 1: 后端 TWR、截尾和配置字段

**Files:**
- Modify: `src/workbench/quant.py`（`mt5_account`、`snapshot`，新增 `twr`、`twr_tail`、`PALETTE`）
- Modify: `quant-config.example.json`（示例账户加 `color`、`short`；再加一个带 `stopped` 的示例账户）
- Test: `tests/test_quant.py`
- 本机（不进 git）：`data/quant-config.json`

**Interfaces:**
- Produces:
  - `twr(curve: list[list]) -> list[list | None]`：输入 `[[t, equity, floating, balance], …]`（`mt5_account` 内部的整条 `pts`），输出 `[[t, pct], …]`，断线处插 `None`，pct 保留 3 位小数，首点为 0。
  - `twr_tail(series: list, since: int) -> list`：从第一个 `p[0] >= since // TWR_STEP * TWR_STEP` 的点开始截；它前一个元素是 `None` 就一起带上；没有符合的点返回 `[]`。
  - 常量 `TWR_STEP = 300`、`TWR_GAP = 1800`、`PALETTE`（8 个十六进制颜色的 tuple，第一个起依次是 `#1FA971 #3B82F6 #EA6A35 #E5A00D #E46F9F #7C5CFF #0EA5B7 #8A94A6`）。
  - `snapshot()["mt5"][id]` 每个账户新增：`twr`（`since` 为空时整条，否则 `twr_tail`）、`color`（配置的，没有就 `PALETTE[配置里的序号 % 8]`）、`short`（配置的，没有就 `label.split(" · ")[-1]`）、`stopped`（配置的停用原因字符串，没有就 `None`）。已停账户照样出现在 `mt5` 里，由前端排除。

- [ ] **Step 1: 写失败的测试**（加在 `tests/test_quant.py` 的 MT5 一节后面）

```python
def test_twr_deposit_is_not_a_gain():
    out = quant.twr([[0, 1000, 0, 1000], [300, 1010, 0, 1000], [600, 6010, 0, 6000]])
    assert out == [[0, 0.0], [300, 1.0], [600, 1.0]]  # 入金 5000 那一步不算涨


def test_twr_gap_inserts_none():
    out = quant.twr([[0, 1000, 0, 1000], [3600, 1010, 0, 1000]])
    assert out == [[0, 0.0], None, [3600, 1.0]]


def test_twr_one_point_per_5min_bucket_and_rebased():
    out = quant.twr([[0, 1000, 0, 1000], [60, 1005, 0, 1000], [300, 1010, 0, 1000]])
    assert [p[0] for p in out] == [0, 300] and out[0][1] == 0.0
    assert out[1][1] == pytest.approx(0.498, abs=1e-3)  # 以同格最后一点 1005 为起点


def test_twr_skips_zero_readings():
    assert quant.twr([[0, 1000, 0, 1000], [300, 0, 0, 0], [600, 1010, 0, 1000]]) == [[0, 0.0], [600, 1.0]]


def test_twr_tail_keeps_gap_marker():
    s = [[0, 0.0], [300, 0.5], None, [3600, 1.0]]
    assert quant.twr_tail(s, 3600) == [None, [3600, 1.0]]
    assert quant.twr_tail(s, 310) == [[300, 0.5], None, [3600, 1.0]]
    assert quant.twr_tail(s, 9999) == []


def test_snapshot_twr_full_then_tail(tmp_path):
    make_events(tmp_path / "events.db")
    full = quant.snapshot(write_cfg(tmp_path))["mt5"]["acc_a"]
    assert full["twr"][0] == [full["twr"][0][0], 0.0] and None in full["twr"]  # 示例数据里有超过 30 分钟的空档
    since = full["curve"][-1][0]
    part = quant.snapshot(write_cfg(tmp_path), since=since)["mt5"]["acc_a"]
    assert part["twr"] == quant.twr_tail(full["twr"], since) and part["twr"]


def test_config_color_short_stopped(tmp_path):
    make_events(tmp_path / "events.db")
    accs = [{"id": "acc_a", "label": "组 · 主力", "role": "primary", "initial": 1000, "stopped": "示例：已停"},
            {"id": "acc_b", "label": "对照", "role": "control", "color": "#123456", "short": "B"}]
    s = quant.snapshot(write_cfg(tmp_path, mt5_accounts=accs))["mt5"]["acc_a"]
    assert (s["color"], s["short"], s["stopped"]) == (quant.PALETTE[0], "主力", "示例：已停")
```

- [ ] **Step 2: 跑测试，确认失败**

Run: `uv run pytest tests/test_quant.py -k "twr or color_short" -v`
Expected: FAIL，`AttributeError: module 'workbench.quant' has no attribute 'twr'`

- [ ] **Step 3: 在 `quant.py` 实现 `twr`、`twr_tail`、`PALETTE`，并在 `mt5_account` 返回里加四个字段**

`twr` 照搬 `export.py` 的 `twr()`（算法如下，常量换成 `TWR_STEP` / `TWR_GAP`，shortcut 注释原样保留）：

```python
pts = [p for p in curve if p[1] > 0 and p[3] > 0]          # 0 是断线时的空读数
f, prev, last_t, out = 1.0, None, None, []
for t, eq, fl, bal in pts:
    t = t // TWR_STEP * TWR_STEP
    if prev:
        d = bal - prev[3]
        # shortcut: 余额一步变动 ≥500 且 ≥5% 当成出入金；单笔平仓赚亏超过这个量会被误判，策略变大时改用成交记录里的 deal_type
        f *= (eq - (d if abs(d) >= 500 and abs(d) >= 0.05 * prev[3] else 0)) / prev[1]
    if last_t is not None and t - last_t > TWR_GAP:
        out.append(None)
    r = round((f - 1) * 100, 3)
    if out and out[-1] and out[-1][0] == t: out[-1] = [t, r]
    else: out.append([t, r])
    prev, last_t = (t, eq, fl, bal), t
# 以第一个格的最后一点重新归零
```

`mt5_account` 里 `twr` 用整条 `pts` 算，再按 `since` 决定整条还是 `twr_tail`。`color` 的序号要在 `snapshot` 里用 `enumerate(accounts)` 给出（传进 `mt5_account` 或在 `snapshot` 里补，二选一）。

- [ ] **Step 4: 跑全部量化测试**

Run: `uv run pytest tests/test_quant.py -v`
Expected: 全部 PASS（包括原有的 `test_since_only_returns_new_points` 和两条隐私测试）

- [ ] **Step 5: 更新示例配置和本机配置**

- `quant-config.example.json`：给现有示例账户加 `"color"`、`"short"`；再加一个 `{"id": "stopped_account", "label": "已停示例", "role": "control", "initial": 10000, "stopped": "示例：策略已停"}`。跑 `uv run pytest tests/test_quant.py -k example -v` 仍过。
- 本机 `data/quant-config.json`（主仓库和 worktree 里的副本都改，不进 git）：按小样 `export.py` 的 `COLORS`、`SHORT` 表给每个账户填 `color`、`short`；`SKIP` 里那个账户加 `"stopped": "12-11 强平后停用"`。

- [ ] **Step 6: Commit**

```bash
git add src/workbench/quant.py tests/test_quant.py quant-config.example.json
git commit -m "量化：后端算时间加权收益（TWR），账户加颜色、短名、停用原因"
```

---

### Task 2: 前端纯函数（换范围、今天涨跌、刻度、轮询合并）

**Files:**
- Create: `web/pages/quant-pulse.js`（这一任务只写纯函数的导出，不碰 `document`）
- Create: `tests/quant_pulse.test.mjs`
- Modify: `tests/test_quant.py`：`QUANT_FILES` 加上 `"web/pages/quant-pulse.js"`

**Interfaces:**
- Consumes: Task 1 的 `twr` 数据形状 `[[t, pct] | null, …]`（t 是 UTC 秒）、`stopped` 字段。
- Produces（都从 `quant-pulse.js` 导出）：
  - `rangeStart(range: 'all'|'same'|'today', seriesList: Array<Array>, now = new Date()) -> number`：all 返回 `-Infinity`；same 返回各条第一个非空点时间的最大值（空序列不参与）；today 返回本机当天 0 点的秒数。
  - `rebase(series, from) -> { s, vals, now: number|null, dd: number|null }`：取 `t >= from` 的点（保留其间的 `null`，去掉开头的 `null`），以第一个点归零；`dd` 是这一段里的最大回撤（%，≤0）；没有点时 `now` 和 `dd` 都是 `null`。
  - `todayPct(series, now = new Date()) -> number|null`：最新点相对本机今天 0 点前最后一个点；今天 0 点前没有点就相对第一个点；序列为空返回 `null`。
  - `niceTicks(lo, hi, n = 4) -> number[]`：照搬小样。
  - `mergeTwr(old, tail) -> Array`：`tail` 为空返回 `old`；否则找 `tail` 第一个非空点的时间 t0，丢掉 `old` 里从第一个 `p[0] >= t0` 的点起的全部内容，再接上 `tail`。
  - `pollSince(mt5: object) -> number`：没停的账户里，各自 `curve` 最后一点时间的最小值；全都没点时返回 0。

- [ ] **Step 1: 写失败的测试** `tests/quant_pulse.test.mjs`

```js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { rangeStart, rebase, todayPct, niceTicks, mergeTwr, pollSince } from '../web/pages/quant-pulse.js';

const S = [[100, 0], [400, 10], null, [4000, -12]];          // 示例：涨到 +10% 再断线、跌到 −12%

test('rebase 全部：回撤按这一段算', () => {
  const r = rebase(S, -Infinity);
  assert.equal(r.now, -12);
  assert.ok(Math.abs(r.dd - (0.88 / 1.1 - 1) * 100) < 1e-9);
  assert.deepEqual(r.s[2], null);
});
test('rebase 从中间起点：重新归零、去掉开头的 null', () => {
  const r = rebase(S, 401);
  assert.deepEqual(r.s, [[4000, 0]]); assert.equal(r.now, 0);
});
test('rebase 没点：不编数字', () => {
  assert.deepEqual([rebase(S, 9999).now, rebase(S, 9999).dd], [null, null]);
  assert.equal(rebase([], -Infinity).now, null);
});
test('rangeStart same 取最晚开跑；空序列不参与', () => {
  assert.equal(rangeStart('same', [S, [[300, 0]], []]), 300);
  assert.equal(rangeStart('all', [S]), -Infinity);
});
test('todayPct 相对今天 0 点前最后一点', () => {
  const now = new Date(2026, 0, 2, 12), d0 = new Date(2026, 0, 2) / 1000;
  assert.ok(Math.abs(todayPct([[d0 - 60, 10], [d0 + 60, 21]], now) - 10) < 1e-9);
  assert.equal(todayPct([], now), null);
});
test('mergeTwr 改写最后一格、保留断线标记', () => {
  assert.deepEqual(mergeTwr([[0, 0], [300, 1]], [[300, 2], [600, 3]]), [[0, 0], [300, 2], [600, 3]]);
  assert.deepEqual(mergeTwr([[0, 0], [300, 1]], [null, [3600, 5]]), [[0, 0], [300, 1], null, [3600, 5]]);
  assert.deepEqual(mergeTwr([[0, 0]], []), [[0, 0]]);
});
test('pollSince 不看已停账户', () => {
  const mt5 = { a: { curve: [[60], [600]] }, b: { curve: [[900]] }, old: { stopped: '示例', curve: [[5]] } };
  assert.equal(pollSince(mt5), 600);
  assert.equal(pollSince({}), 0);
});
test('niceTicks 覆盖区间', () => {
  const t = niceTicks(-1.2, 3.4); assert.deepEqual(t, [0, 2]);  // 步长 2，落在区间里的只有 0 和 2
});
```

- [ ] **Step 2: 跑测试，确认失败**

Run: `node --test tests/quant_pulse.test.mjs`
Expected: FAIL，`Cannot find module …/web/pages/quant-pulse.js`

- [ ] **Step 3: 写 `web/pages/quant-pulse.js` 的六个导出**

`rebase` 从小样 `view()` 里的单条逻辑拆出来，改两处：没点时返回 `null` 而不是 0；`from` 由参数给。`todayPct`、`niceTicks` 照小样，补空序列判断。文件开头一行注释说明：上半纯函数（有 `node --test`），下半 `mountPulse`（Task 4）。

- [ ] **Step 4: 跑测试，确认通过**

Run: `node --test tests/quant_pulse.test.mjs && uv run pytest tests/test_quant.py -k "git_scope or real_account" -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add web/pages/quant-pulse.js tests/quant_pulse.test.mjs tests/test_quant.py
git commit -m "量化前端：脉搏页的纯函数（换范围归零、今天涨跌、轮询合并）和测试"
```

---

### Task 3: 健康卡内容进抽屉、象限图挪到擂台

**Files:**
- Modify: `web/pages/quant.js`（`openAccount`、`HTML` 里 `#view-pulse` 和 `#view-arena` 的标记、`INIT.pulse` 里象限那段、`INIT.arena`）
- Modify: `web/quant.css`（抽屉顶部圆环那一行的排版）

**Interfaces:**
- Consumes: Task 1 的 `a.twr`。
- Produces: `openAccount(acc: string)` 签名不变（Task 4 的「成交明细 ›」按钮调它）；`cushion(a)`、`ringCol(u)` 从 `INIT.pulse` 挪到 `render()` 作用域。

- [ ] **Step 1: 抽屉顶部加健康块**

`openAccount` 的 `d-stats` 前面加一行：左边安全垫圆环（复用现有 `.ring` 标记和 `--to/--c1/--c2`，打开后下一帧加 `qgo` 让它扫出来，减少动态效果时直接到位），右边「持仓 n 笔 · x 手」「浮盈亏 $…」。`d-stats` 里的「vs 本金」换成「起跑以来」，取 `a.twr` 最后一个非空点的 pct（没有就「—」）。

我的判断：「vs 本金」用 `equity / start_balance`，真钱账户入过金就把入金算成了赚，和反目标「入金被画成一段上涨」是同一个错，所以一起换成 TWR。

- [ ] **Step 2: 象限图挪到擂台**

把 `#quadCard` 那个 `article` 从 `#view-pulse` 移到 `#view-arena` 末尾，改成 `card c12`；象限的 `ec(...)` 初始化整段从 `INIT.pulse` 移到 `INIT.arena` 末尾。删掉和健康卡互相点亮的那几行（`primCard`、`cardOf`、`linked`、`mouseenter/leave`），保留 tooltip 和点圆打开 `openStrategy`。`.health.linked` 和 `@keyframes qlink` 的 CSS 一起删。

- [ ] **Step 3: 手动验证**

在开发实例（8794）打开 `#/quant?view=arena`：象限图在、能点开策略抽屉；打开 `#/quant` 点任一健康卡（这时旧脉搏还在），抽屉顶部有圆环、持仓、浮盈亏，「起跑以来」是百分比。浏览器控制台没有报错。

- [ ] **Step 4: Commit**

```bash
git add web/pages/quant.js web/quant.css
git commit -m "量化：安全垫、持仓挪进成交明细抽屉；风险×收益象限挪到策略擂台"
```

---

### Task 4: 新「实时脉搏」

**Files:**
- Modify: `web/pages/quant-pulse.js`（加 `mountPulse`）
- Modify: `web/pages/quant.js`（`#view-pulse` 标记、`INIT.pulse` / `ENTER.pulse` / `pulseLive`、`show()`、`poll()`、`vendor()` 和图表库检查、`onLeave`、`enter()` 的选择器）
- Modify: `web/quant.css`（末尾新一节「实时脉搏 v3」；删掉 `#lwLegend`、`#lwChart`、`#lwCap`、`#healthCards`、`.health*`、`.h-*` 这些不再用的规则）
- Delete: `web/vendor/lightweight-charts.standalone.production.js`（Task 4 之后只有脉搏用过它，已确认别的页签不用）

**Interfaces:**
- Consumes: Task 1 的 `twr/color/short/stopped/role`；Task 2 的六个纯函数；Task 3 的 `openAccount(acc)`。
- Produces: `mountPulse(view: HTMLElement, ctx: { D, openAccount: (id) => void, reduce: boolean, signal: AbortSignal }) -> { live(): void, show(): void }`。`live()` 在轮询并进新数据后调用；`show()` 在每次切回脉搏页签时调用（量尺寸、重画，不播入场动画）。

- [ ] **Step 1: 标记和样式**

`#view-pulse` 里放小样的三块：`section.p-hero`（`.p-main` + `aside.p-side`）和 `section.p-strip`，结构、ARIA（`role=tabpanel`、竖向 `tablist`、`aria-pressed`、`#chartSum`、`aria-live` 区）照小样。时间范围 `.p-seg`（`role=radiogroup`）放在 `.tabs-row` 右端，只在脉搏页签显示。大卡标题行右边加一个「成交明细 ›」按钮，调 `ctx.openAccount(当前选中 id)`。样式照小样搬，数值以 spec「定下的样子」的字号表和动效表为准（大数字 Inter 200、60px/手机 46px；小于 18px 不用 200/300；镜片 260ms、排行底色 240ms、大数字 220ms、曲线淡入 200ms、首次画线 700ms）。环境光（左上暖、右下冷两团静止的 radial-gradient）放在 `.qx.fit` 的背景上。

一屏：`show()` 里 `host.classList.toggle('fit', tab === 'pulse')`。`.qx.fit` 是纵向 flex，`#view-pulse` 占 `flex:1; min-height:0`，内部 `grid-template-rows: minmax(0,1fr) auto`，曲线区域吃掉剩下的高度，最小 96px。矮屏放不下时按这个顺序让位，量过一步就停：① `≤720px 且高 ≤700px` 隐藏大卡说明 `#desc`；② 手机上页签行上下外边距从 20/16 减到 8/8；③ 账户卡内边距减小。不靠缩小正文字号。

- [ ] **Step 2: `mountPulse` 搬小样逻辑**

把小样的 `drawChart`、`showAt`、`endScrub`、`setBig`、`leadText`、`spark`、`moveSel`、`render`、`pick`、`moveLens`、`setRange` 和指针、键盘处理搬进来，数据改从 `ctx.D.mt5` 取：只取没停的账户；名字用 `short`，「真钱」看 `role === 'live'`，颜色用 `color`，说明用 `desc`，净值、浮动、持仓用 `equity`、`floating`、`n_positions`。已停账户在排行底部写一行「已停：短名（原因）」。

和小样不同的地方：
- 每条的值用 Task 2 的 `rangeStart` + `rebase` 算，`now === null` 时大数字和胶囊写「这段时间还没有数据」，曲线区留空。
- 默认选中排行第一名（同小样）；选中项存在模块变量里，换范围、轮询都不丢。
- 事件监听都挂 `ctx.signal`，离开页面时一起撤掉。
- `live()`：大数字用 220ms 滚到新值，曲线直接重画、不淡入，排行和账户卡的数字直接换。正在扫看时不动大数字和那行说明。
- `show()`：曲线按当前宽度重画。在别的页签时窗口缩放过，回来要是对的。

- [ ] **Step 3: 接进 `quant.js`**

- `INIT.pulse = () => { pulse = mountPulse($('#view-pulse'), { D, openAccount, reduce, signal: ac.signal }); }`，`ENTER.pulse = () => pulse.show()`，`pulseLive = () => pulse.live()`。
- `poll()`：`since` 改用 `pollSince(D.mt5)`；合并时 `const { curve, twr, ...rest } = b`，`a.twr = mergeTwr(a.twr, twr)`，其余照旧。
- `vendor()` 只加载 echarts；`render()` 开头的检查去掉 `window.LightweightCharts`；`onLeave` 去掉 `lwChart`；`TZ` 等只给 Lightweight Charts 用的常量删掉。
- `enter()` 的选择器去掉 `.health`。
- 删掉 `web/vendor/lightweight-charts.standalone.production.js`（`git rm`）。

- [ ] **Step 4: 一屏检查（验收门槛）**

Run（开发实例在 8794）：`node tools/check_one_screen.mjs http://127.0.0.1:8794 --only quant`
Expected: 七种尺寸（1440×900、1280×800、900×800、390×844、390×750、390×700、375×667）全部 ✓。不过就按 Step 1 的让位顺序调，再跑。

- [ ] **Step 5: 手动检查**

在 8794 上逐条看，有问题就修了再看：
- 键盘：Tab 到范围控件，←/→ 切换；Tab 到排行，↑/↓/Home/End 换策略，换的时候没有动画；Tab 到曲线，←/→、Shift+←/→、Home/End 扫看，Esc 回到最新。
- 指针：在图上任意位置拖都能扫看，松手回到最新；手机尺寸（DevTools 设备模式）拖曲线页面不滚。
- 系统打开「减少动态效果」：切换不滑动、首屏不画线；打开「减少透明度」：分段控件是白底深边框。
- 选「今天」：要是今天还没有点，显示「这段时间还没有数据」。
- 所有涨跌（大数字旁胶囊、账户卡、排行）都带 ▲▼ 和正负号，不只靠红绿；排行每行高 44px，分段控件高 32px。
- 切到「资金地图」「16 年体检」能正常往下滚；在那里缩放窗口再切回脉搏，曲线宽度正确。
- 等两次轮询（16 秒）：大数字滚一下，曲线不闪；DevTools Network 里 `/api/quant?since=` 的响应只有尾巴，不是几小时的点。

- [ ] **Step 6: Commit**

```bash
git add -A web/pages/quant-pulse.js web/pages/quant.js web/quant.css web/vendor
git commit -m "量化：实时脉搏换成一策略一张图（手画 SVG、TWR、三个时间范围、扫看和键盘）；去掉 Lightweight Charts"
```

---

### Task 5: 全量验收

**Files:** 无新改动；验收中发现的问题回到对应任务修。

- [ ] **Step 1: 测试**

Run: `uv run pytest tests/test_quant.py -v && node --test tests/quant_pulse.test.mjs && uv run pytest -q`
Expected: 全部 PASS

- [ ] **Step 2: 一屏（其余页面没被量化的样式带坏）**

Run: `node tools/check_one_screen.mjs http://127.0.0.1:8794 --extra "#/quant"`
Expected: 全部 ✓

- [ ] **Step 3: 审查脚本**

Run: `powershell -File tools/review.ps1 -Url http://127.0.0.1:8794`
Expected: axe 在 `#/quant` 上没有新问题；Bandit、Semgrep、gitleaks 没有新增条目。看一遍它出的截图。

- [ ] **Step 4: 配置体检**

Run: `uv run python -m workbench.doctor`
Expected: 没有 ✗

- [ ] **Step 5: 汇报**

把七种尺寸的截图（`--only quant` 出的）和上面几条命令的结果交给用户看。不合并主分支、不跑 `publish.sh`，等用户定。
