# 技能清单（底账）实施计划

> **For agentic workers:** 照任务顺序做，每步 `- [ ]` 打勾。做的人是 Gemini（Antigravity），按知识库 `AGENTS.md`「和 Gemini 协作」和 `05-产品开发/个人工作台/派活单.md` 的 G2 干活：**不提交、不推送**，做完把派活单 G2 改成「待验收」，写几句交付说明。

**Goal:** 工作台把「学过、做过的事」整份写进知识库 `03-实习/技能清单.md`，给以后写简历当底账。

**Architecture:** 新模块 `src/workbench/skills.py`，照 `code_course.mirror()` 的做法：从四个现有来源现算，`_write_atomic` 整份重写；数据一变、服务启动时各写一次，写不进不报错。

**Tech Stack:** Python 3 + FastAPI，pytest；跑测试用 `.venv/Scripts/python.exe -m pytest -q`（`uv run` 在这台机器上会报 trampoline 错）。

**Spec:** `docs/superpowers/specs/2026-11-30-skills-and-backup-design.md` 的「A. 技能清单」一节（「简历说法」那部分不归这份计划，Claude 另做）。

## Global Constraints
- 输出文件：`Path(cfg.vault_dir) / "03-实习" / "技能清单.md"`；`cfg.vault_dir` 为 None 时什么都不写（测试默认不配，碰不到真库）。
- 文件开头两行：`# 技能清单`、空行，然后一句「工作台自动生成，只用来看：学完一课、勾完一章就整份重写。写进简历的说法在 [[技能清单｜简历说法]]。」
- 每条一行：`- 学会了什么 · 证据 · 日期`，没有日期写 `—`。
- 四组二级标题，顺序固定：`## Python 编码`、`## AI 原理与 Agent 工程`、`## 学习路线`、`## 学校课程`。
- 总数行：`Python 编码 N 课 · AI 原理与 Agent M 课 · 学习路线 K 步 · 学校课程 L 章`。
- 一条都没有的组只写一行 `还没有`。
- 组内按日期倒序，没日期的排在后面、保持原来顺序。
- 只读现有来源，不改它们的格式、不改它们的文件。
- 「过关」口径照工作台：编码课 `code_course._status(...) == "passed"`（经 `code_course.levels`/`list_all` 的 `status`），AI 课 `lessons._done(cfg)` 里为真。

## Review Focus
1. `code-course.json` 读不了或写到一半：副本不能被写成「全是 0」（今天 15:51 的 `编码课进度.md` 就出过这事，进度明明 32 课过关）。
2. 复习清单里的 wikilink：`[[高级深度学习｜从零复习 01 …|01 …]]` 要只剩显示文字，`[[X]]` 剩 `X`。
3. 学习路线里 kind 是 `code`、`ai` 的步骤不进「学习路线」组（会和前两组重复）。
4. 一个来源坏了（比如学习路线文件不存在）其他三组照常写，坏的那组写 `还没有`。
5. 课程权重里法语原名：`code` 去掉开头课号（如 `SMINFO3A Programmation parallèle et distribuée` → `Programmation parallèle et distribuée`）；去掉后没有拉丁字母（如项目的 `市场分析 / 市场预测`）就不写法语名。

---

### Task 1：编码课进度副本读不到进度时不写

**Files:**
- Modify: `src/workbench/code_course.py`（`mirror()`）
- Test: `tests/test_code_course.py`

- [x] **Step 1：写失败的测试** `test_mirror_skips_when_state_unreadable`：先正常写出一次 `编码课进度.md`，再把 `code-course.json` 写成坏 JSON（`"{"`），调 `cc.mirror(c, exps)`：断言返回值是非空字符串（原因），且 `编码课进度.md` 内容和之前一字不差。
- [x] **Step 2：跑，确认失败**：`.venv/Scripts/python.exe -m pytest tests/test_code_course.py -q -k mirror_skips`
- [x] **Step 3：改 `mirror()`**：开头先 `_state(cfg, strict=True)`，抛 `OSError` / `ValueError` 就返回原因、不写文件。
- [x] **Step 4：跑 `tests/test_code_course.py` 全过。**

### Task 2：`skills.py` 生成底账

**Files:**
- Create: `src/workbench/skills.py`
- Test: `tests/test_skills.py`

**Interfaces:**
- Produces:
  - `FILE = "技能清单.md"`
  - `build(cfg, exps: list[dict]) -> str`：返回整份 Markdown，不写盘。`exps` 是 `practice.exps(cfg)` 的结果。
  - `mirror(cfg, exps: list[dict]) -> str | None`：写盘，成功返回 None，写不进或 `vault_dir` 为 None 返回原因，**不抛**。编码课进度读不了（`code_course._state(cfg, strict=True)` 抛错）时也不写，返回原因。
- Consumes（都是现成的，只读）：
  - `code_course.levels(cfg, exps)` → 每课 `id/title/status`；过关日期取 `code_course._state(cfg)[id]["passed"]`；证据写 `课 id`，有做对的实验再加 `· 实验 a、b`（`exps` 里 `lesson==id` 且 `done` 的 `id`）。
  - `lessons.catalog(cfg)` → 各组 `lessons`（有 `id/title/done`）；日期从 `学习记录.md` 里 `<!-- lesson:ID -->` 下一行 `### YYYY-MM-DD · …` 取（`lessons._record_text(cfg)`）。
  - `route.status(cfg, exps)` → 各周 `steps`（`kind/id/week/title/done`）；只收 `kind not in ("code", "ai")` 且 `done` 的；日期取 `route._checks(cfg).get(id)`，证据写 `第 N 周`。
  - `review.load_courses(cfg.courses_dir)` + `review.load_weights(cfg.courses_dir)`：每门课一个 `### 中文名 法语名`（没有法语名就只中文名），列 `done` 的 `item.text`（去 wikilink 壳）；证据写课程中文名，日期 `—`。

- [x] **Step 1：写失败的测试**（`tests/test_skills.py`，用 `tmp_path` 搭假库，照 `tests/test_code_course.py`、`tests/test_route.py`、`tests/test_review.py` 里搭 cfg 的办法）：
  - `test_build_four_groups_in_order`：四个二级标题按固定顺序出现，总数行数字对。
  - `test_empty_group_says_none`：没有任何过关时四组都是 `还没有`。
  - `test_code_lesson_line`：py01 过关于 2026-11-28、有做对实验 `py01-1` → 有一行 `- <py01 的 title> · py01 · 实验 py01-1 · 2026-11-28`。
  - `test_ai_lesson_date_from_record`：学习记录里有 `<!-- lesson:p11 -->\n### 2026-11-29 · 第 2 周 · 分词` → 这一课的行以 `· 2026-11-29` 结尾；没有记录段的过关课以 `· —` 结尾。
  - `test_route_skips_code_and_ai_steps`：路线里 code、ai、wf 三步都做完 → 「学习路线」组只有 wf 那一步。
  - `test_review_strips_wikilinks`：勾了 `[[课｜从零复习 01 宇宙|01 宇宙从哪来]]` → 行里是 `01 宇宙从哪来`，没有 `[[`。
  - `test_french_name_from_weight_code`：Review Focus 第 5 条的两个例子。
  - `test_order_newest_first_undated_last`。
  - `test_one_source_broken_others_still_written`：学习路线文件不存在 → 「学习路线」组是 `还没有`，其他三组照常。
  - `test_mirror_no_vault_dir_returns_reason`、`test_mirror_unreadable_code_state_does_not_write`。
- [x] **Step 2：跑，确认失败**：`.venv/Scripts/python.exe -m pytest tests/test_skills.py -q`
- [x] **Step 3：实现 `skills.py`**（每组各自 try，坏了那组当空；写盘用 `schedule_edit._write_atomic(path, text, False)`）。
- [x] **Step 4：跑 `tests/test_skills.py` 全过。**

### Task 3：数据一变就重写

**Files:**
- Modify: `src/workbench/api.py`（`_mirror()`、`lifespan`、复习打勾、AI 课过关、路线打勾这几个接口）
- Test: `tests/test_api_smoke.py`

- [x] **Step 1：写失败的测试** `test_review_toggle_rewrites_skills`：照 `tests/test_api_smoke.py` 的 monkeypatch `load_config`，cfg 配上 `vault_dir=tmp_path`，调 `/api/review/toggle` 勾一章 → `tmp_path/03-实习/技能清单.md` 存在且含那一章的文字。
- [x] **Step 2：跑，确认失败。**
- [x] **Step 3：改 `api.py`**：`_mirror()` 里在 `code_course.mirror(...)` 后面再调 `skills.mirror(cfg, exps)`（同一个 try，吞 `OSError`/`ValueError`）；在复习打勾成功、AI 课过关成功、路线打勾成功之后各调一次 `_mirror()`；`lifespan` 里 `yield` 之前调一次 `_mirror()`（用 `asyncio.to_thread`，别卡启动）。
- [x] **Step 4：全部测试**：`.venv/Scripts/python.exe -m pytest -q` 全过（现在是 559 个，加上新的）。
- [x] **Step 5：在真库上生成一次**：`.venv/Scripts/python.exe -c "from workbench.config import load_config; from workbench import skills, practice; c=load_config(); print(skills.mirror(c, practice.exps(c)))"`，应打印 `None`；顺手重写一次编码课副本（`code_course.mirror` 同样调一次），确认 `编码课进度.md` 不再是 0 / 113。
- [x] **Step 6：交付**：不提交。把派活单 G2 改成「待验收」，交付说明写：改了哪些文件、测试数、真库上技能清单四组各几条。

## 不归这份计划（Claude 验收后自己做）
- `AGENTS.md`「工作台会往这几处写」加 `03-实习/技能清单.md`。
- `weekly-vault-audit` 加「简历说法」一步。
- 提交。
