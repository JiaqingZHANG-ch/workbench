# 「学习」页重做：8 周大模型路线 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把「AI 学习」「编码课」合成一个工作台自己的「学习」页（`#/learn`），照 8 周路线排；全站只有一个「下一步」；嵌进来的训练地图、网状图、练习页退场；全站一律白底。

**Architecture:** 路线正本是库里的 `04-AI学习/学习路线.md`（按周写）。`route.py` 解析它、合上三本进度账（`code-course.json`、`前线训练地图进度.json` 的 done、新的 `data/route-checks.json`），算出每周、下一步、今天这 2 小时、编码能力；`/api/route` 交给前端，MCP `learning_route` 交给清晨排程。前端新页 `web/pages/learn.js` 只读这一个接口。

**Tech Stack:** Python 3 + FastAPI（`src/workbench/`），原生 ES module 前端（`web/`），pytest。

**Spec:** `docs/superpowers/specs/2026-11-28-learn-8weeks-design.md`（执行的人两份都要读）。样稿：`.impeccable/mocks/learn/learn-light.html`（被 .gitignore 忽略，只在本机，照它的结构和颜色做）。

## Global Constraints

- 仓库：`U:/Obsidian/AI工作空间/项目/workbench`，分支 french-rules。测试：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`（开工前 456 passed、8 xfailed）。
- 改了 Python 要重启服务：停掉命令行含 `-m workbench`（不含 mcp）的 python 进程，再 `Start-Process powershell.exe -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','U:\Obsidian\AI工作空间\项目\workbench\autostart.ps1'`。
- 提交只用明确路径；`docs/handoff/` 永不 add。另一个会话（local_384a6066，健身/课程一屏改版）在改 `web/pages/gym.js`、`train.js`、`review.js`、`course.js`、`web/style.css`、`web/dark.css`：这些文件本计划不碰（Task 9 删 dark.css 前要先和它对好）。
- 周头格式：`## 第N周 ｜ 标题 ｜ YYYY-MM-DD`；目标行：`目标：…`；步只认 `- code:` `- ai:` `- wf:<id> 说明（分钟）` `- iv:<id> 说明（分钟）`。
- 默认分钟：`code` 60、`ai` 25；课笔记属性区 `min` 覆盖。今天这 2 小时：周一到周五 120 分钟，周六周日 240 分钟。
- 「这周」按进度算不按日期；页面不出现「落后」「没完成」「逾期」这类字。
- 颜色：编码青 `#0891B2`、原理紫 `#7C3AED`、Wayfinder 绿 `#4D7C0F`、面试橙 `#B45309`；底 `#F5F5F7`、卡 `#FFF`、字 `#1D1D1F / #45454D / #73737C`、空轨 `#E4E4EA`；卡片阴影 `0 1px 2px rgba(0,0,0,.04),0 10px 28px -18px rgba(0,0,0,.22)`，圆角 22px。
- 一屏：1440×900 和 390×844 下 `#/learn` 和主页都不出现页面滚动；放不下的收成「还有 n 项」点开看。
- 新中文界面文字都在 `web/i18n.js`（法语）和 `web/i18n-en.js`（英语）里加翻译；更具体的模板放在更宽的模板前面（第一个匹配的生效）。导航名：学习 / Apprendre / Learn。
- 改库里文件前先加载 `obsidian:obsidian-markdown` 技能；程序读的文件（路线笔记、课笔记、`给日程助手的话.md`）保持程序认的格式。不往真实数据库或库里写假数据。
- 不在内置浏览器里打开 `/map/`、`#/map`；永远不写 `jiaqing-fde-map-v1`。
- 课程 JSON 和课件只读；不删任何课笔记和进度记录。

## Review Focus

1. 路线笔记里有步写在第一个周头之前、或周头写错（半角 `|`、少日期）：不能整页白屏，这些步进 `stray`，页面照常画。→ Task 1 `test_steps_before_first_week_are_stray`、`test_week_header_accepts_ascii_bar`。
2. 当前周剩下的步全是「待补」（课还没写）：下一步要跳到下一周的第一个可做步，「这周」跟着走，不卡住。→ Task 1 `test_next_skips_unready_into_next_week`。
3. `route-checks.json` 被手改坏或不存在：当空的读，打勾照常能写。→ Task 1 `test_bad_checks_file_reads_as_empty`。
4. 地图 HTML 已归档后打开不在路线里的老周课（第 02、03 周）：照常能上课，只是没视频；不能 503。→ Task 3 `test_week_note_opens_without_map`。
5. 周六日今天这 2 小时凑 240、而剩下的步不够：给剩下的全部，不报错；全部走完时 `today` 为空列表。→ Task 1 `test_today_weekend_budget_and_runs_out`。

---

### Task 1: 路线按周解析和计算（route.py）

**Files:**
- Modify: `src/workbench/route.py`（整份重写）
- Modify: `src/workbench/code_course.py`（`list_all` 每课多给 `min`）
- Modify: `src/workbench/lessons.py`（`get` 多给 `min`）
- Test: `tests/test_route.py`（旧的按段测试改成按周）

**Interfaces:**
- Consumes: `code_course.list_all(cfg, exps) -> [{"id","title","status","level", "min"?}]`，`lessons.get(lid, cfg) -> {"title", "min"?, ...}`，`lessons._done(cfg) -> {id: True}`，`exps`（`practice.list_all` 的结果，每项有 `"done": bool`）。
- Produces:
  - `route.checks_path(cfg) -> Path`：`Path(cfg.db_path).with_name("route-checks.json")`
  - `route.toggle(cfg, sid: str, day: date) -> bool`：有就删、没有就记 `{sid: day.isoformat()}`，返回之后是不是打了勾；`sid` 不是路线里的 wf/iv 步抛 `KeyError`。
  - `route.status(cfg, exps, today: date | None = None) -> dict`，返回：
    ```
    {"weeks": [{"n", "title", "start", "goal", "steps", "done", "total", "min_plan", "min_done",
                "by_kind": {"code": [已做分钟, 计划分钟], "ai": [...], "wf": [...], "iv": [...]}}],
     "steps": [...所有周的步按顺序摊平...], "stray": [课号...], "done", "total",
     "next": 步 | None, "week": 当前周号 | None, "stuck": bool, "missing": [课号], "dup": [课号],
     "today": [步...], "budget": 120 | 240,
     "code": {"passed", "total", "labs", "levels": [{"n", "passed", "total"}]}}
    ```
    每一步：`{"kind","id","title","week","min","ready","done","href","note"(wf/iv 的说明，其余 ""),"tag"("面试题型" 或 "")}`。wf/iv 的 `href` 为 `""`、`ready` 恒为真。
    没有路线文件时返回 `{"error": ..., "weeks": [], "steps": [], "stray": [], "done": 0, "total": 0, "next": None, "week": None, "stuck": False, "missing": [], "dup": [], "today": [], "budget": 120, "code": {"passed": 0, "total": 0, "labs": 0, "levels": []}}`。

- [ ] **Step 1: 写失败的测试**（沿用现有 `world` fixture，`code` 字典的值改成 `{"status":…, "level":…}`，再加一个 `checks` 写文件的帮手）

```python
NOTE = """# 学习路线
说明
## 第1周 ｜ 让模型跑起来 ｜ 2026-11-30
目标：本机和云端各跑通一次
- code:py01 print
- ai:p2
- wf:w1-read 读懂调本地模型那段（90）
## 第2周 ｜ 看懂 Transformer ｜ 2026-12-07
目标：看懂在算什么
- code:py60
- iv:w2-pitch 用法语讲 1 分钟（30）
"""

def test_weeks_parse_title_goal_minutes(world):
    c, code, done, write = world   # py01 passed（第1级），py60 new（第6级），p2 写好没学
    write(NOTE)
    out = route.status(c, [], date(2026, 11, 30))
    w1, w2 = out["weeks"]
    assert (w1["n"], w1["title"], w1["start"], w1["goal"]) == (1, "让模型跑起来", "2026-11-30", "本机和云端各跑通一次")
    assert [s["min"] for s in w1["steps"]] == [60, 25, 90]
    assert w1["min_plan"] == 175 and w1["min_done"] == 60 and w1["by_kind"]["code"] == [60, 60]
    assert w1["steps"][2]["note"] == "读懂调本地模型那段" and w1["steps"][2]["href"] == ""
    assert w2["steps"][0]["tag"] == "面试题型"

def test_note_min_overrides_default(world): ...       # lessons.get 返回 {"title":..,"min":40} → 该步 min == 40
def test_next_is_first_ready_undone_and_sets_week(world): ...  # 上面的 NOTE：next.id == "p2"，week == 1
def test_next_skips_unready_into_next_week(world): ... # 第1周只剩一个没写的 ai 步：next 落到第2周第一步，week == 2，stuck False
def test_wf_done_comes_from_checks(world): ...        # checks 文件 {"w1-read": "2026-11-30"} → 该步 done
def test_bad_checks_file_reads_as_empty(world): ...   # checks 文件写成 "{坏" → 不抛错，wf 步 done False；toggle 之后文件是合法 JSON
def test_toggle_flips_and_rejects_unknown(world): ... # toggle 两次回到 False；toggle("py01") 和 toggle("nope") 都抛 KeyError
def test_steps_before_first_week_are_stray(world): ...# "- code:py01\n## 第1周 ｜ 甲 ｜ 2026-11-30\n- ai:p2\n" → stray == ["py01"]，steps 只有 p2
def test_week_header_accepts_ascii_bar(world): ...    # "## 第1周 | 甲 | 2026-11-30" 也认
def test_today_weekday_fills_120(world): ...          # 下一步起分钟 60,25,90 → 周一 today 取前三个（60<120 加 25，85<120 加 90，停）
def test_today_weekend_budget_and_runs_out(world): ...# 周六 budget == 240，剩下的全给；全部做完时 today == [] 且 next is None
def test_code_ability_counts_route_lessons_and_labs(world): ...  # exps=[{"done":True},{"done":False}] → labs == 1；passed/total 只数路线里的 code 步；levels 按级号分
def test_duplicate_id_counts_once(world): ...         # 同一课号第二次出现进 dup，不进 steps
def test_missing_file_has_full_empty_shape(world): ...# 不写文件 → error 有值，其余键齐全如 Interfaces 所列
```

- [ ] **Step 2: 跑测试确认失败** — `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_route.py`，期望 FAIL（`weeks` KeyError / `checks_path` 不存在）。

- [ ] **Step 3: 重写 `route.py`**
  - 正则：周头 `^## 第(\d+)周\s*[｜|]\s*(.+?)\s*[｜|]\s*(\d{4}-\d{2}-\d{2})\s*$`；目标 `^目标[：:]\s*(.+)$`；步 `^- (code|ai|wf|iv):([A-Za-z0-9-]+)\s*(.*)$`；wf/iv 的分钟取说明末尾 `[（(](\d+)[）)]`，没写按 30，说明去掉这对括号。
  - 第一个周头之前的步进 `stray`；同一课号只算第一次，后面的进 `dup`。
  - code 步：`ready` = 课在 `list_all` 里；`done` = status == "passed"；`tag` = 级是第 6 或第 7 级时 "面试题型"；`min` = 课的 `min` 或 60。ai 步沿用现有 try/except；`min` = 课的 `min` 或 25。wf/iv：`done` = sid 在 checks 里。
  - `next` = 摊平顺序里第一个 `ready and not done`；`week` = 它的周号；`stuck` 同现在。
  - `today`：`budget` = 240 if `today.weekday() >= 5` else 120（`today` 缺省 `date.today()`）；从 `next` 开始按顺序取 `ready and not done` 的步，累计分钟 < budget 时继续加。
  - `code.levels`：路线里 code 步按 `level` 文件夹名里的数字分组，`[{"n", "passed", "total"}]` 按 n 升序。
  - checks 读不出来（不存在、JSON 坏、不是 dict）当 `{}`；`toggle` 写回用 `json.dumps(..., ensure_ascii=False, indent=1)`。
  - 模块 docstring 改成新格式的说明（四种步、周头、默认分钟）。
- [ ] **Step 4: `code_course.list_all` 每课加 `"min": int(fm["min"])`（能转成正整数才给，否则不给）；`lessons.get` 返回里加 `"min"`（同样规则，没有为 `None`）。** 各加一条测试：`test_list_all_reads_min`（tests/test_code_course.py）、`test_get_reads_min`（tests/test_lessons.py）。
- [ ] **Step 5: 跑测试确认通过** — 同 Step 2 的命令加上 `tests/test_code_course.py tests/test_lessons.py`，期望全 PASS；再跑整套，期望除 `test_mcp_tools` 里 learning_route 相关外都过（那条 Task 8 改）。如果 learning_route 那条也过了就更好。
- [ ] **Step 6: 提交** — `git add src/workbench/route.py src/workbench/code_course.py src/workbench/lessons.py tests/test_route.py tests/test_code_course.py tests/test_lessons.py`，`git commit -m "feat(route): 学习路线按周算，加 wf/iv 打勾、今天这 2 小时和编码能力"`。

### Task 2: 路线接口和打勾接口

**Files:**
- Modify: `src/workbench/api.py`（`/api/route` 附近）
- Test: `tests/test_route.py`（接口测试用 `TestClient`，照 `tests/test_lessons.py::test_lesson_api` 的写法 monkeypatch `load_config`）

**Interfaces:**
- Consumes: `route.status`、`route.toggle`（Task 1）。
- Produces: `GET /api/route` → `route.status(cfg, _exps())`；`POST /api/route/check/{sid}` → `{"id": sid, "done": bool}`，不是路线里的 wf/iv 步回 404；成功后 `events.publish("map")`；读写失败（OSError）回 503。

- [ ] **Step 1: 写失败的测试** `test_check_api_toggles_and_404`：POST 两次 `w1-read`，第一次 `done is True`、第二次 `False`；POST `py01` 回 404。
- [ ] **Step 2: 跑测试确认失败**（405/404 不对）。
- [ ] **Step 3: 在 `api.py` 加 `api_route_check(sid: str)`**，错误信息用中文（「路线里没有这一步」「路线笔记暂时读写不了，等一下再试」）。
- [ ] **Step 4: 跑 `tests/test_route.py` 确认通过。**
- [ ] **Step 5: 提交** `git add src/workbench/api.py tests/test_route.py` → `feat(api): 学习路线 wf/iv 打勾`。

### Task 3: 课页离开地图也能跑 + 「全部课」目录

**Files:**
- Modify: `src/workbench/lessons.py`（`_skeleton`、`get`；新增 `catalog`；删掉 `with_topics`、`_lesson_node`）
- Modify: `src/workbench/api.py`（新增 `GET /api/lessons/catalog`）
- Test: `tests/test_lessons.py`（删 4 条 with_topics 测试：`test_no_topic_folder_keeps_graph`、`test_each_topic_lesson_is_its_own_node`、`test_links_cross_topic_folders`、`test_bad_topic_note_does_not_break_graph`；加下面的）

**Interfaces:**
- Produces: `lessons.catalog(cfg) -> list[{"line": str, "name": str, "lessons": [{"id", "title", "done": bool}]}]`：每个带 `_topic.md` 的文件夹一组（组按文件夹名排，组内按 `_num`），所有 `第NN周` 文件夹合成最后一组 `{"line": "weeks", "name": "早先的周课"}`（按课号里的周和天排）。标题取属性区 `title`，没有用课号。`_` 开头的文件不算课。`GET /api/lessons/catalog` 返回它，OSError 回 503。
- `lessons.get` 在地图文件不存在时：笔记属性区有 `week` 就当周课（`week=int(fm["week"])`、`line=ai_graph._default_line(week)`、视频走 `_fm_video`）；有 `_topic.md` 照旧；都没有才 NotReady。

- [ ] **Step 1: 写失败的测试**
  - `test_week_note_opens_without_map`：删掉 fixture 的 `m.html`，笔记属性区写 `week: 2`、`title: 先读最后一行`、`video: abc`、`video_t: 103` → `get("w2d1")["week"] == 2`、`["title"] == "先读最后一行"`、`["video"]["yt"] == "abc"`、`["video"]["start"] == 103`。
  - `test_map_missing_is_not_503`：同上但属性区没 `video` → `video is None`，不抛 OSError。
  - `test_catalog_groups_topics_then_weeks`：建一个专题文件夹（`_topic.md` 写 `name: 工作台实战`）放 `b1.md`、`b2.md`，`第02周/w2d1.md`；`done` 里有 `b1` → 两组，第一组 name 工作台实战、课 `[b1 done, b2 not]`，最后一组 name 早先的周课、课 `[w2d1]`。
  - `test_catalog_api`：`GET /api/lessons/catalog` 200，返回上面的结构。
- [ ] **Step 2: 跑测试确认失败。**
- [ ] **Step 3: 实现。** `_skeleton` 里地图 `not p.is_file()` 时直接 `raise NotReady`（get 里已有 `except NotReady: raw = None`）；`get` 里先读笔记再判断「周课 / 专题 / 都不是」。`catalog` 复用 `_topic`、`_front`、`_num`、`_done`。删 `with_topics`、`_lesson_node`（它们只被 `/api/ai-graph` 用，Task 7 删那个接口；本任务里先把 `/api/ai-graph` 里的 `with_topics` 调用一起拿掉，接口留到 Task 7 整个删）。
- [ ] **Step 4: 跑 `tests/test_lessons.py` 和整套确认通过。**
- [ ] **Step 5: 提交** `git add src/workbench/lessons.py src/workbench/api.py tests/test_lessons.py` → `feat(lessons): 地图不在也能上课；全部课目录`。

### Task 4: 写新路线笔记、归档旧版、补周课属性区、第 1 周新课

**Files（库里，不进 git）:**
- Create: `_归档/2026-11-学习路线改版/04-AI学习/学习路线.md`（旧版原样挪过去）
- Rewrite: `04-AI学习/学习路线.md`
- Modify: 路线里每节 `w` 课笔记的属性区（`04-AI学习/AI学习课/第NN周/wNNdN.md`）
- Create: `04-AI学习/编码课/第12级/_级.md`、`04-AI学习/编码课/第12级/py107.md`、`AI工作空间/项目/练习场/py107-1-…/`…（3 个实验）

**Interfaces:**
- Produces: 新路线笔记，课号定为：
  - 新 AI 课放 `AI学习课/AI原理与编排/`：p11 分词和采样温度（W2）、p12 切块·混合检索·重排（W3）、p13 ReAct 是什么（W4）、p14 框架替你做了什么、p15 RAG/微调/Agent 各在什么时候用（W6）、p16 部署面试题（W7）、p17 Dify 和 Coze（W8）。
  - 新编码课：py107 本机用 Ollama 跑小模型（第 12 级，W1）；py108 多头、py109 位置编码、py110 残差（第 11 级，W2）；py111 LangChain 版 RAG、py112 LangGraph 版 Agent（第 12 级，W6）；py113 Docker 打包（第 12 级，W7）。
  - 本计划只写 py107（11-30 前要用）；其余新课照设计「提前一周写好」，不在本计划里，路线里先占位（`route.py` 当「待补」跳过）。

- [ ] **Step 1: 加载 `obsidian:obsidian-markdown` 技能。** 把旧 `学习路线.md` 原样挪到归档路径（保持相对路径），不改名。
- [ ] **Step 2: 写新 `学习路线.md`**：开头几行给人看的说明（四种步怎么写、默认分钟、`wf/iv` 在学习页上打勾），然后 8 个周头，日期 2026-11-30、12-07、12-14、12-21、12-28、2027-01-04、01-11、01-18，标题和目标照设计「8 周内容」表，课号照表和上面的新课号。每周内顺序：先基本功 code → 原理 ai 与实验 code 交替 → wf 放后半 → 周末的 code（第 6、7 级）和 iv 放最后。wf/iv 的 id 用 `w<周>-<词>`（如 `w1-read`、`w3-eval`、`w3-pitch`）。
- [ ] **Step 3: 校验每周分钟**：
  ```
  .venv/Scripts/python.exe -c "from workbench import route; from workbench.config import load_config; s=route.status(load_config(), []); print([(w['n'], w['min_plan'], w['total']) for w in s['weeks']], s['stray'], s['dup'], s['next']['id'])"
  ```
  期望：8 周，每周 `min_plan` 在 1000–1150 之间（不够就加大 wf 分钟或加一步 `wf:wN-redo 回头重做本周卡住的实验（60）`），`stray`、`dup` 都是空的，`next` 是 `py11`。
- [ ] **Step 4: 补周课属性区**：在 scratchpad 写一个一次性脚本（不进仓库），对路线里每个 `^w\d+d\d+$` 的 ai 步：从地图 HTML 读 `ai_graph.raw_lessons`，把缺的 `week`、`title`、`video`、`video_t`、`video_title`、`video_ch` 插进笔记属性区 `id:` 那行下面；已有的键不动；值里的 `: ` 换成 `：`、去掉换行（`_front` 只认单行、不去引号，所以不加引号）。先 dry-run 打印要改的文件和键，再真写。
- [ ] **Step 5: 校验离开地图也能读**：
  ```
  .venv/Scripts/python.exe -c "import dataclasses; from pathlib import Path; from workbench import route, lessons; from workbench.config import load_config; c=dataclasses.replace(load_config(), map_html=Path('不存在.html')); bad=[s['id'] for s in route.status(c, [])['steps'] if s['kind']=='ai' and s['ready'] and (lambda l: l['week'] and not l['video'])(lessons.get(s['id'], c))]; print('缺视频', bad)"
  ```
  期望：`缺视频 []`（地图里本来就没视频的课除外，逐个看一眼确认是本来就没有）。
- [ ] **Step 6: 写 py107 和第 12 级**：照现有 `编码课/第10级/py93.md` 的属性区和五块（讲给十五岁的你 / 电脑一步步怎么跑 / 常见的错 / 法语关键词 / 先猜后看）写；`_级.md` 属性区 `title: 跑模型、框架和部署`、`about`、`goal`、`project`，正文 `- ` 列出 py111、py112、py113 的标题。3 个实验照现有 `练习场/py93-…` 的结构，`任务.md` 写 `课: py107`。实验不能要求联网下大模型才能检查：检查只验代码结构和对一个假的本地接口的调用（照 py93 对 Claude API 的做法）。
- [ ] **Step 7: 校验 py107** — `.venv/Scripts/python.exe -c "from workbench import code_course, practice; from workbench.config import load_config; ..."` 用 `code_course.get('py107', cfg, exps)` 读出来不抛错；在工作台 `#/code?id=py107` 打开看一眼；3 个实验各跑一次检查，原样应该是红的。
- [ ] **Step 8: 不提交（库里文件）；在 `05-产品开发/开发日志/2026-11-28｜开发日志.md` 记一段「学习路线改成 8 周」。**

### Task 5: 新「学习」页 + 合并导航

**Files:**
- Create: `web/pages/learn.js`、`web/learn.css`
- Modify: `web/app.js`（routes、TITLES、侧栏高亮 `sec`、返回 `up`、`body.map/full` 去掉地图分支、`reloadWhenIdle` 正则）、`web/index.html`（侧栏两项换一项、挂 `learn.css`）、`web/i18n.js`、`web/i18n-en.js`
- Test: `tests/test_i18n.py`（新文字都有翻译，现有测试会查）

**Interfaces:**
- Consumes: `GET /api/route`（Task 1/2 的形状）、`POST /api/route/check/{sid}`、`GET /api/lessons/catalog`；`web/ui.js` 的 `el`、`getJson`、`postJson`、`openModal`、`closeModal`、`failNote`、`ring`；`app.js` 的 `live`。
- Produces: `#/learn` 页；`render(root, alive, q)`；`routes['/learn'] = 'learn'`、`TITLES.learn = '学习'`；侧栏一项 `<a href="#/learn" data-r="learn" style="--c:var(--m-ai)">`（图标沿用原「AI 学习」那颗星），去掉 `data-r="map"`、`data-r="code"` 两项。
- 导航规则：`lesson` → 高亮 learn、返回「← 学习」；`code?id=` → 高亮 learn、返回「← 学习」；`code?lv=` → 返回「← 编码课」(`#/code`)；`code`（路线图）→ 返回「← 学习」。`#/map`、`#/practice`（任何参数）→ `location.replace('#/learn')`。

- [ ] **Step 1: 照样稿搭页面结构**（读 `.impeccable/mocks/learn/learn-light.html`），数据全部来自 `/api/route`：
  - 顶栏：「学习 · 第 {week} 周 / 8 · {goal}」+ 胶囊「本周 {done}/{total}」「到 {结束日}」（结束日 = 周开始 + 6 天，只作参考）+ 右上「全部课」按钮。
  - 「下一步」：课名；三步小卡（code：看视频 → 先猜后看 → 实验；ai：看视频 → 读讲解 → 过关题；wf/iv：只显示说明）；今天这 2 小时时间条（`today` 每步一段，宽度按分钟、颜色按类，段上写课名缩写和分钟）；按钮「开始 →」指 `next.href`（wf/iv 的按钮是「做完了 ✓」，调打勾接口）；这周进度圆环（`min_done/min_plan`）。
  - Wayfinder 块：当前周的 wf 步，每步一个可点的勾。
  - 本周清单：每步一行（颜色点、标题、`tag` 小标签、分钟、勾），当前步高亮；放不下的收成「还有 n 项」→ 弹层列全部。行数由可用高度决定（在 `ResizeObserver` 里算能放几行），保证不滚动。
  - 右列：8 周进度弧（每周一段，已走完的实色、当前周带外圈；点一周弹出那一周的全部步）；编码能力（`code.passed`/`code.total` 课 · 实验 `code.labs`，每级一根小柱 `passed/total`，点了去 `#/code`）；这周同心圆环（4 圈，`by_kind` 各类 已做/计划，图例写小时，保留一位小数）。
  - 手机（`max-width: 760px`）：8 个小环一排 → 「下一步」卡 → 编码能力和同心环两小块并排 → 清单露 4–5 项 +「这周还有 n 项 →」。
  - 实时：`live(['map'], 重拉 /api/route 并重画)`。
  - 「全部课」弹层：`/api/lessons/catalog` 按组列，每课一个链接 `#/lesson?id=`，学过的带 ✓；弹层内部可以滚，页面不滚。
  - 没有路线文件（`error`）：显示那句 error，不白屏。`stuck`：「下一步」块写「剩下的课还没写好」并列出 `missing`。走完：写「8 周走完了」。
- [ ] **Step 2: `learn.css`** 用 Global Constraints 的颜色和阴影，变量挂在 `body[data-m=learn]` 下；不用 backdrop-filter、不放循环动画。
- [ ] **Step 3: 改 `app.js`、`index.html`、i18n**（上面的导航规则）。
- [ ] **Step 4: 验证** — 重启服务后：
  - `~/.claude/skills/impeccable/scripts/impeccable shot "http://localhost:8790/#/learn" --viewport 1440x900,390x844 --out .impeccable/review/learn` 两张都看一眼，和样稿对比；
  - 内置浏览器打开 `#/learn`，`javascript_tool` 跑 `document.scrollingElement.scrollHeight <= innerHeight` 两种尺寸都为 `true`；点一个 wf 勾、再点一次取消，`data/route-checks.json` 跟着变；点「全部课」能打开、能关；`#/map` 自动跳到 `#/learn`；控制台无报错；切法语界面看一眼没有漏翻。
  - 整套 pytest 通过。
- [ ] **Step 5: 提交** `git add web/pages/learn.js web/learn.css web/app.js web/index.html web/i18n.js web/i18n-en.js` → `feat(web): 学习页（8 周路线）并合并 AI 学习和编码课入口`。

### Task 6: 课页接到路线：返回、下一步、AI 课实验

**Files:**
- Create: `web/practice-card.js`（把 `web/pages/practice.js` 里的 `card` 及它用到的 `say`、`line`、`CODE` 原样挪过来并导出 `card`）
- Modify: `web/pages/lesson.js`、`web/pages/code.js`（import 改成 `../practice-card.js`）
- Modify: `web/i18n.js`、`web/i18n-en.js`

**Interfaces:**
- Produces: `lesson.js` 导出 `async function routeNext(): Promise<[string, string]>` —— 读 `/api/route`，有 `next` 返回 `[\`下一步：${next.title} →\`, next.href || '#/learn']`，否则 `['← 学习', '#/learn']`；读不到也返回 `['← 学习', '#/learn']`。`quiz()` 的 `back` 参数默认改成这个函数（过关之后再调用它），编码课页同样传它。

- [ ] **Step 1: 改 `lesson.js`**：读课失败时的链接、`quiz` 默认返回都改成「← 学习」`#/learn`；删掉「去训练地图打怪 →」；`follow()` 里的练习链接和非 follow 课都改成：`/api/practice` 里 `x.lesson === l.id` 的实验，在课页最下面放一节「可选：动手练」，每个实验一张 `card(x, i, false, { tutor: true })`，说明一行「做不做都不影响过关，做对了算进编码能力」。没有实验就不放这一节。
- [ ] **Step 2: 改 `code.js`**：过关后的「下一课」按钮和 `quiz` 的 `back` 都用 `routeNext()`；`kc-next`（第 136 行附近按级算的「正在学」链接）保留不动——它只在路线图页用。
- [ ] **Step 3: 验证** — 浏览器打开一节有实验的 AI 课（`练习场` 里 `课:` 写了 AI 课号的，比如 b 或 m 开头的课），实验卡能展开、「检查」能跑；打开 `#/code?id=py11`，顶栏是「← 学习」；在 devtools 里手动调 `routeNext()`（`await (await import('/pages/lesson.js')).routeNext()`）返回路线的下一步。整套 pytest 通过。
- [ ] **Step 4: 提交** `git add web/practice-card.js web/pages/lesson.js web/pages/code.js web/i18n.js web/i18n-en.js` → `feat(web): 课页返回学习、下一步跟路线走、AI 课实验放进课页`。

### Task 7: 主页 AI 卡换成路线卡，停用地图、网状图、练习页

**Files:**
- Modify: `web/pages/today.js`（`drawAI` 只吃 `/api/route`；去掉 `globe`、`aiLines`、`/api/ai-graph` 和 `/api/map/progress` 的加载）、`web/home.css`（删 `.ai-globe`、`.ai-paths` 等不再用的规则，路线卡样式）、`web/golinks.js`（`#/map` → `#/learn`，字「去学习 →」）
- Delete: `web/pages/map.js`、`web/pages/practice.js`、`web/map-practice.js`、`web/globe.js`、`web/ai-graph.css`（`index.html` 里那行 link 一起删）
- Modify: `src/workbench/api.py`（删 `/api/ai-graph`、`/map/`）、`src/workbench/code_course.py`（删 `with_levels`）
- Modify tests: `tests/test_map.py`（删 `/map/` 相关的测试，文件空了就删文件）、`tests/test_code_course.py`（删 with_levels 测试）、`tests/test_golinks.py`（期望改成 `#/learn`）；`tests/test_ai_graph.py` 保留（`ai_graph.py` 还被 `lessons` 用，不删）

**Interfaces:**
- Consumes: `/api/route`（Task 1）。
- 主页 AI 卡内容：「第 {week} 周 / 8」、`weeks[week-1].goal`、「下一步」链接到 `next.href`、这周进度 `done/total` 小条；走完写「8 周走完了」；还占原来那格，主页仍一屏。

- [ ] **Step 1: 先改测试**：`test_golinks` 期望 `#/learn`；删掉上面列的测试。跑一次，golinks 那条应当 FAIL。
- [ ] **Step 2: 改 `golinks.js`、`today.js`、`home.css`；删文件和接口。** 全库搜一遍确认没有残留引用：`grep -rn "globe\|ai-graph\|map-practice\|pages/map\|pages/practice\|#/map\|#/practice\|with_levels\|with_topics" web src tests`，期望只剩 `app.js` 里把旧链接跳到 `#/learn` 的那一处。
- [ ] **Step 3: 验证** — 整套 pytest 通过；重启服务，`impeccable shot "http://localhost:8790/#/" --viewport 1440x900,390x844 --out .impeccable/review/home-route` 看主页一屏、AI 卡显示第 1 周和 py11；点「下一步」进 `#/code?id=py11`。
- [ ] **Step 4: 提交** 用明确路径 add 改动和删除的文件（`git add -u web/pages/map.js ...` 逐个列出）→ `feat: 主页路线卡；停用训练地图、网状图、练习页`。

### Task 8: MCP、规则和给日程助手的话

**Files:**
- Modify: `src/workbench/mcp_server.py`（`learning_route`、`learning_progress`）
- Test: `tests/test_mcp_tools.py`
- 库里：`07-个人档案/AI记忆/我的规则.md`（用 workbench MCP `remember`）、`01-每日/给日程助手的话.md`

**Interfaces:**
- `learning_route()` 返回 `{"week": {"n","title","goal","start"} | None, "today": [{"kind","id","title","min"}], "budget": 120|240, "next": {"kind","id","title"} | None, "done", "total", "stuck", "missing"}`（有 error 时带 `error`）。docstring：清晨排程用；日程里写「学习路线：<today 第一步标题>（<课号>）（2 小时）」，周六日 4 小时、可拆两段，早上 8:00 以后放；next 为 None 且 stuck 为 false 才是走完了。
- `learning_progress()` 改成读路线：`{"week", "goal", "done", "total", "code": route 的 code 块}`；不再读地图 `summary`。
- 查过：`chat.py`、`memory_digest.py`、`tutor.py` 都不读地图进度（`memory_digest` 读的是 `学习记录.md`），不用改。

- [ ] **Step 1: 写失败的测试** `test_learning_route_has_week_and_today`、`test_learning_progress_reads_route`（monkeypatch `route.status` 返回固定结构，断言上面的键和值）。
- [ ] **Step 2: 跑确认失败；Step 3: 实现；Step 4: 跑 `tests/test_mcp_tools.py` 和整套通过。**
- [ ] **Step 5: 提交** `git add src/workbench/mcp_server.py tests/test_mcp_tools.py` → `feat(mcp): learning_route 给周和今天这几步，learning_progress 读路线`。
- [ ] **Step 6: 规则** — 先读 `我的规则.md`，调 `remember`，把「每天留 1 小时走学习路线」那条原文放进 `replaces`，新文字：「工作日 2 小时、周末约 4 小时走学习路线（8 周大模型路线），早上 8:00 以后放」；规则 ② 里路线的说明同样替换。
- [ ] **Step 7: 给日程助手的话** — 加载 obsidian-markdown 技能；把 11-28 那条 1 小时的说法改成：「排程前调 `learning_route` 拿今天这几步；日程里写『学习路线：<第一步标题>（<课号>）（2 小时）』，周末写 4 小时、可拆成两段」，保持文件原有条目写法。

### Task 9: 全站白底

**Files:**
- Modify: `web/index.html`（删 `dark.css` link 和 `theme.js` script、`color-scheme` 保持 `light only`）、`web/home.css`（把 `html:not([data-theme=light])` 的深色规则删掉、`html[data-theme=light]` 那块的值变成默认；底色 `#F5F5F7`、卡片 `#FFF`）、`src/workbench/course_maps.py`（删 `DARK` 和 `with_dark`，`course_map_v5_file` 不再注入）、`web/course-map/index.html`（删 dark.css link）
- Delete: `web/theme.js`、`web/dark.css`、`web/course-map/dark.css`、`tools/dark_css.py`
- Test: `tests/test_course_maps.py`（删 with_dark 测试，加一条：v5 页面返回里不含 `dark.css`、不含 `theme.js`）

- [ ] **Step 0: 先和另一个会话对好**：`git status --short web/dark.css web/style.css`。`dark.css` 还有没提交的改动，就给 local_384a6066 发消息：「我要删 web/dark.css 和 theme.js，全站改白底（用户 11-28 定的）；你那边 dark.css 的改动请先提交或告诉我可以丢」，等它回话再动。不碰 `style.css`。
- [ ] **Step 1: 改测试（course_maps）并确认失败；Step 2: 改代码、删文件；Step 3: 整套 pytest 通过。**
- [ ] **Step 4: 验证** — 全库搜 `data-theme\|dark.css\|theme.js\|dark_css`，期望没有残留；把系统时间当成晚上的情况不用测（已经没有切换逻辑）。`impeccable shot` 主页、学习页、课程页、健身页 1440×900 各一张，都是白底、没有黑块。
- [ ] **Step 5: 提交** 明确路径 → `feat(web): 全站白底，去掉晚上深色`。

### Task 10: 训练地图 HTML 退场

**Files:**
- Modify: `src/workbench/config.py`（`map_html` 缺省时给 `Path("")`）、`data/config.json`（删 `map_html`）
- 库里：`04-AI学习/前线训练地图/前线训练地图.html` → `_归档/2026-11-学习路线改版/04-AI学习/前线训练地图/前线训练地图.html`
- Modify: 库里 `AGENTS.md`「工作台读的文件」：删训练地图那行，加 `04-AI学习/学习路线.md（学习页和清晨排程读它，格式见文件开头）`；`AGENTS变更记录` 顶部追加一行

**Interfaces:**
- `load_config`：`map_html` 不在 `raw` 里时 `Path("")`（`lessons._skeleton` 用 `is_file()` 判断，Task 3 已改）；`Config` 字段位置不动（测试按位置构造）。

- [ ] **Step 1: 写失败的测试** `test_config_without_map_html`（tests 里找 config 相关的测试文件，没有就放 `tests/test_lessons.py`）：写一份不含 `map_html` 的 config.json，`load_config(p).map_html.is_file() is False`，不抛 KeyError。
- [ ] **Step 2: 跑确认失败；Step 3: 改 `config.py`；Step 4: 测试通过。**
- [ ] **Step 5: 归档前核对 done**：记下 `前线训练地图进度.json` 的 done 数和路线 `status` 的 `done`；挪走地图 HTML、改 config、重启服务后再看一遍，两个数都不能变；路线里所有 `ai:` 步 `ready` 不变（和挪之前比）。
- [ ] **Step 6: 改 AGENTS.md 和变更记录（先加载 obsidian-markdown 技能）。**
- [ ] **Step 7: 提交** `git add src/workbench/config.py tests/...` → `chore: 训练地图 HTML 退场，map_html 可缺省`（`data/config.json` 若在 .gitignore 里就不提交，先 `git check-ignore data/config.json` 看）。

### Task 11: 收尾验收

- [ ] **Step 1:** 整套 pytest：期望全过（数量会比 456 变，写明新数字）。
- [ ] **Step 2:** `impeccable shot` 1440×900、390×844：主页、`#/learn`、`#/lesson?id=p1`、`#/code?id=py11`、`#/code`；每张都不滚、白底；对照反目标逐条看：只有一个下一步（主页卡、学习页、过关后按钮、`learning_route` 的 next 是同一课）；晚上不变深色；已学的课在「全部课」里带 ✓。
- [ ] **Step 3:** 开发日志 `05-产品开发/开发日志/2026-11-28｜开发日志.md` 补「学习页重做」一段；`00-首页/知识库日志.md` 顶部记一段归档了什么（旧路线、训练地图 HTML）。
- [ ] **Step 4:** `log_done`（course 写「个人工作台」）；停掉 brainstorm 样稿服务。
