# Research-idea · v2.0.0

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](README.zh-CN.md)

## 1. Purpose

**An interactive literature reading, analysis, and ideation workspace for LLM, NLP, and agent research. Understand existing work, connect the main approaches, and develop meaningful research questions through ongoing discussion.**

Start with a research direction. You can also provide initial ideas, reference papers, and resource constraints. The system searches multiple sources, reads abstracts broadly, synthesizes approach families, and examines relevant full-text passages. Author claims, conditions, and source evidence remain traceable. Discuss papers and research questions, correct the direction, and carry reading records and decisions forward into a coherent research argument.

You first see a short card covering **background → existing approaches → a possible problem → motivation → idea**, with one sentence about what would change if the idea holds. Open **查看完整报告** or use `/report` for the supporting papers, decisions and discussion. The workflow ends at the research claim. It does not generate an implementation or experimental plan.

**Language:** all public user and developer guides are available in English and Simplified Chinese. Use the language switch at the top of each page. The CLI, Web interface, and generated research reports primarily use Chinese; documentation language does not change the application language.

**Local Web workbench.** Start a conversation, explore the literature and review candidate questions in the browser. The [Web workbench](docs/web-workbench.md) and CLI share project records and checkpoints.

## 2. What makes a good research idea?

**Motivation is central; finding the right problem comes first.** The goal is a meaningful question that could support research at a leading CCF-A venue: explaining an important phenomenon, identifying an obstacle to the field's original goal, or pursuing a valuable new capability. An extra module, a small score improvement, or a restated trade-off does not establish significance on its own. A technique should not dictate the question simply because it is easy to implement.

1. **Start with the broader need and the main approaches, then derive the problem.** Preserve the user's research goal. Read introductions, related work, methods, and results to understand the major lines of work. Representative papers explain how these approaches operate and what they have achieved; their datasets do not automatically define the scope of the new research.
2. **Derive important problems in two ways.** Either an important need remains unmet because existing approaches, even when working as intended, cannot overcome a key obstacle; or approaches solve an earlier problem but introduce new difficulties as they are used or developed. In both cases, explain how the difficulty arises, what it affects, and why ordinary improvements may not resolve it. Acknowledge prior contributions before explaining what remains; do not manufacture motivation by dismissing those contributions.
3. **Ask what an answer would change.** For each candidate, compare the strongest existing response with another plausible explanation. Where would the explanations lead to different conclusions? If we knew the answer, which other difficulties would remain? This helps separate independent questions from different accounts of the same problem. A specific question can stay the sole focus.
4. **Compare contributions in detail, rather than rejecting an idea because a title sounds similar.** Find the closest work and examine its question, conditions, available information, and actual progress. Similar methods can be useful building blocks. What matters is whether the proposed question, explanation, or capability is already covered, and why the difference is meaningful. Distinguish authors' claims from the conclusions their experiments support.
5. **Allow bold, reasonable hypotheses and explain their reasoning.** A new difficulty need not already be documented in a paper. Derive when it might arise from existing mechanisms, explain why it matters, and develop a research proposition from it. Make the assumptions and supporting facts clear. Address foreseeable issues such as unavailable information or contradictory objectives during discussion; an instruction to “make the model identify it accurately” does not explain how the central difficulty can be overcome.

The current workflow writes the background, existing approaches, problem, and motivation in **detailed, plain Chinese**. Readers should understand what cannot yet be done, why existing approaches may still encounter the difficulty, and why it deserves attention without opening every paper or repeatedly looking up terminology. These principles guide search, reading, independent analysis and discussion. Researchers decide which questions to pursue.

## 3. Workflow

```mermaid
flowchart TD
    A["Your goal, constraints and corrections"] --> B["Shared literature search and reading"]
    B --> C["Lead researcher · start from the goal"]
    B --> D["Independent researcher · start from complementary evidence"]
    C --> E["Compare proposals · in group mode four reviewers and a scorer advise the lead"]
    D --> E
    E --> F["1 · Direction discussion"]
    F -->|Continue in single mode| G["Develop each question and consult four reviewers"]
    F -->|Continue in group mode| H["Up to five teams · seven roles per question"]
    H --> I["Roundtable of team leads, then central review"]
    G --> J["Compare importance, novelty, evidence and feasibility"]
    I --> J
    J --> K["2 · Problem discussion"]
    K -->|Continue| L["Short idea card and independent assessment"]
    L -.-> M["Full report on request"]
    classDef discuss fill:#e6f4ed,stroke:#6caa90,color:#174936
    classDef work fill:#eff6ff,stroke:#93b4d6,color:#243c55
    class F,K discuss
    class B,C,D,E,G,H,I,J,L work
```

| Mode | When to use it | Project defaults |
| --- | --- | --- |
| **Single group** · `/agents single` | Start here. Compare ideas, check the best existing responses and get an independent assessment. | 200 calls, 300 minutes |
| **Multiple groups** · `/agents groups` | Explore competing explanations in depth. Each team argues for a question and answers objections from reviewers and peers. | No total call or time cap. Set your own in **预算与存储** or with `/budget`. |

Choose **多课题组** before you start to include the opening review. The lead decides how many distinct topics merit a team, up to five. You can revise these directions in the first discussion. Switching at that pause keeps earlier work and applies the new mode to the remaining steps. At each of the two discussions, send as many corrections as you want. Click **继续** or type `/continue` to advance.

**What would change if we knew the answer?** Each candidate names the strongest existing response and a plausible competing explanation. The discussion identifies an observation or property that could tell them apart, how to obtain it, and the assumption most likely to fail. The final proposition briefly explains where to start and why it could work.

**How independent brainstorming works.** Both authors receive your original goal, corrections and papers. The second starts with results or limitations underused in the first synthesis, without seeing the first author's proposals. All the sources remain available for checking. The chair combines ideas only when the underlying question and consequence coincide. `/why brainstorm` shows the original proposals, decisions and reasons for setting one aside.

**What can the roundtable discover?** Leads ask one question of each peer and defend their own claim. If an exchange suggests a prediction that neither team could make alone, both authors propose a revision and a counterexample independently. The central panel can drop the idea or compare it with the strongest original proposal. The recorded decision explains what the new question adds and how to obtain the key evidence. [Team roles, memory and costs](docs/teams.md).

**What survives a long discussion?** The project saves messages, decisions, sources and debate records in SQLite. Ask about one group to recover its objections, incoming questions and outgoing questions with the replies. Ask about all groups to compare the whole roundtable. Research corrections follow the work through scoring. A request about this reply alone expires after the reply.

**Why did an agent pick this question?** Open **为什么这样判断** in the Web app or enter `/why`. See the evidence behind a judgment, which step depends on an assumption and what would change the conclusion. A question can earn a high score even when its proposed explanation is tentative. The three confidence labels reflect the agent’s own assessment. Reading them costs no calls.

**Choose a model for each role.** In **设置 → 成员与模型** or with `/agent`, change just the reviewers you want. For example, keep Codex for the research and use Claude Code for the final score. A local role follows its team lead, who initially uses the project model. [Model setup and examples](#6-models-and-backends).

**How strong is the idea?** Open **Idea 评分** or enter `/score`. The independent scorer explains what would change if the claim held, what its refutation would teach, which observation could distinguish competing explanations and when the evidence would remain inconclusive. Scores are advisory.

**Which question should I pursue first?** After a multi-group study, choose **比较各组原案** or enter `/score compare`. The central scorer compares anonymous pre-defense claims against the original literature. It identifies the best next question, the idea with the greatest upside and what would change its choice. This optional comparison usually takes one call and leaves the roundtable decision intact.

**Different starting points need different reasoning.** A broad direction invites comparison of distinct important questions. An existing, coherent idea calls for refining its whole argument. A request to critique a problem calls for examining its premises and the strongest existing responses. The system makes this interpretation before search, shows it briefly, and lets you correct it in ordinary conversation.

**Related difficulties do not have to compete for one slot.** The system records the research goal, user hypotheses, their source messages, and whether concerns are alternatives, joint requirements, dependencies, or possible effects of a shared cause. Search and reading examine these relationships as well as individual topics. After deeper analysis, the question can be selected, synthesized, or reframed. The original analyses are retained, with reasons for keeping, revising, or setting aside each concern. New evidence can change a hypothesis without silently replacing the user's goal.

Use `/memory` to inspect the current interpretation and its source words. During either discussion, explain what the system misunderstood or how you want to change the focus. The revision is saved with the conversation and carried into later reasoning; temporary wording requests remain separate. No additional approval step is introduced.

**Two pauses let you revise the reasoning before the final proposition.** The first discussion checks whether the direction has become too narrow or overlooks a more important question. After `/continue`, the system examines each problem in depth and compares their significance and priority. The second discussion focuses on the problems themselves: whether the difficulty matters, whether its causes make sense, and why existing approaches might still leave it unresolved. Another `/continue` produces the motivation and research proposition from the current discussion. Ordinary messages stay within the discussion rather than advancing automatically.

**Abstract readings remain available in discussion.** The first pass covers up to 40 candidates across retrieval routes, in batches of at most 8 abstracts. It saves each paper's question, approach, author claims, stated conditions, relevance, and useful follow-up questions. Missing abstracts remain title-only leads. A separate synthesis connects approach families and competing explanations. If a missing route or terminology could change the picture, one optional supplement adds up to 2 queries and 16 candidates before updating the synthesis. Calls share the research budget and completed tasks are reused on resume.

**Breadth and depth have separate roles.** Abstract notes live outside the body-reading quota and continue to inform ideation even when a paper is not selected for body reading. `max_papers` now allows up to 6 representative background reads by default, without the old two-thirds reservation; fewer can be selected. Later reading targets specific method or result passages. Discussion receives the overview and compact paper notes, plus up to 6 relevant abstract excerpts; complete abstracts remain stored. Papers can be requested by ID for focused reading. `/papers`, Web literature views, and report exports include skimmed sources; Web paper cards show the notes.

**Check what would change the argument.** Open the problem details in Web or type `/problems detail` in the CLI. You can see where explanations differ, what the closest work covers, and why the answer matters. A title is a reading lead. The details distinguish abstract claims from passages in the full text.

The discussion also distinguishes the outcome you care about from what can be observed first. If the same observation could lead to different outcomes, it explains which further evidence could tell them apart. You can correct that link before continuing.

**Correct a premise in the conversation.** The working argument updates while earlier versions remain in the project history. The system reuses existing readings, reopens a paper for a disputed detail, or searches for a missing approach. If a turn needs both an original and a fresh search, it keeps the first requested paper and compares other named papers with new hits for the second slot. Use **Continue** in Web or `/continue` in the CLI when ready.

**Correct an unwanted expansion directly.** Explain what you meant and which part goes beyond it. The system should revise both its interpretation and the current question, explain what it retains or withdraws, and reuse relevant papers. Your clarification defines your goal; literature is used to discuss scientific hypotheses. The correction carries into later messages and `/continue`, including any reading and follow-up discussion performed in the same turn.

**A specific question stays the research focus.** Broad topics explore different important problems. Given a concrete question, the workflow instead compares existing responses, alternative explanations, synonymous terminology, and adjacent-field perspectives; one question is enough. Similar titles, method names, or abstract slogans never establish duplication. Substantive comparison considers the actual question, available information, mechanism, conditions, solved scope, and contribution, with targeted body reading when needed.

**Build an understanding of the field before reading problem-specific details.** Before the first discussion, each available full text receives one scoped background read, prioritizing the introduction, related work, and conclusion. Discussion starts without requiring a complete analysis card and audit for every paper. After `/continue`, reading focuses on the closest work's methods, information sources, conditions, and results. It considers strong existing responses as well as potential new difficulties, rather than only collecting support for a hypothesis.

**Turn focused reading into an understanding of the method.** In the same source-reading call, the system explains the paper's problem, core intuition, actual inputs, how important feedback or labels are obtained, processing, and output. It records how these findings change the current research question and carries them into synthesis and discussion. The CLI leads with that impact, followed by the mechanism and information source, with a paper link. Paper statements, the paper's account of earlier work, analysis, and hypotheses remain distinguishable. Background orientation stays lightweight; no fixed extra model call, experiment plan, or full paper-review round is added. These new explanations have a separate context allowance, favoring different papers and complete points with their conditions. It does not trim source evidence or the user goal. When a discussion revises the goal and requests reading, new explanations use that provisional goal; the goal revision is committed only after the reply succeeds.

**Explain how the difficulty arises.** “Some information is missing, so performance suffers” is not a complete research problem. The workflow asks why the gap arises in normal use, why it might remain after existing approaches acquire information, receive feedback, or update, and how it obstructs the original goal. Bold, reasonable hypotheses are welcome; the focus is a clear argument rather than a score threshold.

**Synthesize across papers and compare competing explanations.** Alongside individual paper analyses, the system records what major approaches rely on, what progress they have enabled, and what might happen when their conditions change. These observations inform problem discovery. Deeper analysis compares possible causes of the same difficulty and existing responses to each, explaining how different causes would change the research focus. It does not force a claim that every approach shares the same weakness when the sources do not support one.

**Read for a decision.** A reading request names the fact that could change a conclusion. With local sources only, a group can inspect supplied full text. The author answers the strongest objection and explains which part of the claim changed. In the single group, an additional reading can lead to a focused revision. Both modes retain successful work across interruptions.

Search favors short concepts and synonyms. If a long natural-language arXiv query returns few results, the system makes one keyword expansion within the same field and date filters, then ranks by relevance. Explicit query syntax and full-title queries are preserved.

**Discussions leave records that later steps can use.** The complete conversation is saved. Ongoing research requirements, temporary instructions for the current stage, and assistant suggestions are handled separately. Later calls receive active notes, their original messages, relevant history, and the current discussion version, so earlier corrections are not simply displaced by recent messages. These records survive model changes and CLI restarts.

Specific objections, reasons for changed judgments, and conditions for revisiting a question are also recorded. Revisions update the active record while retaining earlier versions; assistant judgments are not treated as user decisions. Use `/memory` to inspect these records. Built-in skills load the guidance needed for the current task—synthesis, causal comparison, reconsideration, discussion, or writing—instead of supplying every stage's instructions at once.

The controller coordinates search, reading, and staged analysis. Research skills guide background synthesis, problem discovery, contribution comparison, and argument development. State is stored in SQLite, with Markdown and JSON outputs. See the [workflow](docs/workflow.md), [architecture](docs/architecture.md), and [open-source inspirations](docs/sources.md) for implementation details.

## 4. Installation and launch: CLI / Web

Requires **Python 3.11+ and Git**. For a Codex or Claude backend, install and sign in to the corresponding CLI in the same system environment first.

Follow the instructions for your operating system once, then launch with `research-idea`. [pipx](https://pipx.pypa.io/latest/how-to/install-pipx.html) manages an isolated environment for the command, so you do not need to activate a virtual environment or enter the repository each time.

### macOS

Install Homebrew first, then run:

```bash
brew install pipx poppler
git clone https://github.com/ghh1125/Research-idea.git
cd Research-idea
pipx install --editable .
pipx ensurepath
```

### Linux (Ubuntu / Debian)

Check that `python3 --version` is 3.11 or newer. On Ubuntu 24.04+ or Debian 12+:

```bash
sudo apt update
sudo apt install git python3-venv pipx poppler-utils
git clone https://github.com/ghh1125/Research-idea.git
cd Research-idea
pipx install --editable .
pipx ensurepath
```

On Fedora, install the tools with `sudo dnf install git pipx poppler-utils`, then use the same clone and pipx commands. For **WSL2** on Windows, follow the instructions for your Linux distribution and run both the project and the selected model CLI inside WSL.

### Windows (PowerShell)

Install Python 3.11+ with the `py` launcher and Git, then run in PowerShell:

```powershell
py -3 -m pip install --user pipx
git clone https://github.com/ghh1125/Research-idea.git
cd Research-idea
py -3 -m pipx install --editable .
py -3 -m pipx ensurepath
```

PDF reading requires Poppler's `pdftotext`. On Windows, install the [Poppler package from WinGet](https://github.com/microsoft/winget-pkgs/tree/master/manifests/o/oschwartz10612/Poppler):

```powershell
winget install --id oschwartz10612.Poppler --exact --source winget
```

The macOS and Linux instructions already include the PDF tools. On Windows, make sure both your model CLI and `pdftotext` are available from the same terminal.

### Check the installation

On all three platforms, **close and reopen your terminal** after installation so the updated command path takes effect. Then run:

```bash
research-idea --version
research-idea doctor
```

`doctor` checks whether the model CLIs and `pdftotext` are available. If `research-idea` is still not found, run `pipx ensurepath` on macOS/Linux or `py -3 -m pipx ensurepath` on Windows, then reopen the terminal.

This is an editable installation from the local repository, so keep the repository directory. An existing working virtual environment or local launch command can still be used without reinstalling. For a development virtual environment, see [advanced usage](docs/advanced-usage.md#virtual-environment-installation).

### Automatic updates at launch

With the editable installation above, `research-idea` and `research-idea web` check [GitHub main](https://github.com/ghh1125/Research-idea/tree/main) before opening. They compare commits, so a fix can arrive even when the version still says `2.0.0`. A clean official checkout on `main` fast-forwards and restarts once with the same arguments. You can start from any directory.

If the Git query stalls, the launcher checks the [public GitHub branch reference](https://docs.github.com/en/rest/git/refs#get-a-reference) without an API token. Only a matching commit fetched by Git from the official repository can be applied.

For one offline launch use `research-idea --no-update` or `research-idea web --no-update`. Set `RESEARCH_IDEA_AUTO_UPDATE=0` to disable checks. Scripted runs, help, version queries, forks and standalone wheels skip them. If GitHub is unreachable, the checkout has local changes or independent commits, or the new version requires a different installation, the local copy continues to run.

### Upgrade an older installation

An older checkout needs one manual update to get the startup check. Close the running service and use the commands below **in your Research-idea repository**. They also work when installation requirements change.

macOS / Linux:

```bash
git pull --ff-only
pipx reinstall research-idea
research-idea --version
```

Windows (PowerShell):

```powershell
git pull --ff-only
py -3 -m pipx reinstall research-idea
research-idea --version
```

The version should show `2.0.0`. If you installed into a virtual environment, activate it and replace the pipx command with `python -m pip install -e .`. Launch `research-idea` again and use `/open PROJECT_DIR` to continue an existing discussion; your project stores its conversation, notes, and progress.

### Launch the CLI: run real research in your terminal

From your terminal, run:

```bash
research-idea
```

This opens the conversation window and creates a project under `research-projects/` in the current directory. Use `/model` to choose a model, `/reasoning` to set reasoning effort, and `/intro` for an introduction. Enter your research direction, discuss it, then use **`/run`** to begin the literature review. The system pauses first for direction discussion, then for discussion of the deeper problem analysis. Use **`/continue`** at each pause to advance toward the motivation and research proposition.

To open a specific project or choose a model at launch:

```bash
research-idea chat --project ./research-projects/my-idea --backend codex --model gpt-6.1-sol --reasoning-effort high
```

Running the same `--project` command reopens that project's conversation, settings, and progress. You can also use `/open PROJECT_DIR` inside the window.

For a guided setup of the topic, model, papers, and budget, run `research-idea launch`.

### Launch the Web: research in your local browser

Use the sidebar to create, search, switch and pin projects. Deleted projects go to local Trash. The tracker above the conversation shows the current stage. **Send** discusses your goal. **Start literature research** begins the review. At each of the two pauses, send feedback as often as needed, then click **Continue** to advance.

macOS / Linux:

```bash
research-idea web
```

Windows (PowerShell):

```powershell
research-idea web
```

The browser opens **http://127.0.0.1:8769/** automatically. Keep the terminal open; press **Ctrl+C** to stop. Use `--no-browser` to suppress opening the browser, `--port 8770` to change the port, or `--codex-bin` / `--codex-profile` to select the local Codex installation and profile.

Use `research-idea web --projects ./research-projects --output ./results` to choose the project root and the output directory for new research. Existing CLI projects share their SQLite records and checkpoints. The first Web project starts with Codex and `gpt-6-astra`. New projects inherit the active project's settings, including model assignments. Use **设置 → 成员与模型** to select providers and models. Closing the browser leaves research running. Stop preserves completed checkpoints. The service listens only on loopback and checks origins and session tokens for writes. See the [Web guide](docs/web-workbench.md).

**The browser opens directly in the seminar room.** Choose a mode in the room and click a researcher or the roundtable to read the discussion. The activity log shows decisions and papers. While a stage accepts feedback, choose **主研分派** to let the lead route it, or address one team or everyone. A receipt names the members who used it in a later turn. At a discussion pause, send a regular message to revise the current step and click **继续** to move on.

### CLI: start a research run directly

```bash
research-idea start "How can interactive environments help LLM agents keep learning?" \
  --project ./research-projects/agent-environment \
  --backend codex --model gpt-6.1-sol --reasoning-effort high \
  --literature-preset ai-recent \
  --max-papers 6 --max-candidates 1 \
  --max-calls 200 --max-seconds 18000 --timeout-s 1200
```

To explore the seminar room without an account, run both commands in the same directory. Open the demo from the top-left project list and select a member. The demo uses synthetic materials and makes no model calls. Click **新建研究** to start your own project.

```bash
research-idea demo --team-mode groups --project ./research-projects/demo-groups
research-idea web
```

To try single mode instead, run `research-idea demo --project ./research-projects/demo`.

## 5. CLI commands and settings

### Discuss and research in the window

Plain text starts a discussion with the model; the first message becomes the research topic by default. **`/run` starts the literature review and pauses after proposing distinct problem directions.** Ask questions, make corrections, or add directions. The first `/continue` triggers deeper analysis and comparison, then pauses for problem discussion. The second `/continue` develops the research proposition from the current version. The footer shows the current stage and what comes next.

While a task runs, the input box is hidden and step output appears with a spinner. Ctrl+C stops the task and saves progress; input returns when the task pauses or completes. Each step shows its main findings first. Longer analyses retain the opening context and final selection in the compact view; `/details` expands the full output. Asking “why?” does not automatically advance the workflow.

| Tag | What it shows |
| --- | --- |
| `[search]` / `[paper]` / `[read]` | Search targets, selected papers, and current reading |
| `[skill]` / `[analysis]` | The analysis approach and main findings |
| `[thinking]` | Waiting for the model's response; the footer keeps updating the spinner and elapsed step time |
| `[direction]` | Direction discussion after the initial review; waiting for `/continue` to deepen the problems |
| `[problem]` | Discussion after deeper analysis; waiting for `/continue` to develop the research proposition |
| `[concept]` | Organizing the background, existing approaches, problem, motivation, and research proposition |
| `[history]` | Original conversation messages with message IDs |
| `[update]` | Changes actually saved this turn, retained content, and the current focus; independent of the model's verbal assurances |
| `[evidence]` / `[idea]` | Paper evidence and the final research proposition |

Paper citations in the main window show **titles and article links** directly. There is no need to look up internal evidence IDs. `/evidence` expands source quotations, page numbers, and locations. The display shows progress and analysis results, not a token-by-token stream of the model's internal reasoning.

### All conversation-window commands

**Slash commands in the conversation window and `research-idea` subcommands in your system terminal are separate interfaces.** Enter the commands below in the conversation window. Ordinary text starts a discussion; reading help does not call a model or change settings.

```text
/help                  Browse commands by purpose
/help date             Read date parameters and examples
/help budget           Read budget keys and units
/date --help           Read help without changing dates
/help all              Expand the complete command reference
```

Every command supports `/help COMMAND`, `/COMMAND --help`, and `/COMMAND -h`. Tab completion also shows its purpose. Square brackets mean optional arguments; a vertical bar means choose one. Do not type those notation characters.

| Command | Purpose | Examples |
| --- | --- | --- |
| `/intro` | Read the guided introduction from topic entry to the research proposition. | `/intro` |
| `/help [command\|all]` | Browse all commands or read one command’s parameters and examples; does not call a model. | `/help date`<br>`/help /budget`<br>`/help all` |
| `/topic [direction]` | View or set the topic before research starts; use /new to change topics after tasks exist. | `/topic`<br>`/topic Multi-agent collaboration` |
| `/input PATH` | Send a UTF-8 text file (up to 128 KiB) as one discussion message. Calls the model. | `/input ./brief.txt` |
| `/constraints [text]` | View resource constraints, or replace them with new text for later research. | `/constraints One 24GB GPU, two weeks` |
| `/agents [single\|groups\|on\|off]` | Show or change modes. New projects start in single mode. `off` disables collaboration. `on` restores the saved mode. | `/agents`<br>`/agents single`<br>`/agents groups`<br>`/agents off` |
| `/agent [role [backend model [effort]]]` | Choose a role and model interactively or set one directly. `inherit` restores the link to the lead. | `/agent`<br>`/agent score claude sonnet`<br>`/agent score inherit` |
| `/why [role]` | Read the selection rationale, both drafts (`brainstorm`), a team's defense (`g1` through `g5`), the joint decision (`joint`), a review (`prior`, `evidence`, `value`, `alternative`) or the score rationale. | `/why`<br>`/why brainstorm`<br>`/why g1`<br>`/why joint`<br>`/why score` |
| `/score [run\|compare]` | Read the saved score for free. `run` assesses the finished claim or applies a new rubric or model. `compare` reviews two or more teams' original ideas together. Each review has its own cache. | `/score`<br>`/score run`<br>`/score compare` |
| `/run [direction]` | Start research or resume saved progress. An optional direction sets the topic for a new project. | `/run`<br>`/run Multi-agent collaboration` |
| `/continue` | Advance from direction discussion to deeper comparison, or from problem discussion to the final proposition. | `/continue` |
| `/stop` | Stop the active task while keeping completed work. While input is hidden, press Ctrl+C instead. | `/stop` |
| `/problems [detail]` | Review the current direction/problem discussion; detail expands its full argument. | `/problems`<br>`/problems detail` |
| `/model [MODEL_ID\|inherit]` | Choose the lead model. `inherit` uses the CLI default. To change providers, use `/agent main`. | `/model`<br>`/model gpt-6.1-sol`<br>`/model inherit` |
| `/reasoning [level\|inherit]` | Set the lead model’s reasoning effort on Codex or DeepSeek. Available levels depend on the model. | `/reasoning`<br>`/reasoning high`<br>`/reasoning inherit` |
| `/models [backend]` | List the current or requested provider’s models and available effort levels. | `/models`<br>`/models deepseek` |
| `/account` | Check the lead connection and local prerequisites for assigned roles. Keys and balances stay private. | `/account` |
| `/papers [PATH…]` | List saved papers and full-text status, or import PDF/TXT/Markdown/JSON files and directories without model reading. | `/papers`<br>`/papers "./my papers/paper.pdf" ./notes.md` |
| `/scope [ai-recent\|local\|START END]` | View scope, restore the recent-literature preset, disable automatic search, or set fixed dates. | `/scope`<br>`/scope ai-recent`<br>`/scope local`<br>`/scope 2025-01-01 2026-10-23` |
| `/date [operation arguments…]` | View/edit arXiv windows and conference editions; fixed dates also set conferences to window mode. | `/date`<br>`/date rolling 12 6`<br>`/date fixed 2025-01-01 2026-10-23`<br>`/date conference latest`<br>`/date conference window` |
| `/venues [PRESET or VENUES]` | View or replace selected venues. Does not re-enable search after /scope local; use /scope ai-recent first. | `/venues`<br>`/venues ACL EMNLP COLM ICLR`<br>`/venues core-astar-ai-2026` |
| `/status` | Show the current project, stage, cumulative usage, paper counts, and next step. | `/status` |
| `/report` | Read the saved research proposition without rerunning research; use /problems before a final report exists. | `/report` |
| `/evidence [NUMBER or ID]` | List paper evidence, then expand a quotation and its location by its evidence-list number or ID. | `/evidence`<br>`/evidence 1` |
| `/details [on\|off]` | Expand the last analysis, enable full ongoing output, or restore the compact view for this window. | `/details`<br>`/details on`<br>`/details off` |
| `/memory` | Review active research notes, their source messages, objections, and reasons for changed judgments. | `/memory` |
| `/history [keyword]` | View recent original messages or search older messages throughout the project. | `/history`<br>`/history research scope` |
| `/config` | Inspect current model, search, budget, resource, and output settings; does not change them. | `/config` |
| `/budget [KEY INTEGER]` | View limits or change one limit; time values are in seconds. Raising a limit preserves usage. | `/budget`<br>`/budget max_calls 200`<br>`/budget max_seconds 18000`<br>`/budget max_papers 6` |
| `/output [DIRECTORY\|default]` | View/change the result parent directory. Keeps the generated folder name; re-exports existing results and retains old files. | `/output`<br>`/output ~/research-results`<br>`/output default` |
| `/new [direction]` | Create an empty project with inherited settings and zero usage; previous conversation and papers remain in the old project. | `/new`<br>`/new Multi-agent collaboration` |
| `/open PROJECT_DIR` | Open a project and restore settings, conversation, and pause state; a new path initializes a project. Use the project directory, not the report folder. | `/open ./research-projects/my-idea` |
| `/exit (alias /quit)` | Exit, stopping any active task and preserving records. Ctrl+D also exits. | `/exit`<br>`/quit` |

Enter sends a message. Press Esc, then Enter to insert a newline. Tab completes commands; ↑/↓ browse input history. Multiline pasted text is handled as a single input.

The complete conversation is stored in the project's SQLite database, with a stable ID for every message. `/history` shows recent original messages, while `/history KEYWORD` searches earlier content across the project. Each discussion updates the active user notes and their source messages. When a decision changes, the old entry is replaced in the active view but remains traceable.

Instructions have three lifetimes. **Reply instructions** such as “at most 250 words,” “use three sentences,” or “do not search this turn” end after that reply succeeds. **Discussion instructions** such as “do not finalize until I say `/continue`” end when that discussion advances. **Research requirements** such as resource limits, “no experiment plans throughout this research,” or “use plain language in every reply” persist. Local length and formatting requests do not become permanent preferences unless you make that intent clear; “keep the final report under 250 words” still constrains the report. `/memory` shows active notes and identifies instructions used only for the last reply. Earlier misclassified reply-format notes are checked against their original messages when the project is reopened.

Assistant hypotheses do not automatically become user decisions. Later calls receive active notes, their original messages, the current problem version, and relevant earlier conversation—not the entire history in every prompt. Expired instructions remain traceable without becoming active again. The full record remains stored locally.

You can point to a specific passage during discussion, such as “check the update rule after Algorithm 1.” Follow-up reading prioritizes the current question and requested location instead of reusing an old reading question. Paper selection also receives the current problem argument to identify work most likely to address the difficulty, beyond topical similarity. Later reasoning shares exact repeated material through references; source evidence, conditions, user messages, and active requirements remain available. Stored project records and reports are not rewritten or shortened.

`/open PROJECT_DIR` restores the pause point and next-step guidance. Closing the window, restarting the CLI, or switching models does not discard these records. Time spent waiting for user input does not count toward the research budget; discussion calls and additional reading do.

The command-line `start/run/resume` commands use automatic completion for new projects. Projects paused in the interactive window retain their discussion state and need `/continue` from that window.

### Refine the same question through multiple discussion rounds

**You do not have to accept the first version. Keep asking questions, adding sources, and correcting the reasoning until the discussion is ready to move forward.** Send feedback as ordinary messages; you do not need to restart `/run` or create a project for each round.

1. **Start the review.** Enter a direction and use `/run`. The system proposes several problem directions and pauses, then pauses again after deeper comparison.
2. **Say what needs to change.** Ask how the problem follows from the background, compare more important questions, examine the closest prior work, or request a clearer explanation. Wait for the reply and follow up. A stage can contain many discussion turns.
3. **Review the current version.** `/problems` shows the working discussion; `/problems detail` expands the argument. Use `/memory` to check which points were retained and `/history KEYWORD` to find original messages. If the model misunderstood you, state what to keep and what to change.
4. **Request supporting reading within the discussion.** Ask it to check the closest paper's actual approach or find literature bearing on a specific judgment. Targeted search and reading are guided by the question and remaining budget, with findings brought back into the discussion.
5. **Use `/continue` when ready.** After direction discussion, it starts deeper comparison; after problem discussion, it develops the final proposition. Ordinary messages—even “keep discussing”—do not advance past the pause.

For example, send the following as separate messages while paused for problem discussion. Wait for each reply, then decide what to ask next:

```text
Why does this problem obstruct the original research goal? Explain it plainly.
You said existing approaches still cannot resolve it. Which approaches, and why does the difficulty remain?
Keep the background, but do not limit the question to one dataset. Compare two other important problems.
Update the working version from our discussion and explain what changed and why.
```

These are ordinary messages you can send directly. Then use `/problems detail` to review the revision and send `/continue` separately when ready. **A question is not approval of the model's recommendation.** The system may explain or revise the problems and priorities; later steps use the current version.

**Discussion can help you form a judgment.** When your perspective would change the reasoning, the system asks one focused question. You can answer briefly, say “I don't know,” or correct its interpretation. The previous question is saved with the project to support the next reply; it is not treated as your preference. Requests to summarize, search, or analyze directly are handled without a mandatory question, and an unanswered question never blocks `/continue`. If related work prompts a narrower scope, the discussion explains what that work covers and why the remaining question still matters, rather than adding arbitrary conditions to manufacture novelty.

**You can revise a completed proposition too.** Send new feedback to reopen problem discussion. Review the working draft with `/problems`, then use `/continue` to update the final proposition and `/report` to read it. There is no need to restart the entire literature review.

**See what actually changed after each reply.** The `[update]` notice compares successfully saved versions to show changes to the question, background, priority, or research notes, along with retained content. If nothing was changed, it says so; a reply saying “updated” is not enough. The window shows a short notice, `/memory` expands the latest changes, and `/problems detail` shows the working draft. Failed calls do not publish partial changes.

**Vague follow-ups use the current discussion to find earlier messages.** For a message such as “that earlier explanation is wrong,” retrieval also considers the current problem and the latest assistant reply. Explicit keywords retain priority. At most six earlier messages are added; replaced or withdrawn requirements remain marked as such, and assistant replies serve only as search cues. Both change notices and historical retrieval run locally without additional model calls.

**To pick up later, reopen the same project.** Find its path with `/status`, then use `/open PROJECT_DIR` or `research-idea chat --project PROJECT_DIR`. Original messages, active notes, and discussion versions are preserved. Use `/new` when starting a separate topic. Discussion turns consume model calls, and additional reading can require more; time spent waiting for your reply does not count toward runtime.

### Literature scope and dates

| Setting | Command |
| --- | --- |
| Recent conferences + CS arXiv | `/scope ai-recent` |
| Local materials only | `/scope local` |
| View / adjust arXiv dates and conference editions | `/date` |
| Rolling arXiv windows: 12 months for background and approaches, 6 for motivation comparison | `/date rolling 12 6` |
| Latest publicly available conference edition (default) | `/date conference latest` |
| Apply the date window to conferences too | `/date conference window` |
| Fixed publication date range for all sources | `/date fixed 2025-01-01 2026-10-23` |
| View / choose conferences | `/venues` / `/venues ACL EMNLP COLM ICLR` |

**Conference editions and arXiv dates are handled separately.** By default, arXiv windows move with the run date: 12 months for background and existing approaches, and 6 months for motivation and contribution comparison, restricted to computer science. For each conference, the system uses the latest edition with publicly available or indexed papers. If the current edition is not yet available, it falls back to the previous one rather than excluding it because the conference cycle exceeds six months. Different conferences may use different years. Relevance still determines what gets read.

**For the same research question, newer conference editions take priority.** For example, a 2026 edition is preferred over 2025; older papers can still supply essential methods, context, and comparisons. Ranking uses verified conference years rather than mistaking an earlier arXiv upload for the conference date. The CLI shows the paper title, conference edition, and link together.

**Vision and multimedia proceedings.** CVPR and ICCV use the [CVF main conference indexes](https://openaccess.thecvf.com/menu). ACM MM uses the publisher's proceedings metadata in [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/) and can fall back to the organizers' regular-paper list or [main-track program](https://2026.acmmm.org/site/technical-programme.html). A verified proceedings DOI establishes the volume. It does not by itself establish the track. Coverage notes record blocked and partial indexes.
**If a full-text download fails, the system looks for a public version.** It first uses the conference's actual PDF link. If that still fails, it searches arXiv by the full title and checks the title and known authors before reading a matching preprint. The report retains the conference metadata and identifies the version and source actually read.

`/date fixed` applies the specified range to both conferences and arXiv. You can then run `/date conference latest` to select the latest public edition available by the cutoff date. `/scope ai-recent` restores the default of latest conference editions plus rolling arXiv windows. Previously read materials and explicitly imported foundational papers remain usable.

The `ai-recent` / `ai-recommended` presets include **NeurIPS, ICML, ICLR, ACL, EMNLP, NAACL, COLM, AAAI, IJCAI, AAMAS, KDD, ICDM, ICDE, SIGMOD, VLDB, ACM MM, CVPR, ICCV, SIGIR, and WWW**. Papers are screened by topic, relevance, and recency before deeper reading; inclusion in the venue list does not mean every paper is read. Update an existing project's scope with `/scope ai-recent`. Run `research-idea venues` for the full classifications and sources.

### Estimated time and model calls

For **about 30–40 abstract readings, up to 6 representative background reads, targeted investigation, and one research proposition**, allow roughly the following, excluding the time you spend reading and replying:

| Stage or resource | Estimate |
| --- | --- |
| Through the first discussion | About 14–22 calls in single mode, 19–27 in groups, usually 20–80 minutes |
| Single group, complete run | Roughly 34–62 calls, 50–160 minutes |
| Multiple groups, 2–5 directions | Allow about 55–125 calls and 90–360 minutes |

These estimates include literature searches and some reading. With two directions, core reasoning takes 12 calls in single mode and 36 in groups. Five groups use 66 core calls, including ten for the roundtable. A joint question adds three calls only when an exchange warrants it. Automatic routing adds one per batch of messages. Reading, user turns, repairs and retries are extra. [See the calculation](docs/teams.md).

An ordinary discussion turn usually adds one model call. A turn requiring literature may also need search planning, reading, and updated analysis. Each problem or specific follow-up question selects a small number of additional papers as needed, usually at most two. All calls share the overall budget. Successful checkpoints are reused when resuming.

Full texts are read in selected sections as needed; idea development uses the resulting analyses and source evidence. Search request logs and section indexes are summarized in the ideation context, while full indexes, locations, and records remain in the project for targeted reading. Source quotations, applicable conditions, and citation locations are preserved. Reading summaries avoid repeated explanations; use `/details` for full analysis and `/evidence` for full evidence. `[context]` shows input characters, not tokens or the account's context limit.

Single mode defaults to **200 calls and 300 minutes**. Multiple groups default to **uncapped total calls and runtime**. Usage accumulates across the project, including discussion, repairs and retries. Switching mode changes the active limits and keeps prior usage. Individual request timeouts, stop controls, retry limits and provider charges still apply. Existing projects keep their saved settings. Raise a limit and use `/run` to resume.

### Budgets and recovery

| Setting | Command | Default for a new chat project |
| --- | --- | --- |
| Paper metadata results per query | `/budget search_results_per_query 20` | 20 |
| Background body-reading ceiling | `/budget max_papers 6` | Up to 6, not a quota; abstract reading is separate and targeted follow-up shares the total budget |
| Number of priority problems | `/budget max_candidates 1` | 1; compare different problems before choosing a focus |
| Call limit for the current mode | `/budget max_calls 200` | Single 200, groups unlimited |
| Cumulative runtime in seconds | `/budget max_seconds 18000` | Single 300 minutes, groups unlimited |
| Remove both group limits in group mode | `/budget max_calls 0` and `/budget max_seconds 0` | Zero is accepted for these two group limits only |
| Timeout per model call in seconds | `/budget timeout_s 1200` | 20 minutes |
| Concurrent tasks in multi-group mode | `/budget group_parallelism 3` | 1–5, default 3. Set 1 to run in sequence. |

In **Settings → 预算与存储 → 同时运行的任务数**, choose how many independent model calls can run at once. The room highlights all active members. Each group still reviews its own claim, and every lead receives the full set of questions before the defense. If your provider limits concurrent requests, stop the run, lower this number and resume the same project. Completed tasks remain cached. Calls in progress may have to be repeated.

The footer's **“调用 3/200” means the project has used 3 model calls out of a limit of 200**, not that it has read three papers. Discussion, research, structured-output repair, and failed retries share the budget. You can raise the limit and continue after reaching it.

Clearing input, exiting, or reopening a project preserves cumulative usage. **`/new` starts a new research project with zero usage**, inheriting the current model, date, and budget settings. The previous project remains available through `/open`.

### Errors and retries

Model service errors are shown by category: `[network]` for connection problems, `[timeout]`, `[api]` for request errors, `[model]` for unavailable or unauthorized models, `[auth]` for authentication, `[quota]` for insufficient balance or quota, `[rate_limit]`, and server errors. Quota and rate-limit errors are distinguished using the provider's response.

**After the first failure, the system retries every 30 seconds, up to 10 retries—11 attempts in total.** `[retry]` shows the reason, waiting time, and attempt count. `[recovered]` appears when a retry succeeds, and the current step continues. Retries keep the selected model, reasoning effort, and task materials.

If attempts are exhausted, `[error]` explains the failure and ends the current task, restoring chat input. Completed analyses and progress are retained. Resolve the issue and use `/run` to resume research, or resend a normal chat message. Ctrl+C stops a retry wait. Each attempt counts toward the call budget, and waiting counts toward runtime; the system stops earlier if the remaining budget is insufficient.

### Output location

For a source installation, results are saved automatically under **`idea-TIMESTAMP/` in the Research-idea repository**, for example `idea-20261024-193304-123456/`. This location is used even when you launch `research-idea` from another directory.

```text
/output                       Show the current output location
/output ~/research-results    Change the parent directory
/output default               Restore the default location
```

On Windows, you can use `/output D:\ResearchResults`; quote paths containing spaces. **Only the parent directory is configurable; the timestamped folder name is generated automatically.** Resuming or exporting the same project reuses its folder name. `/new` creates a new timestamped folder under the current output parent. Changing the location re-exports existing results to the new location while keeping the old files; `/report` reads from the new location.

The folder contains `report.md` (the research question and motivation), `report.json` (structured results and discussion records), and `papers/` (paper analysis cards). Configuration, original materials, complete conversation, and SQLite checkpoints stay in the research project directory. Older reports remain readable. For an installation without a source repository, the launch directory is the default; use `/output` to choose a stable location.

### All system-terminal subcommands

Run these in your macOS terminal, Linux shell, or Windows PowerShell, rather than sending them to the research conversation. Replace `TOPIC` with your direction and the example project path with your own.

Every subcommand has a description, argument help, and examples. Use `research-idea --help` for the overview, `research-idea search --help` for search, or `research-idea skills use --help` for skill selection. `-h` is equivalent to `--help`; `--version` prints the installed version. Runtime help currently uses Chinese.

| Subcommand | Purpose | Example |
| --- | --- | --- |
| `chat` | Open the conversation window; running research-idea without a subcommand does the same. | `research-idea chat --project ./research-projects/my-idea` |
| `launch` | Run the guided setup, then start research; --setup-only saves without running. | `research-idea launch` |
| `init` | Initialize the project and topic without calling a model. | `research-idea init "TOPIC" --project ./research-projects/my-idea` |
| `start` | Configure a topic and materials, then run; use chat for interactive discussion pauses. | `research-idea start "TOPIC" --project ./research-projects/my-idea` |
| `web` | Open the local research workbench, sharing conversations, papers and checkpoints with the CLI. | `research-idea web`<br>`research-idea web --projects ./research-projects --port 8770` |
| `run` | Start or continue using project settings; --replan reconsiders directions from current materials. | `research-idea run --project ./research-projects/my-idea` |
| `resume` | Resume from successful checkpoints; interactive pauses still require /continue in chat. | `research-idea resume --project ./research-projects/my-idea` |
| `add` | Import paper files without immediately calling a model to read them. | `research-idea add --project ./research-projects/my-idea paper.pdf notes.md` |
| `search` | Search and save paper records; --full-text also attempts to download full texts. | `research-idea search "multi-agent collaboration" --project ./research-projects/my-idea --limit 10 --full-text` |
| `venues` | List supported conferences, classifications, presets, and sources. | `research-idea venues` |
| `status` | Inspect project stage, task status, and budget usage. | `research-idea status --project ./research-projects/my-idea` |
| `inspect` | Inspect papers, evidence, or legacy candidates; --events shows events, --paper-card reads a given paper’s analysis. | `research-idea inspect --project ./research-projects/my-idea --events` |
| `export` | Re-export saved reports without new research calls. | `research-idea export --project ./research-projects/my-idea --output ./results` |
| `doctor` | Check model CLIs, PDF tools, and optional project configuration without model requests. | `research-idea doctor` |
| `skills` | Manage local research skills using the four subcommands below. | `research-idea skills --help` |
| `skills list` | List discovered local skills; --root adds a discovery directory. | `research-idea skills list` |
| `skills show` | Read one skill’s guidance text. | `research-idea skills show /path/to/SKILL.md` |
| `skills use` | Replace the project’s selected local skills; accepts several and does not run their scripts. | `research-idea skills use --project ./research-projects/my-idea /path/to/SKILL.md` |
| `skills clear` | Clear extra selected skills while preserving the built-in-skill setting. | `research-idea skills clear --project ./research-projects/my-idea` |
| `demo` | Run an offline demonstration with synthetic materials and no real model. | `research-idea demo --project ./research-projects/demo` |

### Command-line options and project configuration

| Option | Purpose |
| --- | --- |
| `--no-update` | Skip the startup update for this CLI, `chat`, `launch` or `web` session |
| `--project PATH` | Project directory for configuration, materials, conversation, and checkpoints |
| `--output PATH` | Output parent directory; the generated folder is always named `idea-TIMESTAMP` |
| `--backend codex --model MODEL_ID` | Select the backend and model |
| `--reasoning-effort high` | Set Codex or DeepSeek reasoning effort. `inherit` uses the backend default. |
| `--agent-model ROLE=BACKEND:MODEL[@EFFORT]` | Repeat once per override. Use `--agent-model score=inherit` to clear a scoring override. |
| Positional topic / `--topic-file ./brief.txt` | Supply a topic directly or through a UTF-8 file; choose one |
| `--papers ./papers paper.pdf` | Import PDF, TXT, Markdown, paper JSON, or a directory |
| `--constraints "Resource constraints"` | Record equipment, time, data, and other constraints |
| `--team-mode single` / `--team-mode groups` | Select a single research group or a joint defense. Supply `--max-calls` and `--max-seconds` to cap the active mode. |
| `--group-parallelism 3` | Limit simultaneous independent model calls in multi-group mode. This does not change how many groups the lead selects. |
| `--multi-agent` / `--no-multi-agent` | Enable or disable independent brainstorming, reviews and automatic scoring. New projects default to enabled. |
| `--literature-preset ai-recent` | Use recent conferences and CS arXiv |
| `--date-mode rolling --strategy-months 12 --novelty-months 6` | Set rolling arXiv windows; conference date policy is separate |
| `--conference-policy latest` / `--conference-policy window` | Use the latest public conference edition or filter by the date window |
| `--since YYYY-MM-DD --until YYYY-MM-DD` | Set fixed dates, also applied to conferences unless `--conference-policy latest` is explicit |
| `--venues ACL COLM` / `--arxiv-categories cs.CL cs.AI` | Select conferences or arXiv categories |
| `--max-papers` / `--max-candidates` | Set the background body-reading ceiling and number of priority problems |
| `--max-calls` / `--max-seconds` / `--timeout-s` | Set call and time limits |
| `--skill /path/to/SKILL.md` | Add a local skill; repeatable. Built-in skills load by task stage |
| `--no-search` | Use existing materials without online search |
| `--setup-only` | Save configuration and import materials without calling a model |

Additional search, import, and management options:

| Option | Purpose and applicable command |
| --- | --- |
| `--source` / `--search-source` | Choose arxiv, openalex, or hybrid; --search-source is an alias on research-run commands. |
| `--search-results-per-query 20` | Maximum metadata records per query, not the number of full texts to read. |
| `--cs-only` / `--no-cs-only` | Enable or disable the CS-field restriction; venue filters remain separate. |
| `--fetch-full-text` / `--no-fetch-full-text` | Persist whether full texts are retrieved automatically; enabled by default. |
| `--codex-bin PATH` / `--codex-profile NAME` | Choose the Codex executable or an existing configuration profile. |
| `--skill-root PATH` / `--no-builtin-skills` | Add a local skill discovery directory, or disable built-in skills; --skill-root is repeatable. |
| `--replan` | run/resume: reconsider directions from current materials while preserving conversation. |
| `--kind full_text` / `--kind abstract` / `--kind notes` | add: identify imported content as paper full text, an abstract, or notes. |
| `--limit 10` / `--full-text` | search: limit returned records and optionally attempt full-text downloads. |
| `--events` / `--paper-card` | inspect: view events or the analysis card for a supplied paper ID; mutually exclusive. |
| `--root PATH` | skills list/show/use: additional skill discovery directory; repeatable. |

These tables combine options from different commands. Check `research-idea start --help` or `research-idea chat --help` for each command's supported options. Settings are stored in the project's `research.toml` and reused by `resume`. For example:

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

Use `/output` to inspect the result location at any time. Successful tasks can be cached. Changing only the output location does not trigger new model calls; changes to materials or relevant research settings invalidate the corresponding cached work. See [advanced usage](docs/advanced-usage.md) for import formats, skill selection, citation handling, and recovery details.

## 6. Models and backends

**Choose how models are shared.** The project lead (`main`) handles conversation, shared research, final selection and writing. Each central role can override the project model. Each team can set a different lead and override any member individually.

| Role | What it checks |
| --- | --- |
| `brainstorm` | Independent ideas at the start and a cross-group review after the roundtable |
| `g1-lead` | Group 1’s argument, revision, questions to all other teams and defense |
| `g1-brainstorm` | A separate account of the same question without seeing the draft |
| `g1-evidence` | Access to signals and the assumptions that could invalidate them |
| `g1-value` | Importance of the question and consequences of a good answer |
| `g1-critic` | Competing explanations and ways to tell them apart |
| `g1-score` | Independent assessment of the revised local claim |
| `g1-reader` | Closest work and any focused search, screening and reading needed |
| `prior` | How far the closest work has already gone |
| `evidence` | Whether you can obtain the evidence needed to answer the question |
| `value` | What the answer would change |
| `alternative` | Which competing explanation could change the selection |
| `score` | Quality of the finished claim, plus initial proposals in groups mode |

Replace `g1` with `g2` through `g5`. An unused seat costs nothing. In **设置 → 成员与模型** or the `/agent` menu, choose the central group or one team, then a member. Use models available through your own accounts.

```text
/agents groups
/agent brainstorm claude sonnet
/agent g1-lead codex gpt-6.1-sol high
/agent g2-critic claude sonnet
/agent g2-reader codex gpt-6.1-sol high
/agent g5-score claude sonnet
/agents
```

`/agent score inherit` restores the lead model for scoring. `/agents off` keeps your choices for later. With a finished idea, `/score` shows the saved assessment and `/score run` applies a new scoring choice without rerunning the research. Changes apply to future calls. The roles share the project's time and call limits. Each chosen provider receives its role’s materials and handles billing for its calls.

| Backend | Model selection | Authentication and requirements |
| --- | --- | --- |
| **Codex CLI**: `--backend codex` | `--model MODEL_ID` or `/model`; omitted values inherit the Codex configuration | Uses the local Codex sign-in and supports project-specific reasoning effort |
| **Claude Code CLI**: `--backend claude` | `--model MODEL_ID`; omitted values inherit the Claude CLI configuration | Uses the local Claude sign-in; requires a CLI version supporting the adapter's arguments |
| **OpenAI API** (`openai`) | Choose a chat model with strict structured output | `OPENAI_API_KEY` |
| **Anthropic API** (`anthropic`) | Choose a model with native structured output | `ANTHROPIC_API_KEY` |
| **DeepSeek API** (`deepseek`) | Choose a text model with JSON mode | `DEEPSEEK_API_KEY` |
| **Project API** (`api`) | Uses your existing OpenAI-compatible or Anthropic endpoint | `api_key_env` from `research.toml` |

Set the relevant variables **before** launching the CLI or Web service. For a custom connection, see [backend configuration](docs/advanced-usage.md#backend-configuration).

### Codex model and reasoning effort

```bash
research-idea chat --project ./research-projects/my-idea \
  --backend codex --model gpt-6.1-sol --reasoning-effort high
```

Use `/model` and `/reasoning` inside the window to change these settings. Accepted values are `none/minimal/low/medium/high/xhigh/max/ultra`; actual support depends on the selected model and CLI. `inherit` uses the existing setting. These overrides affect only calls from the current project, not the global Codex configuration.

`/models` reads the current provider's directory. Codex uses its local catalog, Claude Code offers common aliases, and API connections request their models endpoint. Availability and structured-output support depend on the account and model. `/account` checks the lead connection and the local prerequisites for assigned roles.

Add `--codex-profile research` to use an existing Codex profile, or `--codex-bin /path/to/codex` to choose the executable. Codex manages authentication; Research-idea does not copy sign-in files or display secret keys.

**You can keep MCP tools enabled in your normal Codex setup.** Research-idea automatically disables inherited MCP servers for its own inference calls and verifies the temporary setting before sending research materials. Your regular Codex configuration, tools, and sign-in remain unchanged; a separate profile or launch wrapper is not needed. Literature retrieval stays with the research controller. If an older Codex CLI cannot apply the setting, update that CLI and retry.

### API configuration

In your project's `research.toml`:

```toml
backend = "api"
api_provider = "openai-compatible"
base_url = "https://api.openai.com/v1"
api_key_env = "RESEARCH_API_KEY"
model = "YOUR_SUPPORTED_MODEL_ID"
reasoning_effort = ""
max_output_tokens = 8192
api_max_tokens_field = "max_completion_tokens"
```

Set `RESEARCH_API_KEY` in your terminal environment, then run `research-idea chat --project PROJECT_DIR` or `research-idea run --project PROJECT_DIR`. The key is read from the environment; the configuration file stores only its variable name.

For the native Anthropic API, change `api_provider` to `anthropic`, `base_url` to `https://api.anthropic.com/v1`, and `api_key_env` to `ANTHROPIC_API_KEY`, then choose the corresponding model ID. See [backend configuration](docs/advanced-usage.md#backend-configuration) for protocol details, CLI compatibility, and local services.

For development, run `PYTHONPATH=src python -m unittest discover -s tests -v`. The automated test matrix covers Python 3.11, 3.12, and 3.13.

## 7. Documentation

Every guide has an English default and a Simplified Chinese version. The language switch at the top of each page opens its counterpart.

| Guide | Contents |
| --- | --- |
| [Research groups and joint defenses](docs/teams.md) | What each role sees, who answers whom and how the call budget works |
| [Web workbench](docs/web-workbench.md) | Browser controls, attachments, discussion, settings, and recovery |
| [Advanced usage](docs/advanced-usage.md) | Installation, paper imports, skills, backend protocols, and budgets |
| [Research workflow](docs/workflow.md) | Broad reading, problem discovery, two discussions, and final framing |
| [Architecture](docs/architecture.md) | Modules, persistent state, conversation memory, and context handling |
| [Discussion evaluation](docs/discussion-evaluation.md) | Optional multi-turn evaluation and what it checks |
| [Design influences and sources](docs/sources.md) | Open-source ideas and interface references |
| [Changelog](CHANGELOG.md) | Release history and upgrade notes |
| [Archived Web preview](docs/web-preview/README.md) | Historical interface design; use the Web guide for current behavior |
