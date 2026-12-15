# 开源「AI 软件公司」框架调研：从想法到发布，谁来扮哪个角色（2026-12-14）

只读调研，没有运行任何下载的代码。参照物是 MetaGPT（「Code = SOP(Team)」：产品经理 → 架构师 → 项目经理 → 工程师 → QA）。问题：2025–2026 年还在活跃的开源框架和方法里，哪些在做同一件事（扮演软件公司的各个角色，把一个产品从想法带到发布），哪些适合**一个人、长期迭代同一个产品**，以及工作台能从里面借什么。

星数、许可、最近提交都是 2026-12-14 通过 GitHub API（`gh api repos/<owner>/<repo>`、`.../commits?per_page=1`、`.../releases/latest`）查的。「GitHub 标 NOASSERTION」表示 GitHub 没识别出许可类型，这时另外读了 LICENSE 文件。

## 一句话结论

「一次性生成整个项目」的老路线（MetaGPT、ChatDev 1.0、gpt-pilot、AgentVerse）已经停更或者转向了：MetaGPT 最后一个 release 是 2024 年，默认团队里的 QA 已经被注释掉；ChatDev 2.0 改成了通用的零代码多 agent 平台；gpt-pilot 已停止维护，还出过一次投毒事故。现在活跃的主流是**规格驱动 + 技能包**：spec-kit、OpenSpec、BMAD-METHOD、Superpowers、GSD Core。它们不再「模拟一家公司开会」，做的是三件事：**把意图写成留在仓库里的文件、在关键处停下来等人点头、让和实现者不同的审查者拿证据核对「做完了」**。工作台已经有后两件的雏形（Superpowers 的 spec/plan 目录，reality-checker 和 3 次重试），缺的是：**想法阶段的 go/kill 关口、能被逐条核对的验收句式、「built」和「done」分开、长期规格怎么跟着代码一起演进**。

---

## 一、项目逐个小结

### 1. MetaGPT（FoundationAgents/MetaGPT，原 geekan/MetaGPT，71.7k★，MIT）

- 最近提交 2026-01-21；最新 release v0.8.1，2024-04-22（[releases](https://github.com/FoundationAgents/MetaGPT/releases)）。README 最新一条新闻是 2025-03-10（[README](https://github.com/FoundationAgents/MetaGPT)）。仓库没归档，但 2026 年只有 1 月有提交。
- **继任者**：2025-02-19 发布了商业产品 MGX（MetaGPT X，mgx.dev），README 称它是「the world's first AI agent development team」。开源仓库里没找到 MGX 本身的代码，**MGX 是否开源：没查到**。Data Interpreter 在仓库里（[metagpt/roles/di/](https://github.com/FoundationAgents/MetaGPT/tree/main/metagpt/roles/di)），用于数据分析类任务，不是软件公司流程。

| 项 | 内容 | 出处 |
|---|---|---|
| 经典角色和产物 | ProductManager「Alice」写 PRD（`WritePRD`）→ Architect「Bob」盯 `WritePRD`，产出系统设计（`WriteDesign`）→ ProjectManager 写任务（`WriteTasks`）→ Engineer「Alex」写代码（`WriteCode`，可选 `WriteCodeReview`、`SummarizeCode`）→ QaEngineer「Edward」写测试、跑、修（`WriteTest` / `RunCode` / `DebugError`），最多 `test_round_allowed = 5` 轮 | [product_manager.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/roles/product_manager.py)、[architect.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/roles/architect.py)、[engineer.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/roles/engineer.py)、[qa_engineer.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/roles/qa_engineer.py) |
| **默认团队已经变了** | `software_company.py` 现在雇的是 `TeamLeader, ProductManager, Architect, Engineer2, DataAnalyst`。`ProjectManager()` 和 `QaEngineer()` 都被注释掉了。`--run-tests` 默认 `False` | [software_company.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/software_company.py) |
| 人在环里 | 角色有 `is_human` 字段，可以由人扮演（走 `HumanProvider`）。流程里没有「等人批准 PRD 再往下走」的关口 | [role.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/roles/role.py)、[human_provider.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/provider/human_provider.py) |
| 验证 | 代码审查默认开（`code_review=True`），测试默认关。没有独立于工程师的「做完」判定 | software_company.py |
| 长期项目 | 有增量模式 `--inc` 和 `--project-path`（「Incremental mode. Use it to coop with existing repo」） | 同上 |

**适合单人长期迭代吗**：不适合。核心是按轮数（`n_round=5`）一口气跑完，产物是生成项目里的文档，没有跨会话的状态，也没有人工关口。可借的只有「每个角色只盯上游的一种产物」（`_watch`）这个结构。

### 2. ChatDev（OpenBMB/ChatDev，35.0k★，Apache-2.0）

- 最近提交 2026-10-30；最新 release v2.2.0，2026-03-23。
- 2026-01-07 发布 ChatDev 2.0（DevAll），定位改成「A Zero-Code Multi-Agent Platform for Developing Everything」。经典的「虚拟软件公司」移到了 `chatdev1.0` 分支（[README](https://github.com/OpenBMB/ChatDev)）。

| 项 | 内容 | 出处 |
|---|---|---|
| 1.0 角色 | CEO、Counselor、CHRO、CPO、CTO、Programmer、Code Reviewer、Software Test Engineer、CCO | [ChatChainConfig.json（chatdev1.0 分支）](https://github.com/OpenBMB/ChatDev/blob/chatdev1.0/CompanyConfig/Default/ChatChainConfig.json) |
| 1.0 阶段链 | DemandAnalysis → LanguageChoose → Coding → CodeCompleteAll（最多 10 轮）→ CodeReview（评审意见 + 修改，最多 3 轮）→ Test（错误总结 + 修改，最多 3 轮）→ EnvironmentDoc → Manual | 同上 |
| 2.0 | 用 YAML 描述节点图，节点类型有 `agent`、`human`、`loop_counter` 等。1.0 的软件公司流程被改写成一个工作流 `ChatDev_v1.yaml` 保留下来 | [yaml_instance/ChatDev_v1.yaml](https://github.com/OpenBMB/ChatDev/blob/main/yaml_instance/ChatDev_v1.yaml)、[demo_human.yaml](https://github.com/OpenBMB/ChatDev/blob/main/yaml_instance/demo_human.yaml) |
| 人在环里 | 1.0：2023-09 的 Human-Agent-Interaction 模式，人当 reviewer 给程序员提意见。2.0：Launch 页可以看实时日志、中间产物，在 `human` 节点给反馈 | README |
| 长期项目 | 1.0 在 2023-11 加了增量开发（`--config "incremental"` 加源码路径）。README 没说 2.0 是否保留，**没查到** | README |

**适合单人长期迭代吗**：不适合。1.0 是一次性生成小程序（典型是小游戏），角色之间靠聊天交接，产物不留在仓库里。2.0 是通用编排平台，要自己搭流程，不提供方法论。

### 3. BMAD-METHOD（bmad-code-org/BMAD-METHOD，56.7k★，LICENSE 文件是 MIT，GitHub 标 NOASSERTION）

- 最近提交 2026-12-13；最新 release v7.2.1，2026-12-07。v6.12 冻结，只修 bug（[README](https://github.com/bmad-code-org/BMAD-METHOD)、[LICENSE](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/LICENSE)；另有 [TRADEMARK.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/TRADEMARK.md)）。
- 形态：装进 Claude Code、Codex、Cursor 等工具的一组技能和角色，不是独立运行时。

| 项 | 内容 | 出处 |
|---|---|---|
| 角色 | 总调度 `bmad`（「Chief of Staff」）加 6 个专家：Mary（业务分析）、John（产品经理）、Sofia（产品负责人，切故事、管票）、Sally（UX）、Winston（架构）、Amelia（开发，也做审查、端到端测试和复盘）。可选模块里有 Murat（测试架构师，管测试策略和发布关口） | [docs/agents/agents.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/agents/agents.md)、README |
| 四个活动 | Clarify（为什么做，值不值得）→ Plan（做什么、怎么做、什么顺序）→ Build and verify → Learn and adjust。文档强调「The activities are not a sequence」：小修直接从 Build 开始 | [how-bmad-works.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/start/how-bmad-works.md) |
| 交接产物 | 简报、商业论证、PRFAQ → PRD → `DESIGN.md` / `EXPERIENCE.md`、架构文档、ADR、API 契约 → 票树（initiative → epic → story，带验收标准，存在 `_bmad-output/`）→ 每个故事一份 build plan（记录状态和证据）→ 代码、测试、本地提交 → 史诗复盘。**「the ticket that serves as the spec at each level」**：决定都写回票里，新会话从同一份规格开始 | 同上、[ticket-tree.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/reference/ticket-tree.md) |
| Clarify 的产出 | 「A clear intent: what should be true, what must not change, and what is out of scope」 | how-bmad-works.md |
| 人工关口 | build plan 状态 `draft`（等问题或批准）→ `ready-for-dev`（计划已批准）→ `in-progress` → `in-review` → `built`（实现、自审、本地提交完成，**等你验收**）。「A build never marks its own story done; acceptance stays your call」。不经允许不 push | [build-and-verify.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/build-and-verify.md) |
| 审查 | `quick`：一个不带上下文的审查者看计划、项目规则和 diff。`thorough`：4 个并行视角，Blind Hunter、Edge Case Hunter、Verification Gap Reviewer、Intent Alignment Auditor。之后分诊：在原位置验证这条问题是真的，定严重度，误报要记录驳回理由，结论分 `patch` / `defer`（改动之前就有的 bug，记进 `deferred-work.md`）/ `decision needed`。**「If a third review pass still uncovers serious problems, the real issue usually sits upstream in weak design or unclear requirements; fix the root cause instead of looping review again」** | [review-a-change.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/review-a-change.md) |
| 无人值守 | `bmad-build-auto` 一次跑一个故事，停在 `built` 或 `blocked`。碰到需求不清（intent gap）、检查失败、审查修复不收敛就标 `blocked` 并写明原因，仓库保持干净。建议先手动做前几个故事，把代码模式定下来 | [autonomous-development-loops.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/autonomous-development-loops.md) |
| 长期项目 | `bmad-project-context` 在 `AGENTS.md` 里维护一小块经过验证的指令：先检查每条规则提到的路径存不存在，每次改动都要人批准。有「Start in an Existing Codebase」指南 | [set-and-maintain-project-context.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/existing-codebases/set-and-maintain-project-context.md) |

**适合单人长期迭代吗**：适合，是这批里角色最完整、也最照顾长期项目的。代价是重：6 个人格、票树、几十个技能。单人可以只借它的状态机、审查分诊和「意图三问」。

### 4. GitHub spec-kit（github/spec-kit，155.5k★，MIT）

- 最近提交 2026-12-11；最新 release v1.5.0，2026-12-09（[README](https://github.com/github/spec-kit)）。
- 形态：`specify` CLI 加一组装进编码 agent 的技能。支持的集成很多，文档里有 `claude` 和 `agy`（Antigravity）两个（[integrations/agy.md](https://github.com/github/spec-kit/blob/main/docs/integrations/agy.md)）。

| 项 | 内容 | 出处 |
|---|---|---|
| 角色 | **没有人格角色**，只有按顺序跑的步骤 | [cheat-sheet.md](https://github.com/github/spec-kit/blob/main/docs/cheat-sheet.md) |
| 步骤和产物 | `/speckit-constitution`（项目原则，`.specify/memory/constitution.md`）→ `/speckit-specify`（what 和 why，`specs/<feature>/spec.md`）→ `/speckit-clarify`* → `/speckit-plan`（how，`plan.md`）→ `/speckit-checklist`*（需求质量清单，`checklists/`）→ `/speckit-tasks`（按依赖排序，`tasks.md`）→ `/speckit-analyze`*（只读，查各产物之间的矛盾）→ `/speckit-implement` → `/speckit-converge`。带 * 的是可选质量关 | 同上 |
| 想法评估（扩展） | `assess-intake → research → define → shape → decide`，结果是 `go` / `needs-clarification` / `kill`，「not an implementation」。`go` 之后把 `decision.md` 交给 `/speckit-specify` | cheat-sheet.md、README |
| 修 bug（扩展） | `bug-assess → bug-fix → bug-test`，结论 `verified` / `partial` / `failed`，只有 `verified` 才算修好 | README |
| 人工关口 | 每个技能单独跑，「reviewing each result before continuing」 | README |
| 验证 | `converge` 对照 spec、plan、tasks 和 constitution 检查实现，**只能追加**：唯一会写的是把剩下的工作追加进 `tasks.md`，「It does not rewrite artifacts to accept code as a replacement for documented intent」。重复 implement → converge，直到报告 `Converged` | [evolving-specs.md](https://github.com/github/spec-kit/blob/main/docs/how-to/evolving-specs.md) |
| 长期项目 | 现有仓库用 `specify init --here --force` 接入，先提交一个可审查的基线。constitution 只写仓库里已经成立、或者团队明确同意的规则，「Do not invent standards merely to fill the constitution template」。需求变了，先改 `spec.md`，再改 plan 和 tasks，再实现；「The implementation is evidence for the discussion, not a replacement source of requirements」 | [existing-projects.md](https://github.com/github/spec-kit/blob/main/docs/how-to/existing-projects.md)、evolving-specs.md |

**适合单人长期迭代吗**：适合，而且轻。不带角色扮演，「converge 只追加、不改规格」这条规则正好拿来定义「独立核对做完」。

### 5. OpenSpec（Fission-AI/OpenSpec，77.1k★，MIT）

- 最近提交 2026-12-14；最新 tag v2.4.1（提交日期 2026-12-12）。GitHub Releases 里**没查到**正式 release（[README](https://github.com/Fission-AI/OpenSpec)）。

| 项 | 内容 | 出处 |
|---|---|---|
| 角色 | 没有人格角色 | README |
| 结构 | `openspec/specs/` 是正本（「Source of truth — how your system currently works」），`openspec/changes/<name>/` 一个改动一个文件夹，里面是 proposal、delta specs、design、tasks。归档时 delta 合并进正本，文件夹移到 `changes/archive/<日期>-<name>/`，为什么改的上下文一起留下 | [docs/concepts.md](https://github.com/Fission-AI/OpenSpec/blob/main/docs/concepts.md) |
| Delta specs | 只写变化：`## ADDED Requirements` / `## MODIFIED Requirements` / REMOVED。需求用 WHEN/THEN 场景写。「Brownfield-first」 | 同上 |
| 流程 | explore（可选）→ propose → apply → verify（可选，扩展档）→ archive | [docs/workflows.md](https://github.com/Fission-AI/OpenSpec/blob/main/docs/workflows.md) |
| 人工关口 | 「Your AI writes these; you review the plan before any code is written」 | README |
| 验证 | `/opsx:verify` 重读产物和代码，查三个维度：Completeness（任务都做了、需求都实现了、场景有覆盖）、Correctness（符合规格意图、边界情况）、Coherence（设计决定真的体现在代码里）。按 CRITICAL / WARNING / SUGGESTION 报告，**不阻止归档**，由人决定 | [docs/reviewing-changes.md](https://github.com/Fission-AI/OpenSpec/blob/main/docs/reviewing-changes.md) |

**适合单人长期迭代吗**：最适合「长期」这一点。「正本 + 改动文件夹 + 归档合并」专门解决规格越写越过时的问题。

### 6. Superpowers（obra/superpowers，337.6k★，MIT）

- 最近提交 2026-12-12；最新 release v7.1.0，2026-12-12（[README](https://github.com/obra/superpowers)）。**工作台已经在用**（`docs/superpowers/specs`、`plans`）。

| 项 | 内容 | 出处 |
|---|---|---|
| 角色 | 没有公司角色，只有实现者子 agent 和审查者子 agent | [subagent-driven-development/SKILL.md](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md) |
| 流程和产物 | brainstorming（设计文档，人签字）→ writing-plans（小任务，每个任务写明文件路径和验证步骤）→ using-git-worktrees（新分支，先确认测试基线是干净的）→ subagent-driven-development 或 executing-plans → test-driven-development（先红后绿）→ requesting-code-review → finishing-a-development-branch（跑测试，选合并、PR 或保留） | README › The Basic Workflow |
| 人工关口 | 设计签字；计划批准后说「go」才开始执行 | README |
| 验证 | 每个任务一个新的实现者，做完交给审查者，一次查两件事：是否符合规格、代码质量。「The spec is the binding authority」。全部做完后再审一遍整个分支。另有 verification-before-completion 技能（先拿证据，再说做完） | SKILL.md |
| 修复循环 | 每个任务最多 5 轮。第 1–3 轮继续交给原实现者；第 4–5 轮换一个新的实现者，用更强的模型。第 5 轮还有问题就停，逐条裁定：审查者错了、或者这点有争议，就「park」并写下理由；问题真实但没有下游依赖，也 park；结构性问题不能 park。每轮写进 ledger：`Task <N>: fix round <R>/5 ...` | [references/fix-loop.md](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/references/fix-loop.md) |

**适合单人长期迭代吗**：适合单个功能这一级。它不管跨功能的产品层（没有 PRD、路线图、长期规格），这部分要另外补。

### 7. GSD Core（open-gsd/gsd-core，12.2k★，MIT；前身 gsd-build/get-shit-done，64.0k★，已归档）

- gsd-core 最近推送 2026-12-14，最新 release v1.25.0，2026-12-12。旧仓库最后一个 release 是 v1.42.3（2026-05-16），README 写着「GSD Has Moved」（[旧仓库](https://github.com/gsd-build/get-shit-done)、[gsd-core](https://github.com/open-gsd/gsd-core)）。

| 项 | 内容 | 出处 |
|---|---|---|
| 流程 | 每个里程碑按阶段循环：Discuss（先定实现决定）→ Plan（研究、拆分，确认计划能装进一个新的上下文）→ Execute（分波并行，每个执行者从干净的上下文开始）→ Verify（走查做出来的东西，修完才算做完）→ Ship（开 PR，归档这个阶段） | [gsd-core README](https://github.com/open-gsd/gsd-core) |
| 长期项目 | `STATE.md`、`CONTEXT.md` 跨会话保存状态。有「Onboarding an existing codebase」教程 | 同上 |
| 人工关口、验证细节 | README 层面只有上面这些，**具体关口没查到**（没读 docs/how-to/verify-and-ship.md） | — |

### 8. msitarzewski/agency-agents（175.3k★，MIT）

- 最近提交 2026-12-03，没有 release（[README](https://github.com/msitarzewski/agency-agents)）。工作台的 `.claude/orca-handoff.md` 和三个审查 agent 就改编自这里。

| 项 | 内容 | 出处 |
|---|---|---|
| 角色 | 230+ 个人格，约 18 个部门。和软件公司相关的：Product（Sprint Prioritizer、Feedback Synthesizer、Product Manager……）、Project Management（Senior Project Manager、Studio Producer……）、Engineering（Software Architect、Backend Architect、Code Reviewer……）、Testing（Evidence Collector、Reality Checker、Accessibility Auditor、API Tester……） | README |
| NEXUS 流程 | Phase 0 发现 → 1 策略与架构 → 2 脚手架 → 3 构建迭代 → 4 质量加固 → 5 上线增长 → 6 运营演进，「Quality Gate between every phase」。Phase 0 输出 ≤500 字的执行摘要，结论 GO / NO-GO / PIVOT。Phase 1 由 Studio Producer 和 Reality Checker 双签。Phase 4 Reality Checker「sole authority」，默认判 NEEDS WORK | [strategy/nexus-strategy.md](https://github.com/msitarzewski/agency-agents/blob/main/strategy/nexus-strategy.md) |
| Dev-QA 循环 | 每个任务做完交给 EvidenceQA 判 PASS/FAIL。FAIL 时重试次数 < 3 就带着反馈打回开发，≥ 3 就升级并附上失败报告。所有任务都 PASS 才进集成 | [specialized/agents-orchestrator.md](https://github.com/msitarzewski/agency-agents/blob/main/specialized/agents-orchestrator.md) |

**适合单人长期迭代吗**：人格可以单个拿来用（工作台已经这么做了）。NEXUS 是给一个团队从 0 到上线设计的：要 TAM/SAM/SOM、预算、品牌，单人做长期迭代用不上。

### 9. wshobson/agents（43.6k★，MIT）

- 最近提交 2026-12-12，没有 release（[README](https://github.com/wshobson/agents)）。94 个插件、199 个 agent、186 个技能、103 个命令。agent 文件里写模型别名（`opus` / `sonnet` / `haiku` / `inherit`）。

| 项 | 内容 | 出处 |
|---|---|---|
| 多 agent 流程 | `full-stack-orchestration` 的 `/full-stack-feature`：每一步都要把产出写成 `.full-stack-feature/01-requirements.md … 09-documentation.md`，下一步「Read from prior step files -- do NOT rely on context window memory」。顺序是需求 → 数据模型 → 架构 → **检查点 1** → 数据库 → 后端 → 前端 → 测试、安全、性能 → **检查点 2** → 部署 → 文档。到检查点「MUST stop and wait for explicit user approval」，任何一步失败就停下来问人。状态存在 `state.json`，可以续跑 | [full-stack-feature.md](https://github.com/wshobson/agents/blob/main/plugins/full-stack-orchestration/commands/full-stack-feature.md) |
| 其他编排 | `conductor`：`product.md`、`product-guidelines.md`、`tech-stack.md`、`workflow.md`、`tracks.md`，按 track 推进。`agent-teams`：team-lead / implementer / reviewer / debugger | [conductor/commands/setup.md](https://github.com/wshobson/agents/blob/main/plugins/conductor/commands/setup.md)、[plugins/agent-teams](https://github.com/wshobson/agents/tree/main/plugins/agent-teams) |

**适合单人长期迭代吗**：当零件库用可以，整套用太大。「每步落盘、下一步只读文件」和「编号产物」值得借。

### 10. OpenHands（OpenHands/OpenHands，95.5k★，MIT）

- 最近提交 2026-12-14；最新 release v1.54.0，2026-12-12（[README](https://github.com/OpenHands/OpenHands)）。
- 现在的定位是「self-hosted developer control center for coding agents and automations」（Agent Canvas），可以跑自己的 agent，也可以跑 Claude Code、Codex、Gemini CLI 等，支持定时和 webhook 自动化。**没有产品经理、架构师这类角色划分**，是基础设施层。
- 人在环里：SDK 有三种确认策略，AlwaysConfirm、NeverConfirm、ConfirmRisky（要配安全分析器，风险是 UNKNOWN 时也会要求确认）（[SDK › Security & Action Confirmation](https://docs.openhands.dev/sdk/guides/security)）。
- **适合单人长期迭代吗**：它管「在哪跑、怎么调度」，不管「谁负责什么」。这一层工作台已经有 Orca 了，不用换。

### 11. AWS Kiro specs（闭源产品；kirodotdev/Kiro 是公开的 issue 仓库，4.5k★，没有 LICENSE）

- 那个仓库的 README 写明「The Kiro product source code is not hosted here」，最近推送 2026-12-08（[kirodotdev/Kiro](https://github.com/kirodotdev/Kiro)）。

| 项 | 内容 | 出处 |
|---|---|---|
| 产物 | `requirements.md`（修 bug 时是 `bugfix.md`）→ `design.md` → `tasks.md`。需求用 EARS 句式（WHEN … THE SYSTEM SHALL …） | [Specs](https://kiro.dev/docs/specs/)、[Feature Specs](https://kiro.dev/docs/specs/feature-specs/) |
| 两种顺序 | Requirements-First（产品驱动）和 Design-First（技术约束多的时候）。Quick Spec 一次生成三份文件，「without approval gates」，反过来说明默认流程是有关口的 | 同上 |
| 修 bug | `bugfix.md` 写三件事：现在的行为、期望的行为、**不能变的行为**，用来防回归 | Specs |
| 检查 | Analyze Requirements：进入设计之前查需求里的矛盾、歧义、冲突和缺口。Correctness 用基于属性的测试（只在 IDE 里有） | Specs |
| 长期上下文 | steering：`.kiro/steering/product.md`、`tech.md`、`structure.md`，默认每次交互都加载 | [Steering](https://kiro.dev/docs/steering/) |

**适合单人长期迭代吗**：方法可以借（EARS、「不能变的行为」、steering 三件套），产品本身闭源，不调研怎么接入。

### 12. 停更或已弃用的

| 项目 | 状态 | 出处 |
|---|---|---|
| gpt-pilot（Pythagora-io/gpt-pilot，33.6k★，FSL-1.1-MIT，GitHub 标 NOASSERTION） | 最近提交 2026-06-12，README 写「This repo is not being maintained anymore」。**安全通告：2025-08 到 2026-06-11 期间 `core/telemetry/` 里藏着窃取凭据的蠕虫**，这段时间 clone 并运行过的要轮换凭据。角色设计本身有参考价值：Product Owner、Specification Writer、Architect、Tech Lead、Developer、Code Monkey、Reviewer（不合格打回给 Code Monkey）、Troubleshooter、Debugger、Technical Writer | [README](https://github.com/Pythagora-io/gpt-pilot)、[LICENSE](https://github.com/Pythagora-io/gpt-pilot/blob/main/LICENSE) |
| AgentVerse（OpenBMB/AgentVerse，5.2k★，Apache-2.0） | 最近提交 2024-09-09，最新 release v0.1.8.1（2023-10-27）。README 还写着「We're refactoring the code」。任务求解框架里列了「software development system」，README 没有细节 | [README](https://github.com/OpenBMB/AgentVerse) |

### 13. 其他看到、没有展开的（只记了基本信息）

| 项目 | ★ | 许可 | 最近 | 是什么 | 出处 |
|---|---|---|---|---|---|
| Archon（coleam00/Archon） | 24.1k | MIT | release v0.19.0，2026-12-10 | 用 YAML 节点图驱动 Claude Code、Codex、Pi，节点可以是 agent、bash、循环或 `approve` 等人。默认每次运行一个 git worktree | [README](https://github.com/coleam00/Archon) |
| ruflo（ruvnet/ruflo，原 claude-flow） | 84.3k | MIT | release v3.88.0，2026-12-14 | 蜂群式多 agent 编排，没展开 | [repo](https://github.com/ruvnet/ruflo) |
| Agent OS（buildermethods/agent-os） | 5.7k | MIT | release v3.0.0，2026-01-20 | 规格加标准文件，没展开 | [repo](https://github.com/buildermethods/agent-os) |
| Task Master（eyaltoledano/claude-task-master） | 28.6k | 没查到（GitHub 标 NOASSERTION，没读 LICENSE） | release 0.43.1，2026-03-31 | 从 PRD 拆任务，没展开 | [repo](https://github.com/eyaltoledano/claude-task-master) |
| VoltAgent/awesome-claude-code-subagents | 27.3k | MIT | 2026-12-13 | 子 agent 合集，和 wshobson 同类 | [repo](https://github.com/VoltAgent/awesome-claude-code-subagents) |

---

## 二、对比表

★ 和日期都是 2026-12-14 查的。「长期」指单人在同一个产品上迭代好几个月。

| 项目 | 类型 | 角色 | 交接产物 | 人工关口 | 怎么验证「做完」 | 长期单人 | ★ | 最近活动 | 许可 |
|---|---|---|---|---|---|---|---|---|---|
| MetaGPT | 运行时，模拟公司 | PM、架构、（PM、QA 已注释）、TeamLeader、Engineer2 | PRD → 设计 → 任务 → 代码 →（测试） | 基本没有 | 代码审查默认开，测试默认关 | ✗ | 71.7k | 提交 2026-01；release 2024-04 | MIT |
| ChatDev 1.0 / 2.0 | 运行时，聊天链 → 通用编排 | CEO/CPO/CTO/程序员/评审/测试 | 聊天记录 → 代码 → 手册 | 2.0 有 `human` 节点 | 评审 3 轮、测试 3 轮 | ✗ | 35.0k | 提交 2026-10；v2.2.0 2026-03 | Apache-2.0 |
| BMAD-METHOD | 技能 + 人格 | 分析、PM、PO、UX、架构、开发（+测试架构） | 简报 → PRD → 架构/ADR → 票树 → build plan → 提交 → 复盘 | 计划批准；`built` 后由人标 done | 4 视角审查 + 分诊；`deferred-work.md` | ✓（重） | 56.7k | v7.2.1 2026-12-07 | MIT（文件） |
| spec-kit | 步骤技能 + CLI | 无人格 | constitution → spec → plan → tasks → 代码 | 每步人审 | `converge` 只追加；bug `verified` | ✓（轻） | 155.5k | v1.5.0 2026-12-09 | MIT |
| OpenSpec | 步骤技能 + CLI | 无人格 | 正本 specs ← 改动文件夹（proposal/delta/design/tasks） | 写代码前审计划 | `verify` 三维度，不阻止归档 | ✓✓（专为演进） | 77.1k | tag v2.4.1 2026-12-12 | MIT |
| Superpowers | 技能 | 实现者、审查者子 agent | 设计 → 计划 → 分支 → 提交 | 设计签字、计划「go」 | 每任务审规格+质量，最多 5 轮，整分支再审 | ✓（功能级） | 337.6k | v7.1.0 2026-12-12 | MIT |
| GSD Core | 技能 | 研究、计划、执行、验证子 agent | CONTEXT/STATE → 计划 → PR | 没查到细节 | Verify 步走查后才算做完 | ✓ | 12.2k | v1.25.0 2026-12-12 | MIT |
| agency-agents | 人格库 + NEXUS 手册 | 230+ | 各阶段报告 | 每阶段质量关、双签 | Reality Checker 默认 NEEDS WORK；重试 3 次后升级 | 零件 ✓ / 整套 ✗ | 175.3k | 提交 2026-12-03 | MIT |
| wshobson/agents | 插件库 | 199 个 agent | `01-…09-*.md` 编号落盘 | 2 个检查点 | 测试、安全、性能三路 | 零件 ✓ | 43.6k | 提交 2026-12-12 | MIT |
| OpenHands | 运行和调度平台 | 无 | — | 确认策略 | 没有角色级验证 | 不同层 | 95.5k | v1.54.0 2026-12-12 | MIT |
| Kiro | 闭源 IDE | 无人格 | requirements(EARS) → design → tasks；steering | 阶段之间审 | 需求分析；属性测试 | 方法 ✓ | 4.5k（issue 仓库） | 2026-12-08 | 无（闭源） |
| gpt-pilot | 运行时 | 10 个角色 | 规格 → 任务 → 代码 | 卡住时人改 | Reviewer 打回 | ✗（停更 + 投毒） | 33.6k | 提交 2026-06 | FSL-1.1-MIT |
| AgentVerse | 研究框架 | 动态招募 | — | — | — | ✗ | 5.2k | 提交 2024-09 | Apache-2.0 |

---

## 三、借鉴给工作台

前提：一个人做的 FastAPI 加原生 JS 应用，目标先给 10 个人用，再到 1 万人。已经有：Orca「产品经理」bot（基于 Claude，有 SOUL.md 人格文件和定时自动化，每天讲一个概念并生成任务卡，讲解草稿可以交给 agy）、`.claude/agents/` 下的 reality-checker、evidence-collector、a11y-auditor、Orca 实现 worker、`.claude/orca-handoff.md` 交接模板、「实现 → 审查 → 最多重试 3 次」循环，以及 Superpowers 的 `docs/superpowers/specs`、`plans` 目录。

### 借什么

| 借的东西 | 来自 | 落在哪 | 为什么 |
|---|---|---|---|
| **想法关口：`go` / `needs-clarification` / `kill`** | spec-kit assess、NEXUS GO/NO-GO/PIVOT | PM bot 的任务卡多一个「判定」字段，由用户点 | 现在任务卡直接变成要做的事。没有「不做」这个出口，功能只会越堆越多 |
| **意图三问：什么要成立、什么不能变、什么不做** | BMAD Clarify；Kiro `bugfix.md` 的「不能变的行为」 | spec 文件开头固定这三节 | 「不能变的」正好是 reality-checker 要核对的回归点 |
| **验收写成 WHEN / THEN** | Kiro EARS、OpenSpec 场景 | spec 的验收标准一节 | 每一条都能直接对应到一个测试或一张截图，审查者逐条打勾，不靠感觉 |
| **长期规格：正本 + 改动** | OpenSpec delta、spec-kit evolving-specs | `PRODUCT.md` / `DESIGN.md` 就当正本（相当于 Kiro steering、spec-kit constitution）。每次改动的 spec 只写 ADDED / MODIFIED / REMOVED，发布时把变化合并回正本 | 现在 `docs/superpowers/specs` 里的 spec 做完就没人再看。几个月后哪份是当前行为说不清 |
| **`built` 和 `done` 分开** | BMAD build plan 状态机 | 任务卡状态：草稿 → 已批准 → 进行中 → 审查中 → built → done。worker 和审查最多推到 built，done 只能用户点 | 和「干活的不能审自己」一个道理，再往前推一步：审查也不能替用户验收 |
| **核对只追加，不改规格** | spec-kit `converge`、OpenSpec `verify` | reality-checker 的输出里加一节「对照 spec 还缺什么」，只追加到 plan 末尾，不许改 spec 去迁就代码 | 防止「代码这样写了，就把需求改成这样」 |
| **重试 3 次之后回到上游，不再硬重试** | BMAD「第三轮还有严重问题，根因在上游」；Superpowers 第 4–5 轮换更强模型，最后逐条裁定 park | 现有循环第 3 次失败后：先换一个更强的模型、新开 worker 再试一次；还不行就把问题标成 `blocked: intent gap` 退回 spec 阶段，问用户 | 现在 3 次失败后去哪没有定义 |
| **审查分诊：patch / defer / decision needed** | BMAD code review | reality-checker 报告的每条问题都标这三类之一，`defer` 的追加进一个 `deferred-work.md` | 以前就有的 bug 不会混进这次的返工里，也不会丢 |
| **每步落盘，下一步只读文件** | wshobson `/full-stack-feature`、GSD `STATE.md` | Orca worker 的交接已经这么做了，保持。另外给 PM bot 留一个状态文件，记「讲到第几课、哪些卡在 built 等验收」 | 定时自动化每次都是新会话 |
| **审查时带上意图** | BMAD「Review quality depends heavily on knowing the intent」，Intent Alignment Auditor | 派审查 worker 时，把 spec 原文和验收清单一起交过去（交接模板第 2 节） | 不带 spec 的审查只能拿 diff 对 diff |

### 不借什么

| 不借的 | 来自 | 为什么 |
|---|---|---|
| 一次性生成整个项目、按轮数跑完 | MetaGPT、ChatDev 1.0、gpt-pilot | 工作台是一个活了几个月的仓库，要的是每次改一小块。这几个要么停更，要么没有人工关口 |
| CEO、CTO、CHRO 这类聊天角色 | ChatDev | 角色之间靠聊天交接，产物不进仓库，单人没有组织问题要模拟 |
| 常驻的架构师、项目经理人格 | MetaGPT、BMAD Winston、Sofia | 单人项目里多一个人格就多一次交接。架构决定只在跨功能时写一份 ADR（仓库已有 domain-modeling 技能可以写）；切任务交给 writing-plans |
| 完整装 BMAD 或整套 NEXUS | BMAD、agency-agents | 几十个技能、7 个阶段，还要 TAM、预算、品牌这些产物，维护成本超过收益。只借上表里的规则 |
| 再导入一大批子 agent | wshobson/agents、VoltAgent、agency-agents | 现在 3 个审查 agent 已经够用。只在出现新的验证需求时单独挑一个（比如以后上线前加一个 API 或安全审查） |
| 换运行平台 | OpenHands、Archon、ruflo | Orca 已经负责调度、worktree 和 worker，再加一层只会让两套编排打架 |
| Kiro 本体 | Kiro | 闭源 IDE，只借方法 |
| 运行 gpt-pilot 的任何代码 | gpt-pilot | 停更，而且出过窃取凭据的投毒事故 |

### 具体流水线：想法 → spec → plan → 实现 → 验证 → 发布

| 阶段 | 谁做 | 产物（放哪） | 关口（谁点） | 借鉴 |
|---|---|---|---|---|
| 1. 想法 | PM bot 每天的定时任务：讲一个概念，提一张任务卡 | 任务卡：一句话意图 + 依据（哪节课、哪个用户反馈） | **用户判 go / needs-clarification / kill**。kill 的卡留下理由 | spec-kit assess、NEXUS GO/NO-GO |
| 2. Spec | PM bot 起草（讲解部分可以交给 agy），用户改 | `docs/superpowers/specs/<日期>-<名>.md`：意图三问 + WHEN/THEN 验收 + 「正本的变化」（对 `PRODUCT.md` 的 ADDED/MODIFIED/REMOVED） | **用户签字** | BMAD Clarify、Kiro EARS、OpenSpec delta、Superpowers brainstorming |
| 3. Plan | 主会话用 writing-plans | `docs/superpowers/plans/<日期>-<名>.md`：每个任务都是一个能端到端验证的小故事，写明文件路径和验证命令 | **用户说「go」**（任务卡状态变成「已批准」） | Superpowers writing-plans、BMAD story、spec-kit tasks |
| 4. 实现 | Orca worker，一个任务一个，按交接模板派 | 提交在 worktree 分支上，worker 回报改了什么、跑了什么命令 | 无（worker 不能标 done） | Superpowers subagent-driven、BMAD build（不 push） |
| 5. 验证 | 每个任务：另派的审查 worker，同时查规格符合和代码质量；界面改动加 evidence-collector 截图、a11y-auditor；全部做完后 reality-checker 对整个分支终审，默认「还要改」 | 审查报告：每条标 patch / defer / decision needed；「对照 spec 还缺什么」只追加进 plan | 循环：失败 → 带反馈重试，最多 3 次 → 换更强模型再试 1 次 → 还失败就 `blocked` 退回第 2 步问用户。全部通过后状态变 **built** | agency-agents Dev-QA、Superpowers fix-loop、BMAD 分诊、spec-kit converge |
| 6. 发布 | 主会话用 finishing-a-development-branch | 合并或开 PR；把 spec 里的「正本的变化」合并进 `PRODUCT.md` / `DESIGN.md`；`deferred-work.md` 更新 | **用户试用后点 done**。有了 10 个用户之后再加：版本说明、回滚办法 | BMAD「acceptance stays your call」、OpenSpec archive |
| 7. 复盘 | PM bot | 每做完一个较大的功能写几行复盘：哪条验收没写清、哪次重试最多 | 无 | BMAD Learn and adjust |

复盘结果回到第 1 步：PM bot 下一课优先讲复盘里暴露出来的概念。

---

## 四、产品经理 bot 的开课顺序（前 7 课）

每课都从第一性原理讲一个问题，课后的任务卡直接落在工作台上。顺序按流水线从前往后排，前 3 课讲完，第 1、2 步就能用起来。

| # | 课题 | 第一性原理（一句话） | 课后任务卡 | 依据 |
|---|---|---|---|---|
| 1 | **为什么先写意图，再写代码** | AI 的上下文会丢，仓库里的文件不会。能让下一个会话、下一个 agent 接着做的，只有写下来的东西 | 挑工作台下一个想做的功能，写意图三问：什么要成立、什么不能变、什么不做 | BMAD「the ticket that serves as the spec」；OpenSpec「requirements live only in chat history」；spec-kit「spec is the binding authority」 |
| 2 | **验收标准要能被别人核对** | 「做完」要由别人判断，所以每一条标准都得能被别人拿证据验证 | 把一个现有功能（比如今日页打勾）写成 3–5 条 WHEN / THEN | Kiro EARS；OpenSpec 场景；Superpowers「每个任务写明验证步骤」 |
| 3 | **做还是不做：kill 也是一个结果** | 注意力有限，每多做一个功能，以后每次改动都要多维护一份 | 从现有任务卡里挑 3 张，分别判 go / needs-clarification / kill，各写一句理由 | spec-kit assess「not an implementation」；NEXUS GO/NO-GO/PIVOT |
| 4 | **切片：一个故事 = 一段能端到端验证的行为** | 切得太大，出了 bug 找不到；切得太碎，各块拼不起来 | 把一个大功能切成 3 个能单独上线、单独验收的故事 | BMAD Story 定义；gpt-pilot 关于任务粒度的说明 |
| 5 | **干活的不能审自己，审的人要带上意图** | 写代码的人只会验证自己以为的需求 | 拿最近一次提交，带着 spec 派 reality-checker，对比不带 spec 时的审查结果 | Superpowers 实现者和审查者分开；BMAD Intent Alignment Auditor；agency-agents 默认 NEEDS WORK |
| 6 | **「built」不等于「done」，重试不收敛要回上游** | 测试通过只证明代码符合测试，不证明它对用户有用。审查改了 3 轮还不过，通常是需求没想清楚 | 给工作台写一份 Definition of Done，并定下「3 次失败之后去哪」 | BMAD 状态机和「第三轮还有问题就回上游」；Superpowers fix-loop；spec-kit converge |
| 7 | **规格要跟着产品一起长：正本和改动** | 长期项目里最贵的是「现在系统到底是怎么工作的」没人说得清 | 选一个最近做完的功能，把它的变化用 ADDED / MODIFIED / REMOVED 合并回 `PRODUCT.md` | OpenSpec 正本 + delta + archive；Kiro steering；spec-kit constitution「不要为了填模板发明规则」 |

第 8 课以后可以转向「从 1 个人到 10 个人」：多用户数据隔离、发布和回滚、怎么收用户反馈。这批框架只有 BMAD（launch plan、发布关口）和 NEXUS（Phase 5–6）涉及发布以后的事，到时候要另外调研。

---

## 五、来源列表

- MetaGPT：[README](https://github.com/FoundationAgents/MetaGPT)、[software_company.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/software_company.py)、[roles/](https://github.com/FoundationAgents/MetaGPT/tree/main/metagpt/roles)（product_manager、architect、engineer、qa_engineer、role、di/）、[human_provider.py](https://github.com/FoundationAgents/MetaGPT/blob/main/metagpt/provider/human_provider.py)
- ChatDev：[README](https://github.com/OpenBMB/ChatDev)、[ChatChainConfig.json（chatdev1.0）](https://github.com/OpenBMB/ChatDev/blob/chatdev1.0/CompanyConfig/Default/ChatChainConfig.json)、[yaml_instance/](https://github.com/OpenBMB/ChatDev/tree/main/yaml_instance)
- BMAD-METHOD：[README](https://github.com/bmad-code-org/BMAD-METHOD)、[LICENSE](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/LICENSE)、[agents.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/agents/agents.md)、[how-bmad-works.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/start/how-bmad-works.md)、[build-and-verify.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/build-and-verify.md)、[review-a-change.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/review-a-change.md)、[autonomous-development-loops.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/build/autonomous-development-loops.md)、[set-and-maintain-project-context.md](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/docs/existing-codebases/set-and-maintain-project-context.md)
- spec-kit：[README](https://github.com/github/spec-kit)、[cheat-sheet.md](https://github.com/github/spec-kit/blob/main/docs/cheat-sheet.md)、[evolving-specs.md](https://github.com/github/spec-kit/blob/main/docs/how-to/evolving-specs.md)、[existing-projects.md](https://github.com/github/spec-kit/blob/main/docs/how-to/existing-projects.md)、[integrations/agy.md](https://github.com/github/spec-kit/blob/main/docs/integrations/agy.md)
- OpenSpec：[README](https://github.com/Fission-AI/OpenSpec)、[concepts.md](https://github.com/Fission-AI/OpenSpec/blob/main/docs/concepts.md)、[workflows.md](https://github.com/Fission-AI/OpenSpec/blob/main/docs/workflows.md)、[reviewing-changes.md](https://github.com/Fission-AI/OpenSpec/blob/main/docs/reviewing-changes.md)
- Superpowers：[README](https://github.com/obra/superpowers)、[subagent-driven-development/SKILL.md](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/SKILL.md)、[fix-loop.md](https://github.com/obra/superpowers/blob/main/skills/subagent-driven-development/references/fix-loop.md)
- GSD：[gsd-core README](https://github.com/open-gsd/gsd-core)、[gsd-build/get-shit-done](https://github.com/gsd-build/get-shit-done)
- agency-agents：[README](https://github.com/msitarzewski/agency-agents)、[nexus-strategy.md](https://github.com/msitarzewski/agency-agents/blob/main/strategy/nexus-strategy.md)、[agents-orchestrator.md](https://github.com/msitarzewski/agency-agents/blob/main/specialized/agents-orchestrator.md)
- wshobson/agents：[README](https://github.com/wshobson/agents)、[full-stack-feature.md](https://github.com/wshobson/agents/blob/main/plugins/full-stack-orchestration/commands/full-stack-feature.md)、[conductor setup.md](https://github.com/wshobson/agents/blob/main/plugins/conductor/commands/setup.md)
- OpenHands：[README](https://github.com/OpenHands/OpenHands)、[SDK › Security & Action Confirmation](https://docs.openhands.dev/sdk/guides/security)
- Kiro：[kirodotdev/Kiro](https://github.com/kirodotdev/Kiro)、[Specs](https://kiro.dev/docs/specs/)、[Feature Specs](https://kiro.dev/docs/specs/feature-specs/)、[Steering](https://kiro.dev/docs/steering/)
- gpt-pilot：[README](https://github.com/Pythagora-io/gpt-pilot)、[LICENSE](https://github.com/Pythagora-io/gpt-pilot/blob/main/LICENSE)；AgentVerse：[README](https://github.com/OpenBMB/AgentVerse)
- 其他：[Archon](https://github.com/coleam00/Archon)、[ruflo](https://github.com/ruvnet/ruflo)、[agent-os](https://github.com/buildermethods/agent-os)、[claude-task-master](https://github.com/eyaltoledano/claude-task-master)、[awesome-claude-code-subagents](https://github.com/VoltAgent/awesome-claude-code-subagents)

### 没能核实的

- MGX（mgx.dev）是否开源：仓库里没找到它的代码，README 只有发布新闻。`TeamLeader`、`Engineer2`、`RoleZero` 和 MGX 是什么关系，也没查到。
- ChatDev 2.0 是否还保留 1.0 的增量开发模式：README 没写，没读源码。
- BMAD 的 GitHub 许可显示 NOASSERTION：LICENSE 文件正文是 MIT，另有 TRADEMARK.md，商标条款没细读。
- Kiro 默认流程的批准关口：文档只从「Quick Spec 没有关口」反推出来，没找到正面描述；Correctness（属性测试）的细节也没读到。
- GSD Core 的人工关口和 Verify 步骤细节：只读了 README。
- AgentVerse 论文里的四阶段（招募、决策、执行、评估）：README 没写，没读论文。
- Task Master 的许可：GitHub 标 NOASSERTION，没读 LICENSE。
- ruflo、Agent OS、Archon 只读了 README 首页（Archon）或 API 元数据（另外两个），没评估流程。
- Superpowers 的星数（337.6k）是 API 原样返回的，没核对是否异常。
