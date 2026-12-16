# 进阶使用与实现说明

[![English](https://img.shields.io/badge/Language-English-blue)](advanced-usage.md) | **简体中文**

[返回 README](../README.zh-CN.md)。首次使用请先看安装启动与 CLI 操作；本页保留文献来源、skill、后端协议、预算与报告的详细说明。

> 当前 v2.0.0 流程以[工作流说明](workflow.zh-CN.md)为准。本页也保留早期实现细节：第二阶段技术设计、首次阅读三分之二名额分配及报告 schema 14 属于历史兼容说明。当前流程采用泛读和两次讨论，交付问题与动机，报告 schema 为 21；不再为技术设计预留初轮阅读名额。

## 虚拟环境安装

如果需要开发源码或自行管理 Python 环境，可以在克隆后的仓库目录安装。

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
research-idea
```

Windows PowerShell 可以直接调用虚拟环境中的可执行文件，无需修改脚本执行策略：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\research-idea.exe
```

此方式的简短命令依赖已激活的虚拟环境；需要从任意终端直接启动时，使用 README 中对应平台的 pipx 安装步骤。PDF 阅读仍需安装 Poppler，模型后端仍需本机认证。

## 使用自己的主题和论文

先建立独立项目，选择后端。CLI 后端需要用户已在本机完成安装和认证。

```bash
research-idea init "长上下文中的证据冲突" \
  --project ./research-projects/evidence-conflict --backend codex

research-idea add --project ./research-projects/evidence-conflict ./papers/paper.pdf
research-idea add --project ./research-projects/evidence-conflict ./notes/reading.md

research-idea run --project ./research-projects/evidence-conflict --no-search
```

可以提供已有的核心论文全文；默认全流程最多精读 6 篇。没有本地文献时可以从主题自动发现摘要：

```bash
research-idea run "长上下文中的证据冲突" \
  --project ./research-projects/conflict --backend claude

research-idea search "conflicting evidence language models" \
  --project ./research-projects/conflict --source arxiv --limit 10
```

`search` 支持 arXiv 和 OpenAlex；按会议检索时，COLM 另外使用 OpenReview 的录用记录。网络、索引覆盖和 API 配额取决于运行环境；OpenAlex 可用 `search_api_key_env` 指定密钥环境变量。第一阶段从研究意图的不同可能原因与已有思路形成 `research_routes`，通常三条、最多四条，再以最多六条英文查询探索，查询通过 `route_ids` 关联路线。第二阶段围绕 idea 的两个技术角度，用最多三条查询寻找可迁移机制与技术路线，不要求都带上原应用领域。计划与实际搜索分别记录；初轮优先使用 `ceil(2 × max_papers / 3)` 篇的阅读额度，剩余容量留给技术探索。同样的研究要求恢复时复用检索检查点；补充要求、检索范围或阅读额度变化后重新发现，并在项目剩余额度内补读。已有文献不删除，累计预算不重置。`--no-search` 跳过联网检索，第二阶段仍会梳理两个技术角度并使用已有材料。

### 会议论文与全文

推荐先用近期 AI/CS 范围启动：

```bash
research-idea start "如何设计持续演化的 LLM agent 交互环境" \
  --project ./research-projects/agent-environment \
  --backend codex --model gpt-6.1-sol \
  --literature-preset ai-recent
```

`ai-recent` 先检索下方列出的 20 个会议及对应出版系列，再以 arXiv CS 预印本补充。范围覆盖 AI/NLP/Agent、数据挖掘与数据库、检索与 Web、视觉与多模态；选文仍依据当前研究主题。每次混合检索先为会议来源分配约三分之二的名额，其余留给预印本；会议索引失败或结果不足时可以补充更多 CS 预印本。结果名额有限时，按相关性和时间确定优先顺序，并兼顾不同会议，避免名单后面的会议固定被截掉。

新项目默认限制 CS，采用动态日期：背景与技术探索看近 12 个月，第一阶段动机与贡献对照看近 6 个月，每次运行按当天重新计算。已有固定日期项目保持原设置；可用 `/date` 切换，也可以精确覆盖：

```bash
research-idea start "你的研究方向" \
  --project ./research-projects/scoped --backend codex \
  --literature-preset ai-recent \
  --since 2025-01-01 --until 2026-10-23 \
  --venues NeurIPS ICML ICLR ACL EMNLP \
  --arxiv-categories cs.AI cs.CL cs.LG cs.MA
```

对应配置为 `search_source = "hybrid"`、`search_since`、`search_until`、`search_cs_only = true`、`arxiv_categories` 和 `search_venues`。arXiv 请求同时携带分类和首次提交日期范围；OpenAlex 使用发表日期、出版来源 ID，未指定会议时使用 Computer Science 字段。返回记录还要再次通过日期和领域检查，缺少必要元数据的记录被排除并保留原因。旧论文的新版本不会仅因更新时间较新就通过日期筛选。普通关键词以 AND 组合，带引号短语和原生布尔查询保留。

这些限制作用于新执行的联网检索。已有资料和显式导入的经典论文保留为项目上下文；要建立完全受新范围约束的语料，请使用新项目目录。范围和会议变化进入检索缓存身份，不能拿旧范围的缓存当成新检索结果。`--no-cs-only` 可取消 CS 字段检查；arXiv 分类仍由 `--arxiv-categories` 单独控制。传入不带值的 `--venues` 可以清空已保存的会议范围。

```bash
research-idea venues
research-idea init "长上下文中的证据冲突" --project ./research-projects/venues
research-idea search "conflicting evidence language models" \
  --project ./research-projects/venues \
  --venues ACL EMNLP NAACL COLM --full-text --limit 12
research-idea run --project ./research-projects/venues --no-search
```

也可以一次启动：

```bash
research-idea start "conflicting evidence in language models" \
  --project ./research-projects/conflict-venues --backend codex \
  --venues ACL EMNLP NAACL COLM
```

- `--venues` 自动选择 OpenAlex 路由；会议身份来自出版来源元数据，不从论文标题推测。COLM 按 OpenReview 的已录用 `venueid` 读取，最近最多三届、每届有限分页，再用标题和摘要的英文关键词匹配排序。这不是完整语义检索。
- `ai-recent` / `ai-recommended` 默认包含 NeurIPS、ICML、ICLR、ACL、EMNLP、NAACL、COLM、AAAI、IJCAI、AAMAS、KDD、ICDM、ICDE、SIGMOD、VLDB、ACM MM、CVPR、ICCV、SIGIR、WWW。ICAPS、KR、UAI 不在默认范围。会议增加后仍按主题、相关度和时间筛选，全文阅读上限由 `/budget max_papers` 控制。
- `ACM MM`、`ACMMM` 和 `MM` 为同一会议。CVPR、ICCV 通过 CVF 搜主会题名。ACM MM 按 Crossref 会议全称和论文集 DOI 前缀核对，必要时查主办方名单。仅凭论文集不能确定具体赛道。最新届模式先查这些来源，再由 OpenAlex 补充。固定窗口内某会结果为空或受限时，官方回退只查窗口最后两个自然年。
- WWW 同时识别 The Web Conference 与 ACM Web Conference。VLDB 包含 PVLDB。SIGMOD 包含 PACMMOD，保留实际系列名，因为该系列也收录 PODS 文章。会议评级与检索范围分开。
- 已有项目保留保存的会议设置；输入 `/scope ai-recent` 或 `/venues ai-recommended` 即可启用扩展范围。
- 分别记录 CCF 2026、ICORE2026、TH-CPL 2019 评级来源。CCF 2026 的 ICLR 为 A、IJCAI 为 B；COLM 为单独关注会议。清华版本对应已核实的校内公开文件，不声称是 2026 修订。`ccf-a-ai-2026`、`tsinghua-a-ai-2019`、`core-astar-ai-2026` 是有版本的范围预设；`core-astar-2026` 提供完整 62 个 A* 会议供显式选择。`ccf-a-ai-2022` 只为旧配置兼容保留。
- 显式会议筛选针对主会议；Findings、workshop、demo、industry 等不被冒认为主会。解析不到会议来源、分页截断或服务失败会记录在 `coverage.gaps`，不会退回无过滤搜索并冒称命中指定会议。
- `search --full-text` 下载公开学术来源 PDF 并提取正文；未加此参数的手动搜索只导入元数据和摘要。需要 Poppler `pdftotext`。下载失败后，系统按完整标题搜索 arXiv，核对标题与已知作者，读取匹配的预印本，并保留会议身份及实际正文版本。PMLR 使用论文页提供的 PDF 链接，包括官方 `mlresearch` 仓库。仍无法取得公开正文时，可用 `add` 导入本地 PDF。
- `start/run` 默认尝试获取摘要记录对应的全文；`--no-fetch-full-text` 关闭下载，`--no-search` 只使用已导入材料，也关闭自动全文下载。
- 只有下载并提取到非空正文才标为 `full_text`；下载失败、扫描 PDF 或未支持的网站保留摘要与具体缺口。已下载全文仍会受阅读预算限制，报告区分完整提供文本与部分片段。

`report.json` 保留自动/手动检索记录、会议范围、索引覆盖缺口和全文获取记录。模型提出的检索建议不等于实际执行过的检索。

TXT/Markdown 默认作为 `notes`，PDF 提取文本作为 `full_text`。如果 TXT/Markdown 确实是论文全文，可显式 `--kind full_text`。这是来源声明，不是内容真实性认证。

JSON 可以包含一个论文对象、对象数组或 `{"papers": [...]}`。例如：

```json
{
  "id": "local-paper-001",
  "title": "实际论文标题",
  "authors": ["作者"],
  "year": 2026,
  "url": "https://example.org/paper",
  "content_kind": "full_text",
  "text": "实际论文正文……"
}
```

这里的 `example.org` 只是格式示例，不是论文来源。

## 选文与围绕问题的阅读

默认每个检索式召回最多 20 篇元数据；第一阶段最多六个检索式按路线记录真实召回出处，合并去重后按路线交错组织最多 40 篇候选，早期流程再用一次模型调用选择相关且互补的论文。v2.0.0 先让首批候选摘要全部参与泛读与综合，再按需选读正文，见[工作流](workflow.zh-CN.md)。路线内考虑词项相关度和发表时间，语义选文关注用户的问题、动机和机制，同等相关时优先近期工作，不为每条路线凑入只共享 agent、adaptation 等词汇的偏题资料。每篇显示选读原因和正文要回答的问题；`reading_question` 与路线信息继续进入正文阅读和分析卡任务。只有题名的记录也可以入选核查，缺少的方法细节仍由正文确认。筛选计入调用预算并可缓存，不作创新性判决。

只给入选的 top-k 获取全文；历史默认总量 6 篇，初轮最多 4 篇用于形成问题、动机与基本思路，剩余名额用于技术设计的定向检索。修改 `max_papers` 后，初轮额度为总量的三分之二向上取整。不为凑满数量而选入偏题资料。已知较老近邻不会因滚动时间窗口而删除。读取仍有每篇分块与补读预算；没有实际补读新文本时，保留原分析卡并记录补读请求的处理结果，不重复生成整张卡。

第一阶段阅读同时比较问题现象、动机、限制条件、原因解释与研究主张；第二阶段复用这些证据，并寻找能回答具体设计问题的可迁移策略。方法相似不淘汰候选；新的故事必须形成不同的研究问题或可检验预测。输出优先说明问题、动机、现有方法不足、核心洞见和贡献，再附技术参考；内部审阅状态保留在详细记录中。

HTTP 429 遵守 `Retry-After`；较长配额等待不阻塞本轮，而是暂停该服务并使用替代来源。403 不反复重试。成功元数据缓存 24 小时，相同项目多次查询复用会议目录。OpenAlex/OpenReview 索引不可用时，可回退 ACL Anthology、PMLR、NeurIPS 主会目录、ICLR 论文列表及 COLM 官方录用列表。仅入选的 ICLR/COLM 论文再解析全文链接；COLM 的预印本匹配要求标题精确规范化相等。会议目录有时只给月份或年份，保留原始精度，不编造日级日期。

入选会议目录论文的 PDF 下载失败时，在同一次获取的时间预算内查询同标题 arXiv 预印本。匹配要求规范化标题相同；双方有作者信息时还需作者重合。报告分别保留会议元数据、实际阅读的预印本地址与版本。同一轮不会因为补全 PDF 地址而重复下载同一篇失败论文。

## 论文怎么分析

全文阅读默认启用。详细阅读路径先定位章节及图表/公式标记，分块读取方法、实验和可用附录，再形成九维分析卡：**问题、动机、洞见、方法、已有工作差异、实验设计、结果、结论边界、研究启发**。每个维度区分原文支持、模型分析、证据不足和不适用；不会要求理论论文提供不存在的实验。当前流程先做背景初读，具体问题有需要时再深入分析。

核心方法说明输入、输出、必要性和隔离模块贡献的检验；实验对照作者主张、实际设置、结果与可支持结论。作者明确承认的局限、模型疑点、待检验机会分开保存。有具体缺口时，按章节或图表 ID 定向读取尚未提供的文本，再更新分析卡。只进行一次有预算的补读循环，不为补齐表格无限循环。

默认每篇最多先读 3 个连续片段，每片最多 `source_chars` 字符，再按必要性最多补读 2 片。每片最多抽取 6 条原文证据。正文读取、分析卡生成和补读都计入统一调用预算。摘要和笔记保留来源受限标记，不能升级成全文分析。

章节和图表识别是启发式的；覆盖率表示交给成功阅读任务的文本范围，不证明模型理解完整。当前只分析提取文本，未视觉核对图片、表格布局和公式。未读内容、获取失败和缺少对照是待核查项，不是不存在或不可行的证明。

第一阶段使用初期选文的材料副本进行构思和动机、贡献对照，恢复旧项目时也可读取旧批次的初期来源。副本保留源论文的方法、实验、结果、条件、疑点和原文引用，暂不带入阅读者生成的研究机会、对 idea 的建议、疑点中的实验建议及旧候选定向阅读的解释。完整分析卡与证据仍保留在项目中，第二阶段继续使用，并对最多三篇与设计相关的论文提取技术借鉴：原方法、共同结构、适用条件、改造方式与简单替代。已有证据优先复用；有具体阅读问题才补读，不默认重新生成九维分析卡。最终方案记录实际采用的设计选择及其理由。

引文定位容忍 PDF 连字、排版引号、软连字符和行末断词，并保存未改写的原文及精确字符位置。词语、数字、否定和非连续拼接不会通过。定位失败时，控制器向模型提供失败引文和附近原文进行一次定向修复；仍失败的观察单独排除并记入 quote_gaps，保留其他有效证据继续研究。被排除的引文不会进入证据库，也不能用来否决候选。引文匹配只验证原文存在，语义解释与创新判断仍需核查。

PDF 使用 Poppler 的默认阅读顺序抽取，保留分页；不使用会把双栏文字按行交错的物理版式模式。表格和公式仍需按阅读缺口处理。已有项目不会自动重写旧正文，可重新导入更正的全文；显式导入的非空全文即使更短也会更新来源，并使旧证据及候选批次失效，普通摘要补充不会覆盖全文。

研究审阅默认使用同一个配置后端的独立任务，不能称为跨模型独立验证。审阅指出的阻塞、待修订和轮数用尽会单独记录。模型“继续”意见不提升实验证据状态，所有未执行方案保持 `untested`。

## 内置与本地 skill

**CLI 自带 skill 默认启用**，安装 wheel 后也可读取；按阶段加载，不会每次把全部技能都放进提示词：

| Skill | 研究职责 |
| --- | --- |
| `research-idea-analyze-paper` | 按九维框架分析问题、方法与实验，针对影响判断的缺口补读 |
| `research-idea-read-evidence` | 提取方法、条件、限制和原文证据 |
| `research-idea-audit-claims` | 对照作者主张与实验实际支持，保留测试范围、混杂和未读附录 |
| `research-idea-motivation` | 建立 背景 → 现有方法 → 还可能的问题 → 动机 → Idea 的论证，推敲问题价值与核心想法 |
| `research-idea-compare-methods` | 六维比较最近工作，定位核心主张的实际差异 |
| `research-idea-build-mechanism` | 明确干预、信息流、机制和可检验预测 |
| `research-idea-check-feasibility` | 检查信号、接口、数据、学习路径与资源前提 |
| `research-idea-design-falsification` | 检视核心解释与最脆弱的假设，默认不展开实验计划 |

**本地已安装 skill 可额外选择**。常见项目/用户目录中的 `.agents/skills`、`.codex/skills`、`.claude/skills` 可被发现；`CODEX_HOME/skills` 受支持。自定义安装位置用 `--root` 或 `--skill-root` 指定。这里只扫描受限目录，不是完整复刻 Codex 的全局插件发现逻辑。

```bash
research-idea skills list
research-idea skills list --root ~/code/CCFA-Skills
research-idea skills show research-idea-motivation

research-idea skills use ccf-idea-optimizer ccf-idea-reviewer \
  --project ./research-projects/conflict --root ~/code/CCFA-Skills
research-idea resume --project ./research-projects/conflict --no-search
```

`skills use` 保存外部 skill 的明确路径；`skills clear --project PATH` 只清外部选择。也可在 `start/run/resume/init` 用重复的 `--skill NAME_OR_PATH` 和 `--skill-root DIRECTORY` 传入。路径歧义明确报错，不会悄悄选中同名 skill。链接安装的 skill 目录可读取其直接 `SKILL.md`。

```bash
research-idea start "你的研究主题" --project ./research-projects/my-idea \
  --papers ./papers --no-search \
  --codex-bin /absolute/path/to/codex --codex-profile research \
  --skill ~/code/CCFA-Skills/ccf-idea-optimizer/SKILL.md
```

`--codex-profile` 指向你已在 Codex 中配置的 profile；不指定则沿用默认设置。`--codex-bin` 是可执行文件路径或 PATH 中的名称，不是 shell 命令。全局认证文件不由本程序读取或改写。

本机启动脚本可设置 `RESEARCH_IDEA_CODEX_BIN` 提供默认 Codex 可执行文件。它只替代项目中的默认名称 `codex`，保留已保存的自定义路径；显式 `--codex-bin` 优先。

对应项目配置：

```toml
codex_bin = "codex"
codex_profile = ""
builtin_skills = true
skill_paths = []
skill_roots = []
skill_max_chars = 48000
```

设置 `builtin_skills = false` 或运行时指定 `--no-builtin-skills` 可关闭内置技能，用于自定义或对照评估。外部 skill 默认不会因为“安装了”就自动启用。单个文件最多 32 KiB，总加载文本受 `skill_max_chars` 限制；超出则报错，不静默截断。

加载的是指定 Markdown 文本。引用文件需额外显式选择；技能内的脚本、网络访问与工具不会自动执行，也不会改变研究任务的输出格式、证据规则和预算。原文证据与 skill 指导严格分开。每次记录名称、来源、阶段、路径与 SHA-256；修改 skill 后相关任务和候选批次会失效重算，旧历史保留。

推荐把 CCFA idea optimizer/reviewer、experiment designer 作为补充，按需要显式附加它们的具体参考文件。系统内置八个 skill 为项目自主编写，未打包第三方代码或文档；ARIS、Supervisor-Skills、IdeaScientist 和 research-idea-explorer 等的设计借鉴见 [来源](sources.zh-CN.md)。

## 后端配置

每个项目有自己的 `research.toml`。密钥只通过环境变量读取；不要把密钥写进配置、论文或 Git。

### 按角色分配模型

输入 `/agents single`（默认）或 `/agents groups`，再用 `/agent` 设置模型。网页打开「设置 → 成员与模型」。每个小组有 `lead`、`brainstorm`、`reader`、`evidence`、`value`、`critic` 和 `score` 七个角色，前缀从 `g1-` 到 `g5-`。组员默认跟随本组主研究者，小组主研究者和总组成员默认使用项目模型。详见[小组分工与答辩](teams.zh-CN.md)。

点成员行的「个人上限」，或停止任务后在 `research.toml` 中修改对应段落。每次发起模型调用计 1 次，含重试和输出修正。个人时间只累计模型用时。命中缓存不计费。省略或填 0 时，该项沿用项目预算。

```toml
[agent_limits.g1-lead]
max_calls = 13
max_seconds = 1290
```

只想创建项目、先不发送研究材料时，加上 `--setup-only`。每设置一个角色就写一次 `--agent-model`。示例中的模型请换成账号可用的选项。

```sh
research-idea start "How do agents adapt to changing environments?" \
  --project ./research-projects/adaptation --team-mode groups \
  --agent-model g2-critic=claude:sonnet \
  --agent-model g5-score=claude:sonnet \
  --agent-model prior=codex:gpt-6.1-sol@high \
  --agent-model score=claude:sonnet --setup-only
```

用 `research-idea chat --project ./research-projects/adaptation` 打开项目，输入 `/agents` 查看分配。输入 `/agent prior inherit` 或在以后运行时加上 `--agent-model prior=inherit` 可以恢复跟随。直接改 `research.toml` 时，所有顶层参数都要放在角色配置之前。

```toml
backend = "codex"
model = "gpt-6.1-sol"
reasoning_effort = "high"
multi_agent = true
team_mode = "groups"
group_max_calls = 0
group_max_seconds = 0

[agent_models.prior]
backend = "codex"
model = "gpt-6.1-sol"
reasoning_effort = "medium"

[agent_models.score]
backend = "claude"
model = "sonnet"
```

每个角色只接受 `backend`、`model` 和可选的 `reasoning_effort`。删除对应配置表后，角色会重新跟随主研究者。单独选了 CLI 但模型留空时，沿用该 CLI 自己的默认模型。单独分配后没有指定强度，则使用所选连接的默认强度。Codex 和 DeepSeek 可在菜单里选择支持的强度。

| 连接 | 模型列表来源 | 本机准备 |
| --- | --- | --- |
| `codex` | 本机 CLI 缓存或指定配置档的目录 | 登录 Codex |
| `claude` | [Claude Code 模型别名](https://code.claude.com/docs/en/model-config#model-aliases)，如 `sonnet` | 登录 Claude Code |
| `openai` | [OpenAI 模型目录](https://developers.openai.com/api/reference/resources/models/methods/list) | `OPENAI_API_KEY` |
| `anthropic` | [Anthropic 模型目录](https://platform.claude.com/docs/en/api/models/list) | `ANTHROPIC_API_KEY` |
| `deepseek` | [DeepSeek 模型目录](https://api-docs.deepseek.com/api/list-models) | `DEEPSEEK_API_KEY` |
| `api` | 项目自定义接口，与 `/chat/completions` 或 `/messages` 同级的 `/models` | 项目中的 `api_key_env` |

三种具名 API 分别使用固定的官方地址和对应环境变量，可以和已有的自定义接口同时使用。选模型时，请选支持所需输出格式的对话模型。OpenAI 与 Anthropic 使用原生结构化输出。DeepSeek 使用 [JSON 模式](https://api-docs.deepseek.com/guides/json_mode)，请求中附上结构要求。所有连接都执行相同的本地结构和引用校验。如果项目的自定义接口没有模型列表，在 CLI 里用 `/agent value api MODEL_ID` 即可设置。网页会保留已存的模型 ID。

用 `research-idea doctor --project ./research-projects/adaptation` 检查本机命令与环境变量。实际调用权限、费用和输出质量需在使用时确认。各厂商会收到对应角色的任务材料，其中可能包含课题、限制、你的纠正、引用、论文片段和其他角色的意见。厂商分别计费，所有角色共用项目预算。重试和格式修复沿用原角色的连接，同样计入预算。

### Codex CLI

```toml
backend = "codex"
model = ""
```

模型为空时沿用 CLI 的模型选择，也可 `research-idea run --project PATH --model MODEL_ID`。适配器使用非交互执行、只读沙箱和结构化输出；禁用研究任务不需要的内置执行/搜索能力。日常配置可以开启 MCP：适配器读取服务清单，为本次调用添加 `enabled=false` 的覆盖，再检查一次有效清单后发送研究材料。桌面注入的服务也会获得有效但不启动的传输配置，不复制服务地址、环境变量或凭据。无需修改全局配置或另建 profile。相关配置字段见 [Codex 配置说明](https://learn.chatgpt.com/docs/config-file/config-reference)。不兼容的 CLI 会提示更新，不会退化为假结果。

### Claude Code CLI

```toml
backend = "claude"
model = ""
```

使用 `claude --safe-mode -p`、JSON Schema、禁用内置工具与 MCP 的设置。需要支持这些参数的版本；保留现有认证。文献检索与正文读取由 Research-idea 控制器执行，Claude CLI 接收当前任务的材料进行分析。

### OpenAI-compatible API

下面可以作为项目配置的完整最小内容；未列出的参数使用默认值。

```toml
backend = "api"
api_provider = "openai-compatible"
base_url = "https://api.openai.com/v1"
api_key_env = "RESEARCH_API_KEY"
model = "填写账户可用的模型ID"
max_output_tokens = 8192
api_max_tokens_field = "max_completion_tokens"
```

在终端中设置 `RESEARCH_API_KEY`，然后运行 `research-idea run --project PATH`。使用 `/chat/completions` 与严格 `json_schema` 输出；自定义服务必须支持该协议。旧服务如果使用 `max_tokens`，可调整 `api_max_tokens_field`。不支持严格 schema 时明确报错，不会静默改成自由文本。

本机兼容服务可配置 `base_url = "http://127.0.0.1:8000/v1"`、`api_key_env = ""`；远程服务要求 HTTPS。凭据不放在 URL 中。

### 原生 Anthropic API

```toml
backend = "api"
api_provider = "anthropic"
base_url = "https://api.anthropic.com/v1"
api_key_env = "ANTHROPIC_API_KEY"
model = "填写支持结构化输出的模型ID"
max_output_tokens = 8192
```

使用原生 `/messages` 和结构化输出协议。更换 provider 时应同步修改已写入配置的 endpoint/key；用户显式配置值会被保留。

## 预算与恢复

Windows 如果曾报 `[WinError 32] ... research-codex-...`，通常是模型 CLI 或其他程序还占用临时目录，导致调用结束后的清理失败。更新版本会短暂重试清理；持续占用时显示 `[cleanup]` 并保留该目录，不覆盖已返回的模型结果或原本的调用错误。超时或中断时也会尝试结束 Windows CLI 子进程树。旧版本因此中断的项目，更新并重启 CLI 后可用 `/run` 继续，已有检查点会复用。残留目录位于系统 Temp 中，确认相关进程退出后可删除。

```toml
max_candidates = 3
max_rounds = 2
max_papers = 6
search_results_per_query = 20
search_date_mode = "rolling"
strategy_months = 12
novelty_months = 6
max_calls = 200
max_seconds = 18000
timeout_s = 1200
source_chars = 24000
deep_reading = true
max_paper_read_chunks = 3
max_followup_reads = 2
auto_search = true
constraints = "单张24GB GPU；两周；允许小规模微调；禁止调用推理时真实答案"
```

- `single` 默认 200 次、300 分钟，上限须为正数。`groups` 默认累计次数和时间不限。将 `group_max_calls` 或 `group_max_seconds` 设为正整数可限制多组，填 0 恢复不限。两种模式共用已消耗的额度。`max_followup_reads = 0` 关闭额外补读。
- `max_calls` 是持久化的后端 `generate` 调用次数，结构化输出修复也计入。API 每次最多三次 HTTP 尝试，并记录已知尝试数；CLI 内部请求次数未知。
- `max_seconds` 是项目累计控制器运行时间，在任务边界检查并保存。强制杀死进程可能丢失最后一个检查点之后的时间；它不是操作系统级全局计费限额。
- 使用 `start` 或 `init` 新建 Codex 项目时，单次调用与对话模式一样默认最多 1,200 秒。其他批处理后端默认为 180 秒。手动指定的 `--timeout-s` 和项目已有时限优先，单次调用也受项目剩余时间限制。
- 每次后端调用有本地超时，API 请求在可终止子进程中执行。断开连接不能保证远端服务立刻停止推理或计费。
- 成功任务按输入、提示词和后端配置缓存。已有候选批次会保留；内部补充文献不重新生成整批候选。
- 显式 `add/search` 更改语料，或 `run --replan`，会重新建立候选批次；旧批次留在事件记录。
- 预算不足返回退出码 `3` 并导出当前报告；提高配置上限后 `resume`。普通错误返回 `1`。

```bash
research-idea status --project ./research-projects/conflict
research-idea resume --project ./research-projects/conflict
research-idea inspect --project ./research-projects/conflict
research-idea inspect --project ./research-projects/conflict EVIDENCE_OR_IDEA_ID
research-idea inspect --project ./research-projects/conflict PAPER_ID --paper-card
research-idea inspect --project ./research-projects/conflict --events
research-idea export --project ./research-projects/conflict
```

`status` 和 `inspect` 使用 SQLite 只读快照，可在研究流程运行期间查看进度；修改项目的命令仍受单写入进程锁保护。

结果默认保存到源码仓库下自动生成的 `idea-时间戳/`，包含 `report.md`、`report.json`、各候选 Markdown 和 `papers/` 论文分析卡。`/output 路径` 或 `--output PATH` 只修改父目录，文件夹名保持不变；恢复运行沿用同一个文件夹。`research.toml` 中的 `output_dir` 保存父目录；手动填写相对路径时以项目目录为基准，CLI 输入的路径则在输入时解析为绝对路径。历史 JSON 报告的 `schema_version` 为 `14`，包含背景到问题和动机的论证、研究路线与查询关联、问题探索、每项独立深入的 `problem_cases`、完整问题池及逐项比较和选择理由、第一阶段 `positioning`、`idea_core.information_path`、`idea_neighborhoods` 与 `feasibility_sketch`、两个 `design_axes` 及查询和方法的 `axis_ids` 关联、第二阶段 `design_transfers` 与最终 `design_decisions`、贡献主张、逐篇六维对照、七维可行性检查、所需信号及其阶段，以及兼容旧项目的 `validation` 字段（默认不生成实验计划）、`feasibility_status`、`comparison_gaps` 和 `feasibility_assessment`。还包含 `paper_cards`（含实际阅读范围与补读记录）、`search_plans`、`paper_claim_audits` 和每版本的 `revision_record`；主张审计的结论是基于原文的模型判断，不是独立复现。当前报告结构见[架构](architecture.zh-CN.md)。运行数据库为 `research.sqlite3`；研究材料与运行目录不要提交到源码仓库。

## 开发与测试

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

测试覆盖证据定位、引用一致性、断点恢复、预算、CLI 协议、API 本机 HTTP、超时、文献解析、本地 skill、范围筛选和缓存失效。早期联调曾在 macOS 使用真实 Codex CLI 与 `gpt-6.1-sol` 验证结构化输出、重连恢复，并检索下载真实 arXiv CS 论文。该次会议检索遇到 OpenAlex HTTP 429、OpenReview HTTP 403，报告保留这些覆盖缺口；Claude/API 真实账户、GPU 和系统性的 idea 质量评估仍待完成。离线测试通过不能证明研究质量。

下一步重点是用真实主题评估能否产出值得做、可开始验证的 idea，而不是继续增加流程。参见 [架构](architecture.zh-CN.md) 和 [借鉴来源](sources.zh-CN.md)。
