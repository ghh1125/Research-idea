# Research roles and saved discussions

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](teams.zh-CN.md)

A new project uses a single team. Choose **设置 → 成员与模型** or `/agents off` to work with only the lead. Use `/agents on` to re-enable the team. Multi-group launches are paused. Saved roundtables remain available.

## How does one team work?

1. **Independent ideas.** The lead starts with your goal and the main approaches. The other author sees your goal, corrections and sources, including results underused in the first synthesis. Each writes a proposal without reading the other draft.
2. **Direction discussion.** Revise topics in ordinary language. Click **继续** or enter `/continue` to proceed.
3. **Study the questions.** The lead develops each question, consults four reviewers and checks pivotal sources.
4. **Problem discussion.** Ask how the evidence supports the motivation or change the choice. Continue to write the claim and get an independent score.

## What do the seven members do?

| Active role | Equivalent in archived group 1 | Responsibility |
| --- | --- | --- |
| `main` | `g1-lead` | Clarify the original goal, compare possible questions and explain the final choice. |
| `brainstorm` | `g1-brainstorm` | Read the source material and propose another perspective independently of the lead. |
| `prior` | `g1-reader` | Compare the closest existing work, its evidence and the conditions under which it applies. |
| `evidence` | `g1-evidence` | Explain how to obtain the key information and when it could mislead. |
| `value` | `g1-value` | Identify what decision would change if the question were answered. |
| `alternative` | `g1-critic` | Test a competing explanation against the other reviews. Find a condition where the explanations predict different outcomes. |
| `score` | `g1-score` | Independently assess the final claim for importance, novelty, reasoning and tractability. |

These roles share the initial literature search and can use different models. Group identifiers in the second column help interpret saved discussions. Only the first column is configurable.

## Reading an archived roundtable

**Team leads run the exchange.** Each sees the revised claims and supporting material. Each asks one question of every other lead. All questions are collected before anyone answers. A lead gets the local scorer's strongest objection and its incoming questions. It explains what changed or held up and which assumption remains. Leads cannot see the other replies while preparing their own. With one active team, the lead addresses the local objection directly.

**The central group listens first.** Its independent author can flag one exchange that implies a new prediction. Each of the two leads sees the same exchange, evidence and original claims, then suggests a correction, a counterexample and an observable signal without seeing the other's edits. A weak link ends there. A surviving question goes to the four central reviewers alongside all the original questions. The chair states what the new idea adds, where it is weaker than the best original and why one deserves priority. This creates no extra team or approval step.

## What stays in memory?

- The project keeps the conversation, source passages, research decisions, reviews and original replies in SQLite. It records revisions and the message behind a user correction. A request just for this reply expires. A discussion preference expires when you advance. Durable research corrections continue through scoring.
- The tasks that use a focused literature view receive the paper index and intact cited passages. Additional passages rotate across sources. Metadata alone cannot establish overlap. A claim based on inference stays distinguishable from an observation.
- At the first pause, ask why the lead set a proposal aside. At the second, ask which paper or reviewer changed the choice.
- Replacing a question detaches its earlier defense from the current claim. If the project starts a fresh cycle, an explicit question about the **previous roundtable** can recall its archived conclusions as history. Use `/memory` and `/history keyword` to inspect the project. The full archive is larger than the input to any one task.

## How to inspect or change the team

Click an avatar to read that member’s work. Under **设置 → 成员与模型**, set each member’s model, effort and individual limits. The activity log shows who received feedback sent to the lead.

In the terminal run `research-idea`. Type these commands inside the conversation as needed.

```text
/agents on
/agent
/agent brainstorm
/agent score
/agent score inherit
/why brainstorm
/why prior
/why
```

An unassigned member uses the lead’s model. Changes apply to future calls. Each selected provider receives the materials for its assigned role and may charge for use.

## Costs and stopping

New projects default to **200 calls and 300 minutes**. Model calls for discussion, reading, retries and repairs share the budget. A legacy project resumes with one team and keeps its accumulated usage. If it had a stricter positive limit, that limit still applies.

```text
/budget max_calls 100
/budget max_seconds 10800
```

Set positive limits. Stop from the Web app or press Ctrl+C during a CLI run. Completed tasks can be reused. Individual timeouts and retry limits still apply.

See [Web controls](web-workbench.md), [model and budget examples](advanced-usage.md), [implementation](architecture.md) and [how to compare effectiveness](discussion-evaluation.md).

## Roles during method design

When you choose **继续构思技术方案**, the lead checks the goal internally. Existing role settings carry over to challenge discovery, transfer, independent design, critical review and assessment. [See the mapping and commands](method.md). Different local CLIs such as Antigravity and Codex can handle design and review.
