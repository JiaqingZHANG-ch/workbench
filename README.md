# Workbench

A personal dashboard template: schedule, courses, gym, French and learning on one screen, with an AI assistant that can act on it.
Clone it, point it at your own files and make it yours. One person per install; your data stays on your machine (SQLite and an Obsidian vault) and is never part of this repository.

*Both screenshots use invented demo data (a fictional student).*

| Gym | Learning path |
|---|---|
| ![Gym page](docs/demo/gym.png) | ![AI and Python learning path](docs/demo/learn.png) |

## What it does

- **Today and this week**: schedule of the day and of the week, editable by drag and drop.
- **Revision**: progress per course, chapter by chapter.
- **Gym**: training sessions with loads computed by rules (progression and deload).
- **Learning**: an AI learning path and a Python course with an AI tutor.
- **French**: corrections of your spoken French, reviewed on day 1, 3 and 7.
- **Chat assistant**: write in plain language ("move my gym session to 6 pm") and it updates the schedule, revisions and training log itself, or searches your course notes (read-only).

## How it works

- **Tool calling**: the assistant calls Claude through the API (`tool_runner`, at most 10 steps) and is given plain Python functions as tools.
- **MCP server**: the same functions are exposed through an MCP server, so other assistants (e.g. Claude Code) work on the same data. It opens the main database read-only.
- **Memory**: a daily digest of the previous day; once a week the model proposes at most 3 habits as structured output (Pydantic), and the code keeps only those whose cited dates really exist in the history. Nothing is saved without your approval.
- **Prompt injection guard**: once a note has been read in a turn, writing to long-term memory is blocked for that turn. Private folders are excluded from note search.
- **Live page**: Server-Sent Events push changes to the page.

Stack: Python, FastAPI, SQLite, vanilla JavaScript, HTML/CSS, pytest (the model is replaced by a fake client in tests).

## Run it

```bash
uv sync
mkdir -p data
cp config.example.json data/config.json   # then point the paths to your own files
export ANTHROPIC_API_KEY=...              # only needed for the chat assistant
uv run python -m workbench                # http://127.0.0.1:8790
uv run pytest
```

## Make it yours

Everything personal lives in `data/`, which git ignores: the config, the databases and the logs. Nothing about you needs to go into the code.
These optional keys in `data/config.json` make the assistant fit you; leave them out and it stays generic:

| Key | What it does |
|---|---|
| `about_me` | One sentence about you (languages, level, field), given to the French coach and the course tutor. |
| `bus_url` | Live bus times: the `https://…/exports/json` address of your operator's Opendatasoft timetable dataset. Use the `exports` endpoint (`records` stops at 100 rows). Field names are in `src/workbench/bus.py`. Empty means the assistant says no bus source is set. |
| `commute_hint` | Your usual stop and line, so the chat assistant knows which bus you mean. |
| `french_scenes` | Your own daily speaking scenes, as `[French, translation]` pairs. |
| `skills_dir` | Vault folder where the generated skills list (`技能清单.md`) is written; empty means the vault root. |
| `day_words` | Words that mark a block of the day as `fixed`, `free` or `meal`. Your words are added to the built-in ones, so you only list what is missing, such as your bus line. |

Optional: `coach_monthly_usd` in `data/config.json` stops the gym coach once its estimated cost for the month reaches that many US dollars. The default is `null`, no limit; the cost is recorded either way.

Before you publish a fork, list the words that identify you in `data/publish-blocklist.txt` (one per line); `tools/scan_private.sh` then blocks a push that contains any of them.

## 前沿雷达

每天用抓取脚本更新 GitHub Trending（今日 / 本周）榜单并写入 `data/radar.db`（不在 Web 请求链路里联网，只通过命令行或定时任务运行；依赖本机 `gh` CLI 补抓总星数与 topics）：

```bash
uv run python tools/radar_fetch.py --board all                # 抓取全部榜单，写入 data/radar.db
uv run python tools/radar_fetch.py --board github_daily       # 只抓 GitHub 今日榜
uv run python tools/radar_fetch.py --board github_weekly      # 只抓 GitHub 本周榜
uv run python tools/radar_fetch.py --board all --data-dir tmp # 指定数据目录（测试服验收用）
uv run python tools/radar_fetch.py --board x_hot              # 只抓 X 关注名单热帖
uv run python tools/radar_fetch.py --refetch-covers           # 不抓榜，把不像样的旧封面补取一次
```

**封面怎么挑**（三个榜和 7 个领域都一样）：GitHub 条目先看 README 前 6 张图，第一张宽高比 1.3–3、宽至少 600 的当封面；没有就用第一张宽过 300 的；再没有才是社交预览图、头像。量尺寸只读每张图的前 64KB，选中才整张下。超过 3MB 的动图只读前 1MB，切出第一帧存成静态图。

**补取旧封面**：`--refetch-covers` 只处理存成头像、方图、细长条的 GitHub 封面，每条试一次，没有更好的就留着旧图。先备份 `data/radar.db` 和 `data/radar_media/`。

- 每条最多 16 个请求（跳转另算）；开始前会打印条数和上限，结束打印实际发了几个。总共最多跑 180 秒。
- 随时可以中断。断网、限流、到点没试完的条目不算试过，再跑一次会接着试（退出码 1 表示还有没试完的）；试完的不会再试。
- 每天的抓榜不会自动补取旧封面。换下来的旧图文件留在 `data/radar_media/`，不自动删。

### X 榜（默认：本机 RSSHub，免费、不登录）

X 榜默认经本机的 [RSSHub](https://docs.rsshub.app/) 读关注名单里每个账号的公开时间线，不用 X 账号、不配任何凭证、不花钱。只读，不发帖、不点赞、不关注。

1. **装 RSSHub**：照 [RSSHub 官方部署文档](https://docs.rsshub.app/deploy/) 从源码装好并构建（`pnpm i`、`pnpm build`，产物是 `dist/index.mjs`）。RSSHub 要求的 Node 版本以它的 `package.json` 里 `engines.node` 为准，写这段时是 26 以上，系统 Node 太旧会起不来。可以把免安装版 Node 解压到 `<RSSHub 目录>/.local/node/`，脚本会优先用它，找不到再用 PATH 里的 `node`。不用常驻，也不用自己启动。
2. **配置**（`data/config.json`）：

   ```json
   "radar_x_source": "rsshub",
   "radar_rsshub_dir": "<RSSHub 源码目录的绝对路径>",
   "radar_x_handles": ["karpathy", "sama", "AnthropicAI", "OpenAI", "ylecun"]
   ```

   - `radar_x_source`：`"rsshub"`（默认，不写也是它）或 `"api"`（见下面的官方 API）。
   - `radar_rsshub_dir`：RSSHub 源码目录。
   - `radar_x_filter_handles`（可选，两条路线都认）：关注名单里不专讲 AI 的账号，比如 `"radar_x_filter_handles": ["thedankoe"]`。默认是空列表：名单里的账号都是挑过的 AI 账号，帖子一律算 AI 相关，前沿页默认都显示。只有列在这里的账号，帖子才再过一遍 AI 关键词表（和 GitHub 榜同一张），只显示讲 AI 的那些。账号名不分大小写，`@` 可写可不写；不是列表或有非法账号名时报配置错误、不去抓。
3. **每次抓取怎么跑**：
   - 先看 `127.0.0.1:1200` 上有没有 RSSHub 在响应（`/healthz`）。有就直接用，用完不关它。
   - 没有就用上面的 Node 临时起一个：只听 `127.0.0.1:1200`，不开 cluster。环境变量只传白名单：系统必需的（PATH、TEMP、USERPROFILE 等）和代理设置（`HTTP(S)_PROXY`、`NO_PROXY`、RSSHub 的 `PROXY_*`）。`TWITTER_*`、`X_BEARER_TOKEN`、各种 API key 和 `SOCKET` 都不传。等它就绪（最多 90 秒），抓完关掉整棵进程树。RSSHub 的输出写在 `data/rsshub.log`。
   - 每个账号请求 `/twitter/user/<handle>/showLikesCountInTitle=1?format=json`，点赞数从标题前缀 `[12345]` 里取。
4. **怎么排**：RSSHub 不登录时每个账号只给最新 5 条原创（没有转推、回复），还会混进置顶的老帖。所以只留 48 小时内发的帖子，再按排序分取前 20。
   - 排序分 = 这条的点赞 ÷ 这个账号这次返回的全部帖子（含老帖）点赞的中位数；中位数是 0 时按 1 算。这样小账号的爆款不会被大账号的日常帖压住。
   - 排序分只决定名次，卡片上显示的还是点赞数。
5. **它会断**：RSSHub 读 X 靠的是 x.com 给未登录访客的页面，x.com 一改版这条路就断，只能等 RSSHub 上游修。断了就在 RSSHub 目录里 `git pull`，再重新 `pnpm i`、`pnpm build`。修不好又急着用，可以切到下面的官方 API。
6. **报错**：写进 `fetch_runs.error`，退出码 1，上次抓到的数据保留，GitHub 两个榜照常更新。
   - 配置问题：`没配置 radar_x_handles`、`没配置 radar_rsshub_dir`、`radar_rsshub_dir 下没找到 dist/index.mjs`、`找不到 Node`、`radar_x_source 只能填 "rsshub"（默认）或 "api"`、`配置 radar_x_filter_handles 要写成账号名列表`、`配置 radar_x_filter_handles 里有非法账号名`。
   - RSSHub 起不来或所有账号都没抓到：`X 源今天断了（RSSHub 起不来或 X 改版了，不是没人发帖），旧数据先留着：…`，冒号后面写的是具体原因：
     - 进程退出了
     - 启动超时
     - 端口 1200 被别的程序占着
     - N 个账号全部没抓到
   - 账号都正常但都没新帖：`X 账号都正常，只是 48 小时内没人发新帖`。
   - 抓到了一部分：`X 有 N 个账号这次没抓到，已跳过：@…（HTTP 503）`。如果其余账号 48 小时内也都没发帖，前面会加一句 `其余账号 48 小时内都没发新帖（旧数据先留着）`。读到的照常写入，同时记这条报错。RSSHub 对不存在的账号也回 503，先检查名单有没有写错。

### 备选：X 官方 API（按量付费，默认关）

把 `data/config.json` 里的 `radar_x_source` 改成 `"api"` 就切到这条路；改回 `"rsshub"` 就切回去。

X 榜调 [X API v2](https://docs.x.com/x-api/getting-started/pricing)，只用 app-only Bearer token 调两个只读接口：`GET /2/users/by`（用户名换 id，一次最多 100 个）和 `GET /2/users/:id/tweets`（`start_time` 设成 48 小时前，`exclude=retweets,replies`，`tweet.fields=created_at,public_metrics`）。每个账号读 48 小时内最多 N 条原创帖，合并后按点赞数取前 20 条。名单按小写去重。不发帖、不点赞、不关注。

1. **申请开发者账号**：用自己的 X 账号登录 [console.x.com](https://console.x.com)，接受开发者协议，填用途（例如「个人工作台，每天读几个公开账号的帖子，只读」），然后点 New App 建一个 App。
2. **拿 Bearer Token**：在控制台进到这个 App，复制 **Bearer Token**。它只显示一次，丢了只能重新生成，旧的会失效。只读公开帖子不需要 OAuth 或 Access Token。
3. **token 放哪**（二选一，环境变量优先）：
   - 环境变量 `X_BEARER_TOKEN`；
   - 或者文件 `data/x_api.env`，写一行 `X_BEARER_TOKEN=你的token`（UTF-8；`data/` 不进 git；用 `.env` 后缀是因为每日备份 `backup.py` 不复制 `.env`）。

   脚本不打印、不写日志，报错里也不出现 token。
4. **充值并设花费上限**：在控制台买 credits（先充值后扣费），再在控制台的计费设置里设 **Spending limit**（每个账单周期最多花多少）。默认配置估算每月最多约 7.5 美元，建议设 10 美元（账单周期多长以控制台为准，按月算留了余量）。到了上限 X 会直接拒绝请求，不会多扣钱。不建议开自动充值。
5. **关注名单和两个省钱项**（`data/config.json`）：

   ```json
   "radar_x_source": "api",
   "radar_x_handles": ["karpathy", "sama", "AnthropicAI", "OpenAI", "ylecun"],
   "radar_x_max_per_handle": 5,
   "radar_x_max_reads_per_run": 100
   ```

   - `radar_x_max_per_handle`：每个账号每次最多读几条，默认 5。接口限定 5～100，填小了按 5、填大了按 100。
   - `radar_x_max_reads_per_run`：一次运行读帖总数的硬上限，默认 100。按每个账号读满预留，超出的账号直接跳过。已经读到的照常写入，同时报「为了控制花费，跳过了 N 个账号」。
   - 用户名对应的 id 缓存在 `data/x_users.json`，只有新加的账号才会去查。
6. **大概多少钱**：下面是按 [docs.x.com 定价页](https://docs.x.com/x-api/getting-started/pricing) 的单价估的上限，不是账单。单价是 Posts: Read 每条 0.005 美元，User: Read 每个 0.01 美元。同一条帖子在同一个 UTC 自然日内只收一次。
   - 10 个账号、每个 5 条、每天跑 1 次：每次最多 50 条，即 0.25 美元，每月（30 天）最多约 **7.5 美元**。
   - 第一次查 10 个账号的 id 另收约 0.1 美元，之后走缓存。
   - 48 小时窗口意味着前一天读过的帖子第二天会再读一次、再收一次钱，这已经算在上面的上限里。账号 48 小时内发得少，实际会更便宜。
   - 单价以控制台为准。
7. **报错**（这条路特有的）：写进 `fetch_runs.error`，榜单接口的 `error` 里能看到。退出码都是 1，上次抓到的数据保留，GitHub 两个榜照常更新。
   - 配置问题：`没配置 radar_x_handles`、`没配置 X token`、`X token 文件读不了`、`X token 格式不对`。
   - token 和额度：`X token 无效（401）`、`X 额度用完或没充值（402）`、`X 到了花费上限或本月用量上限`。
   - 接口问题：`X 接口限流（429）`、`X 接口超时`、`X 拒绝访问（403）`、`连不上 X 接口`、`X 接口出错（HTTP …）`。
   - 一条都没抓到：
     - `X 一条帖子都没抓到（关注名单里的账号都不存在）`：名单写错，或账号全没了。
     - `X 账号都正常，只是 48 小时内没人发新帖`：账号没坏，只是没新帖。这次不覆盖旧数据。
   - **抓到了一部分**：读到的照常写入，但还是记一条报错、退出码 1，提醒你改名单或调上限。
     - `X 账号不存在（改名、注销或被封），已跳过：@…`
     - `为了控制花费，跳过了 N 个账号（@…）`

### 按领域推荐（7 个领域）

三个榜之外，另按 7 个领域推荐，每个领域 GitHub 最多 3 条、X 最多 2 条，页面上分成两块：`ai_product`、`creator`、`learning`、`pkm`、`workbench`、`ui_design`、`quant`。来源只有 GitHub 搜索和 X 账号，宁缺毋滥：一边没有够好的就写「今天没有够好的」，不拿另一边补。

```bash
uv run python tools/radar_fetch.py --board domains            # 只抓 7 个领域（--board all 也包含；没配来源就跳过）
```

1. **配置**（`data/config.json`，两个键都可以不写）：

   ```json
   "radar_domains": {"quant": {"github": ["topic:backtesting", "topic:algorithmic-trading stars:>100"]}},
   "radar_x_accounts_file": "C:/path/to/x-accounts.json"
   ```

   - `radar_domains`：每个领域的 [GitHub 搜索式](https://docs.github.com/search-github/searching-on-github/searching-for-repositories)。脚本会自动加上「7 天内有推送、没归档」；结果超过 100 个时再搜一次 90 天内新建的。
   - `radar_x_accounts_file`：各领域 X 账号的文件。账号只存在那一份，这里只写路径。内容是 `{"AI产品": ["example_account"], "自媒体": [], "学习方法": [], "知识管理": [], "工作台": [], "设计": [], "量化": [], "法语": []}`，这 8 个名字固定，别的键忽略。法语归到学习方法，候选里带 `group: "法语"`；有合格的法语帖时，候选和规则推荐里至少留 1 条，不受下面的推荐门槛限制，但占的是所在来源的名额。
   - 某个领域没配、写错，或账号文件读不了：接口里这个领域的 `note` 写原因，`/api/health` 的 `radar.domains` 出一条 warn，别的领域照常。
2. **打分**（0–100，低于 40 不进候选）：
   - GitHub：近 7 天涨星占 75（2 万满分），总星数占 25（30 万满分），都按对数。
   - X：点赞占 45，比这个账号平时高多少占 30，新鲜度占 25（满 7 天归零）；只算 7 天内、除了链接还有文字的。以前某天在任何领域上过页面的帖子不再进候选。正文保留换行，只存前 2000 字（X 榜也一样）。
   - 同一个 X 账号在一个领域里最多占 2 条。
   - 候选 15 个名额里，GitHub 和 X 各先保 5 个（够 40 分才算），剩下的按分数排。
   - GitHub 搜索不给近 7 天涨星，脚本每天记搜到的仓库的总星数，满 7 天后就是准的。不满 7 天时按天数折算，第一天按建库以来的平均速度算，这两种 `metric.estimated` 是 `true`。
3. **X**：和 X 榜共用一次 RSSHub 读取，同一个账号只读一次；领域账号不进 X 榜。X 部分最多 15 分钟，到点就停、用已读到的。
4. **失败**：一个来源失败，用上次的候选补上（X 只补 7 天内的；这时不去重，免得页面变空）；一个领域全部失败，接着显示上次的。都会写进 `note`、退出码 1。单个 X 账号没读到只打一行日志。
5. **挑选**：定时任务里的模型读候选、写挑选。没挑之前页面按分数显示，GitHub 前 3、X 前 2（`picked: false`）：只放够 55 分的，X 帖另要至少 50 赞。两边都算上还没满时 `note` 写「今天够格的只有 N 条」，一条都没有写「今天没有够格的」；挑过以后不写前一句。
   - `GET /api/radar/domains`：7 个领域和各自的推荐。带 `?day=YYYY-MM-DD` 就是那天上过页的（不提抓取失败、过期；那天没内容是空领域；日期写错 422）。
   - `GET /api/radar/days`：`{"today", "days": [{"day", "total", "unread"}]}`，有内容的日期，新的在前；另有 `latest`（默认页的日期，那天一条没上页时不在 `days` 里）。已读记在条目上，看过一次每天都算看过。
   - `GET /api/radar/domains/candidates`：同样的结构，`items` 是全部候选（每个领域最多 15 条）。
   - `POST /api/radar/domains/<领域>/picks`：`{"picks": [{"id": "gh:owner/repo", "pick_reason": "10–60 字的理由"}]}`，顺序就是名次（GitHub、X 各排各的），GitHub 最多 3 条、X 最多 2 条，必须都在当天候选里；有一条不合规（包括文字里有半个 emoji 这类坏字符）就整批返回 422。空列表表示今天没有够格的。
   - 挑中又没有深拆解的条目会进下面的队列，排在手动排队的后面、三个榜的前面。

### 每天一份进知识库

```powershell
uv run python tools/radar_note.py                     # 今天上过页的
uv run python tools/radar_note.py --day 2026-12-20    # 补某一天
```

写到 `<vault_dir>/04-AI学习/每日雷达/YYYY-MM-DD｜雷达｜前沿雷达.md`。重跑只换两行 `radar:start` / `radar:end` 标记之间的内容，标记外面自己写的字原样保留；标记被删或改坏了、两行标记中间有手改的字（结尾标记里记着中间内容的校验值）就不写、退出码 1。讲解正文只放行认得的写法（代码块、加粗、列表、引用、表格、http/https 链接、只含安全字符的行内代码），其余记号当普通字显示；代码块只保留常见编程语言名，其余的和内容里带 `::` 的写成 `text`。没配 `vault_dir` 时只说一声没写，那天没内容不建文件。

### 定时任务写中文（接口合同 v1.2）

抓取脚本只写英文原文，中文一句话和深拆解由每天的定时任务通过下面两个接口写回：

- `GET /api/radar/queue`：返回两个列表。
  - `items`：要做深拆解的条目。先列手动排队的（按排队时间从早到晚），再列各领域挑中的，最后列今天三个榜（github_daily、github_weekly、x_hot，和榜单页一样只算 AI 相关的条目）里还没有深拆解的**全部**条目，按榜、榜内名次排，跨榜去重。
  - `needs_one_liner`：各领域挑中的，加上今天三个榜（github_daily、github_weekly、x_hot，和榜单页一样只算 AI 相关的条目）里还没有中文一句话的**全部**条目。按榜、榜内名次排，跨榜去重。写完一句话就不再出现。
- `POST /api/radar/items/<id>/analysis`：请求体是 `{"one_liner": "…", "tags": [...], "deep_dive": {...}}`。
  - `one_liner` 1–40 字，`tags` 0–3 个且只能用词表里的，超出返回 422。条目不存在返回 404。
  - **不带 `deep_dive`**（或 `null`）：只写一句话和标签。已有的深拆解、`has_deep_dive` 和排队标记都不动。用来清 `needs_one_liner`。
  - **带 `deep_dive`**：一句话、标签、深拆解一起写，并把这条移出排队。
    - `sections[].key` 取 `basics`（从头讲起）、`pain`、`how`、`example`（走一遍例子）、`why_now`、`vs`、`value`。`basics`、`how`、`example`、`value` 四段必须有且正文不空，缺了返回 422 并说缺哪段；只有 `tldr` 以「只看到标题和简介」开头时放行，这类条目也至少要有一段。以前存下的旧结构照样能读。
    - 可选 `terms`：`[{"word": "词", "plain": "白话解释"}]`，最多 8 个。

## 只在本机的页面（可选）

自己加的、不想公开的页面不用改共用文件：放一个 `src/workbench/local_extra.py`（起停、接口、往首页加入口、配置检查），服务启动时看到就挂上，没有就跳过。能提供哪些函数写在 `src/workbench/extras.py` 开头，前端登记的地方是 `web/extra.js`。

## 测试模式

试东西、跑检查、验收界面时，用测试模式起工作台。环境变量 `WORKBENCH_TEST_DIR` 指到一个测试目录就打开；不设就是平时的样子。

```powershell
$t = 'C:\Temp\wb-test'                                   # 测试目录，里面的东西随便改
New-Item -ItemType Directory -Force $t | Out-Null
New-Item -ItemType File -Force "$t\.workbench-test" | Out-Null  # 标记文件：没有它就拒绝启动，免得把真目录当成测试目录
if (Test-Path "$t\data") { Remove-Item -Recurse -Force "$t\data" }  # 上次的拷贝先删掉，不然会拷成 data\data
Copy-Item -Recurse data "$t\data"                        # 或者放一份编的 data/config.json
$env:WORKBENCH_TEST_DIR = $t
.venv\Scripts\python.exe -B -m workbench                 # http://127.0.0.1:8791，不让用 8790；Ctrl+C 停
Remove-Item Env:WORKBENCH_TEST_DIR -ErrorAction Ignore   # 停了就清掉：留着的话，这个窗口里再起正式的工作台会起不来
```

- 页面顶上一直有「测试模式」，`/api/health` 里 `test_mode` 是 `true`。
- 不推提醒、不备份、不往知识库抄副本。不连外网，要用 AI 的地方会说「测试模式下不连外网」。网页那头也一样：外面的字体、图片、视频不加载，麦克风关掉，朗读只用装在本机的语音（Edge 的语音识别和在线朗读会把内容发给微软）。公式和流程图的程序也是从外站加载的，所以测试模式下不显示。
- 测试目录以外的文件一律不改，配置里的路径指着真笔记也一样：能看，点了会说「测试模式下不改测试目录以外的文件」。想试写笔记，就把笔记也拷进测试目录，再改 `config.json` 里的路径。
- 不启动别的程序，所以练习的「检查」「打开」在测试模式下用不了。
- 拦截只有一处：`src/workbench/testmode.py`。它拦的是 Python 自己的文件、网络和进程操作；以后加了用 C 写的、自己联网或写文件的依赖，要先看它拦不拦得住。
- `data/` 的拷贝里有密钥和个人数据，用完删掉。

## 看版本，退回旧版

合并只改硬盘上的代码。后端代码（`src/`）和依赖（`uv.lock`、`pyproject.toml`）要重启才生效；网页、文档、测试、工具不用重启。合并的版本改了 `uv.lock` 时，光重启用的还是旧依赖：要先停，再 `uv sync`，再启动，照下面「依赖变了」做。

`/api/health` 的 `version` 里，`running` 是正在跑的提交，`disk` 是硬盘上的提交，读不出来是 `null`。`stale` 是「重启才有用」：后端代码或依赖的内容和启动时不一样才是 `true`，页面顶上会提醒「已合并、还没重启」。所以两个提交号不同、`stale` 是 `false` 很正常，说明这次合并不用重启。改了 `src/` 还没提交也会提醒，写的是「后端代码改了、还没重启」，改回原样提醒就消失。电脑上把鼠标停在状态点上，能看到正在跑的提交。

新版出错时，在主仓库里这样退：

```powershell
git status --short                       # 1. 先看有没有没提交的改动；有就先提交，不然下一步可能做不了
git log --oneline --merges -5            # 2. 找到出错的那次合并
git revert --no-edit -m 1 <合并提交>      #    撤销它（不是合并、只是普通提交，就去掉 -m 1）
uv sync --check                          # 3. 看依赖变没变，只看不装。显示 Would make no changes 就接着做；显示 outdated 就停在这里，改走下面「依赖变了」
$id = (Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8790 -State Listen).OwningProcess
Stop-Process -Id $id                     # 4. 按 PID 结束正在跑的那一个
Remove-Item Env:WORKBENCH_TEST_DIR -ErrorAction Ignore              # 这个窗口试过测试模式的话，不清掉第 5 步会起不来
powershell -NoProfile -ExecutionPolicy Bypass -File autostart.ps1   # 5. 重新起来
Start-Sleep 10                                                      #    起来要几秒，马上查会连不上
Invoke-RestMethod http://127.0.0.1:8790/api/version                 # 6. stale 是 False，出错的页面也好了，才算退完
```

第 2 步找不到合并提交，就是快进合并（Fast-forward），几个提交直接接在后面。用 `git log --oneline --first-parent -20` 找到合并之前的最后一个提交，把它后面的一起撤销：`git revert --no-edit <合并前的提交>..HEAD`。这一段里夹着合并提交时它会报错停下，先 `git revert --abort`，再按刚才那份列表从新到旧一个一个撤，合并提交加 `-m 1`。

用 `revert`，不用 `reset --hard`：历史留着，没提交的改动也不会丢。以后要把修好的版本再合进来，先 `git revert` 掉这次撤销，不然 git 会以为那些改动已经合过了。

退代码退不回这些：

| 情况 | 怎么办 |
|---|---|
| 新版把 `data/` 里的数据改成了新格式，旧代码读不了 | 照下面「恢复 data/」做。每日备份一天一份，之后的记录会丢，所以合并会改数据格式的版本之前，先照下面「合并前复制 data/」留一份 |
| 新版只给数据库加了列（到目前为止的改动都是这样） | 不用管，旧代码照常能读 |
| 已经写进知识库的笔记，比如记忆里的「改过的」已经搬去了归档文件 | 旧代码不会搬回来，要从知识库备份里手动找回 |
| 已经推送的提醒、已经花掉的 AI 额度 | 收不回来 |

### 依赖变了

合并或撤销之后，`uv sync --check` 显示 outdated，就是依赖变了。这时别直接跑 `uv sync`，也别跑 `uv run`（它会自动装依赖）：工作台开着的时候，正在用的文件可能删不掉，装到一半停下，工作台就起不来了。按这个顺序：

1. 跑下面「恢复 data/」的 A：先停用看门狗，再停服务。看门狗用的是同一个 `.venv`，不停用的话 3 分钟内又会把工作台拉起来。
2. 关掉用着工作台 MCP 的 Claude 窗口，它用的也是这个 `.venv`。
3. 跳过 B，跑 C：`uv sync`、启动、启用看门狗。是退回旧版的话，最后照上面第 6 步看一眼。

`uv sync` 报「拒绝访问」（failed to remove file），就是还有程序占着 `.venv`。先别往下做，关掉它，把 `.venv` 清空，再从 C 的第一行接着做。只再跑一次 `uv sync` 不够：失败那次已经删掉了一部分，uv 可能以为装好了，其实一启动就报错。清空重装后第一次启动比平时慢，C 里查 health 连不上，就等半分钟再查一次。

```powershell
Get-Process | Where-Object { $_.Modules.FileName -like "$PWD\.venv\*" } | Select-Object Id, ProcessName, StartTime   # 谁占着；关到什么都不显示
uv venv --clear                                                     # 清空 .venv，C 里的 uv sync 会整个重装；也报「拒绝访问」就是还没关干净，关掉再跑
```

### 恢复 data/

计划任务 Workbench-Watchdog 每 3 分钟看一次，工作台没开就把它拉起来。所以只结束进程停不住，拷到一半它又开了，数据库可能会坏。要先停用它，拷完再启用。用着工作台 MCP 的 Claude 窗口也先关掉，它也会写 `data/`。还要避开每天早上 8:30 起的雷达抓取，它会写 `data/radar.db`。

退代码的第 1、2 步先做完，第 3 步往后不用做（依赖在下面 C 里装）。然后在同一个窗口里按顺序跑：

```powershell
# A. 停
Disable-ScheduledTask -TaskName Workbench-Watchdog                  # 报「拒绝访问」就用管理员身份开 PowerShell
Stop-ScheduledTask -TaskName Workbench-Watchdog                     # 正好在跑的那一次也停掉
(Get-ScheduledTask -TaskName Workbench-Watchdog).State              # 是 Disabled 才往下做
$id = (Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8790 -State Listen).OwningProcess
Stop-Process -Id $id
Start-Sleep 3
Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction Ignore  # 什么都没显示才算停了

# B. 拷
$keep = "$HOME\备份\workbench-data-$(Get-Date -Format yyyyMMdd-HHmmss)"
Copy-Item -Recurse data $keep                                       # 现在这份先整个留着，拷错了还能回来（里面有密钥，确认没事后删掉）
$from = "$HOME\备份\workbench\<日期>"                               # 每日备份；用合并前复制的那份就写它的路径
Remove-Item data\*.db-*                                             # 旧库没写完的日志，留着会被写进换回来的库里
Copy-Item -Recurse -Force "$from\*" data                            # 是 "$from\*"，不是 $from，不然会多套一层文件夹

# C. 装依赖，起来，再启用看门狗
uv sync                                                             # 依赖没变就什么都不动；报「拒绝访问」就停在这里，看上面「依赖变了」
Remove-Item Env:WORKBENCH_TEST_DIR -ErrorAction Ignore
powershell -NoProfile -ExecutionPolicy Bypass -File autostart.ps1
Start-Sleep 10
Invoke-RestMethod http://127.0.0.1:8790/api/health                  # status 是 ok；是 degraded 就看 checks 和 config 里写的哪项不对。再打开页面核对记录
Enable-ScheduledTask -TaskName Workbench-Watchdog
(Get-ScheduledTask -TaskName Workbench-Watchdog).State              # 是 Ready（正好在跑是 Running）才算启用回来
Get-ScheduledTaskInfo -TaskName Workbench-Watchdog                  # NextRunTime 在 3 分钟以内；过了那个点再跑一次，LastRunTime 会变
```

每日备份里没有 `.env`（密钥）、日志和图片，这些用 `data/` 里现有的，不会被覆盖。

### 合并前复制 data/

跑上面的 A，再跑 B 的前两行（`$keep` 那份就是），最后跑 C。C 做完再合并。

## Checks

`python tools/check_quick.py` is the fast check (about a minute): syntax, node tests, and pytest without the browser, end-to-end and slow tests. Its last line lists what it skipped. Run the full `python tools/check.py` before merging. On Windows both queue machine-wide (one full, two quick at a time; `--wait <seconds>` caps the wait) and run at below-normal priority. Exit code 75 means no turn came up, so nothing was checked: neither a pass nor a failure. Wrap other heavy commands with `python tools/check_slot.py full|quick -- <command>`.
After changing a page, run `node tools/check_one_screen.mjs` (every page must fit one screen on desktop and phone) and `node tools/feature_inventory.mjs` (feature inventory check for `#/`, against test server 8791; both are also run by `python tools/check.py` when `web/` changes).
After a big change, run `powershell -File tools/review.ps1 -Url http://127.0.0.1:<port>`: Bandit, Semgrep, pip-audit, gitleaks and axe accessibility (`tools/a11y_check.mjs`). It reports counts and locations only, and tells you how to install any missing tool. Record reviewed false positives with `# nosec Bxxx -- reason`, `.gitleaksignore`, or `KNOWN` in the a11y script.
Once per clone, run `git config core.hooksPath tools/hooks` so a plain `git push` runs the same personal-data scan as `tools/publish.sh` (`tools/scan_private.sh`; it needs `data/publish-blocklist.txt` and reports file and line only).

## License

MIT
