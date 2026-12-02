# 画廊液态玻璃 · 阶段 0 + 健身页 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 先给全站换上「画廊液态玻璃」的底子和外壳（色板、窄轨、玻璃导航、抽屉），再照参考图重做健身页。

**Architecture:**
- 后端只做一处小改：`/api/gym/next` 的 `week` 多返回 `days`。
- 前端：
  - 改 `web/style.css` 的 token 和外壳。
  - 改 `index.html` 的外壳结构。
  - `ui.js` 的弹层在电脑上改成右侧抽屉。
  - 健身页 `web/pages/gym.js` 重排成四张卡，样式放进新的 `web/gym.css`。
  - 人形图单开一个 `web/figure.js`。

**Tech Stack:** FastAPI + pytest，原生 JS ES modules + SVG + CSS，Node 一屏检查脚本。

**Spec:** `docs/superpowers/specs/2026-11-30-glass-redesign.md`。参考图和稿子在 `docs/superpowers/specs/assets/2026-11-30-glass/`（`d.png`、`m.png`、`dd.png`、`ms.png`、`sport.html`、`body.js`）。

## Global Constraints
- **色板和效果**：
  - 底 `#FAFAFB`，卡片 `#FFFFFF`，描边 `rgba(10,10,10,.06)`。
  - 墨色 `#0A0A0A / #4E4F55 / #73747B`。
  - 唯一高亮色 `#FF4D2D`。四个环：训练 `#FF4D2D`、活动 `#F2A516`、睡眠 `#4C7CF5`、喝水 `#22AFD6`。
  - 玻璃只给浮层：`backdrop-filter: blur(20px) saturate(1.6)`。卡片不用玻璃。
  - 手机底部弹层背景约 `rgba(255,255,255,.94)`。
  - 环境光层是静止的，不做动画。
- **字体**：Inter 可变字重 `wght@200..900`；`body { font-variant-numeric: tabular-nums }`。
- **动效**：
  - 只动 transform / opacity / stroke-dashoffset，加上悬停时的 conic 角度。
  - 缓动 `cubic-bezier(.22,1,.36,1)`。
  - `prefers-reduced-motion` 时全关。
  - 入场只放一次（`body.settled`）。
- **一屏**：
  - 电脑 1440×900、1912×914、1280×800 不整页滚。
  - 手机 390×844、390×750、390×700、375×667 不整页滚。
  - `node tools/check_one_screen.mjs` 全 ✓。
- **文字**：源码写中文，法语进 `web/i18n.js` EXACT，英语进 `web/i18n-en.js`；会变的数字用模板；`tests/test_i18n.py` 要过。
- **不编数据**：百分比只取有数据的环，每个环封顶 1 后取平均；体重不做平滑插值。
- **服务器**：
  - 8790 是真实工作台，只发 GET。
  - 点按钮试功能只在 8791（devdb）上做。8791 的日程路径指向真实的 `日程.json`，**不提交日程编辑、不打复习勾、不点法语「复习了」**。
- **提交**：
  - 只用明确路径 `git add`，不 add `docs/handoff/`。
  - 提交信息末尾加 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
  - 不推送。
- **跑测试**：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`。

## Review Focus
- **睡眠没数据（`rings.sleep.state == "nodata"`）**：睡眠环画成空虚线，图例写「没有数据」，百分比只算另外三个，标签写「3 个环的平均」。
- **没设体重目标（`/api/body` 的 `goal` 为 null）**：体重卡出现现在的 `noGoal()` 引导，不报错，也不画空图。
- **本周已练完，或这周没排（`d.day` 为 null）**：黑卡显示「本周练完了」或「这周没有排健身」，J 圆点仍然能选一天加练。
- **抽屉开着时按 Esc、点遮罩、在手机上往下拖，以及弹层里有没存的表单（`holdModal`）**：行为和改版前一样。
- **法语界面**：新加的每条中文（卡片标题、提示、按钮）都有法语，健身页上不能夹着中文。

---

### Task 1: `/api/gym/next` 的 `week.days`

**Files:**
- Modify: `src/workbench/gym/plan.py`（`next_session`，`base["week"]`）
- Test: `tests/test_gym_plan.py`

**Interfaces:**
- Produces: `week.days: list[{"day": "YYYY-MM-DD", "kind": "d1".."d5" | None, "state": "done" | "planned" | "rest"}]`，长度 7，周一到周日。`week.n`、`week.done` 不变。

- [ ] **Step 1: 写失败的测试**，照这个文件里已有的造库办法。
  - 本周周二练了 d3，今天是周四，日程排了周四和周六。
  - 期望：
    - `len(days) == 7`
    - `days[1] == {"day": <周二>, "kind": "d3", "state": "done"}`
    - 周四和周六的 `state == "planned"`
    - 其余是 `"rest"` 且 `kind is None`
    - `week["done"] == 1`
  - 再加一条：今天已经练过，今天就算 `done`，不算 `planned`。
- [ ] **Step 2: 跑测试，确认失败**：`... -m pytest tests/test_gym_plan.py -q -p no:cacheprovider`，应该因为没有 `days` 这个 key 报 KeyError。
- [ ] **Step 3: 实现**。
  - 用已经有的 `done`（`(date, kind, deload)`）和 `future`（`gym_days` 里还没练的那几天）拼出 7 天。
  - `planned` 那几天的 `kind`：第一天取这次算出的 `kind`，往后照 split 顺序轮；算不出来就填 None。
  - 早返回（`not future`）的分支也要带上 `days`。
- [ ] **Step 4: 跑全部测试**，要全过。
- [ ] **Step 5: 提交** `src/workbench/gym/plan.py tests/test_gym_plan.py`。

### Task 2: 阶段 0 · token、字体、环境光、设计文档

**Files:**
- Modify: `web/style.css`（`:root` 和 `body`、`html` 背景，`.card` 和通用卡片的描边、阴影、圆角，选中色、焦点环、滚动条）
- Modify: `web/index.html`（Google Fonts 的链接）
- Modify: `DESIGN.md`（属性区的颜色和字体，正文里写外观的段落，顶部变更记录加一行）

**Interfaces:**
- Produces，给后面的任务用的 CSS 变量：
  - `--canvas`、`--card`、`--well`、`--ink`、`--ink2`、`--ink3`、`--edge`、`--line`、`--shadow`、`--radius`(24px)
  - `--acc`(#FF4D2D)，`--m-gym` 也是 #FF4D2D
  - `--r-train`、`--r-move`、`--r-sleep`、`--r-water`
  - `--glass-bg`、`--glass-edge`，加一个工具类 `.glass`（backdrop-filter 和内高光）
  - `--ease`

- [ ] **Step 1**：按 Global Constraints 改 token。
  - `--glow` 换成环境光：`body::before` 用 fixed 定位，`z-index:-1`，`pointer-events:none`，上面放两三团 radial-gradient：左上暖色 `#FFE3D8`、右下冷色 `#DDE8FF`，透明度和参考图一样淡。
  - Inter 链接换成 `wght@200..900`，`body` 加 tabular-nums。
- [ ] **Step 2**：确认其他页不坏。
  - 启动 8791（见 Global Constraints）。
  - `node tools/check_one_screen.mjs` 全 ✓。
  - 主页、本周、课程、学习各截一张电脑和一张手机，看有没有字和底色分不开、描边消失的地方，有就只修颜色。
- [ ] **Step 3**：改 DESIGN.md，然后提交上面三个文件。

### Task 3: 阶段 0 · 外壳（窄轨、顶栏、手机底栏、抽屉）

**Files:**
- Modify: `web/index.html`（外壳结构）、`web/app.js`（标题和日期、`placeInd` 照旧）、`web/ui.js`（`openModal` / `closeModal` 加抽屉 class，拖动关闭只在手机上生效）、`web/style.css`（外壳和弹层）、`web/i18n.js`、`web/i18n-en.js`
- Test: `tests/test_i18n.py`（已有，要能过）

**Interfaces:**
- Consumes：Task 2 的 token 和 `.glass`。
- Produces：
  - 外壳 DOM：`<aside class="rail glass" id="rail">`（电脑 ≥1024 才显示），`.shell` 顶栏里是 `.page-head`（当前页标题和日期）、`#side` 胶囊、右边的语言按钮。
  - `#scrim` 和 `#modal` 的 id 不变；电脑上 `#modal` 是右侧抽屉，手机上是底部弹层。

- [ ] **Step 1：窄轨**。
  - 先查清楚现在外壳和各页里有哪些「次要入口」：编码课 `#/code`、AI 对话（`chat.js` 怎么打开）、同步状态 `#sync`、语言切换在哪。窄轨只放已经有的入口，不新造页面。
  - 每个按钮 40px，有 `aria-label`，悬停出深色小提示。同步状态点放在最底下。
  - 768–1023px 时不显示窄轨，这些入口回到顶栏右边。
- [ ] **Step 2：顶栏**。左边写当前页标题和日期（标题用 `TITLES`，日期复用 `sideDate`）。中间的胶囊用玻璃底、深色滑块。右边语言按钮用玻璃。内容区左边让出 80px。
- [ ] **Step 3：手机底栏**。悬浮玻璃，左右和底边各 12px 加 `env(safe-area-inset-bottom)`，圆角 24px，高 64px。当前项图标是橙色、文字是墨色。各页的底部留白要跟着调，不能被底栏挡住。
- [ ] **Step 4：抽屉**。
  - 电脑 ≥768px：`#modal` 是右侧抽屉，`top/right/bottom: 12px`，`width: min(440px, 92vw)`，圆角 28px，`translateX(110%)` → `none` 用 550ms，左边缘一条橙色渐隐发丝光。遮罩用 `blur(6px)` 加 `rgba(250,250,251,.35)`。
  - 手机：底部弹层，带拖动条，背景 `rgba(255,255,255,.94)`。
  - 拖动关闭的代码只在手机上起作用。
  - Esc、点遮罩、`holdModal`、`tryClose`、焦点回到原处，这些行为都不变。
- [ ] **Step 5：卡片微动效**。加 `.tap`：悬停放大到 1.006，边缘一圈橙色 conic 光沿着转（`@property --a`）；减少动效时关掉。
- [ ] **Step 6：验证**。
  - pytest 全过；check_one_screen 全 ✓。
  - 在 8791 上打开健身页的称重弹窗，确认电脑上是抽屉、手机上是底部弹层、Esc 能关。
  - 截图：主页电脑 1440×900、手机 390×844，加一张抽屉打开的样子。
- [ ] **Step 7：提交**。

### Task 4: 健身页 · 骨架、「今天」卡、黑色行动卡、手机排法

**Files:**
- Create: `web/gym.css`（在 `index.html` 里引入）
- Modify: `web/pages/gym.js`（`draw`、`today`、`ringsInfo`、`train`、`weekDone`、`days`、`dayPicker`、`pick`）、`web/i18n.js`、`web/i18n-en.js`
- Modify: `tools/check_one_screen.mjs`（只在健身页的选择器变了的时候改）

**Interfaces:**
- Consumes：
  - `/api/body` 的 `rings`、`targets`
  - `/api/gym/next` 的 `kind`、`title`、`pairs`、`minutes`、`days`，以及 Task 1 的 `week.days`
  - Task 3 的 `openModal`
- Produces：
  - 页面网格 `.gy-stage`：四个格子 `.gy-today`、`.gy-launch`、`.gy-weight`、`.gy-mus`。
  - Task 5 会往 `.gy-weight` 和 `.gy-mus` 里填内容。这个任务先放现有的体重卡和肌肉卡占位，保证功能不断。

- [ ] **Step 1：功能清单**。逐个读完 `gym.js` 现有的函数，把每个用户能用到的功能列成清单，写到报告文件里。Task 5 最后要按这张清单逐条核对。
- [ ] **Step 2：网格**。
  - 电脑 `grid-template-columns: 45fr 55fr`；左列行高 `1fr auto`，右列 `1fr 1.08fr`；间距 20px；锁死 100dvh。
  - 手机：标题行（大字「健身」，副标题「日期 · 本周 x/n」，右边 44px 玻璃称重圆钮），然后「今天」卡（`flex: 1`）、两列小卡（约 132px，≤700 高时约 112px）、黑卡。
- [ ] **Step 3：「今天」卡**。
  - 同心环 SVG，viewBox `-150 -150 300 300`。半径 `136 - i*23`，环宽 15，用 linearGradient，加白色细高光，`stroke-dashoffset` 描出来。
  - 中间是细体（200）大百分比，从 0 滚上去。
  - 图例四行。底下一行是 `targets` 的胶囊，加「+ 1 L」按钮（现在的加水和撤销逻辑原样搬过来）。
  - 点卡片打开抽屉，内容是 `ringsInfo` 和 `targets.reasons`。
- [ ] **Step 4：黑色行动卡**。上面一行「下一次训练 · 日期 时间」；大字 J 号用细体、名字用粗体；前 4 个动作两列排；J1–J5 圆点接 `pick(kind)`；橙色「开始 →」去 `#/gym/train`。本周练完、没排、减量周、暂停肌肉这些状态的文字都放进这张卡。
- [ ] **Step 5：验证**。
  - 在 8791 上截图：电脑 1440×900 和 1280×800，手机 390×844 和 375×667，和 `d.png`、`m.png` 对照。
  - check_one_screen 全 ✓，pytest 全过，控制台零报错。
  - 法语界面截一张。
- [ ] **Step 6：提交**。

### Task 5: 健身页 · 体重卡、肌肉卡、人形图、抽屉内容、功能核对

**Files:**
- Create: `web/figure.js`。导出 `figure(side: 'front'|'back', perWeek: Record<string, number>, {compact?: boolean}) -> SVGElement`；路径取自 `assets/.../body.js` 的 FRONT / BACK，左半边加镜像。
- Modify: `web/pages/gym.js`（`chart`、`weights`、`goalCard`、`weigh`、`musCard`、`bars`、`noGoal`）、`web/gym.css`、`web/i18n.js`、`web/i18n-en.js`

**Interfaces:**
- Consumes：
  - `/api/body` 的 `weights`、`plan`、`goal`、`status`
  - `/api/gym/volume`（4 周合计，`÷ 4` 得每周）
  - Task 1 的 `week.days`
  - Task 4 的格子
- Produces：无。

- [ ] **Step 1：体重卡**。
  - 标题行：目标、日期、「+ 称重」（现有弹窗）。
  - 大数字：最近一次称重，没有就用计划起点并注明「计划起点」。旁边两行变化说明。
  - 超过 7 天没称，显示琥珀提示。
  - 图：真实的点、计划虚线、目标线和目标带、「今天」竖线、月份刻度，悬停出提示框。手机上只画迷你版，不放标签。
  - 没设目标时显示 `noGoal()`。
  - 点卡片打开抽屉：称重列表、计划、`goalForm`。
- [ ] **Step 2：肌肉卡**。
  - 正面和背面人形：灰色渐变皮肤，热度色从 `#FFD6C8` 经 `#FF4D2D` 到 `#BE280E`，每周 3.5 组算满；0 组用琥珀虚线。
  - 排行：前 6 名加所有 0 组的，0 组写「该补了」。
  - 本周 7 天条用 `week.days`：练过的是橙色实心写 J 号，排了没练的用浅橙描边，今天加深色描边。
  - 点一块肌肉或一行，打开抽屉：肌肉说明，以及「恢复练这块」（`/api/gym/resume`，只在 8791 上点）。
  - 手机：只放正面人形加前 3 名，不放 7 天条。
- [ ] **Step 3：功能核对**。按 Task 4 的清单逐条在 8791 上点一遍，写进报告；少了的补回来。
- [ ] **Step 4：验证**。
  - 截图：电脑 1440×900、1912×914、1280×800，手机 390×844、390×700、375×667，抽屉打开的样子，法语界面。和参考图对照。
  - check_one_screen 全 ✓，pytest 全过，`powershell -File tools/review.ps1 -Url http://127.0.0.1:8791` 没有新问题。
- [ ] **Step 5：提交**。
