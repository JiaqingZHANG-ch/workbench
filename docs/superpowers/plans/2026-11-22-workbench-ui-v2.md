# 工作台界面重做（C3 液态玻璃）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把工作台前端整体换成 C3 液态玻璃风格，新增周日历页和 `/api/week`。

**Architecture:** 后端只加一个只读接口 `/api/week`，它把现有的 `load_day` 连续调用 7 次。前端仍然不用构建步骤，但从单个 `app.js` 拆成几个 ES 模块：`ui.js` 放共用的件（玻璃、圆环、计数、液态滑块、弹层），`calendar.js` 放周历组件，`pages/*.js` 每页一个文件，`app.js` 只负责路由。

**Tech Stack:** FastAPI、原生 HTML/CSS/JS（ES modules）、Google Fonts（Fraunces、Noto Serif SC、Noto Sans SC、Inter）、pytest。

**Spec:** `docs/superpowers/specs/2026-11-22-workbench-ui-redesign-design.md`；视觉参照 `docs/mockups/2026-11-22/C3-液态玻璃.html` 和 `C3.png`（小样代码可以照抄，样式值以小样为准）。

## Global Constraints

- 不引入任何前端框架、npm 包或构建步骤；`web/` 下的文件由现有的 `StaticFiles` 直接提供。
- 后端只新增 `/api/week`，其他接口的行为和返回值一律不变。
- 现有测试（81 passed、8 xfailed）必须照样通过；`uv run pytest -q` 前要先 dot-source `U:\Obsidian\AI工作空间\加载AI工作空间.ps1`，并把 `%USERPROFILE%\AppData\Local\hermes\bin` 加进 PATH。
- 文字四种角色（照 spec）：标题 Noto Serif SC 600、字距 .06em；数字 Fraunces 300，等宽数字；正文 Inter + Noto Sans SC；标签 Inter 600 大写、字距 .26em。字体链接用小样里的那一条 Google Fonts URL，后备字体是 `"Microsoft YaHei"` 和 `"SimSun"`。
- 颜色令牌（照小样）：`--k-class:#7FB2FF` `--k-must:#B3A6FF` `--k-proj:#F4BE7E` `--k-flex:#F2A3B3` `--teal:#72E0D1`；文字分三级 `--ink:#F2F5F9` `--ink2:#B4BFCC` `--ink3:#7C8999`；页面底色 `#060912`。
- 种类中文名：`class` 课、`must` 习惯、`proj` 项目、`flex` 可选、`life` 生活。健身计划名：`full_A` 全身 A、`full_B` 全身 B、`upper` 上肢、`lower` 下肢。
- 页面上不许出现程序内部的写法：`full_A`、`[[…]]`、「已过去 N 项」、原始英文报错。读取失败时显示「读不到 X，稍后会自动再试」这类人话。
- 系统开了 `prefers-reduced-motion: reduce` 时，所有动画和过渡都关掉。
- 窗口宽度 ≥ 1100px 时用小样的两栏布局；< 1100px 时改成一栏往下排，不能出现横向滚动条。
- `docs/mockups/` 里有个人日程，加进 `.gitignore`，不提交。

## Review Focus

1. **某天没排或整周没有数据**（`日程.json` 缺天或缺文件）：那一列显示「还没排」，「现在」卡显示「现在没有安排」，不能报错或留白。→ Task 1 有测试；Task 3 的验证里要切到没数据的那天看一眼。
2. **时间重叠的行**（比如通勤路上听英语，07:06–07:41 和 07:10–07:40 两行）：日历里要左右并排，不能叠在一起盖住字。→ Task 3 写 `lanes()`，并在验证里检查。
3. **很长的标题**（出行路线带 `→`、番茄标记、括号说明）：块和列表里用 `tidy()` 缩短，单行省略号；弹层里显示全文。→ Task 2 写 `tidy()`，Task 3、4 用它。
4. **断网、字体加载失败**：退回后备字体，布局不变形、不重叠。→ Task 2 的验证在 DevTools 里屏蔽 fonts.googleapis.com 看一眼。
5. **窗口变窄**（笔记本分屏，约 1000px 宽）：一栏往下排，不出现横向滚动。→ Task 2 写断点，Task 4 的验证在 1000px 宽下截图。

---

### Task 1: `/api/week` 接口

**Files:**
- Modify: `src/workbench/schedule.py`（新增 `week_view`）
- Modify: `src/workbench/api.py`（新增路由）
- Test: `tests/test_schedule.py`、`tests/test_api_smoke.py`

**Interfaces:**
- Consumes: `load_day(cfg, day) -> (Day | None, datetime | None)`（已有）
- Produces: `week_view(cfg: Config, start: date, n: int = 7) -> dict`，返回 `{"start": "YYYY-MM-DD", "days": [{"date": "YYYY-MM-DD", "head": str, "note": str, "rows": [[s, e, t, k], ...], "source": "schedule" | "solver" | None}, ...]}`，按日期顺序共 n 项；某天没有数据时 `head`、`note` 为 `""`，`rows` 为 `[]`，`source` 为 `None`。`GET /api/week` 返回 `week_view(load_config(), date.today())`。

- [ ] **Step 1: 写失败的测试**（`tests/test_schedule.py` 末尾）

```python
def test_week_view_seven_days_with_gaps(tmp_path):
    w = week_view(make_cfg(tmp_path), date(2026, 11, 23))
    assert w["start"] == "2026-11-23"
    assert [d["date"] for d in w["days"]] == [f"2026-11-{x}" for x in range(23, 30)]
    assert len(w["days"][0]["rows"]) == 3 and w["days"][0]["source"] == "schedule"
    assert w["days"][2] == {"date": "2026-11-25", "head": "", "note": "", "rows": [], "source": None}


def test_week_view_no_schedule_file(tmp_path):
    cfg = make_cfg(tmp_path, schedule=tmp_path / "none.json", out=tmp_path / "noout")
    assert all(d["rows"] == [] for d in week_view(cfg, date(2026, 11, 23))["days"])
```

并把 import 改成 `from workbench.schedule import gym_days, today_view, week_view`。在 `tests/test_api_smoke.py` 的 URL 元组里加上 `"/api/week"`。

- [ ] **Step 2: 运行，确认失败**：`uv run pytest tests/test_schedule.py -q`，预期 ImportError（`week_view`）。
- [ ] **Step 3: 实现 `week_view`**：对 `start + i` 天调用 `load_day`，再按上面的格式组装。然后在 `api.py` 加上 `@app.get("/api/week")`。
- [ ] **Step 4: 运行全部测试**：`uv run pytest -q`，预期 83 passed、8 xfailed。
- [ ] **Step 5: 提交**：`git add src tests && git commit -m "feat: /api/week 返回 7 天日程"`

---

### Task 2: 外壳、设计系统、共用件和路由（含地图页）

**Files:**
- Rewrite: `web/index.html`、`web/style.css`
- Create: `web/ui.js`
- Rewrite: `web/app.js`（只做路由）
- Create: `web/pages/map.js`，以及 `web/pages/today.js`、`calendar.js`、`review.js`、`gym.js` 四个占位页（只显示页面标题，后面的任务再填内容）
- Modify: `.gitignore`（加上 `docs/mockups/`）

**Interfaces:**
- Produces（`web/ui.js`，ES module 导出；后面所有任务都用它）：
  - `el(tag, text?, attrs?) -> HTMLElement`：和现在的一样
  - `shown(text) -> string`：和现在的一样，`[[目标|别名]]` 显示成别名
  - `tidy(title) -> string`：依次去掉 ` · 番茄` 及其后面的内容、全角括号`（…）`、` —` 后面、` → ` 后面、`；` 后面
  - `minutes("HH:MM") -> number`
  - `getJson(url) -> Promise<any>`（`!r.ok` 时抛错）、`postJson(url, body) -> Promise<Response>`
  - `KIND`（种类到中文名）、`SPLIT`（健身计划名）：取值见 Global Constraints
  - `ring(pct, color, size = 64) -> SVGSVGElement`：挂到页面上后从 0 画到 pct；pct 为 0 时画一个小点（最小按 1.2% 画）
  - `countUp(node, to, ms = 1400)`：数字从 0 缓动数到 to
  - `liquid(container)`：container 里有一个 `.blob` 和若干 `a`，blob 移到 `a.on` 的位置；字体加载完成后再定位一次
  - `openModal(nodes: Node[])`、`closeModal()`：玻璃弹层；点遮罩或按 Esc 关闭
  - `mapProgress() -> Promise<{done, start} | null>`：从现在的 `app.js` 搬过来
  - `failNote(what) -> HTMLElement`：返回「读不到{what}，稍后会自动再试」
- Produces（`web/app.js`）：每个页面模块导出 `render(root: HTMLElement, alive: () => boolean)`；路由表是 `{'/': 'today', '/calendar': 'calendar', '/review': 'review', '/gym': 'gym', '/map': 'map'}`，切换时 `import('./pages/' + name + '.js')`。页面在每次 await 之后都要先检查 `alive()`，返回 false 就停。路由会给导航里对应的项加上 `on` 并调用 `liquid(nav)`，页面里可以用 `setInterval`，但要登记到 `app.js` 导出的 `every(fn, ms)` 里，切路由时由路由统一清掉。

- [ ] **Step 1: `index.html`**：照小样的结构写：四个 `.orb`、`.grain`、`header` 里放 `工作台` 字标、`nav.nav.glass`（带 `.blob`，五项：今天、日历、复习、健身、地图，`href` 用 hash）、同步胶囊「OBSIDIAN · 已同步」、`<main id="app">`、`#scrim > .glass.modal`；`<script type="module" src="/app.js">`。
- [ ] **Step 2: `style.css`**：把小样里的令牌、`.orb`、`.grain`、`.glass`（包括 `:before` 跟随鼠标的反光和 `:after` 上沿高光）、`.lift`、`.nav`、`.blob`、`.sync`、`.eyebrow`、`.reveal`、`.scrim`、`.modal`、`.chip`、`.li`（序号、文字、数值三列）、按钮 `.btn`（玻璃胶囊）、输入框 `.field`（玻璃内凹）、`.check`（自定义勾选框，勾上时是青绿色）搬过来；加上 `<1100px` 的一栏断点；加上 reduced-motion 规则。地图页用 `body.map`：隐藏背景光团，iframe 铺满，导航保留在顶部，同时整体缩成一个浮动的玻璃胶囊。
- [ ] **Step 3: `ui.js`**：按上面的 Interfaces 实现；玻璃反光用事件委托，在 `document` 上监听 `pointermove`，找最近的 `.glass` 设置 `--mx`、`--my`。
- [ ] **Step 4: `app.js` 和 `pages/map.js`**：路由按 Interfaces 写；地图页放全屏 iframe `/map/`。
- [ ] **Step 5: 验证**：`uv run python -m workbench` 起服务，用 preview 打开 `http://127.0.0.1:8790/`，依次点五个导航项：
  - 控制台没有报错；
  - 液态滑块会跟着移动；
  - 地图页 iframe 铺满，并且能切回别的页；
  - 把窗口缩到 1000px 宽，没有横向滚动；
  - 在 DevTools 里屏蔽 `fonts.googleapis.com` 后刷新，布局不重叠。
  
  再跑一遍 `uv run pytest -q`，`test_api_smoke` 检查的是 `/` 里含 `app.js`，仍然要通过。
- [ ] **Step 6: 提交**：`git add web .gitignore && git commit -m "feat: 液态玻璃外壳、设计令牌、共用件和路由"`

---

### Task 3: 周日历组件和日历页

**Files:**
- Create: `web/calendar.js`
- Modify: `web/pages/calendar.js`

**Interfaces:**
- Consumes: `ui.js` 的 `el`、`tidy`、`minutes`、`KIND`、`openModal`、`liquid`；`/api/week`（Task 1）
- Produces: `weekCalendar(week, { now: Date, height: number, mode: 'week' | 'day', dayIndex: number = 0 }) -> HTMLElement`；`lanes(rows) -> Array<{row, lane, lanes}>`（重叠的行分到不同的道，`lanes` 是这一组重叠行一共几道）。

- [ ] **Step 1: `lanes(rows)`**：按开始时间排序，贪心分道；一组互相重叠的行共用同一个 `lanes` 值。块的宽度是列宽的 `1/lanes`，`left` 按道号偏移。
- [ ] **Step 2: `weekCalendar`**：照小样画：表头写星期和日期，今天那列有青绿描边和小圆点；左边是 8、12、16、20 的斜体刻度；纵轴从 06:00 到 23:00。
  - 周视图不画 `life` 行；日视图画 `life` 行，用淡色细条。
  - 块用 `tidy()` 后的标题，高度够 55 分钟才写字。
  - 今天的列里，已经过去的块透明度降到 .42，并画出现在线。
  - 某天 `rows` 为空时，那一列中间写「还没排」。
  - 点块调用 `openModal`，弹层内容依次是：种类 chip、`tidy` 后的标题、时间段、「周X · M月D日」；如果原文和 `tidy` 后不同，再加一段全文；最后是当天的 `head`。
- [ ] **Step 3: 日历页**：标题区写「Week 本周日程」和「22 – 28 十一月」这样的范围，加一个「日 / 周」液态切换。周视图用整页的高度。日视图上面有 7 个日期胶囊可以点着切换天，下面画单列的 `weekCalendar(mode:'day')`，块里写全标题和时间。
- [ ] **Step 4: 验证**：
  - 打开 `#/calendar`，和 `C3.png` 的日历区对照截图；
  - 切到日视图，再点没数据的那天，能看到「还没排」；
  - 找一天有时间重叠的行，确认两块左右并排；
  - 点一个块，弹层显示正确，按 Esc 能关掉；
  - 控制台没有报错。
- [ ] **Step 5: 提交**：`git add web && git commit -m "feat: 周日历组件和日历页（重叠分道、弹层详情）"`

---

### Task 4: 今天页

**Files:**
- Modify: `web/pages/today.js`

**Interfaces:**
- Consumes: `/api/today`、`/api/week`、`/api/review`、`/api/gym/next`、`mapProgress()`、`weekCalendar`、`ring`、`countUp`、`every`

- [ ] **Step 1: 左栏**，照小样写：
  - 英文斜体日期，例如 `Sunday, 22 November`，用 `toLocaleDateString('en-GB', …)`。
  - 大标题：还有没到结束时间的非 `life` 行时，写「接下来，<br>{tidy 后的标题}」；都过去了就写「今天，<br>收工了。」。标点用淡色。
  - 说明句：分两种情况。
    - 还有没做的：「还剩 **N 件**，下一件 HH:MM」。
    - 都做完了：「**N 件事**都做完了。」，后面接明天的安排：明天第一节课是「明天 HH:MM 有课。」；明天没课就写「明天第一件：HH:MM {tidy 标题}。」；明天没排就不写。
  - 「Now 现在」玻璃卡：
    - 当前这一行的 `tidy` 标题、发光的进度条、开始–结束时间、「还剩 N 分钟」。
    - 正在睡觉的那一段，或者没有当前行，就写「现在没有安排」，不画进度条。
  - 「Up next 接下来」：今天剩下的非 `life` 行，加上明天的前几行（明天的行下面加一行小字「明天」），一共最多 3 行，单行省略号。
- [ ] **Step 2: 右栏**：用 `weekCalendar(week, {mode:'week'})` 画本周日历，右上角放「日 / 周」切换，切到日就换成今天的单列。
- [ ] **Step 3: 下排三张玻璃卡**：
  - 复习：圆环、`done / total 章`、「N 门课 · 最近考试还有 X 天」，没有考试日期就写「考试日期待填」。
  - 健身：圆环（本周完成次数）、计划名（用 `SPLIT` 翻译）、「N 组超级组 · 本周 a/b 次」；这周没排健身就写「这周没排健身」。
  - 地图：圆环、`done / 156 天`、「第 W 周 · M·D 开始」；没有进度就写「还没开始」。
  - 三张卡点了分别跳到 `#/review`、`#/gym`、`#/map`。
  - 每张卡单独读取，一张读失败只显示 `failNote`，不影响另外两张。
- [ ] **Step 4: 刷新**：用 `every(fn, 60000)` 每分钟重算一次「现在」卡、标题和现在线，不整页重画，以免重复播放入场动画。
- [ ] **Step 5: 验证**：
  - 1280×800 下和 `C3.png` 并排对照截图；
  - 1000px 宽时一栏往下排，没有横向滚动；
  - 圆环会画出来，数字会往上数；
  - 页面上找不到 `full_A`、`[[`、「已过去」（用 `document.body.innerText` 检查）；
  - 控制台没有报错。
- [ ] **Step 6: 提交**：`git add web && git commit -m "feat: 今天页（现在卡、接下来、本周日历、三张进度卡）"`

---

### Task 5: 复习页

**Files:**
- Modify: `web/pages/review.js`

**Interfaces:**
- Consumes: `/api/review`、`POST /api/review/toggle`（409 和 400 的语义不变）、`ring`、`shown`、`failNote`

- [ ] **Step 1: 每门课一张玻璃卡**，按「有考试日期的在前、日期近的在前」排序。卡片内容：
  - 卡头：圆环、课名（宋体）、`done / total`。
  - 右上角：考试倒计时，「还有 N 天」，天数用 Fraunces 大号字。
    - 7 天以内用琥珀色；
    - 没有日期写「考试日期待填」；
    - 已经过了写「已考完」，不写负数天。
  - 有 `exam_note` 就显示。
  - 「下一章」：有 `link_url` 时可以点，在 Obsidian 里打开。
  - 章节清单：每行是自定义勾选框 `.check` 加 `shown(text)`，已完成的划掉并调淡。
  - 卡片两栏排；章节超过 8 条时折叠，加一个「展开全部 N 章」。
- [ ] **Step 2: 打勾**：先乐观更新勾选框和圆环，再 POST。返回 409 时用玻璃弹层提示「文件刚被改过，已按最新内容刷新」，然后重读；其他失败时在卡片里显示人话错误，再重读。保存期间禁用这个勾选框，防止连点。
- [ ] **Step 3: 验证**：
  - 打开 `#/review`，勾一项再取消，确认对应的 `复习进度.md` 只变了那一个字节（`git diff --no-index` 或用哈希比对）；
  - 手动改一下文件再勾，能看到 409 的提示；
  - 控制台没有报错。
- [ ] **Step 4: 提交**：`git add web && git commit -m "feat: 复习页玻璃卡（倒计时、折叠章节、乐观勾选）"`

---

### Task 6: 健身页

**Files:**
- Modify: `web/pages/gym.js`

**Interfaces:**
- Consumes: `/api/gym/next`、`/api/gym/volume`、`POST /api/gym/log|unavailable|resume`（校验规则不变）、`SPLIT`、`openModal`

- [ ] **Step 1: 头部**：
  - 「Training 健身」标签；
  - 计划名用宋体大字，例如「全身 A」，减量周后面加一个「减量周」chip；
  - 「本周第 k / n 次」；
  - 热身说明放在一张可以折叠的小玻璃卡里；
  - 有 `stopped_muscles` 时，每个肌群显示一行「先不练：{中文名}（连续两次痛）」，后面跟「已好了，恢复」按钮。
- [ ] **Step 2: 超级组列表**：每组一张玻璃卡，左边是序号 i、ii、iii（斜体），里面分 A、B 两行。每行显示：
  - 中文名，下面一行小字是法语名；
  - 组数 × 次数范围，以及「留 N 次」；
  - 建议重量：有数字时用 Fraunces 大号字加 `kg`，没有时写「找重量」；
  - `reason`，用淡色小字；
  - 「店里没有」小按钮，点了弹出确认弹层后再 POST。
- [ ] **Step 3: 记录**：
  - 「开始记录」打开全屏的玻璃弹层。表单内容：每个动作一段，每组一行，有重量和次数两个输入框（`.field`，次数的占位文字是 `8–12`）和一个「疼」勾选框。重量预填建议值，次数不预填。
  - 保存前的校验和现在一样：重量空了提示「有的组还没填重量（自重动作填 0）」，次数空了提示「有的组还没填次数」。保存期间按钮禁用；成功后关掉弹层，重读页面。
- [ ] **Step 4: 训练量**：「最近 4 周每肌群组数」改成横向条形图。每条的长度按 20 组封顶；条的颜色分三档：10 组以下用 `--ink3`，10–20 组用 `--teal`，超过 20 组用 `--k-proj`。肌群中文名沿用现在的 `MUSCLE_ZH`。最下面保留那句免责声明。
- [ ] **Step 5: 验证**：
  - 打开 `#/gym`，和 C3 的风格对照截图；
  - 打开记录弹层，把一组的次数留空，点保存，能看到提示；
  - **不要真的保存**，免得往真实数据库写假数据；
  - 控制台没有报错。
- [ ] **Step 6: 提交**：`git add web && git commit -m "feat: 健身页（超级组卡、记录弹层、训练量条形图）"`

---

## 全部任务之后

1. 整体评审之前，先用 `document.getAnimations().forEach(a => a.finish())` 让动画播完，再截图。在隐藏的面板或无头浏览器里，动画会被暂停。
2. 按用户定的流程请 Fable（model fable，effort high）从两个角度评审：
   - 商业级 UI：对标 App Store 顶尖那一档，打 1–10 分；
   - 用户体验：把典型用户的几个关键时刻走一遍。
   
   最多 2 轮，第 2 轮以后不管分数多少都停，剩下的问题如实列给用户。
