# 从 Idea 继续构思技术方案

[![English](https://img.shields.io/badge/Language-English-blue)](method.md) | **简体中文**

前两次讨论和简短的 Idea 卡片保持原样。想继续弄明白 **这个想法到底怎样才能做成**，再进入方法阶段。也可以从已有 Idea 直接开始。这里只构思技术方案，不生成代码、执行实验或写论文。

## 网页怎么用

在 Idea 卡片上点 **「继续构思技术方案」**，空白对话可以点 **「我已有 Idea」**。点「只保存 Idea」不会调用模型。开始构思后，主研究者会在内部先弄清目标、交付物、使用时点和可见信息，再交给其他角色。整个过程自动推进，不增加确认步骤。

打开「技术方案」讨论某个步骤，主对话仍然用来讨论研究问题。卡片先讲核心思路，每个技术难点用一句话提问，下面紧接着给出做法，最后说明和已有工作的区别。展开可查看保存的原始 Idea、难点的由来、计算细节、论文依据、质询、回应和独立意见。

## 终端怎么用

在交互窗口中按需选择命令。

| 命令 | 作用 |
| --- | --- |
| `/confirm` | 单独保存当前 Idea，不调用模型。 |
| `/confirm new 已有想法` | 在空白对话保存自己的研究主张。 |
| `/method` | 保存 Idea，开始或恢复构思。已有方案时直接查看。 |
| `/method new 已有想法` | 在空白对话直接进入技术构思。 |
| `/method 修改意见` | 只修订受影响的技术环节。 |
| `/method detail` 和 `/method history` | 查看推演、依据和历次修订，不调用模型。 |

也可以在系统终端分步运行。第一条完成构思，第二条针对一处疑问修订。请把引号里的内容换成你的想法。

```sh
research-idea method --project ./research-projects/my-method --idea "我的研究主张"
research-idea method --project ./research-projects/my-method --feedback "第二步的输入是怎么得到的" --detail
```

`--save-only` 只保存，不调用模型。直接在 `--feedback` 或方法讨论里纠正理解。系统会更新相关定义，保留其余内容。`--papers` 支持补充论文文件或目录。已有方案时，新材料会启动方法修订，保留原来的 Idea。补上已有摘要对应的全文后会重新阅读，重复导入同一篇正文不会增加调用。`--no-search` 跳过新检索，`--no-fetch-full-text` 关闭正文下载。用 `research-idea status --project ./research-projects/my-method` 查看 Idea 版本、方法修订号和进度。`--detail` 还会列出各个设计步骤使用的模型设置、思考强度和是否请求 Fast。进展写到标准错误流，标准输出返回带文件路径的 JSON。

额度用完后，可以让另一个模型接着做。中断后首次更换模型时加上 `--keep-completed`，系统会按输入、提示版本和 skill 匹配已完成步骤，再校验结构和引用。详情保留原模型署名。已单独指定模型的角色仍沿用自己的设置。下方命令让独立构思者也跟随新的主模型，请把 `YOUR_MODEL_ID` 换成账号可用的模型。

```sh
research-idea method --project ./research-projects/my-method --backend codex --model YOUR_MODEL_ID --agent-model brainstorm=inherit --keep-completed
```

## 怎样从动机推到方法

1. **说清最终目标。** 保存研究主张、动机、资源限制和用户要点。先定义关键概念，区分使用时已有的信息和未来才知道的结果。明确中间步骤怎样帮助完成原任务。
2. **提炼一到两个难点。** 每个难点都要能追溯到原问题，讲清最强的现有做法能走到哪里，还缺什么能力。先有困难再找技术。
3. **跨领域找原理。** 初轮每个具体问题最多选读两篇正文。文献研究员检查哪些操作仍没讲清，换用其他领域的术语，按领域分开检索，最多补查四个视角。命中少、重复多或只匹配到泛词时，会换一组词再查。每个视角最多保留八条新线索，合在一起筛选，每个视角最多选读一篇新原文。对照原文提炼最多五项有用的操作，比较各自需要什么信息、为什么值得借、哪些地方要改。两位设计者拿到相同的依据。展开详情可以查看检索词、选文理由和读到的原文。
4. **独立设计和逐步质询。** 开启多角色时，两位作者基于相同材料独立提出简洁方案和不同原理的备选。每位作者都可以指出对概念的不同理解。比较者对照原话裁决分歧。技术质询员只看路线选择，不看比较者的理由，从实际输入逐步推到输出，检查每一步需要的信息、计算和下游用途，尤其关注训练时有、使用时拿不到的信息。
5. **围绕疑问修改。** 两位评审各自标出需要改的步骤，汇合后只重构受影响的部分，必要时补读，随后独立复核。独立评阅时用原始目标和更简单的做法作对照。若交付目标变了，主研究者会重新对齐一次。仍有偏差时在卡片上说明。评阅是技术判断，效果需要实际验证。

局部改动时，可以保留其他步骤原文。阅读、构思、评审、修复和重试共用项目预算。首次多角色构思基础调用 8 次。用 `--no-multi-agent` 保留概念澄清、单路线设计和技术质询，基础调用 5 次。开启在线检索与正文获取时，检查领域覆盖和联合选文最多再用 2 次调用。局部修改没有新检索需求时沿用已有材料。补读、重构和重试另计。

## 技术论文和记忆

新增技术检索采用独立的六个月滚动窗口，截止到本次设计日期。利用官方论文集、OpenAlex 和 Crossref 查找论文。[来源清单](../src/research_idea/method_sources.py)包括项目中的 CCF-A 人工智能会议、CORE A* 会议和列明的重点期刊。数据管理、软件工程、编程语言和系统性能建模的 ACM 系列按期刊名称保留，避免把同系列的论文一概当成某场会议的录用。以正式发表日期为准。只标明月份的记录需要整月都在窗口内。仅有年份或预印本上传时间不能证明符合要求。旧论文和已有材料可用于理解问题、对照贡献。具体技术借鉴要关联到符合要求的论文正文。检索覆盖受元数据、正文权限和索引可用性影响。

每版确认的 Idea 在输出目录单独保存 Markdown 和 JSON。项目 SQLite 保留完整纠正和方法版本。每轮携带原目标、当前定义、长期要求、最近的决策和与问题相关的旧质询。新摘要漏写某条要求时会自动保留。撤回时要对应原要求和这次纠正的原话。更换主张或修正概念后，旧方案留在历史中。报告包含当前方案及其依据。

## 模型和角色怎么分配

在「设置 → 成员与模型」或 `/agent` 中选模型。未单独设置的角色跟随主研究者。独立构思使用互相隔离的调用，也可以用相同的模型。

| 角色 | 方法阶段的职责 |
| --- | --- |
| `main` | 澄清概念、设计最简路线、整合终稿。 |
| `value` | 从动机推导技术难点。 |
| `prior` | 检查初轮覆盖，跨领域找论文，比较可迁移的操作与所需条件。 |
| `brainstorm` | 独立提出另一条路线，重构受质疑的步骤。 |
| `alternative` | 比较路线、实质贡献和简单替代方案。 |
| `evidence` | 质询信息来源，推演和复核关键计算。 |
| `score` | 独立判断对齐程度、深度、可行性和关键假设。 |

使用 [Antigravity CLI](https://antigravity.google/docs/cli/headless/) 时，安装支持非交互结构化输出的 `agy`，运行 `agy login` 登录，`agy models` 查看账号模型。在 Research-idea 中输入 `/models antigravity` 查看选择，`/agent main antigravity default` 让主研究者使用该连接，或直接选一个可用模型。让另一个后端质询和评阅，可以用 `/agent evidence codex default` 和 `/agent score codex default`。批处理参数为 `--backend antigravity --agent-model evidence=codex:default --agent-model score=codex:default`。各厂商接收分配到该角色的材料，费用按对应账号结算。请勿将认证文件放入仓库。

可在「设置 → 成员与模型」启用 **Codex Fast 加速**，或在项目命令后加 `--codex-fast`。只为此项目中使用 Codex 的角色请求 [Fast 档位](https://developers.openai.com/codex/speed)，保留原思考强度。可能增加用量，可用 `--no-codex-fast` 恢复本机默认。

## 设计借鉴

领域补查借鉴了 [ARIS 构思工作流](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/idea-creator/SKILL.md)的多角度查找和 [Supervisor 深度调研](https://github.com/HKUSTDial/Supervisor-Skills/blob/main/skills/deep-research/SKILL.md)的覆盖检查。质询与修订参考了 [ARIS 的研究改进流程](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/research-refine/SKILL.md) 和 [Supervisor Skills](https://github.com/HKUSTDial/Supervisor-Skills)。项目[内置方法指导](../src/research_idea/builtin_skills/research-idea-build-mechanism/references)负责串联目标、困难、机制和技术贡献，不要求另外安装外部 skill。
