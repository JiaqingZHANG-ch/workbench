# 法语纠错按规则学 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 纠错按规则计数、按规则间隔复习；整段话复习窗口；进步页柱状图；复习技能 `revision-francais`；全站默认只显示法语，翻译按钮选中文 / English。

**Architecture:** 两个 Node 钩子（`fr-log.cjs` 写、`fr-tutor-hook.cjs` 注入和数字数）往纠错本、规则表和工作台 `data/` 下的 jsonl 写数据；`french.py` 读这些文件，加上 `french.db` 里的复习状态，算出规则统计、到期规则、整段话复习和每日错误率；API、MCP、前端和技能都只调 `french.py`。

**Tech Stack:** Node（钩子，`assert` 自测），Python 3 + FastAPI + sqlite3 + pytest，原生 JS 前端（node 跑纯函数测试），Claude Code skill（Markdown）。

**Spec:** `docs/superpowers/specs/2026-11-26-french-rules-design.md`

## Global Constraints

- 跑 Python 测试：`.venv/Scripts/python.exe -m pytest`（uv 启动器坏了）。钩子测试：`node <name>.test.cjs`。
- 钩子目录 `U:/Obsidian/AI工作空间/工具/钩子/` 不在 git 里，只提交工作台仓库。知识库也不在 git 里。
- 测试只用临时目录和环境变量指过去的路径，永远不碰真纠错本、真 `data/`。浏览器验收用桩 fetch，不点会写库的按钮。
- 规则标签写法：`#règle/<slug>`，slug 只含 `[a-zà-ÿ0-9-]`；行尾形式：`- **错句** → **改法**：原因 #règle/<slug>`。
- 规则表 `07-个人档案/法语/法语规则表.md` 一条一行：`- #règle/<slug>：<法语名> ｜ <中文名> ｜ <English name>`，新规则三段都写「待补充」。
- 档位 `LEVELS = (1, 3, 7, 14, 30)`；复习标记超过 90 分钟作废；整段话按第 1、3、7 天复习。
- 工作台数据文件都在 `Path(cfg.db_path).with_name(...)`：`french-words.jsonl`、`french-messages.jsonl`、`french-session`；钩子里写死 `U:/Obsidian/AI工作空间/项目/workbench/data/`，用 `FR_DATA_DIR` 覆盖（测试用）。
- `#règle/prononciation` 不算进错误率。
- 改纠错本格式前先备份到 `U:/Obsidian/AI知识库/_归档/2026-11-法语回填前/07-个人档案/法语/`。
- 动知识库文件前先加载 `obsidian:obsidian-markdown`；程序读的文件不加属性区。做 UI 前先跑 impeccable，画图前读 dataviz。
- 提交信息末尾：`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。

## Review Focus

1. 原话和地道说法里到处是撇号（« j'ai »）：`fr-log` 必须从 stdin 读 JSON（单引号 heredoc），撇号原样存下来。Task 1 测试覆盖。
2. AI 给的 slug 大小写、带空格（`Genre des noms`）：统一成小写连字符，再查规则表。Task 1 测试覆盖。
3. jsonl 有一行坏了（写到一半断电）：跳过那一行，其他照常读。Task 4 测试覆盖。
4. 复习标记留在那里忘了删：超过 90 分钟钩子当作没有，照常数字数、照常完整格式。Task 2 测试覆盖。
5. 一天有字数、没有纠错（说得全对）：错误率是 0，柱子画 0，不是空。只有没字数的日子才是空。Task 4 测试覆盖。

---

### Task 1: `fr-log.cjs` 接收整段话、写标签和 jsonl

**Files:**
- Modify: `U:/Obsidian/AI工作空间/工具/钩子/fr-log.cjs`
- Create: `U:/Obsidian/AI工作空间/工具/钩子/fr-log.test.cjs`

**Interfaces:**
- Produces: `append(input, now = new Date()) -> number`（记了几条错）；`slug(s: string) -> string`。命令行：`node fr-log.cjs <<'EOF' … EOF` 读 stdin；保留旧的 `node fr-log.cjs '<数组>'`。
- 环境变量：`FR_LOG_PATH`（纠错本）、`FR_RULES_PATH`（规则表）、`FR_DATA_DIR`（jsonl 目录）。
- input 两种形状：旧的数组 `[{faux, correct, pourquoi, regle?}]`；新的对象 `{original, naturel, fautes: [...], tr: {zh: {naturel, pourquoi: []}, en: {...}}}`。

- [ ] **Step 1: 写失败测试** `fr-log.test.cjs`（临时目录，三个环境变量指过去）：
  - 对象输入、2 条错、一条 `regle: 'Genre des noms'`：纠错本出现 `## 2026-11-26`、`### 14:20`、`- **tous les fautes** → **toutes les fautes**：faute est féminin #règle/genre-des-noms`；返回 2。
  - 规则表原来没有 `genre-des-noms`：追加 `- #règle/genre-des-noms：待补充 ｜ 待补充 ｜ 待补充`；已有的 slug 不重复追加。
  - `french-messages.jsonl` 多一行，字段 `id, date: '2026-11-26', time: '14:20', original, naturel, fautes, tr`；`original` 里的 `j'ai` 原样。
  - 旧数组输入：照旧写行，不写 `### `，不写 jsonl。
  - 没有 `regle` 的错：行尾没有标签。
  - `slug('Il faut que + subjonctif')` → `'il-faut-que-subjonctif'`。
- [ ] **Step 2:** `node fr-log.test.cjs` → 失败。
- [ ] **Step 3:** 实现。同一天同一时刻再记一段，照样加一个新的 `### HH:MM`。`id` 用 `date + 'T' + time + '-' + 4 位随机`。命令行没参数时读 stdin。
- [ ] **Step 4:** `node fr-log.test.cjs` → `fr-log ok`。
- [ ] **Step 5:** 不提交（不在 git 里）。在开发日志里记一笔。

### Task 2: `fr-tutor-hook.cjs` 数字数、注入规则名单、复习时变轻

**Files:**
- Modify: `U:/Obsidian/AI工作空间/工具/钩子/fr-tutor-hook.cjs`
- Modify: `U:/Obsidian/AI工作空间/工具/钩子/fr-tutor-hook.test.cjs`

**Interfaces:**
- Consumes: 规则表格式、纠错本标签（Global Constraints）。
- Produces: `countWords(prompt) -> number`；`ruleList(noteText, rulesText) -> string`（一行一个 `slug（N 次）`，次数多的在前）；`sessionOn(now = Date.now()) -> boolean`；`main(input)` 仍然返回注入文字或 null。

- [ ] **Step 1: 写失败测试**：
  - `countWords("euh je je veux euh hum parler")` → 3（去掉 euh / hum，连续重复只算一次）。
  - `ruleList` 用两条 `#règle/genre`、一条 `#règle/cet` 的本子 → 第一行 `genre（2 次）`。
  - 法语消息：`main` 之后 `french-words.jsonl` 多一行 `{"date":…,"words":N}`；返回的文字里有 `genre（2 次）`、`<<'EOF'`、`第 N 次`、`#règle/prononciation`、「原因用简单的法语写」。
  - 有 10 分钟前的 `french-session`：返回很短的「复习进行中」提示，不写字数。
  - 标记是 2 小时前的：照常完整格式、照常写字数。
  - 中文消息：返回 null，不写字数。
- [ ] **Step 2:** `node fr-tutor-hook.test.cjs` → 失败。
- [ ] **Step 3:** 实现。RULE 第 4 条改成：用单引号 heredoc 把整段话对象交给 `fr-log.cjs`（字段按 Task 1），每条错写 `regle`（优先用名单里的 slug），原因用简单法语，`tr` 里写中文和英文；已有规则的错在聊天里标「（第 N 次）」；语音转写出来明显不对的词记成 `prononciation`，不确定就不记。读文件失败时名单留空，照常放行。
- [ ] **Step 4:** `node fr-tutor-hook.test.cjs` → `fr-tutor-hook ok`。

### Task 3: 回填旧纠错本，建规则表

**Files:**
- Create: `U:/Obsidian/AI知识库/07-个人档案/法语/法语规则表.md`
- Modify: `U:/Obsidian/AI知识库/07-个人档案/法语/法语纠错本.md`
- Modify: `U:/Obsidian/AI知识库/AGENTS.md`（「工作台读的文件」那条）、`AGENTS变更记录`

- [ ] **Step 1:** 备份纠错本到 `_归档/2026-11-法语回填前/07-个人档案/法语/法语纠错本.md`。
- [ ] **Step 2:** AI 分批读完全部条目，定 20–40 个 slug，写规则表（法语名 ｜ 中文名 ｜ English，都写完整，不留「待补充」）。
- [ ] **Step 3:** 用脚本（`scratchpad/backfill.cjs`，输入「行号 → slug」的映射）给每条加 `#règle/<slug>`，只在行尾追加，不改其他文字。
- [ ] **Step 4: 校验**：备份和新文件逐行比，去掉行尾标签以后完全相同；`^- \*\*` 行里没标签的 ≤ 5 条（真分不了类的）；每个用到的 slug 都在规则表里。
- [ ] **Step 5:** AGENTS.md 那条改成：条目格式 `- **错句** → **改法**：原因 #règle/<slug>`，另读 `法语规则表.md`、`data/french-*.jsonl`；改了要同步 `french.py`。变更记录顶部加一行。

### Task 4: `french.py` 规则统计、每日错误率

**Files:**
- Modify: `src/workbench/french.py`
- Test: `tests/test_french.py`

**Interfaces:**
- Consumes: Task 1 的纠错本格式和 jsonl；规则表。
- Produces:
  - `_read(cfg)` 的每条多两个字段 `regle: str | None`、`msg: bool`（在 `### ` 下面的为 True）；`why` 去掉行尾标签。
  - `rule_names(cfg) -> dict[slug, {"fr","zh","en"}]`
  - `daily(cfg, today, days=30) -> list[{"date","fautes","mots": int|None,"taux": float|None}]`，旧到新，`taux` 保留一位小数。
  - `stats(cfg, today) -> dict`：`{"rules": [{"regle","fr","zh","en","total","weeks": [4 个 int，旧到新],"last": date-str,"examples": [最近 3 条 {faux,correct,why}]}], "rate7": float|None, "rate7_prev": float|None, "prononciation": int}`

- [ ] **Step 1: 写失败测试**（沿用 `cfg(tmp_path, text)`；字数文件写到 `tmp_path/french-words.jsonl`，因为 `cfg.db_path` 是 `tmp_path/w.db`）：
  - `test_tags_are_read_and_stripped`：`- **a** → **b**：r #règle/genre` → `regle == 'genre'`、`why == 'r'`；没标签的 `regle is None`。
  - `test_items_under_time_heading_are_msg`：`### 14:20` 下面的条目 `msg is True`，`## 日期` 下直接的 `False`；旧的 `review()` 测试照样通过。
  - `test_daily_rate`：11-25 有 3 条错（其中 1 条 prononciation）、字数 100 → `fautes 2, mots 100, taux 2.0`；11-24 有错没字数 → `mots None, taux None`；11-23 有 50 个词没错 → `fautes 0, taux 0.0`。
  - `test_bad_jsonl_line_is_skipped`：字数文件中间一行坏了，其余照算。
  - `test_stats_counts_and_weeks`：`genre` 在 4 周里分别 3、0、1、2 次 → `weeks == [3, 0, 1, 2]`、`total == 6`、`examples` 是最近 3 条。
- [ ] **Step 2:** `.venv/Scripts/python.exe -m pytest tests/test_french.py -q` → 失败。
- [ ] **Step 3:** 实现上面的函数。`_ITEM` 之后再用 `#règle/([a-zà-ÿ0-9-]+)\s*$` 取 slug。
- [ ] **Step 4:** 同上命令 → 全部通过。
- [ ] **Step 5:** 提交 `feat: 法语纠错按规则统计和每日错误率`。

### Task 5: `french.py` 按规则间隔复习、复习标记

**Files:**
- Modify: `src/workbench/french.py`
- Test: `tests/test_french.py`

**Interfaces:**
- Consumes: Task 4 的 `stats`。
- Produces:
  - `french.db` 新表 `rules(regle TEXT PRIMARY KEY, level INTEGER NOT NULL, last_review TEXT)`。
  - `schedule(cfg, today) -> dict[slug, {"level": int（天数）, "next": date-str, "status": "à travailler"|"en progrès"|"acquise"}]`，合进 `stats()` 的每条规则里。
  - `due(cfg, today, limit=5) -> list[rule dict]`：`next <= today`，按 `total` 从多到少。会写 `french-session` 标记。
  - `record(cfg, results: list[{"regle": str, "ok": bool}], today, extra=False) -> list[{"regle","next"}]`：删掉标记。
- [ ] **Step 1: 写失败测试**：
  - `test_new_rule_due_day_after_error`：11-24 犯错、从没复习 → `next == '2026-11-25'`。
  - `test_ok_moves_up_a_level`：11-25 `record ok` → 档位 3 天、`next == '2026-11-28'`；再 ok（11-28）→ 7 天。
  - `test_fail_resets_to_one_day`：raté → 1 天、`next` 是明天。
  - `test_relapse_after_review_resets`：11-25 ok，11-26 本子里又出现这条 → 1 天、`next == '2026-11-27'`；**同一天**（11-25）的错不算重犯。
  - `test_extra_ok_changes_nothing_extra_fail_resets`。
  - `test_status`：档位 30 天且 14 天没犯 → `acquise`；档位 7 天 → `en progrès`；最近两周比前两周少 → `en progrès`；其余 `à travailler`。
  - `test_due_writes_marker_and_record_removes_it`。
  - `test_due_limit_and_order`：6 条到期只给 5 条，次数多的在前。
- [ ] **Step 2:** 跑 → 失败。
- [ ] **Step 3:** 实现。没有 `regle` 的条目不参与排程。
- [ ] **Step 4:** 跑 → 通过。
- [ ] **Step 5:** 提交 `feat: 法语按规则间隔复习`。

### Task 6: `french.py` 整段话复习

**Files:**
- Modify: `src/workbench/french.py`
- Test: `tests/test_french.py`

**Interfaces:**
- Consumes: `french-messages.jsonl`（Task 1 字段），Task 4 的规则次数。
- Produces:
  - 新表 `msg_seen(id TEXT PRIMARY KEY, at TEXT NOT NULL)`。
  - `messages(cfg, today) -> {"messages": [msg + {"ago": int, "fautes": [... + {"n": 这条规则的总次数 | None}]}], "fallback": bool}`：第 1、3、7 天那一轮没看过的都给，新的在前；没有到期的、但今天有消息，就给今天的，`fallback=True`。
  - `msg_seen(cfg, id, today) -> None`。
  - 旧的 `review()` 只给 `msg is False` 的条目（旧单句），别的不变。
- [ ] **Step 1: 写失败测试**：到期规则（1、3、7 天）；看过那轮就不再给；fallback；坏行跳过；`review()` 不再包含 `### ` 下面的条目。
- [ ] **Step 2–4:** 跑 → 失败 → 实现 → 通过。
- [ ] **Step 5:** 提交 `feat: 法语按整段话复习`。

### Task 7: API 和 MCP

**Files:**
- Modify: `src/workbench/api.py`（在现有 `/api/french/*` 旁边）、`src/workbench/mcp_server.py`
- Test: `tests/test_api_smoke.py`、`tests/test_mcp_tools.py`

**Interfaces:**
- Produces:
  - `GET /api/french/stats` → `{"stats": stats(), "daily": daily(), "due": [slug...]}`
  - `GET /api/french/messages` → `messages()`；`POST /api/french/msg-seen {id}`
  - `POST /api/french/record {results: [{regle, ok}], extra: bool}` → `record()`。slug 不认得 → 422。
  - MCP `french_due() -> dict`（`{"rules": due(...)}`，没有就 `{"rules": [], "top": 次数最多的 1 条}`）、`french_record(results: list[dict], extra: bool = False) -> dict`。
  - 写 `french.db` 出 `sqlite3.Error` → 503「没记上，稍后再试」，和现有 `/api/french/seen` 一样。
- [ ] **Step 1:** 冒烟测试：四个接口的形状；MCP 两个工具在 `test_mcp_tools_shapes` 里出现，`french_record` 返回 `next`。
- [ ] **Step 2–4:** 失败 → 实现 → 通过。
- [ ] **Step 5:** 提交 `feat: 法语接口和 MCP 工具`。

### Task 8: 复习技能 `revision-francais`

**Files:**
- Create: `U:/Obsidian/AI知识库/.claude/skills/revision-francais/SKILL.md`

- [ ] **Step 1:** 先加载 `superpowers:writing-skills`，照它写。触发词：« on révise »、「复习法语」、`/revision-francais`。
- [ ] **Step 2:** 内容照设计第 6 节：调 `french_due` → 每条四步（提醒 / 改自己的 2 句 / 法国生活场景说 2 句 / 判 ok 或 raté），每一步等用户回答；结束调 `french_record`，MCP 不通就 `POST http://127.0.0.1:8790/api/french/record`，都不通就在回复里说没记上；`log_done` 写「复习法语：N 条规则」、不填 course；没到期就给次数最多的 1 条、问要不要加练（`extra=true`）。复习时不跑 fr-log。说话照 SOUL：法语为主，每段附中文。
- [ ] **Step 3: 校验**：新开一个知识库会话，看技能列表里有没有它（不真跑复习，免得写库）。在开发日志里记下结果。

### Task 9: 全站只显示法语 + 翻译按钮

**Files:**
- Modify: `web/i18n.js`、`web/style.css:842-845`、`web/index.html:27`
- Test: `tests/test_i18n.py`

**Interfaces:**
- Produces:
  - `tr(zh, lang = 'fr') -> string | null`，`lang` 可以是 `'fr'` 或 `'en'`。英文字典 `EN`（键和 `EXACT` 相同）和英文模板（和现有模板一一对应），英文星期和月份。
  - 每个 `.i18n` 块里有 `.fr`、`.zh`、`.en` 三个 span；`document.documentElement.dataset.tr` 是 `''`、`'zh'` 或 `'en'`。
  - 带 `data-zh` / `data-en` 属性的元素（法语窗口里的地道说法、原因）也会生成同样的 `.zh` / `.en`。
  - 顶栏按钮「Traduire」（`data-no-i18n`），菜单里两项：中文、English；再点一次收起来。所有页面（包括主页）都看得到。不写 localStorage。
- [ ] **Step 1: 写失败测试**：
  - `tr('今天', 'en') == 'Today'`，日期 `tr('11月24日 · 周二', 'en') == 'Tue 24 Nov'`，前缀 `tr('没记上：网络断了', 'en') == 'Not saved: 网络断了'`。
  - `test_every_exact_key_has_english`：`EN` 覆盖 `EXACT` 的每个键。
- [ ] **Step 2–4:** 失败 → 补英文字典、实现 → 通过。
- [ ] **Step 5: CSS**：默认 `.zh`、`.en` 藏起来；`[data-tr=zh] .zh`、`[data-tr=en] .en` 显示在法语**上方**（`order:-1`），小字、颜色用 `--ink3`。`confirm` / `alert` 只显示法语，翻译打开时再附上译文。
- [ ] **Step 6:** 提交 `feat: 界面默认只显示法语，翻译按钮选中文或英文`。

### Task 10: 主页卡、整段话复习窗口、进步页

**Files:**
- Modify: `web/pages/today.js:320-385`（法语卡）、`web/app.js:6`（加 `'/french': 'french'`）
- Create: `web/pages/french.js`、样式加进 `web/style.css`

- [ ] **Step 1:** 先跑 impeccable（`impeccable context --target web/pages/french.js`），再读 dataviz 技能。
- [ ] **Step 2: 主页卡**：数字 = 今天到期几条规则，列出前 3 条的法语名和次数；一行「Dis « on révise » pour commencer」；点卡打开整段话窗口，窗口顶部有一个链接通到 `#/french`。
- [ ] **Step 3: 整段话窗口**：照设计第 9 节，一段话一块：原话 / 错在哪（`details` 点开看改法和原因，`第 N 次` 写成 `N<sup>e</sup> fois`）/ 年轻法国人会这么说（带 `data-zh`、`data-en`）/ 按钮「Ce message est revu」→ `POST /api/french/msg-seen`。点完的状态沿用现在 `fr-done` 那套。旧单句放在最下面一节「Anciennes fautes」，用现有逻辑。
- [ ] **Step 4: 进步页 `#/french`**：照设计第 8 节：大数字 `rate7` 加上和 `rate7_prev` 比；30 天柱状图（`taux` 为 null 的日子用浅色画错数、注明「pas encore de comptage de mots」，`taux` 为 0 的画 0）；规则表（名、总次数、4 周小柱条、状态、下次日期，点开看例句）；「Acquises」一栏。画图照工作台现有页面的做法，不引新依赖。
- [ ] **Step 5: 浏览器验收**：用桩 fetch 给三个接口假数据，在内置浏览器里看主页卡、窗口、进步页；手机宽度 375 看一遍；翻译按钮切中文 / 英文 / 关掉；控制台没有报错。不打开 `#/map`。截图留证。
- [ ] **Step 6:** 提交 `feat: 法语整段话复习窗口和进步页`。

### Task 11: 收尾

- [ ] **Step 1:** 全部测试：`.venv/Scripts/python.exe -m pytest -q`、两个钩子测试。
- [ ] **Step 2:** 请一个全新的审阅者（最强模型）看整个分支的改动和钩子，按 `superpowers:receiving-code-review` 处理意见。
- [ ] **Step 3:** 重启 8790 上的工作台，用真数据只读打开 `/api/french/stats` 看形状对不对。
- [ ] **Step 4:** 开发日志 `05-产品开发/开发日志/2026-11-26｜开发日志.md` 记一段；`00-首页/知识库日志.md` 记回填；`log_done`。推送要另外问用户。
