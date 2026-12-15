# 架构与当前范围 · v1.5.0

[![English](https://img.shields.io/badge/Language-English-blue)](architecture.md) | **简体中文**

Python CLI 组织检索、阅读、问题分析和讨论。SQLite 保存项目及会话状态；模型只完成有界的结构化任务。产品以背景、现有方法、问题和动机为终点，不自动生成解决方案。

## 模块

| 模块 | 职责 |
| --- | --- |
| `cli.py` / `chat.py` / `chat_worker.py` | 批处理与交互窗口、独立任务进程、命令及事件显示 |
| `question_workflow.py` | 当前主流程、两处讨论暂停、确认与恢复、最终研究主张 |
| `problem_discovery.py` | 方向探索、独立深入与比较交接 |
| `problem_dialogue.py` | 方向/问题讨论、增量修订、原子保存对话与研究版本 |
| `problem_revision.py` | 追踪受纠正影响的论证，同步更新当前理由、判断记录及报告数据 |
| `problem_reviews.py` | 整理三份独立意见和一次交叉复核，按问题和来源对齐 |
| `idea_score.py` | 单独评阅写好的研究主张，把评分与该版本关联 |
| `discussion_sources.py` | 具体问题触发的有界检索/补读、选择记录与恢复 |
| `focused_reading.py` | 当前问题与指定编号优先的正文定位，保留连续原文及位置 |
| `research_context.py` | 来源视图、运行记录压缩与模型输入的可还原去重 |
| `conversation.py` | 原始历史、有效要求、旧消息检索、阶段作用域与迁移 |
| `memory_scope.py` | 根据用户原话校正局部表达要求的期限，兼容旧会话 |
| `discussion_focus.py` | 单个可选追问的校验、显示与跨轮接续，独立于用户研究决定 |
| `discussion_changes.py` | 对比成功保存前后的讨论稿和要点，生成可查看的实际修改提示 |
| `controller.py` | 来源与模型任务、结构/引用校验、缓存、预算 |
| `paper_reading.py` / `claims.py` | 分块阅读、九维论文卡、作者主张和结果的联系 |
| `literature.py` / `venues.py` / `fulltext.py` | 学术索引、会议来源、公开全文获取及去重 |
| `schema.py` / `prompts.py` / `local_skills.py` | 任务输出结构、研究规范及按任务加载的 skill |
| `store.py` / `report.py` / `presentation.py` | 持久化、Markdown/JSON 和可读显示 |
| `agent_models.py` 和 `backends/` | 角色分配与 Codex、Claude Code、OpenAI、Anthropic、DeepSeek 和项目 API 连接 |

## 当前主流程

`make_prompt` 仅在问题发现、讨论和最终整理阶段调用 `compact_task_payload`。完全相同且较长的研究记录共享前文 JSON pointer 引用，不进行语义摘要或按长度截断；不同条件不会被合并。证据和对话记忆保持内联。存储、缓存指纹、检查器及报告继续使用完整原始载荷，模型输出也必须是原有完整结构。`expand_task_payload` 供离线后端和测试验证还原，不增加真实模型调用。该措施减少重复，不保证任意大小的证据集都能满足模型上下文上限。

补读使用对应论文的本轮问题；没有新问题才回退到首次选文的问题。引号内检索短语保留为整体。显式编号优先定位正文或附录中的算法/章节/图表标题，再补充附近原文和关键词窗口，仍受 `source_chars` 限制且排除参考文献条目。定位版本加入补读缓存依据，避免复用旧选段；引文校验仍限定到实际提供的连续原文窗口。

```mermaid
flowchart TD
    A[研究目标与用户要求] --> J[interpret_research：目标、假设与关切关系]
    J --> B[检索、筛选与正文阅读]
    B --> C[explore_problems：方向与问题池]
    C --> D[方向讨论与修订]
    D -->|/continue| E[独立深入 → 定向补读 → 修订受影响论证]
    E --> F[map：选择、综合或重构问题]
    F --> G[问题讨论与修订]
    G -->|/continue| H[frame_question：背景、方法、问题、动机]
    D -.具体资料缺口.-> R[定向检索与阅读后更新判断]
    G -.具体资料缺口.-> R
    R --> D
    R --> G
    H --> I[研究主张与论文依据]
    I -->|继续讨论| G
```

`Controller.run_questions` 是 CLI 当前入口。旧版本的方案生成函数和数据结构保留供历史项目及兼容读取，当前命令不执行 `propose/develop/refine/review` 方法循环。

所有问题所需补充来源先获得，再逐个深入；每次深入保留同轮其他问题种子与用户关切关系，不带其他候选的优先级判断。`map` 比较各自价值，保留已深入的原论证。`frame_question` 读取当前讨论版本，输出 `title/background/existing_methods/problem/motivation/research_claim/why_priority` 以及论文、证据 ID，不包含方法或实验字段。

## 对话事务与记忆

用户原话先入库，再调用模型。讨论结果中的 `memory_updates` 只允许引用实际提供给模型的用户消息。更新支持 add/replace/remove；保留失效记录和替代关系。助手答复、研究版本、记忆和处理成功标记通过 `Store.set_many` 一起提交。

记忆作用域包括 `turn`、`discussion`、`research`。单次答复的字数、格式等要求默认 `turn`；明确的长期偏好和最终报告要求继续保留。局部校正只处理表达要求，并核对对应原话，避免同一句中的长期研究约束被一起改短。`finish_turn` 在成功提交时结束本轮要求，`last_turn_changes` 标为仅本轮采用。读取旧会话时应用相同校正，下一次成功保存时写回；原始消息不变。过期记录保留出处，但不加入 `research_notes`。

`finish_turn` 同时计算并保存 `last_turn_changes`：根据实际数据比较背景、方法梳理、问题与选择、要点替换及讨论理由，不读取模型答复来推断修改。工作进程在提交后输出 `update` 事件，完整说明可由 `/memory` 重读。没有结构化修改的答复不改写问题稿。

来源补查是单独的可恢复工作：计划、选中论文、实际阅读记录保存后再生成讨论答复。最终模型回复失败时，消息仍是 pending；重发同文本复用原 ID。不同新消息保留为追加纠正，不删除旧原话。补查前的记忆建议不提前生效，由补查后的最终答复统一提交。

历史不等于当前要求。模型上下文组合现行要点、出处原话、近期消息、待处理用户消息与查询相关的早期内容；被替换的旧要求显式保持失效。所有原话仍在 SQLite，检索视图可以有界。

历史召回使用本轮查询、当前问题和最近助手回复三类线索。直接匹配优先，其他结果交替填充剩余名额，最多补入 6 条用户原话；当前问题和助手线索各最多 1200 字符。长消息的连续节选按相关线索定位，原文不修改。`retrieval_hints` 明确来源，助手线索不加入可引用的用户消息集合；手动历史搜索不做隐式扩展。

`discussion_key` 绑定阶段实例，`kind` 区分方向和问题；修订号变化不改变实例。`/continue` 只结束当前实例的临时要求。更换 checkpoint 前先迁移旧要点的阶段归属，避免把旧临时要求带入新阶段。

## 研究与来源状态

- 项目状态包含 `awaiting_direction_discussion`、`awaiting_problem_discussion`、`running`、`completed`、`interrupted`、`budget_exhausted`、`blocked`。
- checkpoint 保存 `kind/state/revision/original/current/revisions/source_key/confirmed_revision`。
- `question_cycle` 保存步骤及互动模式；`question_brief_provenance` 记录整理正文使用的版本、确认来源与缓存标识。
- 用户更改来源或研究范围使讨论失效并重开；控制器自己补查的来源更新保留在同一阶段。模型/思考强度更改保留选择，但影响后续任务缓存。
- `judgments.py` 展示主研究者和评分者各自的 `assessment`，以及每个问题的 `review_decision`。合并或重定问题时重新生成 `scope_assessment`。复核判断使用该条意见已经核对过的论文引用，另记 `impact`。控制器根据实际材料标注来源，按问题 ID 归集意见，把 `focus_roles` 交给替代解释复核和定向补读。评分输入不含先前的把握和复核优先级。
- 新报告使用 `schema_version: 21`，包含当前研究主张、问题分析、检索记录、完整会话和记忆。`idea_score` 存当前评分，未评分时为 null。补读前的问题卡和复核意见与当前判断分开保存。旧报告仍可显示。

引用校验检查 ID、原文位置、论文归属和实际引文；论文卡区分作者主张、结果及分析。模型可大胆推演新的困难，但不得把推演写成论文已经证明的结果。评分供参考，不影响选题。

## 预算与恢复

初读名额由 `max_papers` 控制；每个具体问题或讨论轮的定向工作最多选两篇。共享项目模型调用/时间预算，正文片段另受 `source_chars` 和分块/补读次数限制。成功调用缓存，失败任务可恢复；窗口等待输入不累计运行时间。

模型服务错误按类别提示，30 秒后重试，最多重试 10 次；每次先检查剩余预算。结构或引用错误仅进行一次有针对性的输出修复。认证和 API 请求由后端负责，应用不复制 CLI 凭据。

结果保存到可配置父目录下固定的 `idea-时间戳` 文件夹，Markdown 面向读者，JSON 保留完整推导及来源。原始论文、旧项目记录与用户对话不会因更改报告范围被删除。


## v0.7.0 研究主线与问题表述

`research_intent.py` 在新研究的检索前增加一次 `interpret_research`，保存 `mode/goal/goal_sources/concerns/relationships/interpretation`。来源引用核对用户原话，关系是模型解读，不当作已经验证的因果。宽方向允许无具体关切；已有想法区分目标与假设。检索规划、问题补读、逐个深入、重新构思、比较和最终表达都收到这份状态；深入任务还收到同轮其他问题种子。

`map.formulation` 支持 select、synthesize、reframe；成员 ID 指向已深入的案例，综合或重构使用独立 ID，原案例不覆盖。程序校验引用、成员链接、关切覆盖和必要字段，允许假设被修订、范围被调整，不判科学得分。当前问题与优先选择由 formulation 更新后才向 CLI 发布；关系判断与聚焦理由一并展示。

`updated_intent` 随讨论稿、原话与记忆原子提交，`research_intent_history` 保存前后版本及消息出处。临时格式要求留在 turn 记忆，不写入研究主线。讨论改了问题或目标就清除旧 formulation，最终整理用当前讨论版本和完整研究主线重新梳理关系。恢复已有暂停不会重跑 intake 或自动改选题；新研究及重新规划在缺少主线状态时建立它。任务输入与最终整理缓存包含研究主线，论文原文与阅读结果继续复用。报告 JSON 导出主线和修订历史，`/memory` 显示当前理解与用户原话。


## 定向阅读中的论文理解

`phase=problem` 的全文阅读使用 `read_problem_source`，替代原先只输出摘录的 `inspect_source`，仍为同一次模型调用。`source_understanding.py` 将本次 `reading_points.observation_indices` 转为校验过的原文证据 ID，记录作用原理、输入来源、实际过程及对研究问题的影响。作者主张、该文对前作的转述、推断和猜想有独立类型。方法、理论或分析论文按实际内容解释，不要求补齐算法栏目。

引用仍按原文位置核验，沿用一次修复预算。第二次仍失败时，删除无效引文及所有依赖它的理解点，重映射剩余索引；不会将已有解释悄悄改引另一条证据。重复摘录按内容映射到同一证据，不能因去重造成引用错位。模型对解释的科学正确性仍需研究判断，结构校验只负责来源和交接。

`source_understandings` 保存完整定向阅读记录；`ideation_context` 为这部分新增内容单独预留最多 12,000 字符（按实际 JSON 字符数计算，不冒充 token 上限），最多选 12 份当前有效理解，先保留不同论文再补同篇的其他阅读。按研究影响、核心直觉和信息来源等优先级，在来源之间轮流选取完整解释点，不截断句子或删掉条件。覆盖记录说明当前与实际带入的数量；完整记录仍在本地，原始证据和用户目标按既有方式传递。正文版本、阅读指导或研究主线变化时，旧解释保留在历史但不作为当前判断；原文证据被移除时也停止传递相应记录。问题补读的缓存包含新阅读指导及研究主线。背景初读沿用轻量入口；不自动增加补读轮次。报告 JSON 导出完整记录，CLI 用论文链接展示研究启发、直觉、信息来源和过程。


同一轮用户修改目标并要求补读时，新的目标作为临时阅读上下文传入，参与阅读缓存及解释归属。补读后的答复收到临时目标、尚未修改的持久目标与新阅读解释；只有最终答复成功才统一提交目标修改。失败重试复用已完成阅读，旧目标下不会误读新解释。补读结果及重新构思的另一条载荷路径只保留来源与进度，解释通过统一有界视图传递一次，避免绕过篇幅预算重复注入。

讨论的可选追问保存在 checkpoint.discussion_focus 中，包含助手归属和所回应的消息 ID；同轮答复、问题修订和记忆一起成功后才提交。下一轮模型只接收当前追问，不累积历史问题清单；无追问及 /continue 会清空当前记录，完整会话仍可回查。旧 checkpoint 和已完成但未提交的旧回复缺少该字段时按空处理。参见[多轮讨论行为复测](discussion-evaluation.zh-CN.md)。

## 问题论证驱动补读

`contrast.entry` 保存关键线索、获取途径和时机、区分解释的理由、最脆弱的假设与关联依据。选择原问题时沿用该记录，综合或重构问题时针对新关系重新推导。`frame_question.why_tractable` 在主张中简短解释当前切入点。

启用 `multi_agent=true` 后，`review_prior_work`、`review_tractability` 和 `review_significance` 分别阅读同一组 `problem_review_cards`，各自缓存。`review_alternatives` 按问题 ID 阅读精简意见，指明主要回应哪一方。所有任务共用项目的调用和时间预算。各角色可单独指定连接方式和模型。`problem_reviews` 保留最初的意见，每个问题的补读规划只拿到对应内容。拆分或合并后，`review_routes` 将来源问题与当前问题对应起来，新加入的无关问题不继承以前的意见。

`map` 在复核过的每项对比中记录 `review_decision`，将取舍和改变判断的条件随对应论证传给 `frame_question`。讨论后失效的对比会清除。主张保存后，`score_idea` 使用单独整理的材料，排除选题理由、先前复核意见及旧评分。主张内容和来源版本共同决定旧评分是否对应这一版主张。手动补评不会重跑选题或改写主张。

`agent_models.for_stage` 在查询缓存和执行前解析五个角色的分工。主研究任务保留原缓存键，复核和评分使用各角色实际采用的连接、模型和强度计算缓存键。重试和格式修正沿用该角色的配置。初次意见变化时，交叉复核和相关问题的补读计划会根据新内容重新判断。报告用 `problem_review_models` 记录复核者，用 `question_brief_provenance.model_choice` 记录主研究者，用 `idea_score_model` 记录评分者。这些标签不会传入独立评分提示。查看原评分保留当时的来源，显式重评时还会比较评分模型配置。

`deepen_problem` 为每个候选返回 `contrast`。控制器核对依据是否属于所引论文，在 `problem_contrasts` 中标明来源类型。只有标题时保留线索，移除推测的解决范围。`map` 用 `if_resolved` 比较得到答案后还会影响什么。综合或重述问题时，`argument_handoff.member_arguments` 分别保留各来源问题的依据。

讨论修改受影响的论证时，当前报告数据一并提交。检查点另存初始版本和历次修订。补读记录保存选文理由、未选中的指定论文和各问题的实际阅读情况。选中的论文在阅读前保存，重试时复用。若改用已有全文的候补论文，会先保存替换结果再读。

`problem_discovery.py` 在方向确认后保存一份初始材料，先独立深入各候选，再把完整 `problem_analysis` 交给 `discussion_sources.py` 规划定向阅读。检索选文同时携带原因、推导与目标影响。`reconsider_problems` 对新阅读执行一次整体修订，仅以 `case_updates` 更新受影响的完整分析；未改动项由程序复用。新建或改写方向缺少对应分析、ID 无效或变化缺少记录，会触发既有输出修复；不对科学价值打分或按标题否决。`problem_development` 持久保存初始输入、分析和阅读进度，修订输入单独冻结；完整修订前后分析进入报告。
