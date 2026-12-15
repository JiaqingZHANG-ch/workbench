# 开源语言学习项目调研：可以搬到法语页的学习机制和交互（2026-12-11）

只读调研，不改代码。对象是工作台法语页（`#/french`）：5 秒接话、场景对聊、生活语岛、每日 AI 出新句、1/3/7/14/30 天卡组、纠错本。目标是日常口语、开口说，不考试。限制：不做发音评分（只有语音转写文本），不按课时排课程线，聊天中途不插练习。

## 一句话结论

「每次都一样」主要不是题少，而是**学过的东西没有回来**：对聊复盘、语岛、接话里 AI 给的句块只显示一次，没进卡组，「我的句子」接上一句就算会了，不看用没用对。好的开源项目都在做同一件事：把练习里碰到的句子收进个人句库，给它一个会变的状态，换着形式反复考，并且在真实对话里检验它。建议先做三件：**句块收进卡组**、**按是否真用上来评分**、**同一句块按熟练度换练法**。都在现有文件里改，不用引新依赖。

---

## 一、我们现在怎么做（对照用）

来自 `src/workbench/french_life.py`、`french_daily.py`、`french_coach.py`、`web/french-life.js`、`web/pages/french.js`，以及设计文档第 11 节。

| 环节 | 现状 | 缺口 |
|---|---|---|
| 5 秒接话 | 内置 16 题，加上每天 AI 新出 6 题（3 个包各 2 题），再加最多 4 道「我的句子」改写题（`generate_daily`）。先盲听，5 秒倒计时，说完翻开看地道接法和句块，AI 给发音提示、改错和 2 句范例（`reaction_coach`） | 底部按钮写着「记住句块 · 下一句」，实际只调 `/api/french/reaction/done` 记一笔（`french-life.js` `nextCard`），**句块没存下来**。每道题都是同一种练法：盲听，自由回答 |
| 「我的句子」 | 卡组到期的前 4 张改写成接话题。接上一句，就按「会了」升档（`record_reaction` → `french_daily.grade(..., "good")`），代码里留着 `shortcut:` 注释 | 不看用没用上目标句、对不对。这是「读一遍就以为会了」的情况（见第三节测验效应） |
| 场景对聊 | AI 扮法国年轻人，不打断。聊完复盘：最多 3 处改错，外加 3 个高频句块（`chat_recap`） | `CHAT_SYS` 不知道用户这几天在练哪些句块、哪些规则。复盘的 `chunks` 只返回前端显示一次，`grep chunks` 在 `french_life.py` 以外没有任何落库 |
| 生活语岛 | 讲一件今天的事，AI 先接一句，再生成 30 秒地道版 `story_fr`，可以看着文字影子跟读 | 页面上写着「明天直接讲给同学听」，但故事没存，第二天不会回来。没有「不看文字复述」这一步 |
| 卡组 | `cards` 表，固定阶梯 1/3/7/14/30 天，自评「又错了 / 差一点 / 会了」，到期积压超过 25 张就不补新卡 | 阶梯固定，不看这张卡多难。没有「总是忘」的识别（leech） |
| 进度 | 一周进度带，加上今日接了几句、聊了几轮、讲了几个语岛 | 只有「今天做了没」，没有「我会的东西在变多」的数字 |

---

## 二、项目逐个小结

### 1. Anki（ankitects/anki，33k★，授权见仓库 LICENSE，GitHub 标 NOASSERTION）

| 机制 | 内容 | 出处 |
|---|---|---|
| 每日新卡上限 + 复习上限 | 新卡默认也受复习上限约束，复习上限到了就不出新卡。手册建议积压时先停新卡 | [Deck Options › Daily Limits](https://docs.ankiweb.net/deck-options.html) |
| 学习步骤 | 新卡先按分钟级的步骤走（例如 1m、10m），Again 回到第一步 | 同上 › New Cards › Learning Steps |
| 埋兄弟卡（bury siblings） | 同一条笔记生成的其他卡推到明天，免得同一天看见同一内容的两种问法 | 同上 › Burying |
| 新旧混排 | New/Review Order 可以设成「和复习混在一起」 | 同上 › Display Order |
| Leech（总是忘的卡） | 一张卡失败 8 次就打上 leech 标签并暂停，之后每过阈值的一半再提醒一次（12、16……）。手册说最有效的处理是**换一种呈现方式**，其次是删掉，或者等相似的卡学会了再放出来 | [Leeches](https://docs.ankiweb.net/leeches.html) |
| FSRS | 默认期望保持率 90%。调高保持率，间隔变短、复习变多，建议不超过 97%。复习数「少于几百次」时，优化器可能表现不好 | [Deck Options › FSRS](https://docs.ankiweb.net/deck-options.html) |

对我们有用：埋兄弟卡和 leech「换呈现方式」都能直接治「同一句老出、老错」。

### 2. FSRS（open-spaced-repetition：fsrs4anki 4.2k★、ts-fsrs 916★、py-fsrs 547★，都是 MIT）

| 要点 | 内容 | 出处 |
|---|---|---|
| 三个量 | R = 可提取性（现在还记得的概率）；S = 稳定性（R 降到 90% 要多少天）；D = 难度，取值 1–10 | [awesome-fsrs wiki › The Algorithm](https://github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm)（fsrs4anki 的旧 wiki 页已经迁到这里） |
| 最新版本 | 页面写的是 **FSRS-7**：长、短两条遗忘曲线加权，共 34 个参数。下次间隔按期望保持率迭代求解。同一天内的复习由分数天数的曲线直接建模 | 同上 |
| 更新规则 | 记住了：S 乘一个增长因子，R 越低（越接近忘的时候复习）增长越多，D 越大增长越少。忘了：S 降为 `min(S, S_fail)`。D 按评分上下调，并向「Easy 的初始难度」回归 | 同上 › Stability / Difficulty |
| py-fsrs | `pip install fsrs`，运行时只依赖 `typing-extensions`，要求 Python ≥ 3.10（我们是 3.12）。默认 `desired_retention=0.9`，学习步骤 1m/10m，重学步骤 10m，开启间隔随机抖动（fuzz）。21 个参数（FSRS-6）。优化器是可选依赖，需要 torch | [py-fsrs README](https://github.com/open-spaced-repetition/py-fsrs)、[pyproject.toml](https://github.com/open-spaced-repetition/py-fsrs/blob/main/pyproject.toml) |
| ts-fsrs | v6 默认 FSRS-7，要求 Node ≥ 24 | [ts-fsrs README](https://github.com/open-spaced-repetition/ts-fsrs) |
| 效果证据 | srs-benchmark 用约 1 万个 Anki 用户、3.5 亿到 5.2 亿条复习记录评测。FSRS-6 的 log loss 是 0.3460，常数基线 AVG 是 0.3945（不含同日复习）。README 里**没有**和 SM-2 的文字对比数字 | [srs-benchmark README](https://github.com/open-spaced-repetition/srs-benchmark) |
| 论文 | wiki 提到墨墨背单词在 ACM KDD 和 IEEE TKDE 发表的论文是算法来源 | awesome-fsrs wiki |

对我们有用：间隔按每张卡自己的难度走，不再一刀切。单人数据量小，**只用默认参数，不跑优化器**。

### 3. LibreLingo（2.6k★，AGPL-3.0，仓库已归档）

| 机制 | 内容 | 出处 |
|---|---|---|
| 一个条目多种题型 | 每个词或短语自动生成好几种题：看图选词、选句子、拼写、听写、词块拼句（两个方向） | [docs/teaching_philosophy.md](https://github.com/LibreLingo/LibreLingo/blob/main/docs/teaching_philosophy.md)、[src/librelingo_json_export/challenges.py](https://github.com/LibreLingo/LibreLingo/blob/main/src/librelingo_json_export/challenges.py) |
| 同一条目由易到难 | 同一个词「绝不会先考拼写、再考看图选」，题型按优先级排：识别 → 回忆 → 产出 | [docs/courses/challenge.md › Challenge order](https://github.com/LibreLingo/LibreLingo/blob/main/docs/courses/challenge.md) |
| 随机分组，减少疲劳 | 文档原话：随机拆分「让练习不那么可预测，减轻疲劳」，还能「增加碰到新词的机会」 | teaching_philosophy.md › How and why are challenges split |
| 过期技能 | 学完的技能会变成 stale，要练一下才恢复 fresh | 同上 |

对我们有用：这是治「每次都一样」最直接的一招。**内容照样重复，练法随熟练度变**。

### 4. Lute v3（LuteOrg/lute-v3，1.7k★，MIT）和 LinguaCafe（1.5k★，GPL-3.0）：LingQ / Readlang / LWT 一类的开源替代

| 机制 | 内容 | 出处 |
|---|---|---|
| 词状态 | Lute：1–5 级，另有 Well Known（99）和 Ignored（98） | [lute/models/term.py](https://github.com/LuteOrg/lute-v3/blob/master/lute/models/term.py)（`class Status`） |
| 读的时候顺手标 | 生词显示成蓝色，点开写释义就存下来。一页读完点绿勾，剩下没标的全部记成 Well Known | [Lute manual › Reading](https://github.com/LuteOrg/lute-manual/blob/master/src/usage/reading/reading.md) |
| 难度预估 | 书单上显示接下来 5 页里各状态词的占比，让人知道前面有多难 | [Lute manual › stats](https://github.com/LuteOrg/lute-manual/blob/master/src/usage/books/stats.md) |
| 多词短语 | 两个项目都能把多个词存成一个「短语」 | LinguaCafe wiki › 3. Usage and features（Reading 一节） |
| 等级与复习 | LinguaCafe：New / Learning（1–7，越接近 0 出现越少）/ Known / Ignored。复习用「类似 Leitner」的 SRS，另有不改数据的练习模式 | LinguaCafe wiki › Reading、Review |
| 目标追踪 | 每天读了多少词、标了多少、复习了多少，首页设每日目标，日历看历史 | LinguaCafe wiki › Goal Tracking |
| 只做阅读 | Lute 自己写明「只为阅读设计，没有测验」，要测验就导出到 Anki | [Lute manual › background](https://github.com/LuteOrg/lute-manual/blob/master/src/background.md) |

对我们有用：**状态随使用变化**，和**看得见的「会的在变多」**。阅读器本身不适合（见第五节）。

### 5. asbplayer（1.6k★，AGPL-3.0）和 VocabSieve（557★，GPL-3.0）：Language Reactor、Migaku 一类的开源替代

| 机制 | 内容 | 出处 |
|---|---|---|
| 一键挖句 | 从带字幕的视频直接做多媒体卡（句子、截图、音频） | [asbplayer README](https://github.com/killergerbah/asbplayer) |
| 播放模式 | 自动暂停（每条字幕开头或结尾停）、单句重复、跳过无字幕段（condensed） | 同上 |
| 按状态上色 | 字幕里的词按 uncollected / unknown / learning 着色，状态从 Anki 同步，另有当前片段的理解度统计 | 同上 |
| 低摩擦挖句 | VocabSieve：查词、存卡「一两下按键」。也能从电子书高亮批量转句卡 | [VocabSieve README](https://github.com/FreeLanguageTools/vocabsieve) |

对我们有用：**收藏一句只要一下点击，存下来的是整句和语境**。我们的「句块」按钮正缺这一下。

### 6. Clozemaster（闭源 App；官方 CLI langovation/clozemaster-cli 是 MIT）

| 机制 | 内容 | 出处 |
|---|---|---|
| 挖空句 | 整句里挖掉一个词让人填。句子和翻译都来自 Tatoeba，词频表来自 Wiktionary | [Clozemaster FAQ](https://www.clozemaster.com/faq) |
| 掌握度 | 0 → 25 → 50 → 75 → 100%，默认间隔 1、10、30、180 天。**任何时候答错都回到 0%** | 同上 |
| 答题方式 | 多选、键入、听力、翻卡四种，可以切换。半速重放、提示、讲解句子 | [clozemaster-cli README](https://github.com/langovation/clozemaster-cli) |

对我们有用：**换答题方式但不换内容**，和 LibreLingo 是一个思路。答错回到 0 的规则很简单，我们的「又错了」已经是这样。

### 7. Tatoeba（句库）

| 要点 | 内容 | 出处 |
|---|---|---|
| 文本授权 | 默认 **CC BY 2.0 FR**，要署原句作者。另有一个 CC0 子集的单独下载 | [Downloads](https://tatoeba.org/en/downloads)、[Terms of use § 6.2–6.5](https://tatoeba.org/en/terms_of_use) |
| 音频授权 | 由贡献者自己选。`sentences_with_audio` 的 license 字段**为空就不能在 Tatoeba 以外使用** | Downloads |
| 格式 | 制表符分隔、`.tar.bz2`，每周六更新 | Downloads |

### 8. AI 口语对话类

| 项目 | 机制 | 出处 |
|---|---|---|
| Polyglot（liou666/polyglot，2.6k★，GPL-3.0） | 自定义 AI 人物和对话场景。按住空格说话。能回听自己的语音。**AI 回复可以先模糊**（先听，再看字）。朗读时高亮正在读的词。TTS 和发音都靠 Azure | [README](https://github.com/liou666/polyglot) |
| Enjoy / 人人都能用英语（ZuodaoTech/everyone-can-use-english，40k★，GPL-3.0） | 逐句跟读，每句记「练习次数、时长」。发音评估用 Azure（`enjoy/src/main/db/models/pronunciation-assessment.ts`）。配套的训练法：**用母语写 100–150 字自己的内容，AI 转成外语和音频，然后跟读、朗读，直到能完整背诵**，每天交第一遍和最后一遍的录音 | [README](https://github.com/ZuodaoTech/everyone-can-use-english)、[1000h.org 训练任务](https://1000h.org/training-tasks/kick-off.html)、`enjoy/src/i18n/zh-CN.json`（`shadowing`、`recordingsCount`） |
| Nihongo Dojo（ayameira/nihongo-dojo，18★，AGPL-3.0，支持法语） | 星不多，但机制正对我们的缺口：系统提示里放进**全部「Learning」状态的词汇和语法**，好让对话用上正在学的东西。后台的 Listener 从用户消息里提取学习者事实（目标、弱点）。语法评估器每 24 小时最多评一次，同一语法点至少要有 3 条相关消息才送 AI 判断 | [README](https://github.com/ayameira/nihongo-dojo)、[backend/app/core/context_builder.py](https://github.com/ayameira/nihongo-dojo/blob/main/backend/app/core/context_builder.py)、`backend/app/services/grammar_assessor.py`、`listener_service.py` |

闭源，略过：Mochi、Speechling、Migaku、Language Reactor、Readlang、LingQ（开源替代见上面第 4、5 项）。

---

## 三、研究依据（只列和建议直接相关的）

- **测验效应**：Roediger & Karpicke (2006), *Psychological Science* 17(3):249–255, doi:10.1111/j.1467-9280.2006.01693.x（[PubMed 16507066](https://pubmed.ncbi.nlm.nih.gov/16507066/)）。5 分钟后测，重读的成绩更好；2 天、1 周后测，**之前被测过的记得明显更牢**。而且重读让学生对自己的记忆**更有信心**。对应我们「看了答案、接上一句就当会了」的问题。
- **重复讲同一内容练流利度（4/3/2）**：de Jong & Perfetti (2011), *Language Learning* 61(2):533–568。同一话题依次讲 4、3、2 分钟的重复组，后测流利度提高得比不重复组多。后续研究提醒：一味压缩时间、逐字重复，可能把错误也练成自动化，对准确度、复杂度的效果也不稳定。（只核对了题录和摘要层面的转述，全文没读到，见最后「没能核实的」。）
- **间隔重复**：FSRS 的建模和评测见第二节第 2 项。

---

## 四、改进建议（按价值排序）

### 1. 句块收进卡组：「记住句块」真的记住
- **借鉴**：asbplayer、VocabSieve 的一键挖句；Lute、LinguaCafe「碰到就存，带状态」。
- **现在**：接话的 `chunks`、AI 的 `native_examples`、对聊复盘的 3 个 `chunks`、语岛的 `chunks` 和 `story_fr`，只显示一次。按钮写着「记住句块」，什么也没存。
- **改法**：
  - 每个句块、范例旁边加一个「⭐ 收下」（默认不收，避免卡组膨胀）。收下的写进新表 `chunks(id, fr, zh, ctx, src, day)`。
  - `french_daily._sources` 加第三种卡 `kind="c"`：正面写中文意思加场景，背面写法语。
  - `_fill` 每天给 c 类留 2–3 个新卡名额（和 `NEW_X`、`NEW_F` 并列）。
  - 「我的句子」包自然就能吃到这些句块，每天回来的是**自己挑过的、真场景里的话**，不是 16 句老题。
- **改动量**：中。涉及 `french_life.py`（存表；`chat_recap` 和 `island_story` 返回的数据带上可收藏的 id）、`french_daily.py`（`_sources` / `_fill` / `_mix`）、`api.py`（`POST /api/french/chunk`）、`web/french-life.js`（三处收藏按钮）。

### 2. 「我的句子」按真用上了没有来评分，不再「接上就算会」
- **借鉴**：测验效应（重读给人虚假的信心）；Clozemaster 答错回到 0%；FSRS、Anki 的 Again/Hard/Good。
- **现在**：`record_reaction` 对 `card` 一律 `grade("good")`。
- **改法**：前端在 `nextCard` 调 `done` 时，把目标句（`replies[0].fr`，即用上那张卡的回答）一起带上。后端判三档：
  - 听写里没出现目标表达的关键词：「差一点」（hard），明天再来。
  - 出现了，但 `reaction_coach` 的 `fautes` 里有这张卡的规则：「又错了」（again）。
  - 出现了，也没错：「会了」（good）。

  关键词比对用 `french-voice.js` 里现成的 `compareFrench`（LCS 逐词，已经处理了省音和重音），只比文本，不碰发音。
- **改动量**：小。涉及 `french_life.record_reaction`、`web/french-life.js` `nextCard`，补 1–2 个 pytest（`tests/` 下现有法语测试的写法）。

### 3. 同一句块按熟练度换练法，内容重复、形式不重复
- **借鉴**：LibreLingo 的「同一条目由易到难，按题型优先级出」和「随机分组减疲劳」；Clozemaster 的多种答题方式；Polyglot 的「先模糊、只听」。
- **现在**：所有接话题都是一种练法：盲听，5 秒自由回答。
- **改法**：按卡的档位给 `mode`，前端 `paintCard` 按 mode 画：
  - 档 0「听 + 跟读」：显示整句，听一遍，跟读一遍（`compareFrench` 已经能做逐词点亮）。
  - 档 1「听挖空」：法国人的话照常播，答案句里挖掉句块，只给中文提示，开口补全整句。
  - 档 2「5 秒接话」：现在这种。
  - 档 3 以上「放进对聊」：见第 4 条。

  三个内置包的出题顺序也加一点随机：同包内按「最久没练」排，前 N 个里随机抽。
- **改动量**：中。涉及 `french_life.overview`（给每题附 `mode`）、`web/french-life.js` `reactionStage`（多两种画法）。

### 4. 对聊带上「这几天要练的句块和规则」，聊完核对用上了没有
- **借鉴**：Nihongo Dojo 的 `context_builder`：把 Learning 状态的词汇和语法放进系统提示，让对话主动用上；它的语法评估器只在相关消息够多时才判。
- **现在**：`CHAT_SYS` 只有角色和场景。复盘只看错，不看「练的东西用上没有」。
- **改法**：
  - `chat_turn` 的提示里加「【这几天在练】」：最多 3 个到期句块，加上本周重点规则（`french_daily.focus`）。要求 AI **只制造能用上它们的话头，不提示、不点名**，这样不违反「聊天中途不插练习」。
  - `RECAP_SCHEMA` 加 `used: [句块 id]`，复盘时显示「这次用上了 ✓ X、Y」。用上的按 good 记一次复习。
- **改动量**：小到中。只涉及 `french_life.py`（`CHAT_SYS`、`chat_turn`、`RECAP_SYS` / `RECAP_SCHEMA`、`chat_recap`），前端复盘卡加一行。

### 5. 语岛做成「自己的故事背下来」：今天复述，明天再讲
- **借鉴**：Enjoy / 1000h：用母语写自己的内容，AI 转外语，跟读、朗读，直到背下来，每天保留第一遍和最后一遍录音；Polyglot：回听自己的语音；4/3/2 重复复述（de Jong & Perfetti 2011）。
- **现在**：生成 `story_fr`，可以看着字跟读，然后就结束了。
- **改法**：
  - 结果页在「影子跟读」后面加一步「**合上文字再讲一遍**」：隐藏 `story_fr`，开口复述，用 `compareFrench` 算覆盖了原文多少个词（只算文字，不评发音），可以再来一遍，给一个比第一遍短的时间条。
  - 第一遍和最后一遍录音留在本页回听（`french.js` 已经有 `MediaRecorder` 的写法）。
  - `story_fr` 存进新表 `islands_log(day, island, story_fr, story_zh)`。**第二天打开语岛，第一项是「昨天的故事，再讲一遍」**，讲完再进新故事。
- **改动量**：中。涉及 `french_life.island_story`（存故事）、`overview`（带上昨天的故事）、`web/french-life.js` `islandStage`。
- **注意**：后续研究提醒逐字重复可能把错误练成自动化。所以复述对照的是 AI 改好的地道版，不是自己的原话。

### 6. 卡组排期换成 FSRS，并处理「总是忘」的卡
- **借鉴**：py-fsrs（MIT，只依赖 `typing-extensions`）；Anki 的 leech 规则和「换呈现方式」建议；Anki 的埋兄弟卡。
- **现在**：固定 1/3/7/14/30 天，难的和容易的走一样的节奏。
- **改法**：
  - `cards` 表加一列 `fsrs TEXT`，存 `Card.to_dict()`。`grade()` 里把 again/hard/good 映射成 `Rating.Again/Hard/Good`，用默认参数和 `desired_retention=0.9`，**不跑优化器**（Anki 手册：几百条复习以下 FSRS 可能表现不好）。旧卡按现在的档位换算一个初始 due，平滑迁移。
  - 加 leech：一张卡累计 again 达到 6–8 次（Anki 默认 8），就不再原样出，改成让 AI 用新场景、新问法重写这道接话题，正好用上每日出题已有的那条路。
  - 同一张卡当天在「我的句子」接话里出现过，就不在「旧错句」翻卡里再出（埋兄弟卡）。
- **改动量**：中。涉及 `pyproject.toml`（加 `fsrs`）、`french_daily.py`（`_db`、`grade`、`today`、`_good_in`）、`french_life.generate_daily`（leech 重写），以及测试。规则复习（`french.py` 的 `_sched`）可以先不动。
- **为什么排第 6**：单人每天十来张卡，排期算法上的差别远不如 1–5 条显眼。先让句子回来、练法变化，再调间隔。

### 7. 看得见「会的在变多」
- **借鉴**：Lute 的状态占比、LinguaCafe 的 Known 数和 Goal Tracking 日历、asbplayer 的理解度统计。
- **现在**：一周进度带只显示「今天做没做」。
- **改法**：在法语页概览已有的「三个真数」位置换上：
  - 「已经会了的句块数」：FSRS 稳定性超过 21 天，或者阶梯到了 14 天以上，按周画增长。
  - 「本周在对聊里用上了几个自己的句块」：数据来自第 4 条的 `used`。

  不加积分、排行榜。
- **改动量**：小。涉及 `french_life.overview`、`french_daily.today`、`web/pages/french.js`。

### 8. 内置题少的时候，至少保证同一天不重复、排序不可预测
- **借鉴**：LibreLingo 的随机分组；Anki 的新旧混排加埋兄弟卡。
- **现在**：AI 没出题时（没 key、断网），16 道内置题按「最久没练」排，顺序固定。默认打开的包也是确定的。
- **改法**：
  - 最久没练的前 6 题里随机取顺序。
  - 已经在「我的句子」里出现的卡，当天的翻卡卡组跳过（和第 6 条的埋兄弟卡同一处改）。
  - AI 出题失败时，在页面上明说「今天用的是内置题」，不让人以为又是同一批。
- **改动量**：小。涉及 `french_life.overview`、`web/pages/french.js`。

---

## 五、看起来很酷但不建议做的

| 东西 | 来自 | 为什么不做 |
|---|---|---|
| 发音打分（Azure Pronunciation Assessment） | Enjoy、Polyglot | 和「不做发音评分」直接冲突，还要另接一个付费服务。我们用 `compareFrench` 只比文字就够了 |
| 完整的阅读器（生词点选、整本书状态统计） | Lute、LinguaCafe、LingQ / Readlang 类 | 要大量阅读语料，目标是开口说，不是读。只借「状态」和「会的在变多」两个点（建议 1、7） |
| 视频字幕挖句 | asbplayer、Language Reactor 类 | 要有剧集、字幕来源和浏览器扩展。以后想练听力可以再看，现在不做 |
| 技能树、课时线 | LibreLingo | 和「不按课时排课程线」冲突，而且仓库已经归档 |
| 批量导入 Tatoeba 句库 | Tatoeba、Clozemaster | 句子偏书面、偏通用，不贴健身房、同学之间这类日常口语。文本是 CC BY 2.0 FR，要**逐句署原作者**；音频授权逐条不同，license 字段为空就不能用。真要用，只取 CC0 子集，或者把作者名一起存下来显示 |
| 键入式挖空 | Clozemaster | 练的是打字和拼写，不是开口。挖空改成「听 + 说」（建议 3） |
| 跑 FSRS 优化器 | FSRS | 要 torch，单人数据量不够（Anki 手册说几百条以下不准），默认参数就行 |
| 积分、排行榜、连续打卡惩罚 | Clozemaster 积分等 | 单人工作台，没有比较对象。进度带已经够用，再加只会多一个压力源 |
| 对话中途弹出小练习 | 很多 AI tutor 的常见做法 | 用户 11-26 明确不要。建议 4 只在 AI 的话头里埋机会，不打断 |

---

## 六、来源列表

- Anki 手册：[Deck Options](https://docs.ankiweb.net/deck-options.html)、[Leeches](https://docs.ankiweb.net/leeches.html)
- FSRS：[awesome-fsrs wiki › The Algorithm](https://github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm)、[py-fsrs](https://github.com/open-spaced-repetition/py-fsrs)（README、pyproject.toml）、[ts-fsrs](https://github.com/open-spaced-repetition/ts-fsrs)、[srs-benchmark](https://github.com/open-spaced-repetition/srs-benchmark)、[fsrs4anki](https://github.com/open-spaced-repetition/fsrs4anki)
- LibreLingo：[teaching_philosophy.md](https://github.com/LibreLingo/LibreLingo/blob/main/docs/teaching_philosophy.md)、[challenge.md](https://github.com/LibreLingo/LibreLingo/blob/main/docs/courses/challenge.md)、[challenges.py](https://github.com/LibreLingo/LibreLingo/blob/main/src/librelingo_json_export/challenges.py)
- Lute：[lute-v3 term.py](https://github.com/LuteOrg/lute-v3/blob/master/lute/models/term.py)、[manual: background](https://github.com/LuteOrg/lute-manual/blob/master/src/background.md)、[reading](https://github.com/LuteOrg/lute-manual/blob/master/src/usage/reading/reading.md)、[stats](https://github.com/LuteOrg/lute-manual/blob/master/src/usage/books/stats.md)
- LinguaCafe：[README](https://github.com/simjanos-dev/LinguaCafe)、[Wiki › 3. Usage and features](https://github.com/simjanos-dev/LinguaCafe/wiki)
- asbplayer：[README](https://github.com/killergerbah/asbplayer)；VocabSieve：[README](https://github.com/FreeLanguageTools/vocabsieve)
- Clozemaster：[FAQ](https://www.clozemaster.com/faq)、[clozemaster-cli](https://github.com/langovation/clozemaster-cli)
- Tatoeba：[Downloads](https://tatoeba.org/en/downloads)、[Terms of use](https://tatoeba.org/en/terms_of_use)
- Polyglot：[README](https://github.com/liou666/polyglot)；Enjoy：[README](https://github.com/ZuodaoTech/everyone-can-use-english)、[1000h 训练任务](https://1000h.org/training-tasks/kick-off.html)；Nihongo Dojo：[README](https://github.com/ayameira/nihongo-dojo)、[context_builder.py](https://github.com/ayameira/nihongo-dojo/blob/main/backend/app/core/context_builder.py)
- 论文：Roediger & Karpicke 2006（[PubMed 16507066](https://pubmed.ncbi.nlm.nih.gov/16507066/)）；de Jong & Perfetti 2011, *Language Learning* 61(2):533–568

### 没能核实的
- de Jong & Perfetti 2011：原文 PDF 链接 404，只核对了题录和检索摘要，具体效应量、能否迁移到新话题没有读到。
- LinguaCafe 的复习算法：wiki 只写了「类似 Leitner」，没有读源码确认档位怎么升降。
- Clozemaster：「100% 之后改用 SM-2 easiness」只出现在官方论坛的讨论帖里，不确定是否已经上线，文中没有采用。
- Enjoy 的跟读流程：只从源码文件名和 i18n 字符串推断（逐句录音、计次数），没有实际运行。
- GitHub 上没有找到星数过千、专门做「AI 口语陪练」、而且还在维护的开源项目。Polyglot（2.6k★，最后推送 2025-09）是最接近的；Nihongo Dojo 星很少，只借它的机制。
- Mochi、Speechling、Migaku、Language Reactor、Readlang、LingQ 都是闭源，没有调研。
