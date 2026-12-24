# From an idea to a method

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](method.zh-CN.md)

The original research discussion still ends with a short idea. Start this optional stage when you want to know **how the idea could work**. You can also bring an existing idea. The output is a proposal, with no implementation, experiment run or manuscript.

## Using the web workbench

Open **继续构思技术方案** on an idea, or **我已有 Idea** in a blank chat. Use **只保存 Idea** to save without a model call. The lead automatically clarifies what the result should be, when it is needed, which inputs exist at that point and why the intermediate process could help. This adds no user checkpoint.

Open **技术方案** to discuss a specific step. The main chat remains available for the research question. The card opens with the core idea, pairs a short question with each technical answer and explains what distinguishes the approach from prior work. Expand it for the saved idea, the reasons behind each challenge, calculations, sources, objections, responses and independent feedback.

## In the terminal

After completing an idea, enter these commands in the interactive window as needed.

| Command | Effect |
| --- | --- |
| `/confirm` | Save a version of the idea without model calls. |
| `/confirm new IDEA` | Save an existing idea in a blank chat. |
| `/method` | Save the idea if necessary, then design, resume, or read a completed method. |
| `/method new IDEA` | Go directly from a supplied idea to a design in an empty conversation. |
| `/method FEEDBACK` | Revise the affected steps of the current method. |
| `/method detail` and `/method history` | Read calculations and prior revisions without model calls. |

For a one-shot command, replace the quoted text with your claim. The first call develops the method. The second revisits a specific concern.

```sh
research-idea method --project ./research-projects/my-method --idea "My research claim"
research-idea method --project ./research-projects/my-method --feedback "Check how the second step obtains its inputs" --detail
```

`--save-only` skips all model turns. Give corrections through `--feedback` or ordinary method discussion. The system updates the affected definitions and preserves the rest. `--papers` accepts files and directories for this stage. New material triggers a method revision and preserves the saved idea. An original supplied after an abstract gets a fresh reading. Reimporting the same full text costs no additional calls. Use `--no-search` to skip new metadata searches and `--no-fetch-full-text` to disable body downloads. Check the saved idea version, method revision and pending work with `research-idea status --project ./research-projects/my-method`. The detailed view also lists the requested model, effort and Fast setting at each design step. Pass `--detail` for the expanded view. The command writes progress to stderr and a JSON result with file paths to stdout.

If a provider runs out of quota during a design, you can switch models for the remaining work. Use `--keep-completed` on the first command that changes the model for an interrupted revision. The controller rechecks the same inputs, prompt version, skills, schema and references before reusing each result. The detailed view credits the original model. Explicit role assignments still take priority. To have the independent author follow the new main model too, include `--agent-model brainstorm=inherit`.

```sh
research-idea method --project ./research-projects/my-method --backend codex --model YOUR_MODEL_ID --agent-model brainstorm=inherit --keep-completed
```

## How the design is developed

1. **Keep the endpoint in view.** The saved claim, motivation, constraints and user notes travel with a short definition of the technical concept. It records which information would exist when an answer is required. The research question determines what counts as an improvement.
2. **Identify one or two bottlenecks.** Trace each one to the motivation and the strongest existing response. Name what capability is missing before choosing a technique.
3. **Read across fields.** Each initial question can select up to two originals. The literature reviewer checks which operations are missing, then searches up to four other fields separately using their terminology. Weak or duplicate results trigger an alternate query. One joint screen considers up to eight new leads per field and can select one original per field. The reviewer traces up to five useful operations to specific passages, compares their assumptions and explains what must change. Both designers receive the same evidence. Open the details to see the searches, why a paper was selected and whether its full text answered the question.
4. **Compare independent designs.** With agents enabled, a minimal design and another approach are written independently from the same material. A reviewer compares the underlying interpretations without author names. A technical reviewer sees the choice without the comparison rationale and traces each input, calculation and output, including whether a training signal could actually be used at decision time.
5. **Revise where it matters.** Objections from either reviewer can trigger targeted reading, redesign and another review. An independent assessor compares the resulting capability with the saved goal and the strongest simpler alternative. If the goal changed, the lead gets one realignment pass. An unresolved mismatch stays visible on the card. Reviews are qualitative judgments, not experimental evidence.

A local change can keep other sections unchanged. The shared project budget includes reading, design, review, repairs and retries. A fresh team design uses eight model calls before reading, revisions and retries. `--no-multi-agent` keeps clarification, a single design and its technical check, with five base calls. With online full-text discovery enabled, the coverage check and combined screening add up to two model calls before reading more papers. A local edit without a new query reuses the findings.

## Literature and memory

New technical searches have a separate rolling six-calendar-month window ending on the design date. They use official proceedings, OpenAlex and Crossref. The [venue list](../src/research_idea/method_sources.py) combines the project's CCF-A AI and CORE A* catalogs with a named journal shortlist. Papers in the ACM series for data management, software engineering, programming languages and performance modeling retain their journal names. Membership in a series does not establish presentation at a particular conference. The publication date must be in range. Month-only records count if the entire month fits. A year alone or a preprint upload date cannot establish eligibility. Older sources and user materials can inform the background and comparison. Technical transfers require eligible full-text evidence. Search coverage depends on metadata accuracy, access and index availability.

Each accepted idea has a versioned Markdown and JSON snapshot in the output directory. The project retains the full correction history and method versions in SQLite. The next turn gets the goal, current definition, durable requirements, recent decision and relevant earlier objections. Omitting a requirement from a new summary does not revoke it. A withdrawal must refer to the original requirement and quote the new correction. A changed idea or corrected concept gets its own design context. Reports contain the current method and its supporting records.

## Models and roles

Use **设置 → 成员与模型** or `/agent` to assign different providers. An unassigned role inherits the lead. Independent authors use separate calls and can use the same model.

| Role | Method responsibility |
| --- | --- |
| `main` | Clarify the concept, build a minimal route and assemble the final design. |
| `value` | Derive challenges from the research motivation. |
| `prior` | Check the coverage of the first search, locate cross-field sources and compare operations and conditions. |
| `brainstorm` | Develop an independent alternative and rethink a contested step. |
| `alternative` | Compare designs, novelty and simpler explanations. |
| `evidence` | Challenge missing inputs and replay revised calculations. |
| `score` | Assess alignment, depth, feasibility and the most consequential assumption. |

For [Antigravity CLI](https://antigravity.google/docs/cli/headless/), install a version of `agy` with headless structured output. Sign in using `agy login` and check `agy models`. In Research-idea, use `/models antigravity`, then `/agent main antigravity default` or choose a listed model. To assign only the review to another provider, use `/agent evidence codex default` and `/agent score codex default`. In batch mode the equivalent options are `--backend antigravity --agent-model evidence=codex:default --agent-model score=codex:default`. Each provider sees its assigned material and bills according to that account. No account files belong in this repository.

Enable **Codex Fast 加速** in member settings or use `--codex-fast` to request [Fast](https://developers.openai.com/codex/speed) for all Codex roles in this project. Reasoning effort stays the same. This can increase usage. `--no-codex-fast` restores the local default.

## Design influences

The coverage check adapts multi-angle search from [ARIS idea creation](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/idea-creator/SKILL.md) and the search gap review in [Supervisor deep research](https://github.com/HKUSTDial/Supervisor-Skills/blob/main/skills/deep-research/SKILL.md). The [ARIS refinement workflow](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep/blob/main/skills/research-refine/SKILL.md) and [Supervisor Skills](https://github.com/HKUSTDial/Supervisor-Skills) informed the objection and revision cycle. The project’s own [method guidance](../src/research_idea/builtin_skills/research-idea-build-mechanism/references) connects the goal, obstacle, mechanism and technical contribution. External skill installations are optional.
