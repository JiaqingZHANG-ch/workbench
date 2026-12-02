# 健身目标工程（三期一起做）设计

2026-11-29。用户原话要点：「把它当成一个目标工程」「每天能可视化看到进步」「主页放进度条」「接 Apple Watch 的训练和睡眠，观察并调整」「越用越懂我」。用户最后说「三期一起做，自动化去做」，所以没再问，下面标「我的决定」的都是 Claude 定的。

## 目标和非目标

- 目标：健身页一打开就是减脂目标：起点、计划线、每周体重点、离目标还差多少；每天四个环（训练、活动、睡眠、喝水）；每天的热量、蛋白质、喝水目标；按体重走势和 Apple Watch 数据自动调整，并说出为什么。
- 非目标：不记吃的（用户定）；不每天称体重（用户定，一周一次）；不做第二个用户、不做登录；不接 HAE；不跑 FreeReps 自己的服务端（Docker）。
- 反目标：不编数字。凡是估算都写明「估算」；没有数据的环显示「还没有数据」，不填假值。不往真数据库写测试数据。

## 用户给的事实（写进 `07-个人档案/AI记忆/我的规则.md` 健身节，id 38–40）

- 起点 2026-11-29：175 cm、85 kg、30 岁、男（示例数字）。目标 69–72 kg，期限 29 周，到 2027-06-20（也是示例）。
- 不记吃的；体重一周称一次。
- 每天看四个环：训练做完、活动消耗够、昨晚睡够、喝水达标；体重每周一个点画在计划线上。

## 方案

- A 全按公式算：准、能测，但不会解释、不会变通。
- B 全交给 AI：灵活，但数字每天可能不一样，没法测。
- **C（用户选）**：数字全由 Python 规则算（可测），早上的 morning-replan 读这些数字和「理由」字段，用一句话告诉用户为什么这样排。

## 数据（都在 `data/config.json` 的 `db_path` 那个 SQLite 里）

新表（`src/workbench/gym/body.py` 的 SCHEMA，`CREATE TABLE IF NOT EXISTS`）：

- `body_goal(id INTEGER PRIMARY KEY CHECK(id=1), height_cm REAL, age INTEGER, sex TEXT, start_day TEXT, start_kg REAL, target_lo REAL, target_hi REAL, end_day TEXT, bottle_ml INTEGER)`：一行。第一次打开健身页没有这一行，就显示「设目标」表单，身体数据不给默认值、由用户自己填（12-22 改），用户点保存才写入（我的决定：不由 Claude 直接写进真库）。
- `body_weight(day TEXT PRIMARY KEY, kg REAL, source TEXT)`：source 是 `manual` 或 `health`。同一天手动的优先，health 不覆盖 manual。
- `body_water(id INTEGER PRIMARY KEY, day TEXT, ml INTEGER, at TEXT)`：每点一次「+1 瓶」加一行；撤销删当天最后一行。
- `body_adjust(week TEXT PRIMARY KEY, day TEXT, delta INTEGER, reason TEXT)`：week 是那周周一的日期，一周最多一条。
- 已有 `health_daily(day TEXT, metric TEXT, value REAL, PRIMARY KEY(day, metric))`：存每天汇总。metric：`active_kcal`、`move_goal`、`exercise_min`、`steps`、`resting_hr`、`sleep_min`（醒来那天记上一晚睡了多少分钟）。
- 新表 `health_samples(uid TEXT PRIMARY KEY, metric TEXT, start TEXT, end TEXT, value REAL)`：FreeReps 发来的原始样本，按 uid 去重（有 `source_uuid` 用它；没有就用 `metric|date|value` 拼）。`health_daily` 从它重新汇总，所以重复发送不会多算。
- 新表 `health_workouts(id TEXT PRIMARY KEY, name TEXT, start TEXT, end TEXT, duration_s REAL, kcal REAL, avg_hr REAL)`。

日期：FreeReps 的时间是 `yyyy-MM-dd HH:mm:ss Z`，一律换成本机时区的本地日期再归到哪一天。

## 规则（`body.py`，全部纯函数，有测试）

- 计划线：`mid = (target_lo + target_hi) / 2`；`expected(day) = start_kg − (start_kg − mid) × clamp((day − start_day)/(end_day − start_day), 0, 1)`。计划速度 `planned_rate = (start_kg − mid) / 周数`（示例数据下 0.50 kg/周）。图上画到期那天 lo–hi 的一条带。
- 最近体重 `latest_kg`：body_weight 里 start_day 以后最新一条；没有就用 start_kg（健康 App 会补传几年前的体重）。
- 已减 `lost = start_kg − latest_kg`；进度 `clamp(lost / (start_kg − mid), 0, 1)`。
- 状态：`diff = latest_kg − expected(那次称重的日子)`；`|diff| ≤ 0.5` 在线上，`diff < −0.5` 比计划快，`> 0.5` 比计划慢。
- 走势（三期）：最近 28 天内的称重，至少 3 次、首尾跨 ≥ 14 天，才用最小二乘算每周掉多少 `rate`（kg/周，正数是在掉）；不够就是「数据还不够」。
- BMR（Mifflin-St Jeor，男 +5，女 −161）：`10×kg + 6.25×cm − 5×age + s`，kg 用 latest_kg。
- 每天消耗 TDEE（估算）：最近 7 天里有 ≥ 4 天 `active_kcal`，就是 `BMR + 这几天平均 active_kcal`（Apple 的总消耗就是静息 + 活动，不再乘 1.1），理由写「按 Apple Watch 近 7 天活动」；否则 `BMR × 1.5`，理由写「按一周练三次估」。
- 热量目标：`TDEE − 500 + 本周及以前全部 adjust 的和`，四舍五入到 50，下限是 BMR 向上取到 50。
- 蛋白质：`1.8 × latest_kg` 四舍五入到 5 g。
- 喝水：2500 ml；今天是练的日子 +500。
- 调整（三期）：每次有新体重写入（手动或 FreeReps）后跑 `maybe_adjust(db, today)`：这周已有一条就不动；走势不够就不动；`rate < planned_rate − 0.2` → −150（理由「近 4 周每周掉 x kg，比计划慢」）；`rate > latest_kg × 1%` → +150（理由「掉得太快，容易掉肌肉」）；累计 adjust 限在 [−600, +300]，到界就不再加。

## 今天的四个环

- 训练：今天日程里有「健身」那一行（`schedule.gym_days` / `load_day`），今天存过一节就满；今天没排健身 → 状态「休息日」，算满。
- 活动：今天 `active_kcal` / 目标；目标用 Apple 的 `move_goal`（今天或最近一天有的），没有就 400。
- 睡眠：今天的 `sleep_min` / 450（7.5 小时）；≥ 420 算够。
- 喝水：今天加起来的 ml / 喝水目标。
- 没有数据的环：灰的，写「还没有 Apple Watch 数据」，不算满也不算没满；四个环里有数据的都满了，就写「今天离目标又近了一步」。

## 睡得差就轻一点（三期）

`plan.next_session` 算的是今天那一节，且今天 `sleep_min < 360`：返回里加 `tired: {"sleep_min": n, "reason": "昨晚只睡了 x 小时 y 分，今天每项少做一组，重量不加"}`，每项 `sets` 减 1（最少 1），不给加重建议（沿用 progress 的建议重量，但不上调）。训练页显示一个提示条。

## FreeReps 接收端（二期，`src/workbench/freereps.py`，FastAPI `APIRouter`，在 `api.py` 里 include）

App 源码已经读过（`meltforce/freereps`，App 端 `app/Sources/FreeReps/Services/FreeRepsService.swift`、`Models/FreeRepsPayload.swift`、`Services/SyncService.swift`；服务端 Go 在 `server/internal/ingest/`、`server/cmd/freereps/`）。App 默认连 `https://<host>.ts.net:443`，正好就是用户手机现在打开工作台的 Tailscale serve 地址。要实现：

- `GET /auth/methods` → 404（App 据此知道「这个服务器不用登录」）。
- `GET /api/v1/me` → 一个小 JSON（字段照 FreeReps 服务端写的，至少能让 App 显示连上了）。
- `GET /api/v1/allowlist` → `[{metric_name, enabled}]`：把 App 认得的全部 metric 名都列出来，只有 `weight_body_mass`、`active_energy`、`step_count`、`resting_heart_rate`、`apple_exercise_time`、`sleep_analysis` 是 true（我的决定：心率、HRV 等先不要，第一次补传两年数据会有几百万条）。
- `GET /api/v1/sync-state` → `{client, server_now, checkpoints:[{domain, item, newest_sample, row_count}]}`，按我们存了的数据算；语义照 FreeReps 服务端。
- `POST /api/v1/ingest/`（注意结尾斜杠，也接不带斜杠的）→ 解析 `data.metrics`、`data.category_samples`（睡眠阶段）、`data.workouts`、`data.activity_summaries`，存进上面的表，重算受影响日子的 `health_daily`；体重写 body_weight(source=health) 并跑 `maybe_adjust`；返回 `IngestResult` 那些计数字段。其他类型（ECG、药物……）收下不存，算进 skipped。
- 不加令牌（我的决定）：工作台已有中间件只放行 localhost 和 `*.ts.net`，Tailscale 里只有用户自己的设备。写进设置说明。
- 睡眠：asleep 类阶段（core、deep、rem、asleep unspecified）加总，归到结束时间的本地日期；in bed、awake 不算。
- 每天活动：有 activity_summary 就用它的 active_energy / goal / exercise_time，没有就加总样本。
- 写一份给用户看的中文设置说明 `docs/setup-freereps.md`：App 里填什么 host、端口 443、HTTPS 打开、令牌留空、权限勾哪几样、快捷指令自动化怎么设（醒来时、体能训练结束时同步）。

## 页面

沿用 11-29「书桌」方案（白卡、只用一种橙色、做完的部分才有光在流、减少动态效果时全静止）。中文写在页面里，法语、英文译文加进 `web/i18n.js` 的 EXACT 和 `web/i18n-en.js`。

- 健身页最上面「目标」卡：标题「85 → 69–72 kg · 到 6 月 20 日」；大字「已减 x kg」+ 状态（在线上 / 快 / 慢 / 数据还不够）；SVG 图：计划线 + 到期那天的 lo–hi 带 + 每次称重的点 + 今天竖线；一个体重输入（0.1 kg 一档，默认今天），距上次称重 ≥ 7 天或今天周日时高亮「该称体重了」；右上角「改目标」打开同一张表单。
- 「今天」卡：四个环 + 三个目标（热量 kcal、蛋白质 g、喝水 L）；喝水环下「+1 瓶」和「撤销」；目标下一行小字写理由（TDEE 怎么估的、本周调整了多少、为什么）。
- 原来的训练卡在下面不动；`tired` 时多一条提示。
- 一屏（11-29 晚，用户 11-28 的规矩）：电脑上三栏等高白卡「目标 | 今天 | 训练」（训练栏宽 1.3 倍），没目标时表单占前两栏；训练卡里动作单占剩下的高度，热身、每肌群组数、补记收成底下一排三个小入口点开弹层；本周练完时每肌群组数缩成一排小柱 + 「要补练」，点开看全部条形。≤1100px（窄窗口、手机）同几张卡左右滑（scroll-snap），底下一排标签（圆点 + 目标 / 今天 / 训练），右边让给聊天浮钮；训练卡里睡得少一行可点开、「第一次做的动作」那句收进每个动作的详情。用 `tools/check_one_screen.mjs --only gym,gym/train` 在三种状态（没目标、有目标要练、本周练完）都验过。
- 主页健身格：加一根细进度条「已减 x / 13–16 kg」和今天喝水「x / y L ＋」小按钮；手机 390 宽仍要一屏放下。
- 新接口：`GET /api/body`（goal、weights、plan 点、status、trend、targets+理由、rings、adjust 列表）、`PUT /api/body/goal`、`POST /api/body/weight {day, kg}`（30–250 kg）、`POST /api/body/water`、`POST /api/body/water/undo`。写完都 `events.publish("gym")`。
- Obsidian 副本：手动称的体重追加到 `01-每日/健身记录/YYYY-MM｜健身记录.md`（照 `vault_log.gym` 的写法，失败不影响数据库）。喝水不写。

## MCP 和早上排程（三期）

- `mcp_server.gym_overview` 返回里加 `body`（就是 `/api/body` 的摘要：targets 和理由、rings、status、trend、本周 adjust、tired）。
- `01-每日/给日程助手的话.md` 加两条（照它原来的写法）：周日早饭前排 5 分钟「称体重」；健身日那一行的详情里用一句话写 `body` 的理由（比如睡得差今天轻一点、本周热量下调 150）。

## 留给实现者

图的具体画法（照 dataviz 技能）、卡片排版细节、i18n 词条的具体译法、FreeReps 各字段的解析细节（以 App 源码为准）。
