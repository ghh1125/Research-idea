# Research-idea · v2.0.0

[![English](https://img.shields.io/badge/Language-English-blue)](README.md) | **简体中文**

## 1. 我们的目的

**面向 LLM、NLP、Agent 研究的文献阅读分析与研究构思工具：读懂已有工作、综合主要思路，通过持续讨论找到值得研究的问题，讲清背景、现有方法、问题和动机。**

你输入研究方向，也可以补充初步想法、参考论文和资源条件。系统完成多来源检索、摘要泛读、方法综合和按需正文分析，保留作者主张、适用条件与原文出处。你可以围绕论文和研究问题反复讨论、纠正方向，阅读记录与关键判断持续保存，最终形成一条连贯的研究论证。

先看一张简短的 Idea 卡片。**背景 → 现有方法 → 还可能遇到的问题 → 动机 → 核心想法**，最后用一句话点出最值得追问的判断。想看依据和讨论过程，再点「查看完整报告」或输入 `/report`。研究到主张为止，不展开技术方案和实验计划。

**本地 Web 工作台**支持直接对话、查文献和比较候选问题。网页与 CLI 共用项目记录和检查点，详见 [Web 使用说明](docs/web-workbench.zh-CN.md)。

## 2. 找 idea 的核心要求

**Motivation 是核心，问题发现是关键。** 目标是形成能支撑 CCF-A 研究的有意义问题：解释一个值得理解的新现象、发现影响原目标的关键障碍，或提出值得追求的新能力。不能只用新增模块、小幅涨分或重新描述 trade-off 代替研究意义，也不能因为某个技术容易写，就反过来为它寻找问题。

1. **从大背景归纳主要方法，再引出问题。** 保留用户的原始研究目标，综合论文的引言、相关工作、方法和结果，先梳理现有研究的几个主要角度。代表论文用来说明这些思路怎样工作、取得了什么进展；论文使用的数据集不自动成为我们的研究范围。
2. **重要问题只从两个角度推导。** 一是背景中有重要需要，现有主要方法正常发挥后仍跨不过某个关键障碍；二是已有方法解决了原问题，但在使用或发展过程中又暴露新的困难。两者都要讲清楚：困难怎样产生，影响什么，为什么通常的改进仍处理不了。承认已有贡献，再解释它之后的问题，不能靠否定论文的贡献制造动机。
3. **想清楚得到答案会改变什么。** 先看最接近的工作已经解决了什么，再考虑还有哪种解释也说得通。在哪些条件下，两种解释会导向不同判断？如果这个问题已经有了答案，其他困难还剩什么？这样能把独立问题和同一现象的不同成因分开。你已提出具体问题时，可以只围绕它深入。
4. **查贡献细节，不因标题相关就否定。** 找到真正最接近的工作，比较它回答的问题、适用条件、使用的信息和已经取得的进展。方法相似可以借鉴；关键是我们的研究问题、解释或能力诉求是否已被覆盖，以及差异为什么有意义。论文的 claim 与其实际实验结论分别理解。
5. **允许大胆、合理的猜想，把原因讲透。** 新困难不必已经出现在论文中。可以从已有机制推演它在什么条件下发生、为什么重要，再据此提出研究主张。把推演的前提与论文事实说清楚；可提前发现的信息不可得、目标自相矛盾等问题就在讨论中解决，而不把“让模型准确识别”当成解决难点的解释。

背景、现有方法、问题和动机用**详细、直白的中文**写出来。读者应当不需要打开论文或反复查术语，就能理解“到底什么事情做不到”“为什么前面的方法仍可能遇到它”“为什么这件事值得优先研究”。这些要求直接用于检索、阅读、独立深入和讨论修订，选题由研究者决定。

## 3. 整体框架

```mermaid
flowchart TD
    A["你的研究目标、资源和纠正"] --> B["共同检索、泛读和梳理主要方法"]
    B --> C["主研究者从目标出发构思"]
    B --> D["独立构思者从另一批文献线索出发"]
    C --> E["比较构思 · 多组模式另有四位评审和评分员参与开题"]
    D --> E
    E --> F["第一次讨论 · 确认研究方向"]
    F -->|继续 · 单课题组| G["逐题分析，四位评审复核"]
    F -->|继续 · 多课题组| H["按问题分组，最多 5 组，每组 7 位成员"]
    H --> I["各组主研究者互问互答，会后总组评议"]
    G --> J["综合比较问题的重要性、新意、依据和可行性"]
    I --> J
    J --> K["第二次讨论 · 确认问题与研究动机"]
    K -->|继续| L["简短 Idea 卡片，独立评分"]
    L -.-> M["按需查看完整报告"]
    classDef discuss fill:#e6f4ed,stroke:#6caa90,color:#174936
    classDef work fill:#eff6ff,stroke:#93b4d6,color:#243c55
    class F,K discuss
    class B,C,D,E,G,H,I,J,L work
```

| 模式 | 适合什么情况 | 默认项目预算 |
| --- | --- | --- |
| **单课题组** · `/agents single` | 默认模式。想尽快比较几个想法、核对已有工作，并看到独立评估。 | 200 次调用，300 分钟 |
| **多课题组** · `/agents groups` | 几种解释都有道理，想让每组深入研究一个问题，再互相提问、联合答辩。 | 总调用和累计时间不限，可在「预算与存储」或 `/budget` 设上限。 |

在网页研讨室内的课题名称旁选模式，或使用上表的 CLI 命令。想体验总组开题，请在开始前选择多课题组。主研究者根据有多少个值得独立研究的问题决定分几组，最多 5 组。第一次讨论时可以改题、合并方向或切换模式。切换后沿用已有进度，接下来的步骤按新模式运行。两次讨论都可以反复交流，点 **继续** 或输入 `/continue` 才会推进。

**知道答案以后，什么判断会改变？** 每个候选都要面对已有方法最有力的回应，也要考虑另一种说得通的解释。讨论时会说明，哪条线索能区分两种解释、从哪里拿到它、哪一步最容易出错。最后用一两句话讲清从哪里入手，为什么有希望。

**独立头脑风暴怎么运作？** 主研究者从你的目标出发。独立构思者只看到你的原话、纠正和文献，优先看第一份综合里没充分用到的结果与局限，看不到主研究者的草案。完整材料仍可用来核对。只有困难和研究判断都相同的想法才适合合并。`/why brainstorm` 能看到两份原始构思、合并了什么、暂时没选什么，以及原因。

**圆桌能产生什么新想法？** 各组主研究者互相提问、答辩。如果一问一答能推导出两组单独都想不到的预测，两位主研究者会各自修改这个猜想、寻找反例。总组可以撤回新题，也可以把它和最强原题一起比较，说明新题多解释了什么，关键线索怎么拿到，最后为什么选它。[查看成员、记忆和调用次数](docs/teams.zh-CN.md)。

**讨论很久，还记得之前的意见吗？** 项目把对话、取舍、文献和答辩记录保存在本地 SQLite 中。可以问「第 5 组为什么改主意？」来调出它收到和提出的质疑、双方的回答及补读发现。问「各组怎么回答？」可以看完整圆桌。你对研究目标的纠正会传到评分环节。只针对本次回复的要求会在回复后失效。

**为什么选这个问题，有多大把握？** 网页展开「为什么这样判断」，或在 CLI 输入 `/why`。每条判断都说明依据、最拿不准的一步，以及什么发现会让它改判。问题很值得研究，背后的解释也可能只是初步猜想。三档把握由 Agent 自评，和 Idea 分数分开显示。查看记录不消耗模型调用。

**每个 Agent 可以选不同模型。** 打开网页「设置 → 成员与模型」或在 CLI 输入 `/agent`，只改需要单独分配的角色。比如主研究者继续用 Codex，最后用 Claude Code 给 Idea 评分。小组成员默认跟随本组主研究者，本组主研究者默认跟随项目设置。[查看设置和示例](#6-可以绑定的模型与后端)。

**这个 Idea 值得做吗？** 点「Idea 评分」或输入 `/score`。独立评分员说明猜想成立会改变什么、被推翻仍能学到什么、哪条线索能分清不同解释，以及哪些结果还不足以下判断。分数供讨论参考。

**几个方向同分，先做哪一个？** 多组研究结束后，点「比较各组原案」或输入 `/score compare`。总组评分员匿名阅读答辩前的主张和当时的文献，分别给出优先追问的方向、猜想成立后影响最大的方向，以及什么事实会改变选择。通常只需一次调用，不改动圆桌结论。

**不同输入用不同的推理方式。** 宽方向适合比较不同的重要问题；已有连贯想法时，重点是完善整条论证；审视一个具体问题时，重点是检查它的前提与最强已有回应。系统在检索前判断并简短说明，你可以直接发消息纠正。

**几个困难不一定要互相淘汰。** 系统分别保存研究目标、用户假设、原话来源，以及困难之间是备选、共同要求、依赖条件还是可能的共同原因。检索与阅读既看各个方面，也看它们如何联系。深入后可以选一个独立问题，也可以综合或重构；原分析保留，并记录各项关切为什么保留、修订或暂不研究。文献可以改变假设，但不能悄悄换掉用户希望推进的目标。

`/memory` 可以查看当前研究主线及用户原话。在任一讨论阶段直接说明哪里理解错了、希望怎样调整重点，修改就会随本轮对话保存并进入后续推理；临时口吻要求仍单独处理，不增加确认步骤。


**两次停下来讨论，把判断改在形成主张之前。** 第一处先看研究方向有没有偏窄、有没有漏掉更重要的问题；输入 `/continue` 后，各个问题分别深入分析，再比较重要性和优先级。第二处讨论问题本身：困难是否真实有意义、原因是否讲得通、现有办法为什么仍可能留下它。再次 `/continue` 后，按当前讨论版本整理动机和研究主张。普通消息用于讨论，不会自动越过暂停点。

**先建立领域认识，再围绕问题读细节。** 第一次讨论前，每篇全文只做一次有范围的背景初读，优先看引言、相关工作和结论，理解主要方法已经取得的进展；不逐篇完成全部分析卡与审计才开始讨论。输入 `/continue` 后，再围绕不同问题查找最接近的工作，补读方法、信息来源、适用条件和结果。选读同时关注最强的已有回应与可能出现的新困难，不只寻找支持猜想的论文。

**定向阅读要读懂方法，再说明它改变了什么认识。** 同一次阅读除了保留原文，还会解释论文想解决什么、核心思路为什么可能有效、实际输入是什么、关键反馈或标签从哪里取得、怎样处理以及输出什么。这份理解直接进入问题构思和讨论。CLI 优先显示“这篇论文对当前研究的启发”，再展示作用原因、信息来源和处理过程，并附论文链接。论文所述、论文转述的前作、分析推断和研究猜想分别保留。背景初读仍保持轻量，不固定增加模型调用、实验计划或整轮论文审查。这部分新增解释有独立的上下文篇幅预算，优先兼顾不同论文、保留完整判断及条件；原文和用户目标不因此被裁剪。同轮修改目标并补读时，新的解释按新目标整理，回复成功后再一起保存。

**把困难产生的过程讲出来。** “缺少某种信息，所以做不好”还没有解释研究问题。框架会继续分析：正常使用中为什么会产生这种信息缺口，已有方法获取信息、接受反馈或更新以后，为什么仍可能留下困难，以及它怎样妨碍最初的目标。允许大胆提出合理猜想，重点是推导清楚，不靠评分门槛筛掉想法。

**泛读的论文也持续参与讨论。** 首批从不同检索路线合并选取最多 40 篇候选，每批最多 8 篇阅读摘要，保存问题、方法、作者主张、条件、研究联系和待查细节。缺少摘要的记录明确保留为标题线索，不编造内容。系统综合主要方法、共同条件和不同解释；只有遗漏的重要路线或术语可能改变认识时，才补充最多 2 个查询、16 篇候选，然后更新综合。所有调用共用研究预算，成功任务可以恢复复用。

**广度与深度分别安排。** 泛读记录保存在独立文献库，不占正文选读名额；未被选中正文阅读的论文仍可影响问题构思。`max_papers` 是背景正文选读上限，默认最多 6 篇，可少选，不再固定只使用三分之二。之后按具体问题定向查方法或实验段落，不默认逐篇完成整套精读。讨论始终获得方法概览和逐篇短笔记，并按当前问题提供最多 6 篇原摘要片段；原摘要完整保存在项目中。可直接点名论文补读。`/papers` 和 Web 文献页包含泛读来源，Web 可展开泛读笔记，报告 JSON 保留完整记录。

**具体问题不必重新找题。** 宽方向比较不同重要问题；已有具体问题则围绕直接回应、同一困难的不同术语、相邻领域认识展开，比较不同解释和研究切口，可以只保留一个问题。标题、名称或摘要口号相似只用于找比较对象，不能判定撞车或据此放弃。是否真正重合，要比较具体问题、可用信息、机制条件、解决范围和核心贡献，必要时查对应正文。

**查看问题为什么值得选。** 在 Web 打开问题详情，或在 CLI 输入 `/problems detail`，可以看到关键分歧、最接近的工作已经做到哪一步，以及弄清后会改变什么。标题只作补读线索，摘要主张和正文依据分开展示。

问题讨论也会区分你真正关心的结果和最先能观察到的线索。如果同一条线索可能通向两种不同的结果，详情会说明还需要什么依据才能分清。你可以在继续之前直接纠正这层联系。

**可以直接在讨论中纠正前提。** 当前论证随讨论修订，旧版本保存在项目历史中。已有材料足够时直接分析，对论文细节有疑问时补读相关段落，缺少重要路线时再检索。如果同一轮既点名原作又需要新检索，会保留第一篇指定论文，其他指定论文与新结果一起比较，选出更有助于判断的另一篇。讨论完在 Web 点 **继续**，或在 CLI 输入 `/continue`。

**系统扩展偏了，可以直接纠正。** 说明“我想研究的是……，刚才的……超出了我的意思”。系统应修正对目标的理解，并改写当前问题稿，说明保留和撤回什么；相关论文继续复用。你的目标由你澄清，不需要论文来证明。纠正随讨论版本保存，后续消息与 `/continue` 继承新主线。同一轮若需要补读，阅读和读后讨论也按纠正后的目标组织。

**把几篇论文连成认识，再比较不同解释。** 除了逐篇阅读，系统单独保存主要思路共同依赖什么、已经带来什么进展、条件变化可能产生什么后果。这些认识用于提出问题。深入时再比较同一个困难的不同成因，以及已有方法对每种成因的有效回应，说明不同解释会怎样改变研究重点。来源不支持共同结论时，不强凑“所有方法都存在同一个问题”。

**遇到会改变判断的问题再补读。** 每次补读都先说清要查明哪一个事实。多组模式下如果只使用本地资料，查证员可以在你提供的全文中查找依据。主笔必须回应关键质疑，说明保留或修改了什么。单组也会根据补读结果修订受影响的判断。两种模式在中断后都可复用已成功的任务。

检索优先使用短概念和同义词。arXiv 的长自然语言查询结果很少时，会在同一领域与日期范围内补充一次关键词扩展，再按相关性筛选；明确指定的查询语法和完整标题保持原样。

**讨论留下可继续使用的记录。** 原始对话完整保存；持续研究要求、当前阶段的临时要求和助手的建议分别处理。后续调用使用现行要点、相应原话、相关历史和当前讨论版本，避免较早的纠正被最近几条消息挤掉。切换模型或重启 CLI 后仍可继续。

具体异议、判断为什么改变、什么新信息值得再次讨论，也会单独保存。修订时旧记录保留、当前记录更新；助手判断不会被写成用户决定。`/memory` 可以查看这些理由。内置 skill 按当前任务加载综合、原因比较、重新构思、讨论或表达所需的内容，避免把各阶段的长说明一次全部交给模型。

控制器组织检索、阅读和分步骤分析，内置研究 skill 提供背景综合、问题发现、贡献对照和论证指导。状态保存在 SQLite，结果输出 Markdown 和 JSON。实现细节见[工作流](docs/workflow.zh-CN.md)、[架构](docs/architecture.zh-CN.md)与[开源思路借鉴](docs/sources.zh-CN.md)。

## 4. 安装与启动：CLI / Web

需要 **Python 3.11+ 和 Git**。使用 Codex 或 Claude 后端时，先在同一个系统环境中安装并登录对应 CLI。

下面按系统选择一套步骤，安装一次，以后直接输入 `research-idea`。使用 [pipx](https://pipx.pypa.io/latest/how-to/install-pipx.html) 为命令管理独立环境，无需每次激活虚拟环境或进入仓库目录。

### macOS（终端）

先安装 Homebrew，然后执行：

```bash
brew install pipx poppler
git clone https://github.com/ghh1125/Research-idea.git
cd Research-idea
pipx install --editable .
pipx ensurepath
```

### Linux（Ubuntu / Debian）

先确认 `python3 --version` 为 3.11 或更高；Ubuntu 24.04+、Debian 12+ 可使用以下步骤：

```bash
sudo apt update
sudo apt install git python3-venv pipx poppler-utils
git clone https://github.com/ghh1125/Research-idea.git
cd Research-idea
pipx install --editable .
pipx ensurepath
```

Fedora 可用 `sudo dnf install git pipx poppler-utils` 安装工具，再执行同样的克隆和 pipx 命令。Windows 的 **WSL2** 也按对应 Linux 发行版安装；研究项目与所选模型 CLI 都放在 WSL 环境中使用。

### Windows（PowerShell）

先安装 Python 3.11+（含 `py` 启动器）和 Git，然后在 PowerShell 中执行：

```powershell
py -3 -m pip install --user pipx
git clone https://github.com/ghh1125/Research-idea.git
cd Research-idea
py -3 -m pipx install --editable .
py -3 -m pipx ensurepath
```

读取 PDF 需要 Poppler 的 `pdftotext`。Windows 可通过 [WinGet 中的 Poppler 包](https://github.com/microsoft/winget-pkgs/tree/master/manifests/o/oschwartz10612/Poppler)安装：

```powershell
winget install --id oschwartz10612.Poppler --exact --source winget
```

macOS、Linux 步骤已包含 PDF 工具。Windows 使用时请确保模型 CLI 和 `pdftotext` 均可从同一终端调用。

### 安装后检查

三种系统都在安装后**关闭并重新打开终端**，让命令路径生效，再运行：

```bash
research-idea --version
research-idea doctor
```

`doctor` 会检查模型 CLI 与 `pdftotext` 是否可找到。如果仍提示找不到 `research-idea`，macOS/Linux 再运行 `pipx ensurepath`，Windows 再运行 `py -3 -m pipx ensurepath`，然后重新打开终端。

安装使用本地仓库的可编辑模式，请保留仓库目录。已有可用的虚拟环境或本地启动命令可以继续使用，无需重复安装。开发用的虚拟环境安装方式见 [进阶使用](docs/advanced-usage.zh-CN.md#虚拟环境安装)。

### 启动时自动更新

按上面的方式安装后，在任意目录输入 `research-idea` 或 `research-idea web`，程序都会先核对 [GitHub main](https://github.com/ghh1125/Research-idea/tree/main) 的最新提交。即使版本都叫 `2.0.0`，也能收到新的修复。官方仓库的 `main` 分支干净、能直接向前更新时，程序会自动同步，带着原参数启动新版。

Git 查询超时时，程序会通过 [GitHub 官方分支查询接口](https://docs.github.com/en/rest/git/refs#get-a-reference) 再查一次，无需配置 API 密钥。代码仍由 Git 从官方仓库下载，提交号一致才会更新。

临时跳过检查用 `research-idea --no-update` 或 `research-idea web --no-update`。长期关闭可设环境变量 `RESEARCH_IDEA_AUTO_UPDATE=0`。脚本任务、帮助、版本查询、个人分支仓库和单独安装的 wheel 不检查。断网、有本地改动、分支分叉或新版需要更换安装依赖时，程序会保留本地版本继续启动。

### 从旧版升级

旧版第一次获取自动更新功能，或新版需要重新安装依赖时，请先关闭正在运行的服务，再**进入原仓库目录**执行以下命令。

macOS / Linux：

```bash
git pull --ff-only
pipx reinstall research-idea
research-idea --version
```

Windows（PowerShell）：

```powershell
git pull --ff-only
py -3 -m pipx reinstall research-idea
research-idea --version
```

版本应显示 `2.0.0`。如果使用虚拟环境安装，激活环境后，将 pipx 那一行替换为 `python -m pip install -e .`。重新输入 `research-idea` 启动，用 `/open 项目目录` 继续原来的讨论；对话、研究要点和进度保存在项目里。

### 启动 CLI：终端中进行真实研究

以后在终端输入：

```bash
research-idea
```

这会直接打开对话窗口，并在当前目录的 `research-projects/` 下新建一个项目。窗口内用 `/model` 选模型、`/reasoning` 调整思考强度、`/intro` 看介绍；输入研究方向讨论，准备好后输入 **`/run`** 开始调研。系统先暂停讨论方向，再暂停讨论深入分析后的问题；每次输入 **`/continue`** 才推进，最后整理动机和研究主张。

需要打开指定项目或在启动时指定模型，可以使用：

```bash
research-idea chat --project ./research-projects/my-idea --backend codex --model gpt-6.1-sol --reasoning-effort high
```

再次运行相同的 `--project` 命令会打开原项目，保留对话、设置和进度；也可以在窗口内用 `/open 项目目录` 恢复已有研究。

希望逐项选择主题、模型、论文和预算时，运行 `research-idea launch`。

### 启动 Web：在本地浏览器中研究

在左侧新建、搜索、切换或置顶研究，删除的研究可以从回收站恢复。对话上方显示当前进度。先发消息讨论目标，想清楚后点击 **开始文献调研**。调研会暂停两次，每次都可以反复讨论，点 **继续** 才推进。

macOS / Linux：

```bash
research-idea web
```

Windows（PowerShell）：

```powershell
research-idea web
```

浏览器会自动打开 **http://127.0.0.1:8769/**。保持终端打开，按 **Ctrl+C** 关闭服务。`research-idea web --no-browser` 只启动服务，`--port 8770` 更换端口；`--codex-bin` 与 `--codex-profile` 指定本机 Codex。

使用 `research-idea web --projects ./research-projects --output ./results` 指定研究和新报告的目录。网页自动发现其中的 CLI 项目，共用 SQLite 记录与检查点。首个网页项目默认使用 Codex 和 `gpt-6-astra`。新建研究会沿用当前项目的模型分工。打开「设置 → 成员与模型」即可按角色选择厂商和模型。关闭网页后任务继续运行，点击“停止运行”会保留已完成的步骤。服务仅监听本机地址，写入校验同源地址与会话令牌。更多说明见 [Web 使用说明](docs/web-workbench.zh-CN.md)。

**网页打开就是研讨室。** 在房间右上角切换模式，点研究员或圆桌看讨论。研讨日志里可以看决定、查文献。运行中出现「发给」时，可选「主研分派」、指定一组或发给所有组。日志会显示后续哪些成员实际收到。讨论暂停时，直接发消息就能修改这一步，点「继续」才推进。

### CLI：一条命令直接开始研究

```bash
research-idea start "如何设计帮助 LLM agent 持续学习的交互环境" \
  --project ./research-projects/agent-environment \
  --backend codex --model gpt-6.1-sol --reasoning-effort high \
  --literature-preset ai-recent \
  --max-papers 6 --max-candidates 1 \
  --max-calls 200 --max-seconds 18000 --timeout-s 1200
```

想先体验研讨室，可以在同一目录依次执行下面两条命令。在左上角打开演示项目，点击成员查看讨论。演示使用合成材料，无需账号，不调用模型。点「新建研究」可开始自己的课题。

```bash
research-idea demo --team-mode groups --project ./research-projects/demo-groups
research-idea web
```

想体验单组，运行 `research-idea demo --project ./research-projects/demo`。

## 5. CLI 操作与参数设置

### 在窗口中讨论与研究

直接输入文字会与模型讨论，第一条消息默认成为研究主题。**`/run` 开始调研，提出不同的问题方向后自动暂停。** 可以追问、纠正或增加方向；第一次 `/continue` 后，系统逐个深入并比较，再停下来讨论问题。第二次 `/continue` 按当前版本形成研究主张。底部始终说明当前在讨论什么、下一步会做什么。

运行时隐藏输入框，显示步骤输出和旋转指示；Ctrl+C 停止并保存进度，暂停或完成后恢复输入。每一步先显示主要发现；较长的分析保留开头背景与末尾选择，完整内容可用 `/details` 展开。讨论不会因为你问了一句“为什么”就自动推进。

| 过程标签 | 展示内容 |
| --- | --- |
| `[search]` / `[paper]` / `[read]` | 在找什么、选择了哪篇论文、正在阅读什么 |
| `[skill]` / `[analysis]` | 当前采用的分析方法与主要发现 |
| `[thinking]` | 等待模型回复；底部旋转指示与本步用时持续刷新 |
| `[direction]` | 调研后的方向讨论；等待 `/continue` 深入比较问题 |
| `[problem]` | 深入分析后的问题讨论；等待 `/continue` 整理研究主张 |
| `[concept]` | 正在整理背景、现有方法、问题、动机与研究主张 |
| `[history]` | 带消息编号的原始对话 |
| `[update]` | 本轮实际保存的修改、保留内容与当前重点；不是模型口头承诺 |
| `[evidence]` / `[idea]` | 论文依据与最终研究主张 |

主窗口中的论文引用直接显示**标题和文章链接**，不需要查后台证据编号；`/evidence` 可展开原文、页码与位置。当前显示的是步骤进展与分析结果，不是逐 token 的模型思考流。

### 全部窗口命令

**窗口里的 `/命令` 与系统终端里的 `research-idea 子命令` 是两种入口。** 下表中的命令都在研究对话窗口中输入。直接输入普通文字会和模型讨论；查帮助不调用模型，也不改变配置。

不知道参数怎么填时，可以直接查：

```text
/help                  按用途查看全部命令
/help date             查看日期设置的参数和示例
/help budget           查看预算设置项与单位
/date --help           同样查看说明，不执行日期设置
/help all              展开每个命令的完整说明
```

每个命令都支持 `/help 命令名`、`/命令 --help` 和 `/命令 -h`。Tab 补全菜单也显示用途。下表中的方括号表示可选参数，竖线表示选一项，实际输入时不用写这些符号。

| 命令 | 用来做什么 | 示例 |
| --- | --- | --- |
| `/intro` | 看从输入方向到交付研究主张的操作步骤。 | `/intro` |
| `/help [命令\|all]` | 查看全部命令，或某个命令的参数与示例。 | `/help`<br>`/help date`<br>`/help /budget`<br>`/help all`<br>`/model --help` |
| `/topic [研究方向]` | 查看主题，或在研究开始前设置主题。 | `/topic`<br>`/topic 多智能体如何持续改进协作` |
| `/input 路径` | 把文本文件作为一条讨论消息发送给模型。 | `/input ./brief.txt` |
| `/constraints [文字]` | 查看或保存设备、时间、数据等资源条件。 | `/constraints`<br>`/constraints 单张24GB GPU，两周，可小规模微调` |
| `/agents [single\|groups\|on\|off]` | 查看或切换课题组。新项目默认单组。用 `off` 关闭协作，用 `on` 恢复已保存的模式。 | `/agents`<br>`/agents single`<br>`/agents groups`<br>`/agents off` |
| `/agent [角色 [连接方式 模型 [强度]]]` | 逐步选择或直接指定各角色的模型。用 `inherit` 恢复跟随主研究者。 | `/agent`<br>`/agent score claude sonnet`<br>`/agent score inherit` |
| `/why [角色]` | 查看当前取舍、两份构思（`brainstorm`）、某组答辩（`g1` 至 `g5`）、共同构思与取舍（`joint`）、原始评审（`prior`、`evidence`、`value`、`alternative`）或评分理由。 | `/why`<br>`/why brainstorm`<br>`/why g1`<br>`/why joint`<br>`/why score` |
| `/score [run\|compare]` | 只读评分免费。`run` 补评最终主张，或应用更新的评分标准、模型。`compare` 匿名对照至少两组原案。两种评阅各自缓存。 | `/score`<br>`/score run`<br>`/score compare` |
| `/run [研究方向]` | 开始调研，或从已保存的进度继续。 | `/run`<br>`/run 多智能体如何持续改进协作` |
| `/continue` | 结束当前讨论，进入底部提示的下一步。 | `/continue` |
| `/stop` | 停止当前任务，保留已完成的进度。 | `/stop` |
| `/problems [detail]` | 重看当前方向或问题讨论。 | `/problems`<br>`/problems detail` |
| `/model [模型ID\|inherit]` | 选择主模型。`inherit` 沿用 CLI 配置。更换厂商用 `/agent main`。 | `/model`<br>`/model gpt-6.1-sol`<br>`/model inherit` |
| `/reasoning [强度\|inherit]` | 选择 Codex 或 DeepSeek 主模型的思考强度。 | `/reasoning`<br>`/reasoning high`<br>`/reasoning inherit` |
| `/models [连接方式]` | 查看当前或指定连接的模型和可选思考强度。 | `/models`<br>`/models deepseek` |
| `/account` | 查看后端、模型、配置档和登录方式。 | `/account` |
| `/papers [路径…]` | 列出已有论文，或导入论文文件与目录。 | `/papers`<br>`/papers ./papers`<br>`/papers "./my papers/paper.pdf" ./notes.md` |
| `/scope [ai-recent\|local\|起始日期 截止日期]` | 查看文献范围，或选择联网检索与本地资料。 | `/scope`<br>`/scope ai-recent`<br>`/scope local`<br>`/scope 2025-01-01 2026-10-23` |
| `/date [操作 参数…]` | 调整 arXiv 时间窗口和会议届次。 | `/date`<br>`/date rolling 12 6`<br>`/date fixed 2025-01-01 2026-10-23`<br>`/date conference latest`<br>`/date conference window` |
| `/venues [预设或会议列表]` | 查看已选会议，或替换会议名单。 | `/venues`<br>`/venues ACL EMNLP COLM ICLR`<br>`/venues ai-recommended`<br>`/venues core-astar-ai-2026` |
| `/status` | 查看当前进度、累计用量和下一步。 | `/status` |
| `/report` | 查看当前保存的研究主张。 | `/report` |
| `/evidence [序号或证据ID]` | 查看论文依据，并展开对应原文。 | `/evidence`<br>`/evidence 1` |
| `/details [on\|off]` | 展开上一步分析，或调整后续过程输出。 | `/details`<br>`/details on`<br>`/details off` |
| `/memory` | 查看持续保留的研究要点和讨论理由。 | `/memory` |
| `/history [关键词]` | 查看原始对话，或查找较早的讨论。 | `/history`<br>`/history 研究范围` |
| `/config` | 查看当前项目的模型、范围、预算等配置。 | `/config` |
| `/budget [设置项 数值]` | 查看或修改调用、时间和选文上限。 | `/budget`<br>`/budget max_calls 200`<br>`/budget max_seconds 18000`<br>`/budget max_papers 6` |
| `/output [目录\|default]` | 查看或更改结果保存的父目录。 | `/output`<br>`/output ~/research-results`<br>`/output "D:\Research Results"`<br>`/output default` |
| `/new [研究方向]` | 新建空白研究，沿用设置并从零计数。 | `/new`<br>`/new 多智能体如何持续改进协作` |
| `/open 项目目录` | 打开项目，恢复对话、设置和讨论位置。 | `/open ./research-projects/my-idea` |
| `/exit`（别名 `/quit`） | 退出窗口，保留项目记录。 | `/exit`<br>`/quit` |

Enter 发送；先按 Esc 再按 Enter 换行；Tab 补全命令；↑↓ 浏览输入历史。多行粘贴作为一条输入处理。

完整对话保存在项目 SQLite 中，每条消息都有稳定编号。`/history` 展示最近的原始对话，`/history 关键词` 可以查找整个项目的较早内容。每次讨论维护现行用户要点和原话出处；改变决定时替换旧项，旧项仍可追溯。

要求分成三种期限。**本轮答复要求**，例如“最多250字”“用三句话”“这轮不查文献”，在本轮成功答复后结束。**当前讨论要求**，例如“等我输入 `/continue` 再定稿”，在推进讨论后结束。**持续研究要求**，例如资源限制、“整个研究不要实验计划”“以后每次都用通俗语言”，继续保留。局部字数、格式要求不会默认变成长久偏好；“最终报告最多250字”仍会约束报告。`/memory` 显示现行要点，并说明哪些要求仅用于上一轮答复。重新打开旧项目时，也会根据原话纠正此前误记为长期偏好的局部表达要求。

助手的猜想不会自动变成用户决定。后续调用会带入现行要点、来源原话、当前问题版本，以及与当前内容相关的较早对话；过期要求可追溯，但不会重新变成现行要求。完整历史仍保存在本地，不一次全部塞进模型上下文。

讨论中可以直接指出需要核对的论文细节，例如“请看 Algorithm 1 后面的更新规则”。补读优先使用本轮问题和指定位置，不沿用旧的阅读问题。选文同时参考当前问题的依据，寻找最可能已回应这个困难的工作，而不只看主题相似。后续分析会合并完全重复的材料引用；原文依据、条件、用户原话和当前要求仍保留，项目记录和报告不做压缩改写。

`/open 项目目录` 会恢复暂停位置和下一步提示。关闭窗口、重启 CLI 或更换模型不会丢掉这些记录。等待输入的时间不计入研究预算，讨论调用与补充阅读仍计入累计预算。

命令行 `start/run/resume` 对新项目保持自动完成模式；在交互窗口暂停过的项目会保留讨论状态，需要回到窗口输入 `/continue`。

### 怎样通过多轮对话打磨同一个问题

**不必接受第一版结果。可以围绕同一个问题反复追问、补充资料、纠正判断，等讨论满意后再推进。** 每次直接输入意见即可，不需要为每轮讨论重新 `/run` 或新建项目。

1. **开始调研。** 输入方向，再用 `/run` 开始。系统先给出几个问题方向并暂停；深入比较之后还会再次暂停讨论。
2. **指出具体想改的地方。** 可以要求解释背景与问题的联系、比较更重要的问题、说明最接近工作的区别，或把绕口的论证讲清楚。等回复后继续追问，同一阶段可以讨论多轮。
3. **查看当前版本。** `/problems` 看正在讨论的内容，`/problems detail` 看完整论证。需要核对哪些意见被保留，用 `/memory`；查以前的原话，用 `/history 关键词`。如果模型理解错了，直接说明“保留什么、改掉什么”。
4. **需要资料时在讨论中提出。** 比如请它核对某篇最接近工作的具体做法，或补查支持某个判断的论文。系统按具体疑问和剩余预算安排定向检索、补读，再带回讨论。
5. **满意后再 `/continue`。** 方向讨论后的 `/continue` 进入深入比较；问题讨论后的 `/continue` 整理最终主张。普通消息，包括“继续讨论”，都不会自动越过暂停点。

例如，在问题讨论暂停后，可以逐条发送以下内容，每条发出后等模型回复，再决定下一句怎样追问：

```text
这个问题为什么会妨碍最初的研究目标？请用直白的话讲清楚。
你刚才说已有方法还解决不了，具体是哪一类方法，为什么仍会遇到这个困难？
先保留背景，但不要把问题局限在某一个数据集。请比较另外两个重要问题。
按我们刚才的讨论更新当前版本，并说明改了哪里、为什么。
```

这些是可直接发送的普通消息。随后用 `/problems detail` 查看修订稿，满意后单独输入 `/continue`。**提问不等于接受模型的建议**；它可以解释，也可以根据讨论修订问题与优先级，后续使用当前版本继续。

**讨论也会主动帮你想清楚。** 需要你的判断时，系统会围绕一个真正影响问题理解的关键点追问；你可以直接说“后者”“我不知道”或纠正它。上一轮的问题会随项目保存，帮助下一轮接续，但不会被当作你的偏好。要求总结、检索或直接分析时就直接完成，不强制每轮提问，未回答也可以 `/continue`。如果相关论文促使范围缩小，系统需要解释原工作覆盖了什么，以及留下的问题为什么仍值得研究，不靠叠加特殊条件制造新颖性。

**最终主张出来后，还能继续改。** 直接发送新的意见，系统会重新进入问题讨论。此时先用 `/problems` 看讨论稿；等满意后输入 `/continue` 更新最终主张，再用 `/report` 查看。无需从头重跑全部文献。

**每轮改动直接看得见。** 答复后会出现 `[update] 本轮修改`，根据成功保存前后的版本显示问题、背景、优先选择或研究要点的变化，以及仍保留的内容。没有实际修改时会明确显示“未修改”，不会仅凭回复里说“改好了”就算完成。窗口先给简短提示，`/memory` 可查看最近一轮完整改动，`/problems detail` 看当前稿；失败的调用不会发布半次修改。

**模糊追问会结合当前讨论找历史。** 像“之前那个解释不对”，系统会参考当前问题和最近助手回复，查找相关的用户原话；你明确写出的关键词仍优先匹配。补入的早期消息仍最多 6 条，旧要求的替换、撤回状态保持不变，助手回复只作为查找线索。修改提示和历史查找都由程序完成，不额外调用模型。

**下次接着聊，要打开同一个项目。** 用 `/status` 查看项目路径，之后通过 `/open 项目目录` 或 `research-idea chat --project 项目目录` 恢复。原始对话、现行要点和讨论版本会保留；只有另起一个课题时才用 `/new`。每轮讨论会消耗模型调用，需要补读时还会增加调用；等待你回复的时间不计入运行预算。

### 文献范围与日期

| 设置 | 命令 |
| --- | --- |
| 近期会议 + CS arXiv | `/scope ai-recent` |
| 只使用本地资料 | `/scope local` |
| 查看 / 调整 arXiv 日期与会议届次 | `/date` |
| arXiv 动态窗口：背景与方法 12 个月、动机对照 6 个月 | `/date rolling 12 6` |
| 会议采用最新公开的一届（默认） | `/date conference latest` |
| 会议也限定在日期窗口内 | `/date conference window` |
| 所有来源采用固定发表日期范围 | `/date fixed 2025-01-01 2026-10-23` |
| 查看 / 选择会议 | `/venues` / `/venues ACL EMNLP COLM ICLR` |

**会议与 arXiv 分开处理时间。** arXiv 默认按运行当天更新窗口：背景与已有方法看近 12 个月，动机与贡献对照关注近 6 个月，并限定 CS 范围。会议默认查看每个会议最新已经公开或收录论文的一届；本届尚未公开就取上一届，不会因为会议周期超过半年而被排除。不同会议可以采用不同年份，仍按研究相关性筛选，不为填满会议名单而精读无关论文。

**围绕同一问题，优先参考较新届次。** 例如，2026 届优先于 2025 届；较早论文用于补足关键方法、研究脉络和必要对照。排序采用已核实的会议年份，不会把会议论文较早上传 arXiv 的时间误当成会议年份。CLI 会同时显示论文标题、会议届次和链接。

**视觉和多媒体会议怎么搜？** CVPR、ICCV 查 [CVF 主会索引](https://openaccess.thecvf.com/menu)。ACM MM 优先使用出版社在 [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/) 登记的论文集，必要时回到主办方的常规论文名单或[主赛道日程](https://2026.acmmm.org/site/technical-programme.html)。同一论文集下的 DOI 能确认收录，具体赛道需要另查。索引受限或只拿到部分结果时，检索记录里会注明。
**正文下载失败时，自动找公开版本。** 系统先使用会议提供的真实 PDF 链接；仍无法下载时，按完整论文标题搜索 arXiv，核对标题和已知作者后读取匹配的预印本。报告保留会议信息，同时标明实际阅读的版本和来源。

`/date fixed` 会让会议和 arXiv 都使用指定日期范围。也可随后运行 `/date conference latest`，让会议按截止日期查找最新公开一届。`/scope ai-recent` 恢复默认的“最新会议届次 + arXiv 动态窗口”。已读资料及显式导入的经典论文仍可使用。

`ai-recent` / `ai-recommended` 的会议范围包含 **NeurIPS、ICML、ICLR、ACL、EMNLP、NAACL、COLM、AAAI、IJCAI、AAMAS、KDD、ICDM、ICDE、SIGMOD、VLDB、ACM MM、CVPR、ICCV、SIGIR、WWW**。先按主题、相关性与时间筛选，再决定精读哪些论文；会议名单不代表每篇都要阅读。已有项目可用 `/scope ai-recent` 更新范围，完整分级与来源见 `research-idea venues`。

### 预计耗时与模型调用

按**摘要泛读约 30–40 篇、背景正文选读最多 6 篇、按需深入并形成一份研究主张**估算，首次研究可按以下范围预留，不含你阅读和输入的时间：

| 项目 | 预估 |
| --- | --- |
| 到第一次方向讨论 | 单组约 14–22 次，多组约 19–27 次，通常 20–80 分钟 |
| 单课题组全程 | 约 34–62 次调用，50–160 分钟 |
| 多课题组全程，2–5 个方向 | 预留约 55–125 次调用、90–360 分钟 |

以上预估包含文献检索和部分阅读。只算核心构思和评议，两个方向时单组用 12 次，多组用 36 次。5 组用 66 次，其中圆桌占 10 次。圆桌发现值得共同推敲的新问题时，额外用 3 次。选择主研分派，每批意见额外用 1 次。阅读、用户讨论、修正和重试另计。[查看计算方式](docs/teams.zh-CN.md)。

普通讨论通常每轮增加 1 次模型调用；需要查文献时，还会有检索规划、阅读和更新分析的调用。每个问题或讨论中的具体补查按需选择少量论文，通常最多 2 篇，所有调用共用总预算。已有成功检查点会复用，恢复时只继续剩余工作。

正文按需要选段阅读；构思时使用泛读概览、论文短笔记及已读正文依据。检索请求日志与章节目录在构思上下文中改为覆盖摘要，完整目录、位置和记录保留在项目中，供定向阅读使用。原文引文、适用条件及引用位置完整保留。CLI 阅读摘要不再重复输出同一解释；`/details` 查看完整分析，`/evidence` 查看完整证据。`[context]` 显示输入字符数，不是 token 数或账户上下文上限。

单组默认 **200 次模型调用、300 分钟**。多组默认**总调用次数和累计运行时间不限**。讨论、输出修复和重试都计入项目用量。切换模式会切换上限，已用额度不清零。单次请求仍有超时，失败重试有上限，可以手动停止，模型服务按实际使用计费。旧项目保留已有设置。用完预算后可以提高上限，再用 `/run` 恢复。

### 预算与恢复

| 设置 | 命令 | 新建对话项目的默认值 |
| --- | --- | --- |
| 每个查询召回的论文元数据数 | `/budget search_results_per_query 20` | 20 |
| 背景正文选读上限 | `/budget max_papers 6` | 最多 6 篇，可少选；摘要泛读独立，后续定向补读共用总预算 |
| 优先问题数量 | `/budget max_candidates 1` | 1；先比较不同问题，再决定重点 |
| 当前模式的调用上限 | `/budget max_calls 200` | 单组 200，多组不限 |
| 当前模式的累计运行秒数上限 | `/budget max_seconds 18000` | 单组 300 分钟，多组不限 |
| 多组取消两项总上限 | `/budget max_calls 0` 和 `/budget max_seconds 0` | 仅这两项多组上限允许填 0 |
| 单次模型调用超时（秒） | `/budget timeout_s 1200` | 20 分钟 |
| 多组同时运行的任务上限 | `/budget group_parallelism 3` | 1–5，默认 3，设为 1 时依次运行 |

网页打开**设置 → 预算与存储 → 同时运行的任务数**即可调整。研讨室会同时点亮正在工作的成员。每组照常独立评议，圆桌收齐所有问题后，各组再同时答辩。如果模型服务频繁限流，可以先停止，调低这个数，再在原项目里继续。已完成的任务可复用，停止时尚未完成的调用可能需要重跑。

底部的 **“调用 3/200”表示本项目累计使用了 3 次模型调用，上限为 200 次**，不是论文数量。讨论、研究、结构化输出修复和失败重试共享预算；达到预算后可以提高上限并继续。

清空输入、退出或重新打开项目都会保留累计用量。**`/new` 才开始计数为零的新研究**，并沿用当前模型、日期与预算设置。原项目保留，可用 `/open` 返回。

### 错误提示与重试

模型服务出错时，窗口会显示具体类别：`[network]` 网络连接、`[timeout]` 超时、`[api]` 接口请求、`[model]` 模型不可用或无权限、`[auth]` 登录认证、`[quota]` 余额或额度不足、`[rate_limit]` 限流，以及服务端异常。余额不足和限流会根据服务商返回的信息区分。

**首次失败后，每隔 30 秒重试一次，最多重试 10 次（共最多 11 次尝试）。** `[retry]` 显示原因、等待时间和次数；成功后显示 `[recovered]`，继续当前步骤。重试始终沿用所选模型、思考强度和本次任务材料。

仍失败时，`[error]` 提示原因并结束当前任务，对话窗口恢复输入。已完成的分析和进度会保留，处理问题后可用 `/run` 继续研究；普通对话可以重新发送消息。等待期间可按 Ctrl+C 停止。每次尝试计入调用预算，等待时间计入累计时间；预算不足时会提前停止，不会额外超支调用。

### 结果保存位置

从源码安装时，结果默认自动保存在 **Research-idea 代码目录下的 `idea-时间戳/`**，例如 `idea-20261024-193304-123456/`。从其他目录输入 `research-idea` 启动也使用这个位置。

```text
/output                       查看当前保存位置
/output ~/research-results    修改保存父目录
/output default               恢复默认位置
```

Windows 也可以直接输入 `/output D:\ResearchResults`；带空格的路径可加引号。**只能修改父目录，文件夹名由程序自动生成。** 同一项目继续运行、恢复或导出时沿用原文件夹名；`/new` 会生成新的时间戳文件夹，并沿用当前保存位置。修改位置会把已有结果重新导出到新位置，原文件保留；`/report` 会读取新位置。

文件夹包含 `report.md`（研究问题与动机）、`report.json`（结构化结果与讨论记录）和 `papers/`（论文分析卡）。配置、原始材料、完整对话和 SQLite 检查点仍保存在研究项目目录。旧版报告仍可查看。非源码安装没有代码仓库时，默认使用启动目录；可以用 `/output` 指定固定位置。

### 系统终端的全部子命令

下面这些在 macOS 终端、Linux shell 或 Windows PowerShell 中运行，不要把整条命令发进研究对话窗口。`TOPIC` 替换成研究方向，示例目录替换成自己的项目路径。

每个子命令都有用途、参数说明和示例：`research-idea --help` 看总览，`research-idea search --help` 看检索详情，`research-idea skills use --help` 看 skill 选择详情。`-h` 与 `--help` 相同，`--version` 查看安装版本。

| 子命令 | 作用 | 示例 |
| --- | --- | --- |
| `chat` | 打开持续对话窗口；省略子命令直接运行 research-idea 也可。 | `research-idea chat --project ./research-projects/my-idea` |
| `launch` | 逐项询问设置，完成后开始研究；加 --setup-only 只保存。 | `research-idea launch` |
| `init` | 只初始化项目和主题，不调用模型。 | `research-idea init "TOPIC" --project ./research-projects/my-idea` |
| `start` | 配置主题和材料后直接运行；需要暂停讨论时使用 chat。 | `research-idea start "TOPIC" --project ./research-projects/my-idea` |
| `web` | 启动本地研究工作台，与 CLI 共用对话、论文和检查点。 | `research-idea web`<br>`research-idea web --projects ./research-projects --port 8770` |
| `run` | 按项目设置开始或继续研究；--replan 用当前材料重新探索方向。 | `research-idea run --project ./research-projects/my-idea` |
| `resume` | 恢复已有项目并复用成功步骤；交互暂停仍需回窗口 /continue。 | `research-idea resume --project ./research-projects/my-idea` |
| `add` | 导入论文文件，不立即调用模型精读。 | `research-idea add --project ./research-projects/my-idea paper.pdf notes.md` |
| `search` | 手动检索并保存论文记录；--full-text 同时尝试下载正文。 | `research-idea search "multi-agent collaboration" --project ./research-projects/my-idea --limit 10 --full-text` |
| `venues` | 查看支持的会议、分类、预设与来源。 | `research-idea venues` |
| `status` | 查看项目阶段、任务状态和预算用量。 | `research-idea status --project ./research-projects/my-idea` |
| `inspect` | 查看论文、证据或旧版候选记录；--events 看事件，--paper-card 看指定论文分析卡。 | `research-idea inspect --project ./research-projects/my-idea --events` |
| `export` | 重新导出已保存报告，不重新调用模型研究。 | `research-idea export --project ./research-projects/my-idea --output ./results` |
| `doctor` | 检查模型 CLI、PDF 工具和可选项目配置，不发模型请求。 | `research-idea doctor` |
| `skills` | 本地分析 skill 的管理入口，用以下四个子命令操作。 | `research-idea skills --help` |
| `skills list` | 列出已发现的本地 skill；--root 增加查找目录。 | `research-idea skills list` |
| `skills show` | 查看一个 skill 的指导文本。 | `research-idea skills show /path/to/SKILL.md` |
| `skills use` | 替换项目选中的本地 skill，可一次选多个；不执行其中脚本。 | `research-idea skills use --project ./research-projects/my-idea /path/to/SKILL.md` |
| `skills clear` | 清除额外选中的 skill，保留内置 skill 启用设置。 | `research-idea skills clear --project ./research-projects/my-idea` |
| `demo` | 运行合成材料的离线演示，不调用真实模型。 | `research-idea demo --project ./research-projects/demo` |

### 命令行参数与项目配置

| 参数 | 用途 |
| --- | --- |
| `--no-update` | 本次启动交互窗口、`chat`、`launch` 或 `web` 时跳过更新 |
| `--project PATH` | 指定项目目录，保存配置、材料、对话和检查点 |
| `--output PATH` | 指定结果父目录；文件夹固定命名为 `idea-时间戳` |
| `--backend codex --model MODEL_ID` | 选择后端和模型 |
| `--reasoning-effort high` | 设置 Codex 或 DeepSeek 的思考强度。`inherit` 沿用后端默认值。 |
| `--agent-model ROLE=BACKEND:MODEL[@EFFORT]` | 可重复传入，每次设置一个角色。用 `--agent-model score=inherit` 恢复跟随。 |
| 主题位置参数 / `--topic-file ./brief.txt` | 直接输入主题或使用 UTF-8 文件，二选一 |
| `--papers ./papers paper.pdf` | 导入 PDF、TXT、Markdown、论文 JSON 或目录 |
| `--constraints "资源条件"` | 记录设备、时间和数据等条件 |
| `--team-mode single` / `--team-mode groups` | 选择单课题组或多课题组联合答辩。用 `--max-calls` 和 `--max-seconds` 限制当前模式。 |
| `--group-parallelism 3` | 限制多组模式同时运行的独立模型任务数。主研究者仍根据课题本身决定分几组。 |
| `--multi-agent` / `--no-multi-agent` | 开关独立构思、评审和自动评分。新项目默认开启。 |
| `--literature-preset ai-recent` | 使用近期会议与 CS arXiv |
| `--date-mode rolling --strategy-months 12 --novelty-months 6` | 设置 arXiv 动态窗口；会议时间策略单独选择 |
| `--conference-policy latest` / `--conference-policy window` | 会议按最新公开一届，或按日期窗口筛选 |
| `--since YYYY-MM-DD --until YYYY-MM-DD` | 设置固定日期范围，会议默认也按此窗口；可显式传入 `--conference-policy latest` |
| `--venues ACL COLM` / `--arxiv-categories cs.CL cs.AI` | 指定会议或 arXiv 分类 |
| `--max-papers` / `--max-candidates` | 设置背景正文选读上限与优先问题数量 |
| `--max-calls` / `--max-seconds` / `--timeout-s` | 设置调用与时间上限 |
| `--skill /path/to/SKILL.md` | 附加本地 skill，可重复传入；内置 skill 按任务阶段加载 |
| `--no-search` | 使用已有资料，跳过联网检索 |
| `--setup-only` | 仅保存配置并导入资料，暂不调用模型 |

其他检索、导入与管理参数：

| 参数 | 用途与适用命令 |
| --- | --- |
| `--source` / `--search-source` | 选择 arxiv、openalex 或 hybrid；--search-source 是研究运行命令中的别名。 |
| `--search-results-per-query 20` | 每个查询最多召回的论文记录数，不是精读数量。 |
| `--cs-only` / `--no-cs-only` | 启用或取消 CS 领域限制；会议筛选另外保留。 |
| `--fetch-full-text` / `--no-fetch-full-text` | 保存自动获取正文的开关，默认启用。 |
| `--codex-bin PATH` / `--codex-profile NAME` | 指定 Codex 可执行文件，或使用已有配置档。 |
| `--skill-root PATH` / `--no-builtin-skills` | 增加本地 skill 查找目录，或停用内置 skill；--skill-root 可重复。 |
| `--replan` | run/resume：根据当前材料重新探索方向，保留对话。 |
| `--kind full_text` / `--kind abstract` / `--kind notes` | add：声明导入的是论文正文、摘要还是笔记。 |
| `--limit 10` / `--full-text` | search：限制本次返回数，并选择是否尝试下载正文。 |
| `--events` / `--paper-card` | inspect：查看运行事件或给定论文 ID 的分析卡；两者不能同时使用。 |
| `--root PATH` | skills list/show/use：额外的 skill 查找目录，可重复。 |

上表汇总不同命令的参数；完整支持范围用 `research-idea start --help` 或 `research-idea chat --help` 查看。设置保存在项目的 `research.toml` 中，`resume` 会沿用它们。例如：

```toml
backend = "codex"
model = "gpt-6.1-sol"
reasoning_effort = "high"
conference_policy = "latest"
max_papers = 6
max_candidates = 1
max_calls = 200
max_seconds = 18000
timeout_s = 1200
```

```bash
research-idea resume --project ./research-projects/my-idea
research-idea status --project ./research-projects/my-idea
```

结果位置可随时用 `/output` 查看。成功任务可以缓存；只修改保存位置不会重新调用模型，材料或相关研究设置变化时才重新计算。文献导入格式、skill 选择、引文处理和恢复细节见 [进阶使用](docs/advanced-usage.zh-CN.md)。

## 6. 可以绑定的模型与后端

**按需设置不同模型。** 总组主研究者（`main`）负责和你讨论、共同调研、综合取舍和最终写作。总组成员默认跟随项目模型，小组可以单独设置主研究者和任意组员的模型。

| 角色 | 负责回答什么 |
| --- | --- |
| 独立构思 `brainstorm` | 开题前独立提出想法，圆桌后跨组分析 |
| 第 1 组主研究者 `g1-lead` | 提出主张、修订、向其他各组提问、答辩 |
| 第 1 组独立构思 `g1-brainstorm` | 不看组内初稿，独立解释同一个问题 |
| 第 1 组可行性 `g1-evidence` | 检查关键信息从哪里获得，什么时候会误导判断 |
| 第 1 组研究价值 `g1-value` | 判断研究这个问题能改变什么 |
| 第 1 组竞争解释 `g1-critic` | 提出能解释同一现象的其他原因和区分依据 |
| 第 1 组评分 `g1-score` | 独立评估本组修订后的主张 |
| 第 1 组已有工作与查证 `g1-reader` | 对比最接近的工作，按需规划检索、选文和核对原文 |
| 已有工作 `prior` | 最接近的研究已经回答到哪一步？ |
| 证据来源 `evidence` | 研究这个问题所需的关键证据能拿到吗？ |
| 研究价值 `value` | 知道答案会改变什么？ |
| 竞争解释 `alternative` | 还有哪种解释可能改变选题？ |
| Idea 评分 `score` | 给最终主张评分，多组模式还会比较开题候选 |

把 `g1` 换为 `g2` 到 `g5` 可以设置其他组。没分到课题的小组不调用模型。打开网页「设置 → 成员与模型」或在 CLI 输入 `/agent`，先选总组或小组，再选具体成员。示例里的模型要换成你的账户支持的型号。

```text
/agents groups
/agent brainstorm claude sonnet
/agent g1-lead codex gpt-6.1-sol high
/agent g2-critic claude sonnet
/agent g2-reader codex gpt-6.1-sol high
/agent g5-score claude sonnet
/agents
```

输入 `/agent score inherit` 让评分重新跟随主研究者。`/agents off` 会保留分工。主张写好后，`/score` 可以看原评分，换了评分模型再用 `/score run` 就能单独重评，无需重跑研究。修改只影响后续调用。所有角色共用项目的时间和调用预算，各厂商收到分配给自己的研究材料并分别计费。

| 后端 | 如何选择模型 | 认证与适用范围 |
| --- | --- | --- |
| **Codex CLI**：`--backend codex` | `--model MODEL_ID` 或窗口中的 `/model`；留空则继承 Codex 配置 | 沿用本地 Codex 登录；支持项目内设置思考强度 |
| **Claude Code CLI**：`--backend claude` | `--model MODEL_ID`；留空则继承 Claude CLI 配置 | 沿用本地 Claude 登录；需要支持适配器参数的 CLI 版本 |
| **OpenAI API**（`openai`） | 选择支持严格结构化输出的对话模型 | `OPENAI_API_KEY` |
| **Anthropic API**（`anthropic`） | 选择支持原生结构化输出的模型 | `ANTHROPIC_API_KEY` |
| **DeepSeek API**（`deepseek`） | 选择支持 JSON 模式的文本模型 | `DEEPSEEK_API_KEY` |
| **项目 API**（`api`） | 沿用项目的 OpenAI 兼容或 Anthropic 接口 | `research.toml` 中的 `api_key_env` |

使用 API 时，在启动 CLI 或 Web 服务前设置对应的环境变量。自定义服务见[后端配置](docs/advanced-usage.zh-CN.md#后端配置)。

### Codex 模型与思考强度

```bash
research-idea chat --project ./research-projects/my-idea \
  --backend codex --model gpt-6.1-sol --reasoning-effort high
```

进入窗口后随时通过 `/model` 和 `/reasoning` 调整。程序接受 `none/minimal/low/medium/high/xhigh/max/ultra`，具体可用档位以所选模型和 CLI 为准；`inherit` 表示继承。设置只覆盖本项目的调用，不修改 Codex 全局配置。

`/models` 读取当前连接的模型目录。Codex 读取本机目录，Claude Code 提供常用别名，API 查询对应厂商的模型列表。实际权限和结构化输出能力取决于账号和模型。`/account` 可检查主研究者的登录方式和单独分配的连接是否有相应命令或环境变量。

需要已有 Codex profile 时，启动命令附加 `--codex-profile research`；需要指定可执行文件时附加 `--codex-bin /path/to/codex`。认证由 Codex 管理，Research-idea 不复制登录文件或显示密钥。

**日常 Codex 配置中的 MCP 工具可以保持开启。** Research-idea 会自动在自己的推理调用中临时关闭继承的 MCP 服务，确认设置生效后再发送研究材料。你的日常工具、全局配置和登录状态保持不变，无需另外建 profile 或启动脚本。文献检索仍由研究控制器完成。若旧版 Codex CLI 无法应用该设置，更新 Codex CLI 后重试即可。

### API 模型配置

在项目的 `research.toml` 中设置：

```toml
backend = "api"
api_provider = "openai-compatible"
base_url = "https://api.openai.com/v1"
api_key_env = "RESEARCH_API_KEY"
model = "填写服务支持的模型ID"
reasoning_effort = ""
max_output_tokens = 8192
api_max_tokens_field = "max_completion_tokens"
```

在终端环境中设置 `RESEARCH_API_KEY` 后，运行 `research-idea chat --project 项目目录` 或 `research-idea run --project 项目目录`。密钥通过环境变量读取，配置文件只保存变量名。

使用原生 Anthropic 时，将 `api_provider` 改为 `anthropic`，`base_url` 改为 `https://api.anthropic.com/v1`，`api_key_env` 改为 `ANTHROPIC_API_KEY`，并填写对应模型 ID。详细协议、CLI 兼容要求与本地服务配置见 [后端配置](docs/advanced-usage.zh-CN.md#后端配置)。

开发者可运行 `PYTHONPATH=src python -m unittest discover -s tests -v`；自动化测试覆盖 Python 3.11、3.12、3.13。

## 7. 文档导航

全部对外使用与开发文档提供默认英文版和简体中文版。每页顶部可切换到对应语言，中文文档中的站内链接继续进入中文页面。程序界面和研究报告的语言不随文档切换。

| 文档 | 内容 |
| --- | --- |
| [小组分工与答辩](docs/teams.zh-CN.md) | 各角色能看到什么、怎样互相质询、如何计算调用 |
| [Web 工作台](docs/web-workbench.zh-CN.md) | 网页操作、附件、讨论、设置与恢复 |
| [进阶使用](docs/advanced-usage.zh-CN.md) | 安装、论文导入、skill、后端协议与预算 |
| [研究工作流](docs/workflow.zh-CN.md) | 泛读、问题发现、两次讨论与最终表述 |
| [系统架构](docs/architecture.zh-CN.md) | 模块、状态保存、对话记忆与上下文处理 |
| [讨论行为复测](docs/discussion-evaluation.zh-CN.md) | 可选的多轮讨论评估及检查内容 |
| [设计借鉴与来源](docs/sources.zh-CN.md) | 开源框架思路与接口参考 |
| [版本更新](CHANGELOG.zh-CN.md) | 版本历史与升级说明 |
| [旧版 Web 预览](docs/web-preview/README.zh-CN.md) | 历史界面设计；当前功能请看 Web 工作台说明 |
