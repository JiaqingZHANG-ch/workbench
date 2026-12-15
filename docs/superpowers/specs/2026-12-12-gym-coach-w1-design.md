# 健身教练模型 W1：数据底座和旋钮校验器

总计划在知识库 `05-产品开发/个人工作台/2026-12-12｜计划｜健身教练模型.md`（含个人数字，不进仓库）。这份只写 W1 要落地的工程部分，数字全是示例。

## 为什么先做这些

教练模型（W4 起）只在规则引擎开放的「旋钮」里做选择，数字仍由引擎算（放宽后的 E4）。所以模型上场前要先有：

1. 训练后的主观反馈：没有它，「按表现调整」没有标签可学；
2. 更全的准备度规则：模型要解释它，评测要判它；
3. 每天的计划快照：「计划 vs 实际做的」是 DPO 偏好对的原料；
4. 旋钮的 schema、校验器和执行：模型的输出只能走这条路变成计划。

## 1. 训练后 10 秒反馈

- 表 `feedback(session_id INTEGER PRIMARY KEY, rpe INTEGER, state TEXT, note TEXT, at TEXT)`。`rpe` 1–10 可空；`state` 是 `good` / `ok` / `tired`；`note` ≤ 200 字可空。同一节再交一次就覆盖。
- `POST /api/gym/feedback {day, rpe, state, note}`：记到那天最后一节上；那天没有课 → 404。
- `GET /api/gym/next` 多一个 `feedback_due`：今天或昨天练完（`store.DONE`）的最后一节还没有反馈时给 `{day, kind}`，否则 `null`。健身页据此在训练卡上方显示一行「刚练完 · 感觉怎么样」。

## 2. 准备度规则（扩展原来的「睡得差就轻一点」）

原规则：今天要练且昨晚睡不到 360 分钟 → 每项少一组（最少 1 组），重量不超过上次。现在触发条件扩成三条，满足任意一条：

| 代号 | 条件 | 证据 |
|---|---|---|
| `sleep` | 今天的 `sleep_min` < 360 | 约定（原规则） |
| `rhr` | 今天的 `resting_hr` 比前 7 天均值高 ≥ 5；前 7 天少于 4 天有数据就不判 | 约定 |
| `feedback` | 最近一节（3 天内）的反馈是 `tired`，或 `rpe` ≥ 9 | 约定 |

降量机制不变。返回的 `tired` 变成 `{sleep_min, why: [...], reason, rest}`，`sleep_min` 只在 `sleep` 触发时有值。

`rest`：今天触发，而且昨天也被 `sleep` 或 `rhr` 触发 → `true`，理由里加一句「连续两天状态差，今天建议休息或只做轻松有氧」。计划照常给，练不练由人定。昨天不看 `feedback`：同一条反馈会连着两天都算，不能当「连续」。

## 3. 计划快照

- 表 `plan_log(day TEXT, kind TEXT, source TEXT, plan TEXT, at TEXT, PRIMARY KEY(day, kind))`。
- 网页第一次存当天某一节（`POST /api/gym/log` 且 `day` 是今天）之前，把当时 `next_session` 给出的处方存一份：每个动作的 `id / sets / rep_low / rep_high / weight`，加上 `deload` 和 `tired.why`。`source` 先都是 `engine`，模型上线后写模型版本。已有就不再写。
- 对话框里记的组不写快照（多是事后补记，当时的处方已经不在了）。

## 4. 旋钮：schema、校验、执行（`gym/coach.py`）

模型输出（Ollama `format` 用 `coach.SCHEMA`）：

```json
{"drop_one_set": false, "deload_now": false,
 "priority": {"side_delts": 1},
 "swaps": [{"from": "示例动作A", "to": "示例动作B"}],
 "rationale": "一段解释", "ask": null}
```

| 旋钮 | 允许的值 | 校验 |
|---|---|---|
| `drop_one_set` | bool | 引擎已经因准备度降过量就不再叠加 |
| `deload_now` | bool | 只能打开；引擎判了减量周，模型关不掉 |
| `priority` | `{肌群: -1 或 1}` | 肌群在 `MUSCLES` 里；当次以它为主练的每个动作 ±1 组，结果必须在 1–4 组（C4）；`+1` 时近 4 周的周均组数加上这次多出的组不能超过 20（A7 上限） |
| `swaps` | `[{from, to}]` | `from` 是今天计划里的动作，`to` 必须在它的 `alts` 里（同主练部位、店里有、今天没排） |
| `rationale` | 字符串 ≤ 600 字 | 必填 |
| `ask` | 字符串或 null | 信息不够时先问 |

`coach.plan(cfg, db, today, knobs, kind=None)`：先查类型，再按 `deload_now` 算出引擎计划，然后逐条做上下文校验。有错就抛 `KnobError(errors)`，一条都不执行；全过才执行，并重算分钟数。结果带 `coach: {knobs, rationale, ask}`。

没做（等 W5 出每天计划时再加）：有氧分钟数、步数目标、HTTP 和 MCP 接口。

## 测试

`tests/test_gym_coach.py`：反馈存取和 `feedback_due`；三种准备度触发和连续两天；快照只写一次；旋钮的每条校验和执行。原来 `test_gym_plan.py` 里的睡眠用例不改，照样要过。
