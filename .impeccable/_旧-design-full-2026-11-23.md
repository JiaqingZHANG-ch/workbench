---
name: 个人工作台
description: 一张整洁的学习书桌：每条线一张白卡、一种颜色，打开就看全今天
colors:
  canvas: "#F2F2F5"
  surface: "#FFFFFF"
  well: "#F5F5F8"
  ink: "#16181D"
  ink-2: "#4B5260"
  ink-3: "#5F6673"
  line: "#DCDDE3"
  line-soft: "#ECECF0"
  module-today: "#16181D"
  module-plan: "#2F6BEA"
  module-week: "#5B5BD6"
  module-course: "#0F9D8A"
  module-gym: "#F2542D"
  module-ai: "#8B5CF6"
  module-news: "#E5484D"
  module-github: "#24292F"
  module-log: "#30A46C"
  kind-class: "#2F6BEA"
  kind-must: "#8B5CF6"
  kind-proj: "#F29A2E"
  kind-flex: "#E5487A"
  kind-life: "#B4BAC4"
  success: "#137347"
  warn: "#9A5000"
  error: "#C51D2B"
  clock-night: "#1B2340"
typography:
  page-title:
    fontFamily: "Inter, Noto Sans SC, Microsoft YaHei, sans-serif"
    fontSize: "30px"
    fontWeight: 900
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  big-number:
    fontFamily: "Inter, Noto Sans SC, sans-serif"
    fontSize: "40px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
  card-label:
    fontFamily: "Inter, Noto Sans SC, Microsoft YaHei, sans-serif"
    fontSize: "14px"
    fontWeight: 700
    lineHeight: 1.3
  body:
    fontFamily: "Inter, Noto Sans SC, Microsoft YaHei, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
  caption:
    fontFamily: "Inter, Noto Sans SC, Microsoft YaHei, sans-serif"
    fontSize: "12.5px"
    fontWeight: 500
    lineHeight: 1.5
rounded:
  tile: "9px"
  field: "12px"
  well: "16px"
  card: "20px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  lg: "22px"
  xl: "32px"
components:
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "16px 18px 18px"
  icon-tile:
    backgroundColor: "{colors.module-plan}"
    textColor: "{colors.surface}"
    rounded: "{rounded.tile}"
    size: "30px"
  button:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    height: "40px"
    padding: "0 18px"
  button-primary:
    backgroundColor: "{colors.module-plan}"
    textColor: "{colors.surface}"
    rounded: "{rounded.pill}"
    height: "48px"
  field:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.field}"
    padding: "8px 12px"
  nav-item-active:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "13px"
    padding: "8px 10px"
---

# Design System: 个人工作台

## Overview

**Creative North Star: "整洁的学习书桌"**

工作台是一张收拾好的书桌：浅灰的桌面上摆着几张白卡，每张卡只管一条线——今天的计划、本周、课程、健身、AI 学习、每周 AI 动态、今天做了什么。东西分格摆好，安静、耐看，伸手就能拿到。每条线有自己固定的一种颜色和一个线条图标，从侧栏到卡头到按钮都用同一种颜色，扫一眼就知道看的是哪条线。

信息不靠大段文字讲：进度用环，分布用分段条，每天的量用小柱子，时间用时间线，现在几点用会走的小表盘。但一张卡里只放一件事，图形都从真实数据算出来，没有数据就照实写一句。

整体轻快：大圆角白卡、柔和的浅阴影、悬停时微微抬起。唯一的深色块是主页的时钟卡（夜蓝渐变），健身页的标题块用健身橙铺底；别处都是白卡。明确不要的：深色液态玻璃、`backdrop-filter` 模糊、会动的背景光斑（2026-11-23 用户因为卡顿否掉）。

**Key Characteristics:**
- 浅灰桌面（canvas）+ 白卡（surface），卡片之间 16px 间距
- 每条线一种固定颜色和图标：侧栏图标块、页面标题图标、卡头文字同色
- 数字大而粗（Inter 800，等宽数字），单位小而灰
- 进度环、分段条、小柱子、时间线这几种小图反复使用
- 只有时钟卡和健身标题块是深色/彩色铺底

## Colors

一块中性的浅灰桌面，上面用九种「板块色」区分功能，再用五种「日程种类色」区分一天里的事情。

### Primary
- **板块色**：主页墨黑 module-today、今天的计划蓝 module-plan、本周靛紫 module-week、课程青绿 module-course、健身橙 module-gym、AI 学习紫 module-ai、本周大事红 module-news、GitHub 炭黑 module-github、今天做了什么绿 module-log。用在侧栏图标块、页面标题图标、卡头的图标和名字、这条线里的按钮和进度环。进入某个板块的页面时，`--primary` 换成这个板块色（`body[data-m]`）。

### Secondary
- **日程种类色**：课 kind-class、习惯 kind-must、项目 kind-proj、可选 kind-flex、生活 kind-life。用在日历事件块、时间线圆图标、打勾圈、「时间花在哪」的分段条。
- **课程卡色**：课程页每门课按顺序轮一种颜色（青绿、蓝、紫、橙、粉、天蓝、绿、品红、橙红、靛、琥珀、灰），只用在那张卡的图标块、小环和按钮上。

### Tertiary
- **夜蓝**（clock-night 起的渐变 `#1B2340 → #2F3E7A → #3D56B8`）：只给主页时钟卡。
- **健身橙渐变**（`#C2391A → #DC4A20 → #EE6A2C`）：只给健身页标题块，白字在上面要够清楚。

### Neutral
- **桌面灰** canvas：页面底色。
- **纸白** surface：所有卡片。
- **浅格** well：卡里的进度环底板、小格子、灰色说明框。
- **墨色** ink / ink-2 / ink-3：正文、次要文字、说明文字。ink-3 在 well 上也要过 4.5:1。
- **细线** line / line-soft：输入框边、分隔线、空柱子。

### Named Rules
**一线一色规则。** 一条功能线只用自己的板块色；不同板块的颜色不混在一张卡里（日程种类色除外，它属于日程本身）。

**浅底彩字规则。** 彩色文字放在白底或 color-mix 10–14% 的浅色底上；彩色底上只放白字。

## Typography

**Display Font:** Inter（数字和拉丁字母）
**Body Font:** Noto Sans SC（中文），后备 PingFang SC、Microsoft YaHei

**Character:** Inter 的粗数字负责「一眼看到多少」，思源黑体负责安静地讲清楚是什么。

### Hierarchy
- **Page title**（900，30px，1.15）：页面标题，前面带板块图标块。
- **Big number**（800，40px，等宽数字）：卡里的主数字，后面跟 15px 灰色单位。时钟数字更大（56–64px）。
- **Card label**（700，14px）：卡头的板块名，用板块色。
- **Body**（400，14px，1.6）：列表标题 600。
- **Caption**（500，12–12.5px）：时间、来源、说明，用 ink-3。

### Named Rules
**大数小单位规则。** 数字和单位分开排：数字粗大，单位细小且灰，「10 门课」「75.2 小时排了事」。

## Layout

- 桌面：左侧固定侧栏 232px，主区最大约 1240px，内容区用 12 列网格（主页：时钟 4 + 计划 8，下排 4 + 4 + 4）。
- 概览行：本周计划 3 : 5 : 4；课程总览 4 等分；课程卡 3 列。
- 1180px 以下：大卡占满一行，课程卡 2 列；820px 以下侧栏变成底部标签栏，主区左右 16px；720px 以下全部单列。
- 间距节奏：卡与卡 16px，卡内 16–18px，卡头到内容 12–14px，列表行 10px。

## Elevation & Depth

几乎是平的：白卡浮在浅灰桌面上，只靠一层很淡的阴影分开。悬停时卡片上移 2px，阴影加深一点。弹窗用更深的大阴影。不用模糊和彩色光晕。

### Shadow Vocabulary
- **卡片静止**（`0 1px 2px rgba(22,24,29,.04), 0 8px 24px -14px rgba(22,24,29,.18)`）：所有白卡、侧栏选中项。
- **卡片悬停**（`0 1px 2px rgba(22,24,29,.05), 0 16px 32px -16px rgba(22,24,29,.28)`）：可点的卡。
- **主按钮**（`0 8px 18px -10px rgba(22,24,29,.45)`）：开始训练这类大按钮，中性色，不带板块色光晕。

### Named Rules
**无模糊规则。** 不用 `backdrop-filter`、不放会动的背景；深度只靠阴影和色块。

## Shapes

圆润：卡片 20px，卡里的底板 16px，图标块 9–12px，进度环和时间线图标是正圆，按钮和标签是胶囊（999px）。小图表的柱子和条也带 3–8px 圆角。

## Components

### Buttons
- **Shape:** 胶囊（999px），普通 40px 高，主按钮 48px 高。
- **Primary:** 板块色由浅到深的竖向渐变，白字 700。
- **Hover / Focus:** 普通按钮悬停边框和文字变板块色；按下缩到 0.97；键盘焦点是白圈 + 板块色外圈。
- **Ghost:** 透明底，用于「返回」「重新整理」。

### Chips
- **Style:** 板块色 12% 浅底 + 板块色文字 + 30% 边框；「完成 / 没弄懂」小标签是 7px 圆角的实心浅底。

### Cards / Containers
- **Corner Style:** 20px
- **Background:** 纸白；特殊卡：时钟（夜蓝渐变）、健身标题块（健身橙渐变）。
- **Shadow Strategy:** 见上面「卡片静止 / 悬停」。
- **Border:** 无。
- **Internal Padding:** 16px 18px 18px。
- **卡头：** 18px 线条图标 + 板块名（板块色 700）+ 右边灰色说明和箭头。

### Inputs / Fields
- **Style:** 1px 细线边框，12px 圆角，白底，数字用等宽。
- **Focus:** 板块色外圈。

### Navigation
- **桌面侧栏：** 浅灰底，每项是 30px 板块色图标块 + 文字；选中项白底加卡片阴影、字加粗。
- **手机：** 底部浮起的圆角标签栏，图标在上文字在下。

### 进度环（signature）
112px 正圆（概览里 76–96px，课程卡里 56px），11px 粗；浅灰轨道 + 板块色弧，中间「n/总数」加小字单位。

### 时间线（signature）
36px 种类色圆图标排成一列，中间一条 2px 竖线；正在进行的一行有浅色底和底部进度条，右边倒计时；做完的是实心勾圈，过去的变淡。

### 小柱子 / 分段条（signature）
每天几件、每天几小时用一排圆角小柱子，今天那根是实色、星期字反白；时间分配用一条 12px 分段条加色块图例。

## Do's and Don'ts

### Do:
- **Do** 每个新页面先定它属于哪条线，用那条线的板块色和图标（侧栏、标题、卡头、按钮一致）。
- **Do** 用进度环、分段条、小柱子、时间线把数字画出来，每张卡只放一件事。
- **Do** 数字用 Inter 800 等宽，单位跟在后面、小一号、灰色。
- **Do** 没有数据时照实写一句（「还没有复习清单」「考试日期还没填」），不画假图。
- **Do** 加新功能时往已有页面上加，保留用户依赖的结构（AI 学习的训练地图是主页）。

### Don't:
- **Don't** 用 `backdrop-filter` 模糊、深色液态玻璃、会动的背景光斑。
- **Don't** 给阴影加彩色光晕。
- **Don't** 在一张卡里混用别的板块的颜色。
- **Don't** 编造热度、进度、评价这类没有来源的数字。
- **Don't** 用一边粗色条的圆角卡来强调（日历事件块是日历惯例，例外）。
