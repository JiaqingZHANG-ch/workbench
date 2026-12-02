# 主页本周 AI 动态 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 主页顶部实时时钟；底部「本周 AI」：GitHub AI 前十 + 本周 AI 大事，点开看详细解释；每周生成一次存进 Obsidian。

**Architecture:** 新模块 `weekly.py`：抓 GitHub Trending 周榜 + README → 一次 `messages.parse` 挑 AI 前十并写解释；本周大事先用 `web_search_20260209` 搜（处理 `pause_turn`），再 `messages.parse` 整理成结构（结构化输出不能和引用同用，所以分两步）。结果写 `17-AI学习/每周AI动态/<周>.json` 和 `.md`。后台线程生成，接口报状态。

**Tech Stack:** FastAPI、anthropic SDK（`messages.parse` + Pydantic）、urllib、原生 ES module。

**Spec:** `docs/superpowers/specs/2026-11-23-home-weekly-ai-design.md`

## Global Constraints

- 模型 `claude-opus-5-5`；key 用 `chat._key()`；请求里不带用户个人信息。
- 数据目录 = `map_progress_json.parent / "每周AI动态"`；周 id `YYYY-Www`（ISO 周）。
- 解释标准：十岁能听懂，术语首次出现要解释；大事每条至少一个来源链接、日期在过去 7 天内。
- 主页不变卡：时钟每秒只改文字节点，不重画卡片。

## Review Focus

- 没设 API key → 状态 error「还没设置 ANTHROPIC_API_KEY」，显示上周的（测）。
- GitHub 抓取失败 → GitHub 一栏报错，大事照常生成（测）。
- 同时多次请求 → 只开一个生成线程（测）。
- Trending 页面里某条没有简介或星数 → 解析不崩（测）。
- 生成到一半出错 → 不写半截文件，下次可重试（测）。

---

### Task 1: `weekly.py` 解析与生成

**Files:** Create `src/workbench/weekly.py`, `tests/test_weekly.py`, `tests/fixtures/trending_weekly.html`（真实页面存档）

**Produces:** `week_id(d: date) -> str`；`parse_trending(html) -> list[dict{repo, desc, lang, stars_week}]`；`generate(cfg, client=None, fetch=None) -> dict{week, generated_at, github:{items}|{error}, news:{items}|{error}}`；`state(cfg) -> dict{week, state: ready|working|error|none, data, previous, error}`；`start(cfg) -> bool`（已有线程在跑返回 False）。

- [ ] 测试：解析存档出 ≥10 条且字段齐；缺简介不崩；`generate` 用假 client/假 fetch：GitHub 抓取抛错时 github 有 error、news 有 items；写出 json 和 md；中途抛错不留文件；`start` 并发只开一个线程；无 key → error。
- [ ] 实现并通过；提交。

### Task 2: 接口

**Files:** Modify `src/workbench/api.py`；Test `tests/test_weekly.py`

- [ ] `GET /api/weekly`：本周文件在 → ready；不在 → 调 `start` → working（带 previous）；无 key → error。`POST /api/weekly/refresh` → 重新生成。生成完 `events.publish("weekly")`。
- [ ] 测试通过；提交。

### Task 3: 主页

**Files:** Modify `web/pages/today.js`, `web/style.css`

- [ ] 顶部时钟（时:分:秒 + 日期星期，`every(1000)` 只改文字）；今天的计划、今天做了什么不变；底部「本周 AI」两栏：大事（标题 + 日期）、GitHub（名次、项目名、本周 ★、一句话）；点开 `openModal` 详情；working 时显示「本周的还在整理」并 `live(['weekly'])` 刷新；error 显示原因和上周数据；「重新整理」按钮。
- [ ] 浏览器 1440 与 375 验证无横向溢出、无控制台错误；提交。

### Task 4: 真跑一次

- [ ] 用户的 key 真生成本周一次（花一次额度，用户已同意方案 A），检查前十都是 AI 项目、大事都在本周且有来源；推 ui-v4。
