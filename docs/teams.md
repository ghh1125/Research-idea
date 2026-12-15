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
| `score` | `g1-score` | Assess importance, novelty, reasoning and tractability. The central scorer evaluates opening proposals in groups mode and the final claim. |

The roles are separate model tasks that can use the same model or different providers. They share the initial literature search. Teams are assigned to the confirmed directions, so empty slots incur no calls. At the opening, all five assessments are independent. In the local and final reviews, the first three reviewers work independently. The fourth reads their arguments.

## Does the central group intervene at the roundtable?

**Team leads run the exchange.** Each sees the revised claims and supporting material. Each asks one question of every other lead. All questions are collected before anyone answers. A lead gets the local scorer's strongest objection and its incoming questions. It explains what changed or held up and which assumption remains. Leads cannot see the other replies while preparing their own. With one active team, the lead addresses the local objection directly.

**The central group reviews the completed exchange.** The independent author looks for a connection or shared blind spot. The four reviewers and the chair check all questions and replies against the sources. The chair has to account for the alternatives. The local marks remain separate. The central scorer evaluates the finished claim without seeing earlier marks or the selection pitch.

## What stays in memory?

- The project keeps the conversation, source passages, research decisions, reviews and original replies in SQLite. It records revisions and the message behind a user correction. A request just for this reply expires. A discussion preference expires when you advance. Durable research corrections continue through scoring.
- The tasks that use a focused literature view receive the paper index and intact cited passages. Additional passages rotate across sources. Metadata alone cannot establish overlap. A claim based on inference stays distinguishable from an observation.
- At the first pause, ask why the lead kept or set aside a proposal. At the second, ask **“What changed for group 5 after the roundtable?”** The model gets the current positions and both sides of that team's exchanges. Ask about **all groups** for all exchanges. A composite choice retains the original arguments behind it.
- Replacing a question detaches its earlier defense from the current claim. If the project starts a fresh cycle, an explicit question about the **previous roundtable** can recall its archived conclusions as history. Use `/memory` and `/history keyword` to inspect the project. The full archive is larger than the input to any one task.

## How to inspect or change the team

In the Web app choose **多课题组** below the input and open **教室**. Click any of the seven members in a colored area to read the contribution or select **调整模型**. Click the central roundtable for the recommendation and all exchanges. Click one lead at the table for the questions that person asked and received.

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

Single mode defaults to **200 calls and 300 minutes**. Multiple groups have **no default total call or time limit**. Set caps in **设置 → 预算与存储** or use the commands below while in groups mode.

```text
/budget max_calls 100
/budget max_seconds 10800
```

Use 0 for an unlimited group setting. Switching modes preserves cumulative usage. Stop from the Web app or press Ctrl+C during a CLI run. Successful tasks can be reused. Individual timeouts and retry limits still apply.

See [Web controls](web-workbench.md), [model and budget examples](advanced-usage.md), [implementation](architecture.md) and [how to compare effectiveness](discussion-evaluation.md).
