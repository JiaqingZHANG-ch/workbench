---
类型: 调研
领域: AI应用开发
系列: AI从0开发
创建日期: 2026-11-22
来源: 子代理调研（Europe PMC 接口读 PubMed 摘要；PMC 全文；wger 源码 master 分支；Liftosaur 官方文档）
---

# 健身模块：增肌 + 超级组的确定性规则

> 证据强度记号：**强** = 多个 meta 分析结论一致；**中** = 一个 meta 分析或立场声明；**弱** = 单个 RCT、专家共识、问卷调查；**约定** = 没研究，是工程上的取舍。
> 摘要都是 2026-11-22 通过 Europe PMC 读的 PubMed 原文摘要。Springer 全文页面拒绝抓取，所以 Pelland 2026、Robinson 2024 只读了摘要。

## 结论：规则表

**输入**：本周可练次数 `n`（0–4，来自课表里空着的 14:00–16:00）；每个动作上次每组的 `重量 × 次数`（以及可选的 RIR）；连续第几周在练。
**输出**：每次课的部位、超级组配对、每个动作的组数、次数区间、目标 RIR、下次用的重量。

### A. 本周怎么分

| # | 规则 | 证据 | 来源 |
|---|---|---|---|
| A1 | `n=0`：不排。连续 ≥2 周没练，回来第一次所有重量 ×0.9。 | 约定 | — |
| A2 | `n=1`：一次全身课。每个大肌群 6–8 个直接组。一周达不到 10 组，接受。 | 中 | 一周 4 组以上就有效果 [Iversen 2021]；单次课收益在约 11 个「折算组」后变平 [Remmert 预印本] |
| A3 | `n=2`：全身 A + 全身 B。每肌群每次 5–6 组 → 每周 10–12 组、每周 2 次。 | 中 | ACSM 2026：每周 ≥10 组；Schoenfeld 2016：每周 2 次优于 1 次 |
| A4 | `n=3`：全身 A / B / A（下周 B / A / B）。每肌群每次 4 组 → 每周 12 组、3 次。 | 中 | 同上；分化 vs 全身在总量相同时没差别 [Ramos-Campo 2024] |
| A5 | `n=4`：上肢 / 下肢 / 上肢 / 下肢。每肌群每次 5–6 组 → 每周 10–12 组、2 次。 | 中 | 同上 |
| A6 | 不用「推 / 拉 / 腿」：一周 ≤4 次时，它让每块肌肉每周只练 1 次。 | 中 | Schoenfeld 2016 |
| A7 | 每周每肌群目标：起步 10 组，上限 20 组。前 8 周不超过 14 组。 | 中（10 组）/ 弱（上限） | ACSM 2026；Schoenfeld 2017；Baz-Valle 2022（有训练经验者 12–20 组） |
| A8 | 组数怎么算：直接练这块肌肉的组算 1，连带练到的算 0.5（例：卧推 = 胸 1、三头 0.5）。 | 中 | Pelland 2026 的「fractional」计数法拟合最好 |
| A9 | 两次课在相邻两天时：`n=4` 自然是上 / 下交替；`n=2/3` 的全身课第二天把下肢组数减 1。 | 弱 | 没找到直接证据，属于常见做法 |

### B. 每次课怎么排（超级组）

| # | 规则 | 证据 | 来源 |
|---|---|---|---|
| B1 | 全部用**拮抗肌 / 不相干肌群**配对，默认不用同肌群配对。 | 中 | Zhang 2025 meta：拮抗配对的总次数反而更多（SMD 0.68）；同肌群配对的总负荷量明显降低（SMD −1.08） |
| B2 | 允许的配对（按动作模式）：水平推 ↔ 水平拉；垂直推 ↔ 垂直拉；屈肘 ↔ 伸肘；伸膝 ↔ 屈膝（器械）；侧平举 ↔ 提踵；大重量下肢复合动作 ↔ 核心或轻的上肢孤立动作。 | 中（拮抗）/ 约定（其余） | Zhang 2025；Robbins 2010 |
| B3 | 禁止的配对：两个大重量下肢 / 髋铰链动作（深蹲 + 硬拉、深蹲 + 罗马尼亚硬拉、深蹲 + 弓步）；两个都吃腰背的（硬拉 + 俯身划船）；两个都吃握力的（硬拉 + 引体）；同一肌群的两个动作。 | 弱 | 机制推理 + Zhang 2025 同肌群量下降；没找到专门 RCT |
| B4 | 先复合后孤立：每次课第一对是大复合动作。 | 中 | ACSM 2009；ACSM 2026（放在课开头对力量有利） |
| B5 | 组内两个动作之间不休息或 ≤30 秒；一轮做完休 90–120 秒。 | 中 | Zhang 2025（多数研究这样做）；Singer 2024：组间 >60 秒对增肌略好，>90 秒后再长没差别 |
| B6 | 时间预算：一轮超级组 ≈ 3–3.5 分钟。120 分钟 − 热身 15 − 收尾 5 = 100 分钟 → 每次课最多 24 轮（48 组），超了就砍孤立动作。 | 约定 | 超级组比直线组省 37% 时间 [Zhang 2025]、整课省 23 分钟 [Frontiers 2022] |

### C. 每个动作几组几次

| # | 规则 | 证据 | 来源 |
|---|---|---|---|
| C1 | 次数区间：复合动作 6–10 或 8–12；孤立动作 10–15；侧平举、提踵、腹部 12–20。 | 强 | 增肌在很宽的负荷范围内都有效 [Schoenfeld 2017、2021]；ACSM 2009 强调 6–12RM |
| C2 | 每组离力竭：复合动作 RIR 2（1–3），孤立动作 RIR 1（0–2）。深蹲、硬拉类不练到力竭。 | 中 | Robinson 2024：越接近力竭增肌越多；Refalo 2023：真力竭不比不力竭好；ACSM 2026：练到力竭没有一致的效果 |
| C3 | 新手前 2 周 RIR 3，只学动作，不加重。 | 弱 | 人估 RIR 平均少估约 1 次 [Halperin 2022] |
| C4 | 每个动作每次 2–4 组。每肌群当次组数按 A2–A5 拆到 1–2 个动作上。 | 约定 | 由 A 和 B6 推出 |

### D. 下次加不加重（双重渐进）

| # | 规则 | 证据 | 来源 |
|---|---|---|---|
| D1 | **全部组**都做到次数上限、而且 RIR 没低于目标 → 下次加重，次数回到下限。 | 中 | ACSM 2009：能比目标多做 1–2 次就加 2–10% |
| D2 | 加多少：取「器械能加的最小一档」与「当前重量 × 2.5%（上肢）/ 5%（下肢）」里较大的那个。 | 中（2–10% 范围）/ 约定（具体档） | ACSM 2009 |
| D3 | 没全到上限：重量不变，目标是比上次多 1 次（任意一组）。 | 中 | Plotkin 2022：加次数和加重量对增肌一样有效 |
| D4 | 哑铃 / 器械一档就超过 10%：把次数区间上限放宽 3 次（如 10–15 → 10–18）再加。 | 约定 | 由 D1–D2 推出 |
| D5 | 连续 2 次课有组低于次数下限 → 重量 ×0.9，次数回到下限。 | 弱 | 没找到研究；Liftosaur `lp()` 的「失败 N 次就减」是同一个思路 |
| D6 | 减量周（deload）：每练满 6 周，或同一周里 ≥3 个动作触发 D5 → 下一周组数减半、RIR 4、重量不变。 | 弱 | 运动员平均每 5.6±2.3 周减量一次、一次约 6 天 [Bell 2024 问卷]；Delphi 共识 [Bell 2023]；两个 RCT：减量一周对增肌没坏处 [Coleman 2024、Sci Rep 2026] |
| D7 | 考试周 `n=0` 的那周，算作减量周，6 周计数清零。 | 约定 | 同 D6 |

### E. 安全护栏（通用原则，**不是医疗建议**）

| # | 规则 | 证据 | 来源 |
|---|---|---|---|
| E1 | 热身：5 分钟全身低强度；每个模式的第一个复合动作做 2–3 个渐进热身组（约 50%×8、70%×4、85%×2），不算进组数。 | 弱 | Iversen 2021：热身只做该动作的专项热身就够 |
| E2 | 用户标「刺痛 / 关节痛」的动作：本次停掉，下次换一个不痛的同肌群替代动作。肌肉酸胀不算。 | 弱 | 通用原则 |
| E3 | 同一部位连续 2 次课都标痛，或有肿、麻、无力 → 停练该部位，提示看医生 / 理疗师。 | 弱 | 通用原则 |
| E4 | 大模型只写说明，不能改 A–E 的任何数字。 | 约定 | — |

### 最大的不确定

1. **超级组的长期增肌证据很少**：Zhang 2025 里只有 2 个研究测了肌肉横截面积（SMD −0.05，差不多）。省时间是确定的，「长得一样好」只是低把握的「没发现差别」。
2. **加重 / 减重 / 减量周的具体阈值几乎都没研究**：D2、D5、D6 的数字是从立场声明的范围和教练做法里挑的，不是试验得出的最优值。
3. RIR 靠自己估，平均差 1 次，个人差异大。

---

## 1. 每周组数、频率、次数、离力竭多远

### 每周每肌群组数（剂量-反应）

| 研究 | 发现 |
|---|---|
| Schoenfeld 2017 meta（15 个研究） | 每多 1 组/周，增肌效应量 +0.023（约 +0.37%）。分档看，≥10 组/周的组趋势最好。 |
| Baz-Valle 2022 系统综述（有经验者） | 12–20 组/周和 >20 组/周对股四头、二头没差别；三头 >20 组更好。建议 12–20 组。 |
| Pelland 2026 meta 回归（67 个研究，2058 人） | 组数越多增肌越多，后面收益递减。把连带练到的组算 0.5 时模型最准。 |
| Remmert 预印本（未同行评审） | 单次课里一块肌肉的组数，收益在约 11 个折算组后变平。 |
| ACSM 2026 立场声明（137 个系统综述） | 增肌：每周 ≥10 组更好；离心超负荷也有用。 |

白话：**每周 10 组起步**，往上加有用但越加越不划算。

### 每周频率

| 研究 | 发现 |
|---|---|
| Schoenfeld 2016 meta（10 个研究） | 同样总量下，每周 2 次（ES 0.49）好于 1 次（ES 0.30）。 |
| Schoenfeld 2019 meta（25 个研究） | 总量相同时，频率对增肌没有明显影响；总量不相同时，频率高一点略好，但差别不大。 |
| Pelland 2026 | 频率对增肌的作用「可能可以忽略」；对力量有用。 |

白话：**频率主要是把总量分摊开的工具**。每周 2 次让每次课的组数不超过单次上限，所以规则里还是用「每周 ≥2 次」。

### 次数范围

| 研究 | 发现 |
|---|---|
| Schoenfeld 2017 meta（21 个研究，都练到力竭） | 低负荷（≤60% 1RM）和高负荷增肌一样；高负荷力量更好。 |
| Schoenfeld 2021 综述 | 「6–12 次才增肌」这个说法证据不足，很宽的负荷都可以。 |
| ACSM 2009 | 增肌建议 1–12RM 轮换，重点在 6–12RM，组间 1–2 分钟。 |

白话：次数选 6–20 都行。复合动作用低一点的次数（省时间、安全），孤立动作用高一点（小重量加重档太粗）。

### 接近力竭程度（RIR）

| 研究 | 发现 |
|---|---|
| Refalo 2023 meta（15 个研究） | 练到真力竭 vs 不力竭：没差别（ES 0.12，不显著）。 |
| Robinson 2024 meta 回归 | 越接近力竭，增肌越多；力量和 RIR 关系不大。作者自己说是探索性的。 |
| ACSM 2026 | 练到力竭对结果没有一致的影响。 |
| Halperin 2022 meta | 人估「还能做几次」平均少估约 1 次；>12 次的组估得更差。 |

白话：**离力竭 0–3 次之间就好**，不用真力竭。高次数组估得不准，系统要容忍这点误差。

## 2. 超级组的证据

### 主要研究

| 研究 | 设计 | 发现 |
|---|---|---|
| **Zhang, Weakley 等 2025**（Sports Med） | meta，19 个研究、313 人，多为有训练经验的年轻男性 | 总次数、总负荷量和直线组一样；用时短约 37%；效率（负荷量/时间）高很多（SMD 1.74）；血乳酸、RPE 更高；CK（肌肉损伤指标）和恢复感没差别；长期力量、增肌没差别（只有 2–3 个研究） |
| 同上，按配对类型分 | 子组 | 拮抗配对：总次数更多（SMD 0.68）。同肌群配对：总负荷量更低（SMD −1.08）。上下肢交替：次数略少，不显著。 |
| Frontiers in Psychology 2022 | 交叉试验，29 名有经验者，8 个动作全身课 | 不同肌群超级组：总量少 4.2%，省 23 分钟，RPE 高 1.3 分；29 人里 18 人更喜欢超级组。 |
| Weakley 2017（EJAP） | 交叉试验，14 人 | 超级组、三组超级组：乳酸更高，24 小时后 CK 升高、跳跃能力没恢复，直线组已经恢复。建议多给恢复时间。 |
| Robbins 2010 综述 | 拮抗配对综述 | 拮抗配对是省时又有效的练力量方式；急性表现提升证据有限。 |
| Iversen 2021 综述 | 省时训练叙述综述 | 超级组、递减组、休息-暂停大约省一半时间、量不变；可能对增肌比对力量更合适。 |
| Sports Med 2026 网络 meta | 比较 7 种进阶训练法 vs 传统 | 没有任何方法在增肌上持续更好。 |
| ACSM 2026 | 立场声明 | 「组的结构」对结果没有一致影响。 |

### 三种做法对比

| | 直线组 | 拮抗 / 不相干肌群超级组 | 同肌群超级组（复合组） |
|---|---|---|---|
| 训练量 | 基准 | 一样或略多 | 明显更少 |
| 增肌 | 基准 | 没发现差别（证据少） | 没单独研究 |
| 疲劳感 / 乳酸 | 基准 | 更高 | 子组没显著差别 |
| 用时 | 基准 | 短约 1/3 | 短 |
| 本模块用不用 | 不用（用户要求） | **默认用** | 不用 |

### 配对表

| 适合 | 为什么 |
|---|---|
| 卧推 ↔ 划船；肩推 ↔ 下拉 / 引体 | 经典拮抗，次数不掉 |
| 二头弯举 ↔ 三头下压 | 拮抗，都是小重量 |
| 腿屈伸 ↔ 腿弯举 | 拮抗，器械安全 |
| 深蹲 / 腿举 ↔ 腹部动作或面拉 | 大动作配轻动作，第二个不抢恢复 |
| 侧平举 ↔ 提踵 | 互不影响，可以在原地做 |

| 不适合 | 为什么 |
|---|---|
| 深蹲 ↔ 硬拉 / 罗马尼亚硬拉 | 都压腰背、都是大重量，心肺和技术一起掉，受伤风险上升（推理，没有专门研究） |
| 硬拉 ↔ 引体 / 重划船 | 握力先没了 |
| 同一肌群的两个动作 | 总量明显降低 [Zhang 2025] |
| 两个都要占不同器械的大动作 | 健身房人多时占不住（工程约定） |

> 注意：Liftosaur 文档的超级组示例正好是 `Squat` 和 `Deadlift` 配成一组，只是演示语法，别照抄。

## 3. 每周次数变化时怎么分化

| 本周次数 | 分化 | 每肌群每周次数 | 每肌群每次组数 | 每周组数 |
|---|---|---|---|---|
| 1 | 全身 | 1 | 6–8 | 6–8 |
| 2 | 全身 A / B | 2 | 5–6 | 10–12 |
| 3 | 全身 A / B / A（下周换） | 3 | 4 | 12 |
| 4 | 上 / 下 / 上 / 下 | 2 | 5–6 | 10–12 |

- Ramos-Campo 2024 meta（14 个研究）：总量一样时，分化和全身对力量、增肌没差别。所以分化选的是「方便」：次数少就全身，4 次时上下肢分开让单次课短一些。
- **一周只有 1 次**：只能做全身。单次课的组数受上限限制（约 11 个折算组后变平），所以每周量达不到 10 组。Schoenfeld 2019 显示总量不同时每周 1 次和 3 次差别「不大」，Iversen 2021 说每周 4 组以上就有效。结论：1 次也有用，就是长得慢一点；把它当「维持 + 小幅进步」。
- **关键工程点**：A、B 两套全身课和上下肢课**共用同一个动作池**。每个动作的进阶记录跟着动作走，不跟着课表走。这样本周 2 次、下周 4 次，重量记录也不断。

## 4. 加重规则

### 双重渐进

| 来源 | 内容 |
|---|---|
| ACSM 2009 立场声明 | 能比目标次数多做 1–2 次时，加 2–10% 的重量。 |
| Plotkin 2022 RCT（43 名有经验者，8 周） | 「加重量、次数不变」vs「重量不变、加次数」：增肌、力量都差不多。 |
| Liftosaur `dp(加重, 最少次数, 最多次数)` | 次数从下限爬到上限，再加重、次数回到下限。 |
| wger `requirements.all_sets` | 注释原文：严格双重渐进，**每一组**都要到区间顶部，而且组数要记够。 |

### 规则

1. 次数区间 `[lo, hi]`，目标 RIR。
2. 上次**所有组** ≥ `hi`（且 RIR ≥ 目标 −1）→ 加重：`max(最小档, 重量×2.5% 上肢 / 5% 下肢)`；次数目标回到 `lo`。
3. 否则重量不变，下次目标每组 +1 次。
4. 连续 2 次有组 < `lo` → 重量 ×0.9。
5. 每 6 周或多个动作卡住 → 减量周。

### 新手 vs 有经验者

| | 新手（< 6 个月） | 有经验（≥ 6 个月） |
|---|---|---|
| ACSM 2009 次数 | 8–12RM | 1–12RM 轮换 |
| 加重速度 | 几乎每次都能加 | 几周才能加一档 |
| 本模块的差别 | 前 2 周 RIR 3 只学动作；之后正常按规则 | 同一套规则；双重渐进自己会变慢，不用另写分支 |
| 每周组数 | 10 组就够 | 可以慢慢往 14–20 加 |

白话：**双重渐进的好处是不用区分新手老手**，进步快的人自然更快碰到上限。

### 减量（deload）

| 研究 | 发现 |
|---|---|
| Bell 2023 Delphi 共识（21–34 位教练） | 定义：为了减轻身心疲劳而降低训练压力的一段时间。没给出统一频率。 |
| Bell 2024 问卷（246 名力量 / 健美运动员） | 平均每 5.6±2.3 周一次、约 6.4 天；减组数和次数，频率不变，RIR 上升；在卡住或关节酸痛时做。 |
| Coleman 2024 RCT（39 名有经验者，9 周） | 中途停练 1 周：增肌没差别，下肢力量略差。 |
| Sci Rep 2026 RCT（19 名新手，8 周） | 第 4、8 周改成每周 1 次、每动作 2 组：增肌和耐力没差别。 |

白话：**减量周对增肌没坏处**，频率和阈值没有最优解，6 周一次是取了调查的中间值。

## 5. 安全护栏（**不是医疗建议**）

| 项目 | 原则 | 依据强度 |
|---|---|---|
| 配对 | 见第 2 节「不适合」表 | 弱（推理） |
| 热身 | 5 分钟低强度 + 第一个复合动作 2–3 个渐进组；不用长时间静态拉伸（Iversen 2021：只在要提高柔韧性时才优先拉伸） | 弱 |
| 力竭 | 深蹲、硬拉、卧推类不练到力竭；超级组更累（RPE 更高），复合动作 RIR 留 2 | 中（Zhang 2025 RPE 更高；ACSM 2026 力竭不必要） |
| 恢复 | 超级组后 24 小时疲劳恢复更慢 [Weakley 2017]；相邻两天别连续练大重量下肢 | 弱 |
| 疼痛 | 肌肉酸胀可以继续；刺痛、关节痛、放射痛 → 停这个动作，换不痛的替代动作；连续 2 次或有肿、麻、无力 → 停练该部位、找医生 / 理疗师 | 弱（通用原则） |
| 记录 | 每组都要能标「痛」，系统才能执行上面这条 | 约定 |

> 有一个临床研究可以参考思路：Silbernagel 2007（跟腱病 RCT）用「疼痛监测模型」允许带着可控的疼痛继续运动。那是有诊断的康复场景，**不要**把它直接搬进本模块的规则。

## 6. 开源实现参考

### wger（[github.com/wger-project/wger](https://github.com/wger-project/wger)，`wger/manager/models/`，2026-11-22 读 master 分支）

数据结构是 4 层：

| 层 | 文件 | 关键字段 |
|---|---|---|
| Routine（计划） | [routine.py](https://github.com/wger-project/wger/blob/master/wger/manager/models/routine.py) | `start`、`end`、`fit_in_week`、`is_template` |
| Day（训练日） | [day.py](https://github.com/wger-project/wger/blob/master/wger/manager/models/day.py) | `order`、`is_rest`、`need_logs_to_advance`（记了日志才进下一天） |
| Slot（一个「组位」） | [slot.py](https://github.com/wger-project/wger/blob/master/wger/manager/models/slot.py) | `order`；**`is_superset` = 这个 Slot 里有多于 1 个 SlotEntry** |
| SlotEntry（组位里的一个动作） | [slot_entry.py](https://github.com/wger-project/wger/blob/master/wger/manager/models/slot_entry.py) | `exercise`、`type`（normal / warmup / dropset / myo 等）、`weight_rounding`、`class_name`（可插自定义计算类） |

**超级组**：不是单独的表，就是「一个 Slot 挂多个动作」。`Slot.set_data_gym()` 把各动作的组交错排开（动作 1 第 1 组、动作 2 第 1 组、动作 1 第 2 组……）。组数不一样也能排。

**进阶**：每个可变字段（weight / repetitions / sets / rir / rest，以及各自的 max_ 上限）都有一张 Config 表，共同父类在 [abstract_config.py](https://github.com/wger-project/wger/blob/master/wger/manager/models/abstract_config.py)：

| 字段 | 意思 |
|---|---|
| `iteration` | 第几次执行这个训练日时生效 |
| `value` | 数值 |
| `operation` | `+` / `-` / `r`（替换） |
| `step` | `abs`（绝对值）/ `percent`（百分比） |
| `repeat` | 之后每次都重复这条规则，直到出现新规则 |
| `requirements` | JSON，如 `{"rules": ["weight", "repetitions"], "all_sets": true}`：上次日志达到要求才生效 |

`requirements` 里能用的规则在 [consts.py](https://github.com/wger-project/wger/blob/master/wger/manager/consts.py) 的 `REQUIREMENT_RULES`：`weight`、`repetitions`、`rir`、`rest`、`max_weight`、`max_repetitions`。`all_sets: true` 时每一组都得达标，注释里明说这是「严格双重渐进」。不设时只要有一组达标就算。

**能借鉴的**：「Slot 挂多个动作 = 超级组」很省表；进阶规则是数据（不是代码），可以存、可以给用户看。
**不够用的**：没有「失败几次就减重」和减量周的现成字段，要靠 `class_name` 自定义计算类。

### Liftosaur（[liftosaur.com/doc/liftoscript](https://www.liftosaur.com/doc/liftoscript)）

一行一个动作的小脚本语言：

```
Bench Press / 3x8-12 / progress: dp(2.5kg, 8, 12)
Squat / 3x8 / progress: lp(5lb, 2, 1, 10lb, 3)
Bent Over Row / 3x8 180s / superset: A
```

| 内置进阶 | 意思 |
|---|---|
| `lp(加重, 成功几次, 已成功次数, 减重, 失败几次)` | 线性渐进；成功 N 次加重，失败 M 次减重 |
| `dp(加重, 最少次数, 最多次数)` | 双重渐进 |
| `sum(总次数阈值, 加重)` | 所有组次数加起来到阈值就加重 |
| `custom(state...) {~ 脚本 ~}` | 自己写；能读 `completedReps`、`reps`、`weights`、`completedRPE`、`week`、`state.xxx` |

超级组：给几个动作写同一个 `superset: 组名`，App 按顺序轮着做。

**能借鉴的**：`lp` 的「成功 N 次加 / 失败 M 次减」正好是规则 D1 + D5 的现成格式；`state` 变量可以存「连续失败几次」。

## 这些规则的弱点

| 弱点 | 说明 |
|---|---|
| 超级组长期增肌证据少 | 只有 2 个研究测了肌肉大小，样本小，多是年轻男性 |
| 阈值不是试验得出的 | 加重档（2.5% / 5%）、失败减 10%、6 周减量、单次组数上限，都是从范围或调查里挑的 |
| 组数上限 | 「单次约 11 组后变平」来自未同行评审的预印本 |
| 配对禁令 | 「深蹲不配硬拉」是推理，没有直接 RCT |
| 频率证据有分歧 | Schoenfeld 2016 说 2 次 > 1 次；2019 和 Pelland 2026 说总量相同时频率影响很小 |
| 个体差异 | 同样的方案，增肌多少人人不同；数据里看不出遗传、睡眠、蛋白质、热量 |
| 数据看不出的 | RIR 是自己估的（平均差 1 次）；动作做得标不标准、幅度够不够，重量 × 次数看不出来；疼痛只能靠用户自己标 |
| 研究人群 | 多数研究是 18–35 岁、健康、以男性为主 |

## 来源

**立场声明**
- ACSM 2026. Resistance Training Prescription for Muscle Function, Hypertrophy, and Physical Performance in Healthy Adults: An Overview of Reviews. *Med Sci Sports Exerc*. PMID 41843416. doi:[10.1249/mss.0000000000003897](https://doi.org/10.1249/mss.0000000000003897)
- ACSM 2009. Progression models in resistance training for healthy adults. *Med Sci Sports Exerc*. PMID 19204579. doi:[10.1249/mss.0b013e3181915670](https://doi.org/10.1249/mss.0b013e3181915670)

**训练量、频率、负荷、力竭**
- Schoenfeld, Ogborn, Krieger 2017. Dose-response relationship between weekly resistance training volume and increases in muscle mass. *J Sports Sci*. PMID 27433992. doi:[10.1080/02640414.2016.1210197](https://doi.org/10.1080/02640414.2016.1210197)
- Pelland et al. 2026. The Resistance Training Dose Response: Meta-Regressions… *Sports Med*. PMID 41343037. doi:[10.1007/s40279-025-02344-w](https://doi.org/10.1007/s40279-025-02344-w)
- Remmert et al. 2025（预印本，未同行评审）. Is There Too Much of a Good Thing? Meta-Regressions of the Effect of Per-Session Volume. [SportRxiv 537](https://sportrxiv.org/index.php/server/preprint/view/537)
- Baz-Valle et al. 2022. A Systematic Review of The Effects of Different Resistance Training Volumes on Muscle Hypertrophy. *J Hum Kinet*. PMID 35291645. doi:[10.2478/hukin-2022-0017](https://doi.org/10.2478/hukin-2022-0017)
- Schoenfeld, Ogborn, Krieger 2016. Effects of Resistance Training Frequency on Measures of Muscle Hypertrophy. *Sports Med*. PMID 27102172. doi:[10.1007/s40279-016-0543-8](https://doi.org/10.1007/s40279-016-0543-8)
- Schoenfeld, Grgic, Krieger 2019. How many times per week should a muscle be trained… *J Sports Sci*. PMID 30558493. doi:[10.1080/02640414.2018.1555906](https://doi.org/10.1080/02640414.2018.1555906)
- Schoenfeld, Grgic, Ogborn, Krieger 2017. Strength and Hypertrophy Adaptations Between Low- vs. High-Load Resistance Training. *J Strength Cond Res*. PMID 28834797. doi:[10.1519/jsc.0000000000002200](https://doi.org/10.1519/jsc.0000000000002200)
- Schoenfeld et al. 2021. Loading Recommendations… A Re-Examination of the Repetition Continuum. *Sports*. PMID 33671664. doi:[10.3390/sports9020032](https://doi.org/10.3390/sports9020032)
- Refalo et al. 2023. Influence of Resistance Training Proximity-to-Failure on Skeletal Muscle Hypertrophy. *Sports Med*. PMID 36334240. doi:[10.1007/s40279-022-01784-y](https://doi.org/10.1007/s40279-022-01784-y)
- Robinson et al. 2024. Exploring the Dose-Response Relationship Between Estimated Resistance Training Proximity to Failure… *Sports Med*. PMID 38970765. doi:[10.1007/s40279-024-02069-2](https://doi.org/10.1007/s40279-024-02069-2)
- Halperin et al. 2022. Accuracy in Predicting Repetitions to Task Failure in Resistance Exercise. *Sports Med*. PMID 34542869. doi:[10.1007/s40279-021-01559-x](https://doi.org/10.1007/s40279-021-01559-x)
- Singer et al. 2024. Give it a rest: … inter-set rest interval duration on muscle hypertrophy. *Front Sports Act Living*. PMID 39205815. doi:[10.3389/fspor.2024.1429789](https://doi.org/10.3389/fspor.2024.1429789)
- Ramos-Campo et al. 2024. Efficacy of Split Versus Full-Body Resistance Training… *J Strength Cond Res*. PMID 38595233. doi:[10.1519/jsc.0000000000004774](https://doi.org/10.1519/jsc.0000000000004774)

**超级组、省时训练**
- Zhang, Weakley, Li, Li, García-Ramos 2025. Superset Versus Traditional Resistance Training Prescriptions: A Systematic Review and Meta-analysis… *Sports Med*. PMID 39903375. [PMC 全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC12011898/)
- Weakley et al. 2017. The effects of traditional, superset, and tri-set resistance training structures… *Eur J Appl Physiol*. PMID 28698987. doi:[10.1007/s00421-017-3680-3](https://doi.org/10.1007/s00421-017-3680-3)
- Robbins et al. 2010. Agonist-antagonist paired set resistance training: a brief review. *J Strength Cond Res*. PMID 20733520. doi:[10.1519/jsc.0b013e3181f00bfc](https://doi.org/10.1519/jsc.0b013e3181f00bfc)
- 2022. A Comparison of Affective Responses Between Time Efficient and Traditional Resistance Training. *Front Psychol*. PMID 35783742. doi:[10.3389/fpsyg.2022.912368](https://doi.org/10.3389/fpsyg.2022.912368)
- Iversen et al. 2021. No Time to Lift? Designing Time-Efficient Training Programs for Strength and Hypertrophy. *Sports Med*. PMID 34125411. doi:[10.1007/s40279-021-01490-1](https://doi.org/10.1007/s40279-021-01490-1)
- 2026. The Effects of Advanced Resistance Training Prescription Methods… Bayesian Network Meta-analysis. *Sports Med*. PMID 41951916. doi:[10.1007/s40279-026-02428-1](https://doi.org/10.1007/s40279-026-02428-1)

**渐进、减量**
- Plotkin et al. 2022. Progressive overload without progressing load? *PeerJ*. PMID 36199287. doi:[10.7717/peerj.14142](https://doi.org/10.7717/peerj.14142)
- Bell et al. 2023. Integrating Deloading into Strength and Physique Sports Training Programmes: An International Delphi Consensus. *Sports Med Open*. PMID 37730925. doi:[10.1186/s40798-023-00633-0](https://doi.org/10.1186/s40798-023-00633-0)
- Bell et al. 2024. Deloading Practices in Strength and Physique Sports: A Cross-sectional Survey. *Sports Med Open*. PMID 38499934. doi:[10.1186/s40798-024-00691-y](https://doi.org/10.1186/s40798-024-00691-y)
- Coleman et al. 2024. Gaining more from doing less? The effects of a one-week deload period… *PeerJ*. PMID 38274324. doi:[10.7717/peerj.16777](https://doi.org/10.7717/peerj.16777)
- 2026. Effects of deload periods in resistance training on muscle hypertrophy and strength endurance in untrained young men. *Sci Rep*. PMID 41730991. doi:[10.1038/s41598-026-40612-5](https://doi.org/10.1038/s41598-026-40612-5)

**疼痛（只作思路参考）**
- Silbernagel et al. 2007. Continued sports activity, using a pain-monitoring model, during rehabilitation in patients with Achilles tendinopathy. *Am J Sports Med*. PMID 17307888. doi:[10.1177/0363546506298279](https://doi.org/10.1177/0363546506298279)

**开源实现**
- wger 源码：[wger/manager/models](https://github.com/wger-project/wger/tree/master/wger/manager/models)、[consts.py](https://github.com/wger-project/wger/blob/master/wger/manager/consts.py)、[dataclasses.py](https://github.com/wger-project/wger/blob/master/wger/manager/dataclasses.py)
- Liftosaur 文档：[Liftoscript](https://www.liftosaur.com/doc/liftoscript)
