# 编码能力课 第一批 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 练习页支持三层帮助、看过答案隔 3 天重写、编码课单独一栏；做出 c1 的 10 道题。

**Architecture:** `practice.py` 多切三段 + 读 peek 记录；`api.py` 加 `/peek`；`practice.js` 加切换、「卡住了」按钮和该重写标记；题放 `练习场/c1-*`。

**Tech Stack:** Python 3 / FastAPI / pytest；原生 JS（node 跑纯函数测试）。

**Spec:** `docs/superpowers/specs/2026-11-27-coding-course-design.md`

## Global Constraints

- 测试命令：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`
- 编码课 id：`^c\d`；看答案记录文件 `data/practice-peek.json`（与 `practice.json` 同目录，`{练习: YYYY-MM-DD}`）；重写间隔 3 天。
- 编码课卡片 `data-no-i18n`；半截代码、答案里只放代码。
- 不提交、不推送（用户没要求）。

## Review Focus

1. 旧练习（只有 `## 讲给我听`）的 `steps`/`explain` 不变 → 现有测试照过。
2. 半截代码行首缩进保住（`1.     total = ___` → `"    total = ___"`）。
3. `practice-peek.json` 坏了或不存在 → 当空处理，不 500。
4. 做对后再点答案不记；重写期间再点答案重新计时。
5. 当天看答案马上写对不清记录；满 3 天写对才清。

---

### Task 1: practice.py 认三段、算 redo

**Files:** Modify `src/workbench/practice.py`；Test `tests/test_practice.py`

**Interfaces:**
- Produces: `list_all(root, done, peek=None, today=None) -> list[dict]`，每项多 `hints`、`half`、`answer`（list[str]）、`peeked`（str|None）、`redo`（bool）；`redo_due(peeked: str|None, today: date) -> bool`。

- [ ] 测试 `test_help_sections_keep_indent`：任务.md 有 `## 提示`/`## 半截代码`/`## 答案`，`half == ["for m in minutes:", "    total = ___"]`，steps 只取第一个 `## ` 之前。
- [ ] 测试 `test_redo_after_three_days`：peek `{"x": "2026-11-24"}`、today 11-27 → `redo True`；11-26 → False；无记录 → `peeked None, redo False`。
- [ ] 跑，红。
- [ ] 实现：`num` 改为 `^\d+\. (.*)`（只吃一个空格），按 `## ` 小标题切段；`explain` 照旧。
- [ ] 跑全套，绿（含原 `test_explain_section_is_separate_from_steps`）。

### Task 2: API `/peek` 和清记录

**Files:** Modify `src/workbench/api.py`；Test `tests/test_practice.py`

**Interfaces:** Consumes `practice.list_all(..., peek=...)`, `practice.redo_due`。Produces `POST /api/practice/{pid}/peek -> {"ok": True, "peeked": 日期|None}`。

- [ ] 测试 `test_api_peek_rules`：没做对过点 peek → 记今天；已做对、无记录 → 不记；已有旧记录 → 改成今天；`practice-peek.json` 写坏 → GET 照常 200。
- [ ] 测试 `test_api_check_clears_peek_only_when_due`：记录是今天 → check 绿后记录还在；记录是 3 天前 → check 绿后删掉。
- [ ] 跑，红；实现（读写都走 `_write_atomic`，读坏按 `{}`）；跑，绿。

### Task 3: 练习页

**Files:** Modify `web/pages/practice.js`、`web/style.css`（如需几行）

- [ ] 页顶两个切换「编码课」「训练地图练习」；`?set=c` 或默认进编码课；`?id=` 指向非编码课时切到训练地图练习。计数按当前一栏算，`redo` 不算做对。
- [ ] 卡片：编码课加 `data-no-i18n`；`redo` 的排最前、摊开、标「该重写了（看过答案 3 天了）——先点「恢复原样」再写」、不打勾。
- [ ] 「卡住了」按钮：每点一次露一层（提示 → 半截代码 → 答案），后两层用 `<pre>`；露答案时 POST `/peek`。没有三段的旧练习照旧显示「讲给我听」。
- [ ] 用浏览器预览打开 `#/practice`，点一遍切换和三层，看控制台无报错。

### Task 4: 日程链接

**Files:** Modify `web/golinks.js`；Test `tests/test_golinks.py`

- [ ] 测试 `test_coding_course`：`["07:50","08:30","编码课：c1 变量","proj"]` → `["#/practice?set=c"]`。
- [ ] 跑，红；加一行规则；跑，绿。

### Task 5: c1 十道题

**Files:** Create `练习场/c1-01-算总次数/` … `c1-10-最高价/`（每个：`任务.md`、要写的 `.py`、`test_check.py`、`.原样/`）；Modify `练习场/README.md`（编码课说明 + exercism MIT 署名）。

- [ ] 照 spec「c1 题目」表写 10 题；中文讲解，关键名词第一次出现括号写法语。
- [ ] 验收脚本（放 scratchpad）：每题 ①原样红且 `why` 是中文 ②写入答案绿 ③写入一种常见错法红 ④恢复原样。10 题全过。

### Task 6: 日程规则

- [ ] `01-每日/给日程助手的话.md` 追加长期规则：到 2027-01-15，AI 学习那 1 小时排成「编码课 40 分钟 + AI 学习 20 分钟」，之后各 30 分钟（照文件现有条目写法）。
- [ ] 全套测试绿。
