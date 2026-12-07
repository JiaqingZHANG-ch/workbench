---
name: 个人工作台
description: 画廊液态玻璃：近白底上的纯白实心卡，玻璃只给浮层，一种电光橙高亮，打开就看全今天
colors:
  canvas: "#FAFAFB"
  surface: "#FFFFFF"
  well: "#F4F4F6"
  ink: "#0A0A0A"
  ink-2: "#4E4F55"
  ink-3: "#6B6C73"
  line: "rgba(10,10,10,.07)"
  edge: "rgba(10,10,10,.06)"
  line-soft: "#EEEEF0"
  accent: "#FF4D2D"
  ring-train: "#FF4D2D"
  ring-move: "#F2A516"
  ring-sleep: "#4C7CF5"
  ring-water: "#22AFD6"
  glass: "rgba(255,255,255,.62)"
  module-today: "#16181D"
  module-plan: "#2F6BEA"
  module-week: "#5B5BD6"
  module-course: "#0F9D8A"
  module-gym: "#FF4D2D"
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
    fontWeight: 800
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  big-number:
    fontFamily: "Inter, Noto Sans SC, sans-serif"
    fontSize: "40px"
    fontWeight: 200
    lineHeight: 1
    letterSpacing: "-0.04em"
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
  card: "24px"
  card-lg: "28px"
  drawer: "28px"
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
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.pill}"
    padding: "9px 18px"
---

# Design System: 个人工作台

变更记录:
- 2026-12-01 课程页：左边大卡跟着点的那门走（点右边列表或上面胶囊就换，网址 ?c= 记住；不是自动挑的那门时标签行右边有「回到现在该复习的」；章节清单、问题、学习地图收进大卡里「全部 N 章」打开的抽屉）；手机上没有左栏，点了照旧弹抽屉。右边列表每行两层：课名 + 一句状态（状态点灰 = 还没开始、青 = 进行中、绿 = 做完、空心 = 没清单，后面跟下一章，14 天内考试写在前面）。项目（课程权重表里名字带「项目」的）在 复习进度.md 属性区写 状态 / 下一步 / 学习线，大卡里画状态、学习线一课一格、相关笔记胶囊；项目不进「现在复习」的默认挑选，也不算进已复习章节和加权进度。
- 2026-11-30 健身页 D2「身体当主角」（用户从四轮稿里选的 docs/mockups/2026-11-30-gym/d2-body.html）：主角是正反两面解剖人形（轮廓取自 react-native-body-highlighter，MIT），热度 = 近 4 周每周几组，下一次要练的描黑边、0 组琥珀虚线；今天只剩活动、喝水、昨晚睡眠三格（训练次数不再当一个环），颜色收成橙、靛（睡眠 #5B6CF0）、青（喝水 #1FA9CF）三种；动作示意改成 Open-Exercise-Art 线稿（CC BY-SA），视频点了才播、不循环。一屏怎么放下：电脑左 57 右 43，左边身体卡（三格 / 人形 + 排行 / 本周 7 天，人形吃掉剩下的高度），右边训练卡（1fr，7 个动作两列）/ 睡眠、步数两张 172px 小卡 / 体重一条；1366 以下「热身」只留图标，1100 以下动作单一列只列 4 个。手机身体卡吃掉剩下的高度（三格、人形、一行说明），下面训练一条（标题 + 缩略图 + 开练）和睡眠、步数、体重三块 116px 小卡；高度 ≤760 去掉缩略图、小卡 100px。排行、7 天、动作单、热身、补记、换一天都在点开的抽屉里。
- 2026-11-30 画廊液态玻璃·阶段 0（用户看过参考图定的方向）：底色换成冷近白 #FAFAFB，卡片纯白实心 + 发丝描边 + 极淡投影、圆角 24；唯一高亮电光橙 #FF4D2D（健身板块色同色），四个环各一种功能色；玻璃（.glass）只给浮层；底下铺一层静止的环境光；Inter 改可变字重 200–900，大数字 200 细体、标题 800。ink-3 用 #6B6C73（参考稿的 #73747B 在纯白上够，但在 well 和环境光透出来的底上不到 4.5:1）。原来叫 .glass 的实心卡改名 .solid。

<!-- impeccable:design-map -->
Name: 个人工作台
Colors: primary: module-today #16181D; secondary: kind-class #2F6BEA; tertiary: clock-night #1B2340; neutral: canvas #FAFAFB; accent #FF4D2D; primary: module-plan #2F6BEA; primary: module-week #5B5BD6 (+20 more in the sidecar)
Fonts: Inter (page-title, big-number, card-label, body, caption)
Spacing: xs 6px, sm 10px, md 16px, lg 22px, xl 32px
Radius: tile 9px, field 12px, well 16px, card 24px（健身页大卡、抽屉 28px）, pill 999px
North Star: "画廊液态玻璃"：近白底上一张张纯白实心卡，只有浮在上面的东西是玻璃
Elevation:
- 底层：html 铺 #FAFAFB，`body::before` 固定一层静止环境光（左上暖 #FFE3D8、右下冷 #DDE8FF、中间一团很淡的 #FFF1E2），不动，只为让玻璃有东西可透。
- 卡片静止（`--shadow`：0 1px 2px rgba(10,10,10,.03), 0 6px 24px rgba(10,10,10,.035)）+ 1px `--edge` rgba(10,10,10,.06) 发丝描边：所有纯白实心卡（`.solid`）。
- 玻璃（`.glass`：`--glass-bg` rgba(255,255,255,.62) + blur(20px) saturate(1.6) + `--glass-edge` 内高光和发丝外圈）：只给浮层，左侧窄轨、顶上胶囊导航、语言按钮、手机底栏、抽屉；当前导航项是深色胶囊，切页时滑过去。手机底部弹层接近不透明（rgba(255,255,255,.94)），压在深色卡上不发灰。
- 卡片悬停：可点的卡原地放大到 1.006，边缘一圈橙光沿着转（只在悬停时，减少动效时关掉）。
- 主按钮（0 8px 18px -10px rgba(10,10,10,.45)）：中性深色或电光橙，不带彩色光晕。
- 选中文字 #FFD9CF 底；焦点环是 2px 卡片色间隔 + 2px 板块色；滚动条细、rgba(10,10,10,.2)。
Hard rule（用户 11-28 定、11-29 再次强调，任何设计都先满足它）:
- 每一页电脑（1440×900，用户的屏幕约 1912×914）和手机（390×844）都一屏看完，整页不往下滑，也不靠「在框里滚」把整页内容塞进去。
- 矮手机也要一屏（11-30）：真 iPhone Safari 带工具栏时看得见的高度只有约 660–750，所以除了 390×844 还要看 390×750、390×700、375×667 都不整页滚；`tools/check_one_screen.mjs` 已经把这三种尺寸和电脑、390×844 一起量。
- 放不下：电脑上收成入口、点开在弹层里看；手机上做成左右滑的卡片（scroll-snap，带圆点或标签）。只有真的是一长串列表时，才让它在自己的框里滚，并给那个元素加 `data-scroll-ok`。
- 例外（用户 11-30 从三版里挑的）：要从头读到尾的长文——复习笔记阅读页 `#/note` 和编码课的一课 `#/code?id=`——整页往下滑，不塞进小框里滚；笔记页左边目录跟着走（手机上是顶上一排）。`check_one_screen.mjs` 不查这两种页。
- 每次改完页面跑 `node tools/check_one_screen.mjs`（默认查 8790 的每一页，`--only gym` 只查一页），有 ✗ 就不算完。设计文档里要写明这一页在两种尺寸下怎么放下。
- 大改完跑 `powershell -File tools/review.ps1 -Url http://127.0.0.1:<开发实例端口>`：Bandit、Semgrep、pip-audit、gitleaks（git 历史）加 axe 无障碍（`tools/a11y_check.mjs`），只报数量和位置。工具装在 `AI工作空间/工具与运行环境/审查工具/`，缺了脚本会说怎么装；看过判误报的用 `# nosec Bxxx -- 理由`、`.gitleaksignore`、a11y 脚本里的 `KNOWN` 记下。
Don't（默认不这么做，不是禁令：用户 11-29 说这些是因为当时那一版做得不好才定的；做得好可以用、可以和别的手法组合，比如毛玻璃只用在导航栏、内容卡保持实心）:
- Don't 给内容卡用玻璃，玻璃只给浮层；不用深色液态玻璃；环境光不动。
- Don't 给阴影加彩色光晕。
- Don't 在一张卡里混用别的板块的颜色。
- Don't 编造热度、进度、评价这类没有来源的数字。
- Don't 用一边粗色条的圆角卡来强调（日历事件块是日历惯例，例外）。
Do:
- Do 每个新页面先定它属于哪条线，用那条线的板块色和图标（侧栏、标题、卡头、按钮一致）。
- Do 用进度环、分段条、小柱子、时间线把数字画出来，每张卡只放一件事。
- Do 数字等宽（body 已开 tabular-nums）；大数字 Inter 200 细体、标题 800 粗体，靠粗细反差出层次；单位跟在后面、小一号、灰色。
- Do 只有一种高亮色电光橙 #FF4D2D（主按钮、训练环、热度）；好坏状态照旧绿和琥珀；其他板块色各页轮到改版时再定。
- Do 整体颜色要协调：用户 11-30 觉得白底里突然一大块黑「不协调」。这是口味方向，不是禁令，怎么做由设计判断（比如浅色调做视觉重点）。
- Do 没有数据时照实写一句（「还没有复习清单」「考试日期还没填」），不画假图。
- Do 新功能先往已有页面上加；页面结构可以按需要调整，不当硬约束（2026-11-30 用户定，训练地图已并进学习页）。
Full: .impeccable/design-full.md (read a section when you need its detail)
