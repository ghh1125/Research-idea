# Research groups and joint defenses

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](teams.zh-CN.md)

Choose **single** for everyday discussions. Choose **groups** when several plausible explanations deserve separate arguments. Choose before starting to include the opening review. Both modes end with a short research claim and an optional detailed report.

## Who decides how many groups to form?

The lead decides which directions deserve separate teams. The maximum is **five**. An important, focused question can stay with one team. You can correct the interpretation, merge ideas or add a missing direction before approving the assignment.

1. **Independent ideas.** The lead starts with your goal and the main approaches. The other author sees your goal, corrections and sources, including results underused in the first synthesis. Each writes a proposal without reading the other draft.
2. **Opening review in groups mode.** Four reviewers and a scorer each consider the entire anonymized slate. The lead sees reasons and consequences without the marks. It explains what to keep, combine or set aside. A similar title prompts closer reading. Overlap depends on the research question, conditions, mechanism and actual contribution.
3. **Direction discussion.** Revise topics in ordinary language. Click **继续** or enter `/continue` to proceed. Switching to groups here preserves the opening work. It does not rerun the initial review.
4. **Study the questions.** In single mode the lead develops each question, consults four reviewers and checks pivotal sources. In groups mode each confirmed direction has its own seven roles. They work separately until each team has revised and assessed its argument.
5. **Roundtable and selection.** In groups mode each lead questions the others and defends its own case. The central group reads the exchange afterward. The project lead explains the recommendation and what would change it.
6. **Problem discussion.** You can challenge the motivation, ask what a paper really showed or change the choice. Continue to write the claim and get a separate assessment. The default output ends at the idea.

## Who does what?

| Central group | Team 1 | Responsibility |
| --- | --- | --- |
| `main` | `g1-lead` | Explain why the problem follows from the goal, develop the claim, revise and defend it. The central lead assigns topics and makes the final recommendation. |
| `brainstorm` | `g1-brainstorm` | Propose a different explanation independently. After the roundtable, the central author checks what all groups might have missed. |
| `prior` | `g1-reader` | Compare the strongest existing response and its conditions. The local reader can plan a search and read up to two relevant sources for the question. |
| `evidence` | `g1-evidence` | Explain how to obtain the key information and when it could mislead. |
| `value` | `g1-value` | Identify what decision would change if the question were answered. |
| `alternative` | `g1-critic` | Test a competing explanation against the other reviews. Find a condition where the explanations predict different outcomes. |
| `score` | `g1-score` | Assess importance, novelty, reasoning and tractability. A local scorer sees its group's alternative explanation and how to distinguish it. The central scorer reviews opening ideas and the final claim. After completion, `/score compare` optionally compares all pre-defense claims in one additional call. |

The roles are separate model tasks that can use the same model or different providers. They share the initial literature search. Teams are assigned to the confirmed directions, so empty slots incur no calls. At the opening, all five assessments are independent. In the local and final reviews, the first three reviewers work independently. The fourth reads their arguments.

## Does the central group intervene at the roundtable?

**Team leads run the exchange.** Each sees the revised claims and supporting material. Each asks one question of every other lead. All questions are collected before anyone answers. A lead gets the local scorer's strongest objection and its incoming questions. It explains what changed or held up and which assumption remains. Leads cannot see the other replies while preparing their own. With one active team, the lead addresses the local objection directly.

**The central group listens first.** Its independent author can flag one exchange that implies a new prediction. Each of the two leads sees the same exchange, evidence and original claims, then suggests a correction, a counterexample and an observable signal without seeing the other's edits. A weak link ends there. A surviving question goes to the four central reviewers alongside all the original questions. The chair states what the new idea adds, where it is weaker than the best original and why one deserves priority. This creates no extra team or approval step.

**Outside input.** In the Web app, use **主研分派** when the lead should decide who needs a message. **主研究者** addresses the central lead, **第 1 组** addresses one team, and **所有组** includes the central group and remaining team discussions. These notes affect future eligible turns within this stage. A receipt means the model received the note, not that it agreed. An ongoing call, a source extraction or an independent score is left alone. Use regular discussion at a pause for a correction that should persist.

## What stays in memory?

- The project keeps the conversation, source passages, research decisions, reviews and original replies in SQLite. It records revisions and the message behind a user correction. A request just for this reply expires. A discussion preference expires when you advance. Durable research corrections continue through scoring.
- The tasks that use a focused literature view receive the paper index and intact cited passages. Additional passages rotate across sources. Metadata alone cannot establish overlap. A claim based on inference stays distinguishable from an observation.
- At the first pause, ask why the lead kept or set aside a proposal. At the second, ask **“What changed for group 5 after the roundtable?”** The model gets the current positions and both sides of that team's exchanges. Ask about **all groups** for all exchanges. A composite choice retains the original arguments behind it.
- Replacing a question detaches its earlier defense from the current claim. If the project starts a fresh cycle, an explicit question about the **previous roundtable** can recall its archived conclusions as history. Use `/memory` and `/history keyword` to inspect the project. The full archive is larger than the input to any one task.

## How to inspect or change the team

In the Web app select **多课题组** inside the seminar room. Click an avatar or a team to inspect the discussion. The roundtable shows questions, answers and the decision on any joint idea. Open **设置 → 成员与模型** for each member’s model, effort and optional individual limits. The activity log records who did what and where user input was delivered.

In the terminal run `research-idea`. Type these commands inside the conversation as needed.

```text
/agents groups
/agent
/agent g1-lead
/agent g5-score
/agent g5-score inherit
/why brainstorm
/why prior
/why g1
/why joint
/why
```

Replace `g1` with any slot through `g5`. A local member follows its team lead by default. Each team lead and each central member initially follow the project model. Changing assignments affects future calls. Each selected provider receives the materials for its assigned role and may charge for use.

## Costs and stopping

| Confirmed directions | Single group | Multiple groups | Questions and replies at the roundtable |
| --- | ---: | ---: | ---: |
| 1 | 11 | 25 | Local objection only |
| 2 | 12 | 36 | 2 pairs |
| 3 | 13 | 46 | 6 pairs |
| 4 | 14 | 56 | 12 pairs |
| 5 | 15 | 66 | 20 pairs |

These are core reasoning calls with both modes enabled from the start, no cache hits and one final assessment. Single mode uses ten shared calls and one per direction. Multiple groups use eight opening calls and eight closing calls. Each team uses eight calls to develop and assess its claim, then one to ask all peers and one to answer all peers. One team skips the peer questions. Intent, literature work, discussion turns, repairs and retries are extra.

If a joint question is proposed, add three calls for the two leads and synthesis, even if the question is later withdrawn. Automatic routing costs one call per batch. Direct addressing costs no routing call.

Single mode defaults to **200 calls and 300 minutes**. Multi-group mode defaults to unlimited total calls and time. Expand **个人上限** for a member's own call and model-time limits. Zero means no separate limit. The project budget still applies to the whole study.

Multi-group mode can run up to **three independent requests at once** by default. Abstract batches, background reading, opening reviews, separate teams, questions and defenses can overlap within each stage. Searches that update the shared source list run in order. All questions arrive before any defense begins. The panel's alternative explanation follows the first three reviews.

Two members working for one minute each use two calls and about one minute of project time. Each member uses one minute of their own limit. If your provider rate-limits requests, try `/budget group_parallelism 2` or set it to 1 for sequential work. The range is 1–5. Changing this number preserves completed work. To resume a stopped run in the CLI, enter `/run`.

```text
/budget max_calls 100
/budget max_seconds 10800
```

Use 0 for an unlimited group setting. Switching modes preserves cumulative usage. Stop from the Web app or press Ctrl+C during a CLI run. Successful tasks can be reused. Individual timeouts and retry limits still apply.

See [Web controls](web-workbench.md), [model and budget examples](advanced-usage.md), [implementation](architecture.md) and [how to compare effectiveness](discussion-evaluation.md).
