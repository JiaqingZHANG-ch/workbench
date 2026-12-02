# 法语功能现状（2026-11-28 只读调研）

## 数据
| 数据 | 存在哪 | 条数 | 看过状态 |
|---|---|---|---|
| 旧单句（11-24–11-26，没有 `### HH:MM`） | 只在 `法语纠错本.md` | 247 行（去重 246） | `french.db` 的 `seen(day, faux, at)`，已看 212 |
| 整段话 A 类 | 纠错本 md + `data/french-messages.jsonl`（`fr-log.cjs` 双写） | 25 段 / 124 条错 | `french.db` 的 `msg_seen(id, at)`，17 段 |
| 中文说法 B 类 | `法语表达本.md` + `data/french-expressions.jsonl` | 64 条 | **没有** |
| 规则统计 | 实时从纠错本 md 的 `#règle/slug` 算 | 约 40 条规则 | `french.db` 的 `rules` 表一直是空的 |
| 字数 | `data/french-words.jsonl`（钩子写） | 只有 11-27、11-28 | — |

- md 和 jsonl 只在写入时同步，没有回写；「看过」只在 `french.db`，笔记里看不到。
- 纠错本 11-27 有 2 行手写错句（「ce session」等）没有规则标签、不在 jsonl 里。

## 接口
- `GET /api/french/review` + `POST /api/french/seen {date, faux}`：旧单句，第 1、3、7 天各一轮。
- `GET /api/french/messages` + `POST /api/french/msg-seen {id}`：A 类，第 1、3、7 天各一轮，没到期就给今天的。
- `GET /api/french/expressions`：B 类，最近 14 天，没有看过接口。
- `GET /api/french/stats`：规则统计、最近 7 天错误率、每天错误数、今天要练的规则。
- MCP `french_due` / `french_record`：规则复习（技能 revision-francais）。

## 界面
- 只有首页「法语纠错复习」小格 + 弹窗。弹窗三块：A 类（「这段复习完了」按钮）、B 类「我用中文说过的」（**没有按钮**）、「以前的单句」（「复习过了」按钮）。按钮文案不统一。
- `french-ui.js` 注释里说的 `#/french` 进步页不存在。

## 对照用户要的
1. A、B 都要「我复习了」：B 缺表、接口、按钮；文案要统一。
2. 旧单句挪进知识库：现在和 A 类混在同一个 md，要拆出来，工作台不再显示。
3. 所有数据同步：缺「看过」回写到笔记、md/jsonl 核对。
