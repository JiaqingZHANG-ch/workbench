---
name: 个人工作台
description: 画廊液态玻璃·中性底一页一色：近白中性底上的纯白实心卡，每页只用自己那条线的主色，玻璃只给浮层，打开就看全今天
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
  gym-move: "#FF4D2D"
  gym-sleep: "#5B6CF0"
  gym-water: "#1FA9CF"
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
  module-fr: "#2563EB"
  module-code: "#B45309"
  module-quant: "#E8590C"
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
  well: "14px"
  card: "24px"
  card-lg: "28px"
  drawer: "28px"
  pill: "999px"
spacing:
  2xs: "4px"
  xs: "6px"
  sm: "8px"
  md: "10px"
  lg: "12px"
  xl: "16px"
  2xl: "24px"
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
    backgroundColor: "{colors.well}"
    textColor: "{colors.module-plan}"
    rounded: "{rounded.pill}"
    padding: "9px 18px"
---

# Design System: 个人工作台

变更记录:
- 2026-12-12 配色改成 C「中性底，每页一个主色」（用户从三种里选的）：导航当前项、时钟卡不再用深色块，改主色浅调；课程页主按钮从橙红改课程青绿；学习页「今日回测」从实心青绿改主色浅底，一页只留一个实心主按钮；删掉没人用的 `--r-*` 环色和 `--radius-sm`。规范和代码对齐：补法语、编码课、量化三个板块色，健身三格写实际色，间距、圆角按代码里实际用的值；补「层级」「动效」「一屏的断点」三节，写明只做浅色；量化页、atelier 写成声明过的例外；安全检查挪到 README。11-23「学习书桌」方向的旧完整版和 11-23 生成的 design.json 不再引用，挪到 `.impeccable/_旧-design-full-2026-11-23.md` 和 `_旧-design-2026-11-23.json`；这份就是完整规范。nav-item-active 的底实际是主色 13% 浅底，令牌写不出混色，这里先写 well。
- 2026-12-01 课程页：左边大卡跟着点的那门走（点右边列表或上面胶囊就换，网址 ?c= 记住；不是自动挑的那门时标签行右边有「回到现在该复习的」；章节清单、问题、学习地图收进大卡里「全部 N 章」打开的抽屉）；手机上没有左栏，点了照旧弹抽屉。右边列表每行两层：课名 + 一句状态（状态点灰 = 还没开始、青 = 进行中、绿 = 做完、空心 = 没清单，后面跟下一章，14 天内考试写在前面）。项目（课程权重表里名字带「项目」的）在 复习进度.md 属性区写 状态 / 下一步 / 学习线，大卡里画状态、学习线一课一格、相关笔记胶囊；项目不进「现在复习」的默认挑选，也不算进已复习章节和加权进度。
- 2026-11-30 健身页 D2「身体当主角」（用户从四轮稿里选的 docs/mockups/2026-11-30-gym/d2-body.html）：主角是正反两面解剖人形（轮廓取自 react-native-body-highlighter，MIT），热度 = 近 4 周每周几组，下一次要练的描黑边、0 组琥珀虚线；今天只剩活动、喝水、昨晚睡眠三格（训练次数不再当一个环），颜色收成橙、靛（睡眠 #5B6CF0）、青（喝水 #1FA9CF）三种；动作示意改成 Open-Exercise-Art 线稿（CC BY-SA），视频点了才播、不循环。一屏怎么放下：电脑左 57 右 43，左边身体卡（三格 / 人形 + 排行 / 本周 7 天，人形吃掉剩下的高度），右边训练卡（1fr，7 个动作两列）/ 睡眠、步数两张 172px 小卡 / 体重一条；1366 以下「热身」只留图标，1100 以下动作单一列只列 4 个。手机身体卡吃掉剩下的高度（三格、人形、一行说明），下面训练一条（标题 + 缩略图 + 开练）和睡眠、步数、体重三块 116px 小卡；高度 ≤760 去掉缩略图、小卡 100px。排行、7 天、动作单、热身、补记、换一天都在点开的抽屉里。
- 2026-11-30 画廊液态玻璃·阶段 0（用户看过参考图定的方向）：底色换成冷近白 #FAFAFB，卡片纯白实心 + 发丝描边 + 极淡投影、圆角 24；唯一高亮电光橙 #FF4D2D（健身板块色同色），四个环各一种功能色；玻璃（.glass）只给浮层；底下铺一层静止的环境光；Inter 改可变字重 200–900，大数字 200 细体、标题 800。ink-3 用 #6B6C73（参考稿的 #73747B 在纯白上够，但在 well 和环境光透出来的底上不到 4.5:1）。原来叫 .glass 的实心卡改名 .solid。

Name: 个人工作台
Colors: neutral: canvas #FAFAFB, surface #FFFFFF, ink #0A0A0A; 每页主色（`--primary`，按 `body[data-m]` 切换）: 主页 / 计划 module-plan #2F6BEA, 本周 module-week #5B5BD6, 课程 module-course #0F9D8A, 健身 module-gym #FF4D2D, 学习 module-ai #8B5CF6, 法语 module-fr #2563EB, 编码课 module-code #B45309, 量化 module-quant #E8590C (+ kind-*、状态色、健身三格色)
Fonts: Inter (page-title, big-number, card-label, body, caption)
Spacing: 2xs 4px, xs 6px, sm 8px, md 10px, lg 12px, xl 16px, 2xl 24px（照代码里实际最常用的值；CSS 还没有间距变量，新写的照这几档取）
Radius: tile 9px, field 12px, well 14px, card 24px（`--radius`）, card-lg / drawer 28px, pill 999px
North Star: "画廊液态玻璃 · 中性底一页一色"：近白中性底上一张张纯白实心卡，每页只用自己那条线的一种主色，只有浮在上面的东西是玻璃

配色（2026-12-12 用户从三种里选 C）:
- 底和卡都是中性色：canvas、surface、well、ink 三档灰。颜色只从当前页的主色 `--primary` 来，一页一种。
- 主色用在：页面唯一的实心主按钮、导航当前项（主色 13% 浅底 + 主色压深的字）、进度和选中态、焦点环。次要按钮用主色浅底或白底描边，不再出第二种实心色。
- 主页是各条线的汇总：每张卡只在图标块和小标记上用那条线的颜色，卡本身保持中性；主页自己的主色是 module-plan 蓝。
- 不放大块深色：导航胶囊、时钟卡都已改成主色浅调（12-12）。深色只留给照片和视频底。
- 状态色另算，不受「一页一色」限制：成功 #137347、提醒 #9A5000、错误 #C51D2B；课程页考试临近的红橙 `--hot` 也是状态色。
- 健身页三格（活动 / 睡眠 / 喝水）用橙 #FF4D2D、靛 #5B6CF0、青 #1FA9CF（gym.css），是数据色，不算第二主色。
- 只做浅色（`color-scheme: light only`），不做深色模式。

层级:
- 每页一张主卡（这页最该做的那件事：课程页的「下一章」、学习页的「下一步」），其余是次卡。主卡标题最大、唯一的实心主色按钮在主卡里。
- 次卡靠字号、字重和细线分层，不靠色块。

Elevation:
- 底层：html 铺 #FAFAFB，`body::before` 一层静止环境光（左上暖、右下冷）；atelier.css 的 `body::after` 再按当前页叠一层很淡的同色系光（静态，不动）。
- 卡片：纯白实心 + `--shadow`（0 1px 2px rgba(10,10,10,.03), 0 6px 24px rgba(10,10,10,.035)）+ 1px `--edge` 发丝描边。
- 玻璃（`.glass`：rgba(255,255,255,.62) + blur(20px) saturate(1.6)）：默认只给浮层（左侧窄轨、顶上胶囊导航、语言按钮、手机底栏、抽屉）。手机底部弹层接近不透明（.94）。
- 主按钮阴影 `--shadow-cta`（0 8px 18px -10px rgba(10,10,10,.45)），中性，不带彩色光晕。
- 焦点环：2px 卡片色间隔 + 2px 主色；滚动条细、rgba(10,10,10,.2)。

动效:
- 缓动两条：`--ease` cubic-bezier(.22,1,.36,1) 做一般进出；导航滑块在 atelier.css 里用轻过冲 cubic-bezier(.34,1.26,.64,1)，只用在这一处。
- 时长：悬停和按下 150–200ms，切页和抽屉不超过 300ms（照 emil-design-eng）。
- 高频操作（打勾、切标签）不加装饰动画；指针扫光、悬停放大只在电脑上，「减少动态效果」时全部关掉。
- 现状里还有 10 种缓动曲线散在各页，改到哪页就收到上面两条。

一屏（用户 11-28 定、11-29 再次强调，任何设计都先满足它）:
- 每一页电脑（1440×900，用户的屏幕约 1912×914）和手机（390×844）都一屏看完，整页不往下滑，也不靠「在框里滚」把整页内容塞进去。
- 矮手机也要一屏（11-30）：390×750、390×700、375×667 都不整页滚；`tools/check_one_screen.mjs` 和电脑、390×844 一起量。
- 断点：≤820px 是手机（底部标签栏），821–1023 没有左侧窄轨，≥1024 有窄轨。821–1023 窄轨的入口挤在顶栏右边，语言按钮只留图标、同步只留小点（和窄轨里一样），导航那一栏至少放得下整条，挤不下时左上标题打省略号（12-15）。手机页面可用高度用 `calc(100dvh - 顶栏 - 底栏)` 算（现在写死在 style.css 的 `calc(100dvh - 138px)`）。
- 放不下：电脑上收成入口、点开在弹层里看；手机上做成左右滑的卡片（scroll-snap，带圆点或标签）。只有真的是一长串列表时才在自己的框里滚，并加 `data-scroll-ok`。
- 例外（用户 11-30 选的）：复习笔记阅读页 `#/note` 和编码课的一课 `#/code?id=` 整页往下滑。
- 一屏检查也量 1180×800、1024×768、900×800 三种窄电脑，并且卡片里被 overflow 裁掉的、本该显示却被挤成 0 高的、同一排互相压住的都算 ✗（12-15）。首页窄档（821–1180）路线卡只留总进度环、本周目标和「下一步」，知识网、五条线、反馈点标题去学习页看。电脑档配了量化、屏高 ≤820 时，量化卡占掉路线卡最下一格，知识网也收起来。
- 被裁半行的字不能留（12-15）：一屏检查加量 1366×768 矮笔记本；裁掉的不只看整块元素，文字行露不全、多行省略号框被挤得比 N 行矮、子元素溢出自己的框压到邻居，都算 ✗。放不下的条目整条收走，不留半行：首页反馈列表用 `flex-flow:column wrap` 把放不下的那条折到看不见的第二列；法语页屏高 ≤860 时接话卡的情境和原句不再被 flex 压缩、接话提示收起，对聊卡的推荐短句在宽 821–1100px 收起（`french.css` 的 `@media (max-width:1100px) and (min-width:821px)`），更宽时对聊卡用 `flex-flow:column wrap`，开场白长、短句折两行放不下时整行收到看不见的第二列，不压开聊按钮；健身雷达跟着行高缩，不压标题和下次训练。
- 一屏检查的判定细则（12-15 复审后）：量的时候模拟 `prefers-reduced-motion: reduce`，入场动画不算；`aria-hidden`、`[hidden]`、`inert`、没打开的 dialog 里的装饰不算裁切和压住；遇到里层自己的 overflow 边界（含 `data-scroll-ok` 滚动框）交给里层量；`position:sticky` 不算压住；0 高只在子树里真有可见内容时才报；宽或高不到 1px、或两边都不到 4px 的框算被压扁，带边框但内高 0 的块也算（只有 SVG 豁免）；`display:contents` 的容器（如 `#tools > #rail`）把子项摊平再查重叠。
- 每次改完页面跑 `node tools/check_one_screen.mjs`（`--only gym` 只查一页），有 ✗ 就不算完。设计文档里写明这一页在两种尺寸下怎么放下。安全和无障碍检查见 README「Checks」。

例外（声明过的，不按上面的配色走）:
- 量化页 `#/quant`：12-14 晚重做后不再是例外，用全站令牌（`--card` `--edge` `--radius` `--shadow` `--well` `--ink*` `--num`），主色 module-quant 只给真钱那条线和选中态；颜色只多一个灰色「盈利回吐」区域，没有分类色板。版式：真钱主卡（大数字 + 大图 + 谷底标注）在上，模拟策略排行在下，明细都收起来；理由和口径见 `docs/superpowers/specs/2026-12-14-quant-live-design.md`。
- atelier.css：每页同色系环境光、指针扫光、导航弹簧滑块。12-12 只把导航胶囊改成了主色浅底，其余照旧，留不留由用户定。

默认做法（不是禁令：用户 11-29 说这些是因为当时那一版做得不好才定的；做得好可以用、可以组合）:
- 内容卡用实心，玻璃给浮层；背景静止。
- 阴影不加彩色光晕。
- 一张卡里不混用别的线的颜色。
- 不用一边粗色条的圆角卡来强调（日历事件块是日历惯例，例外）。
硬规矩:
- 不编造热度、进度、评价这类没有来源的数字；没有数据时照实写一句（「还没有复习清单」「考试日期还没填」），不画假图。
Do:
- 每个新页面先定它属于哪条线，在 `body[data-m]` 里给它主色，侧栏图标、标题、主按钮一致。
- 用进度环、分段条、小柱子、时间线把数字画出来，每张卡只放一件事。
- 数字等宽（body 已开 tabular-nums）；大数字 Inter 200 细体、标题 800 粗体，靠粗细反差出层次；单位跟在后面、小一号、灰色。
- 新功能先往已有页面上加；页面结构可以按需要调整（2026-11-30 用户定）。
- 设计技能怎么分工看知识库钩子 `design-skill-hook.cjs`（impeccable 主入口）。

## 量化页

2026-12-15 用户拍板的「B 账本」样图 b2，取代上面「例外」里 12-14 那条量化页描述（那条留作历史）。量化页是全站唯一不用全站令牌的页面：暖纸账本，只读，不放任何交易按钮。

- 作用域：样式全写在 `web/quant.css`，选择器一律限定在 `.qx` 或 `body[data-m=quant]` 里，不改 `style.css`。页面底色 `#F6F1E9` 由 `html:has(body[data-m=quant])` 给，全站环境光 `body::before` 在这页关掉。页面挂 `data-no-i18n`，文案只写中文。
- 色板（`.qx` 上的变量）：纸 `--bg #F6F1E9`、卡 `--surface #FFFDF9`、凹槽 `--well #EFE9DE`、进度条底 `--track #E5DDD0`；墨 `--ink #1C1917` / `--ink-2 #44403C` / `--muted #6C655D`；细线 `--line` 墨色 12%，页头下的粗线 `--ink-rule` 墨色 72%。语义色只有三种：赚 `--pos #136F48`（浅底 `#E5F3EC`），亏和警报 `--neg #B83227`（浅底 `#FCEBE9`），提醒 `--warn #9A5B00`。盈利回吐区域用灰色，不另加分类色。
- 字体：标题用 Georgia + 思源宋体子集（`web/fonts/noto-serif-sc.css`，只有 700 一个字重，和标题字重一致，不让浏览器合成粗体；OFL 授权放在同一目录）；正文和数字用 Inter，开等宽数字。
- 版式（电脑）：页头（衬线标题「量化账本」、状态行、今天 / 7 天 / 自起点三档）→ 单行警报条 → 上半「实盘账户」，左边真钱卡加六格小数据（持仓·浮动、当前回吐、这段最深、强平、终端、EA 云端），右边倍数曲线，画出历史最高包络、灰色回吐区和谷底标注 → 下半左边是每日盈亏日历（周一到周五加周合计，深浅分三档，黑框是今天），右边是模拟策略 2×2（同刻度小曲线 + 天数 / 日均 / 回撤三条门槛条，刻度线就是门槛）。
- 手机：上下排，依次是真钱卡（「明细」挪进卡内）、曲线、日历（3 周）、模拟 2×2。屏越矮收得越多：先隐藏日历星期表头和模拟小图，再把曲线压到 40–66px。有警报时状态行只留给读屏。
- 警报条：只占一行，放不下的从后往前收起，右边显示「全部 N 项 →」，点开是抽屉；状态写成纯文字，不做按钮。警报文字直接用后端给的 `text`，前端不自己拼。没有 `alerts` 字段时不写「全部正常」。
- 印章优先级：警报 > 达标 > 样本太短 > 第一条没达标的原因。卡片从没读成功过（metrics 为空，不看 status）时，印章和门槛区都写「数据不足」，不写「未达标」。
- 口径：真钱倍数 = 1 + 累计 ÷ 本金，不复利；模拟倍数 = 净值 ÷ 起始余额，复利。真钱按本金算：「这段 %」= 末倍数 − 初倍数，日均写美元 = 这段盈亏 ÷ 天数（不足 1 天按 1 天）；模拟日均 =（末 ÷ 初）^(1/天) − 1。不满 14 天写「样本太短」并灰显。EA 在线永远标「推断」，真钱账户的 EA 在云端，显示灰字「云端，本机看不到」，掉线只看终端连接。门槛和警戒线一律读接口里的 `thresholds`，没有就不画进度条。卡上写的当前倍数（上半卡脚、下方模拟卡）同一个口径：先用实时读数 `metrics.multiple`，没有才用曲线最后一点。谷底标注带 6px 纸色描边，曲线穿过时字仍清楚。
- 选卡（2026-12-15 加）：上半（大数字、六格、曲线）和下半日历跟着「选中的卡」走，任何一张都能选。模拟卡整张是按钮（`aria-pressed`），选中描黑框；上半标题跟着所选卡写：选 acc2 写「实盘账户」，选模拟卡写「模拟策略」（模拟数据不挂在实盘名下）；真钱 acc2 的开关是标题旁的小签，选中时显示选中态（手机挪进卡头，选中时收起）。默认按 id 选 `v4_stable`（常量 `DEFAULT_PICK`，不取接口 `order` 或列表的第一个），没有就第一张模拟卡，再没有就第一张卡；选中的 id 存 localStorage `quant-pick`，接口里已经没有这个 id 就回落默认。`#/quant?pick=<id>` 只看不存，给检查和截图用。选模拟卡时六格换成余额·净值、持仓·浮动、当前回撤、这段最深、本金线（没设写「没设」）、EA（推断），曲线脚注换成复利口径。模拟卡超过 4 张时下半排 3 列。
- 日历金额整张用同一种写法：完整（+13,192 USC）→ 去掉币种（币种写进副标题）→ 紧凑（+13.2k）；从完整开始试，任何一格放不下就整张换下一种，不出省略号，完整金额在格子的 title 里。
- 明细默认收起，点「明细 ›」或警报条的「查看 →」打开抽屉（电脑是右侧抽屉，手机从底部弹出），和选卡分开。图表都是手写 SVG，纯计算函数放在 `web/quant-chart.js`，配有 node 测试。
