# 主页改版「时间河流」Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 照参考图把主页 `#/` 改成「目标脉冲带 + 『现在』大卡（焦点 + 时间河流 + 进度/接下来）+ 浮动快捷栏」，原来的小格挪进抽屉，功能一个不丢。

**Architecture:**
- 只动前端：
  - `web/pages/today.js` 重排，数据读取、`kit`、`live`、`tick` 的写法保留。
  - `web/home.css` 重写主页部分。
  - 法语和英语文字分别进 `web/i18n.js`、`web/i18n-en.js`。
- 顺带改两处：`web/golinks.js` 认项目课号；`web/pages/gym.js` 支持 `#/gym?pesee`。

**Tech Stack:** 原生 JS ES modules + SVG + CSS；pytest（含 node 跑的 golinks 测试）；Node 一屏检查脚本。

**Spec:** `docs/superpowers/specs/2026-11-30-glass-home.md`。参考图和稿子在 `docs/superpowers/specs/assets/2026-11-30-glass-home/`（`d.png`、`d2.png`、`d1280.png`、`m.png`、`m667.png`、`dd.png`、`home.html`）。

## Global Constraints
- **沿用阶段 0 的底子**：
  - token、`.solid`、`.tap`、`.glass`、外壳和抽屉（`openModal` 电脑上是右侧抽屉）都已经在 `web/style.css` / `web/ui.js` 里，不新造。
  - 唯一高亮色 `--acc #FF4D2D`。种类色用现有的 `--k-*`。
  - 卡片不用玻璃，只有快捷栏是玻璃。
- **字体**：大数字 Inter 200，标题 800；body 已经开了 tabular-nums。
- **动效**：
  - 只动 transform / opacity，河流块的 left / width 过渡例外（0.7s，`var(--ease)`）。
  - `prefers-reduced-motion` 时全关。
  - 入场只放一次（`body.settled`）。
- **一屏**：
  - 电脑 1440×900、1912×914、1280×800、900×800 不整页滚。
  - 手机 390×844、390×750、390×700、375×667 不整页滚。
  - `node tools/check_one_screen.mjs`（默认查 8790）全 ✓。
- **文字**：
  - 源码写中文，法语进 `web/i18n.js` EXACT，英语进 `web/i18n-en.js`。
  - 会变的数字用模板，`tests/test_i18n.py` 要过。
  - 拼进 innerHTML 的只放算出来的数字，日程原文一律用 `el()` / `textContent`。
- **不编数据**：
  - 没有的写「—」或照实说一句。
  - 「今天过了几成」从第一件开始到最后一件结束算。
- **做 UI 的子任务**：先加载 impeccable 技能，读完 `reference/craft-floor.md` 再动手（用户 11-30 要求）。
- **服务器**：
  - 8790 是真实工作台，只发 GET。
  - 8791 是 devdb 实例，只在上面试打开抽屉、切焦点、看列表。8791 的日程路径指向真实的 `日程.json`，所以**不打勾、不点「复习了」、不提交日程**。
- **提交**：
  - 只用明确路径 `git add`，不 add `docs/handoff/`。
  - 提交信息末尾加 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
  - 不推送。
- **跑测试**：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（现在是 557 个通过）。

## Review Focus
- **今天还没排**（`today.rows` 为空，或 `today` 是 null）：焦点区照实写 `NOT_SCHEDULED` 或 `today.error`，不画河流也不报错；脉冲带和快捷栏照常显示。
- **深夜**：最后一件已经过去时，焦点落在最后一件，河流不越界，「接下来」写空状态，而不是空白。
- **手动点了别的块以后**：每秒的 `tick` 不能把焦点抢回去，要等「现在」那件换了才回到默认；打勾后 `refresh` 重画也不丢手动焦点。
- **弹层开着时数据实时刷新**（`live`）：不能冲掉抽屉里的内容，尤其是法语卡组翻到第几张、列表滚到哪里。
- **法语界面**：新加的每条中文（胶囊名、按钮、接下来、快捷栏）都有法语；`?pesee` 打开的称重弹层照旧。

---

### Task 1: 项目课号入口 + `#/gym?pesee`

**Files:**
- Modify: `web/golinks.js`
- Modify: `web/pages/gym.js`（`render` 里数据读完以后的地方）
- Test: `tests/test_golinks.py`

**Interfaces:**
- Produces:
  - `goLinks(["16:30","18:30","学习路线：…（pj01-1）…","must"])` 返回 `[{href:"#/project?id=pj01-1", text:"去做这个项目 →"}]`。
  - `#/gym?pesee` 打开健身页后，自动开称重弹层。

- [ ] **Step 1: 写失败的测试** `test_route_project_id`。
  - 行：`["16:30","18:30","学习路线：照工作台的 AI 老师，自己写一次调 Claude（pj01-1）（2 小时）","must"]`。
  - 断言 `hrefs(row) == ["#/project?id=pj01-1"]`。
  - 再加一条断言：`（py12）` 仍然去 `#/code?id=py12`。
- [ ] **Step 2: 跑测试看它失败**。命令：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_golinks.py`。
- [ ] **Step 3: 改 golinks.js**。在学习路线分支里先认 `\b(pj\d+-\d+)\b`。
- [ ] **Step 4: 改 gym.js**。
  - `location.hash` 里有 `pesee`、并且 `/api/body` 有目标时，读完数据调 `weighModal(b)`。
  - 然后用 `history.replaceState(null, '', '#/gym')` 把参数去掉。
  - 没设目标时只去掉参数，不开弹层。
- [ ] **Step 5: 跑全部测试**，全过。
- [ ] **Step 6: 在 8791 上看一眼**：打开 `#/gym?pesee`，弹层出来，hash 变回 `#/gym`。**不要提交称重。**
- [ ] **Step 7: 提交**：`git add web/golinks.js web/pages/gym.js tests/test_golinks.py`，提交信息「主页改版准备：项目课号入口、#/gym?pesee 直接开称重」。

### Task 2: 「现在」大卡、快捷栏、手机排法

**Files:**
- Modify: `web/pages/today.js`
- Modify: `web/home.css`（主页部分整段换掉，不再用的选择器删掉）
- Modify: `web/i18n.js`、`web/i18n-en.js`

**Interfaces:**
- Consumes: Task 1 的 `#/gym?pesee`；现有的 `kit`、`detail`、`doneKey`、`goLinks`、`openModal`、`fbRow`、`openList`、`waterB` 逻辑。
- Produces（给 Task 3 用）：
  - `today.js` 里有一个空的 `<section class="pulse">` 占位，放在「现在」卡前面，Task 3 往里填胶囊。
  - 原来的 `drawAI`、`drawCourses`、`drawFrench`、`drawBody` 和它们读数据的代码先留着，但对应的格子不再放进页面。Task 3 把它们改成往抽屉里画。
  - `openFrench()` 保留，法语那一行的「开始复习」按钮调它。Task 3 会把它换成「统计 + 卡组」的抽屉，函数名不变。

- [ ] **Step 1: 加载 impeccable 技能，读 craft-floor**。对着 `d.png`、`d2.png`、`m.png`、`m667.png` 和 `home.html` 看清楚尺寸。
- [ ] **Step 2: 写焦点区、河流、右列**。照 spec「『现在』大卡」：
  - 鱼眼公式、块的三种样子、小标签和时间轴的防重叠间距都照 spec 写。
  - 焦点按钮的规则照 spec（`goLinks` 第一个入口 / 法语 / 其他 / 生活类 / 已打勾）。
  - 手动焦点的规则照 spec「点任意一块」那条。
  - 去掉旧的日弧、指针、列表、手机条、顶栏钟。
- [ ] **Step 3: 写快捷栏**：喝水、称重（`#/gym?pesee`）、新闻、GitHub。手机上是横滑的一排。
- [ ] **Step 4: 写 `tick`**：
  - 每秒更新还剩几分钟、焦点百分比、进度条、现在竖线和小牌、手机标题里的时间。
  - 「现在」那件换了才整块重画。
  - 过了零点就 `refresh`。
- [ ] **Step 5: 写手机排法**：照 spec「手机」，包括 ≤760 和 ≤700 的收法。
- [ ] **Step 6: 文字**：新加的中文都进 i18n.js 和 i18n-en.js，用模板。跑 `tests/test_i18n.py`。
- [ ] **Step 7: 验**：
  - 跑 pytest 全部。
  - 跑 `node tools/check_one_screen.mjs --only today`（参数名看脚本）。
  - 截图主页电脑 1440×900、1280×800、手机 390×844、375×667，和参考图对。
  - 8791 上点几块切换焦点、开「详情」看一眼（不打勾）。
  - 控制台不能有报错。
- [ ] **Step 8: 提交**：只 add 上面四个文件，提交信息「主页改版：『现在』大卡（焦点 + 时间河流 + 进度）、快捷栏、手机一屏」。

### Task 3: 目标脉冲带、四个入口的抽屉、设计文档

**Files:**
- Modify: `web/pages/today.js`
- Modify: `web/home.css`
- Modify: `web/i18n.js`、`web/i18n-en.js`
- Modify: `DESIGN.md`（主页那一段改成新排法，顶部变更记录加一行）

**Interfaces:**
- Consumes: Task 2 的 `.pulse` 占位，以及留着的 `drawAI` / `drawCourses` / `drawFrench` / `openFrench`。

- [ ] **Step 1: 加载 impeccable 技能，读 craft-floor**。对着 `d.png` 的脉冲带和 `dd.png` 的抽屉看。
- [ ] **Step 2: 写四个胶囊**。数字、环、灰字、颜色、读不到时的写法，都照 spec「目标脉冲带」。
  - 这些胶囊挂在 `live` 上：`map` 刷新 AI，`log` 和 `gym` 刷新体重，`review` 刷新复习，法语跟着页面读数据。
  - 刷新时只换数字，不重建整个按钮，免得焦点跳走。
- [ ] **Step 3: 写抽屉**。
  - AI：现在 `drawAI` 的全部内容，画进一个节点再 `openModal`。
  - 复习：`drawCourses` 的方块行和底下那句话，最后加「去课程页 →」。
  - 法语：统计放上面（`drawFrench` 的内容），下面接卡组；翻页、左右滑、「复习了」不变。
  - 体重：点了去 `#/gym`。
  - 抽屉开着时 `live` 刷新，要用 `afterModal` 等弹层关了再重画，不冲掉抽屉内容。
- [ ] **Step 4: 删掉不再用的东西**：小格的 `tile()` 和健身格（雷达、8 周柱子）。健身格的内容健身页上都有。删前 grep 一遍，确认没有别的地方在用。
- [ ] **Step 5: 文字**进 i18n.js 和 i18n-en.js，跑 `tests/test_i18n.py`。
- [ ] **Step 6: 改 DESIGN.md 的主页段**：写清两种尺寸下怎么一屏放下（脉冲带一行 / 横滑；「接下来」在 ≤760 和 ≤700 的收法），顶部变更记录加一行。
- [ ] **Step 7: 验**：
  - 跑 pytest 全部。
  - 跑 `node tools/check_one_screen.mjs`，所有页面、所有尺寸都要 ✓。
  - 跑 `powershell -File tools/review.ps1 -Url http://127.0.0.1:8791`。
  - 截图：四个抽屉在电脑上和手机上各打开一次，再在法语界面下截一次。
- [ ] **Step 8: 提交**：只 add 上面五个文件，提交信息「主页改版：目标脉冲带、AI / 复习 / 法语抽屉，设计文档更新」。
