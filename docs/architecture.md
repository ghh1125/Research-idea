# Architecture and current scope · v3.0.0

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](architecture.zh-CN.md)

The Python CLI and web workbench share search, reading, discussions and checkpoints in SQLite. The research claim remains the default result. [Optional method design](method.md) has separate state and runs on request.

## Modules

| Module | Responsibility |
| --- | --- |
| `cli.py` / `chat.py` / `chat_worker.py` | Batch and interactive interfaces, isolated workers, commands, and event presentation |
| `idea_archive.py`, `method_memory.py` | Immutable ideas, internal definitions and source-linked corrections |
| `method_workflow.py`, `method_protocol.py`, `method_trace.py` | Independent designs, signal checks, challenges, revisions and blind assessment |
| `method_sources.py`, `method_reading.py` | Six-month publication window and focused reading of operations and assumptions |
| `method_command.py`, `method_view.py` | Batch entry, interactive cards and full reports |
| `question_workflow.py` | Main workflow, two discussion checkpoints, confirmation, recovery, and final research proposition |
| `problem_discovery.py` | Direction exploration, independent analysis, and comparison handoffs |
| `problem_dialogue.py` | Direction/problem discussion, incremental revision, atomic conversation and research-version commits |
| `problem_revision.py` | Track which arguments depend on a correction and refresh current reasons, notes and report data |
| `problem_reviews.py` | Align three independent opinions and a cross-examination with each question and its sources |
| `idea_score.py` | Assess the delivered idea in a separate context and bind the result to this version |
| `discussion_sources.py` | Bounded search and follow-up reading for specific questions, saved selections, and recovery |
| `focused_reading.py` | Passage selection prioritizing the current question and explicit identifiers; contiguous text and locations |
| `research_context.py` | Source views, compact run records, and reversible deduplication of model inputs |
| `conversation.py` | Original history, active requirements, earlier-message retrieval, stage scope, and migration |
| `memory_scope.py` | Correcting the lifetime of local presentation requirements from the user's original words, including older conversations |
| `discussion_focus.py` | Validation, display, and continuation of one optional follow-up question, separate from user decisions |
| `discussion_changes.py` | Comparing committed drafts and notes to display actual changes |
| `controller.py` | Source and model tasks, structure/citation validation, caching, and budgets |
| `paper_reading.py` / `claims.py` | Chunked reading, nine-dimension paper cards, and connections between author claims and results |
| `literature.py` / `venues.py` / `fulltext.py` | Academic indexes, conference sources, public full-text retrieval, and deduplication |
| `schema.py` / `prompts.py` / `local_skills.py` | Task schemas, research guidance, and task-specific skill loading |
| `store.py` / `report.py` / `presentation.py` | Persistence, Markdown/JSON export, and readable presentation |
| `agent_models.py` and `backends/` | Role mapping and Codex, Antigravity, Claude Code, OpenAI, Anthropic, DeepSeek and custom API connections |

## Main workflow

`make_prompt` calls `compact_task_payload` only during problem discovery, discussion, and final framing. Long research records that are exactly identical share backward JSON pointer references. This does not summarize their meaning or truncate them by length; different conditions are not merged. Evidence and conversation memory remain inline. Storage, cache fingerprints, validators, and reports use the complete original payload; model output must retain the original complete structure. `expand_task_payload` verifies reconstruction for offline backends and tests without additional live model calls. This reduces duplication but does not guarantee that arbitrarily large evidence collections fit a model's context window.

Follow-up reading uses this turn's question for the corresponding paper, falling back to the original selection question only when there is no new one. Quoted search phrases remain intact. Explicit identifiers prioritize algorithm, section, figure, or table headings in the main text or appendices, followed by nearby passages and keyword windows. Selection remains bounded by `source_chars` and excludes bibliography entries. The locator version participates in the reading cache key so old selections are not reused. Quote validation remains restricted to the contiguous source windows actually supplied.

```mermaid
flowchart TD
    A[Research goal and user requirements] --> J[interpret_research: goals, hypotheses, and concern relationships]
    J --> B[Search, selection, and text reading]
    B --> C[explore_problems: directions and problem pool]
    C --> D[Discuss and revise directions]
    D -->|/continue| E[Independent analysis → targeted reading → affected-argument revision]
    E --> F[map: select, synthesize, or reframe a problem]
    F --> G[Discuss and revise the problem]
    G -->|/continue| H[frame_question: background, approaches, problem, motivation]
    D -.Specific information gap.-> R[Targeted search and reading, then update the reasoning]
    G -.Specific information gap.-> R
    R --> D
    R --> G
    H --> I[Research proposition and paper evidence]
    I -->|Further discussion| G
```

`Controller.run_questions` is the current CLI entry point. Older solution-generation functions and data structures remain for historical projects and compatibility reads. Current commands do not execute the `propose/develop/refine/review` method loop.

The question workflow shares an initial source snapshot and saves two discussion checkpoints. Independent ideation precedes the first one. Development and any targeted reading follow confirmation of the directions. The chair compares questions in `map`. After the problem discussion, `frame_question` receives the current arguments, including any relevant defense and corrections.

## Conversation transactions and memory

The user's original message is stored before a model call. `memory_updates` may cite only user messages actually supplied to the model. Updates support add/replace/remove, retaining inactive records and replacement relationships. The assistant reply, research version, memory, and successful-processing marker are committed together through `Store.set_many`.

Memory scopes are `turn`, `discussion`, and `research`. Length or formatting instructions for one reply default to `turn`; explicit lasting preferences and final-report requirements remain active. Local corrections affect presentation requirements only and check the source wording so a lasting research constraint in the same sentence is not accidentally shortened. `finish_turn` ends turn-scoped requirements on successful commit and marks them as used only for that turn in `last_turn_changes`. Older conversations receive the same correction when read, persisted on the next successful save; original messages remain unchanged. Expired records retain provenance but are excluded from `research_notes`.

`finish_turn` also computes and saves `last_turn_changes`: actual data differences in background, approach synthesis, problems and selections, note replacements, and discussion reasoning. It does not infer changes from the wording of the assistant reply. The worker emits an `update` event after commit; `/memory` can display the complete account. A reply without structured changes does not overwrite the problem draft.

Source follow-up is separately resumable work: plans, selected papers, and actual reading records are saved before generating the discussion reply. If the final model reply fails, the message remains pending; resending identical text reuses its original ID. Different new messages are retained as additional corrections without deleting earlier wording. Memory suggestions made before follow-up reading take effect only when the final post-reading reply commits.

History is not the same as current requirements. Model context combines active notes, source messages, recent messages, pending user messages, and relevant earlier content. Replaced requirements remain explicitly inactive. All original wording stays in SQLite; retrieval views can be bounded.

History retrieval uses three kinds of clues: this turn's query, the current problem, and the latest assistant reply. Direct matches take priority; other results alternate into the remaining slots, up to six user messages. Current-problem and assistant clues are each limited to 1,200 characters. Relevant clues locate contiguous excerpts in long messages without altering the originals. `retrieval_hints` identifies each clue's source; assistant clues are not added to the citable user-message set. Manual history searches do not expand implicitly.

`discussion_key` identifies a stage instance, while `kind` distinguishes direction and problem discussion; revision changes do not change the instance. `/continue` ends temporary requirements for the current instance only. Before replacing a checkpoint, older notes migrate to their original stage so temporary requirements do not leak into a new discussion.

## Research and source state

- Project states include `awaiting_direction_discussion`, `awaiting_problem_discussion`, `running`, `completed`, `interrupted`, `budget_exhausted`, and `blocked`.
- Checkpoints store `kind/state/revision/original/current/revisions/source_key/confirmed_revision`.
- `question_cycle` stores the step and interaction mode; `question_brief_provenance` records the version, confirmation source, and cache identifier used to frame the final text.
- User changes to sources or research scope invalidate and reopen discussion. Sources added by the controller's own follow-up remain within the same stage. Changing model or effort preserves selections but affects subsequent task caching.
- `judgments.py` renders the lead’s `assessment`, each `review_decision` and the scorer’s independent `assessment`. A merged or reframed question gets a fresh `scope_assessment`. Review findings share the paper references checked for that finding and add an `impact` label. The controller derives the source type, groups reviews by question ID and passes `focus_roles` to the alternative reviewer and targeted reading. The scorer sees neither prior confidence nor review priority.
- New reports use `schema_version: 22`. They retain papers, evidence, source scope, conversation, memory, review judgments and advisory scores. `brainstorm` records authors, initial proposals, origins, reasons and deferred ideas. `group_session` contains numbered teams, their model assignments and contributions in group mode. The brief includes a compact `idea_card`. Older briefs use a deterministic short view. Long reports are served on request.

Citation validation checks IDs, source locations, paper ownership, and actual quotations. Paper cards distinguish author claims, results, and analysis. Models may boldly infer new difficulties, but must not present those inferences as results already proved by a paper. An optional assessment is advisory and cannot veto a question.

## Budgets and recovery

Multi-group orchestration remains in the code for compatibility and offline tests. CLI and Web entry points only run one team. `load_config` applies finite limits to legacy projects. The following scheduling details describe the retained engine.

`model_jobs.py` schedules independent model calls in multi-group mode. The project owner advances each job, reserves attempts, fixes the input and feedback cutoff, validates replies and writes SQLite. Pool threads execute only provider requests and retry waits. Each subteam owns one slot throughout its local review. Batch results retain input order. A separate phase collects every question before starting defenses.

The project counts elapsed wall time. `agent_running` tracks each in-flight attempt by task ID, allowing individual member budgets and interrupted older projects to settle correctly. Reading batches for a member with a personal time cap run sequentially. Changing `group_parallelism` does not change task fingerprints or discussion choices.

`max_papers` controls initial reading slots; targeted work for a specific problem or discussion turn selects at most two papers. All work shares the project's call and runtime budgets. Text windows are additionally bounded by `source_chars` and chunk/follow-up limits. Successful calls are cached and failed tasks can resume. Waiting for user input does not consume runtime.

Model-service errors are categorized and retried after 30 seconds, up to ten retries; each attempt checks the remaining budget. Structure or citation errors receive one targeted output-repair attempt. Backends handle authentication and API requests; the application does not copy CLI credentials.

Results go into a stable `idea-TIMESTAMP` folder under a configurable parent directory. Markdown serves readers; JSON retains the complete reasoning and sources. Changing report scope does not delete original papers, historical project records, or user conversations.

## v0.7.0: research intent and problem formulation

Before a new research project's first search, `research_intent.py` adds one `interpret_research` call and stores `mode/goal/goal_sources/concerns/relationships/interpretation`. Source references are checked against user wording. Relationships are model interpretations, not verified causal facts. Broad exploration may have no specific concerns; existing ideas distinguish goals from hypotheses. Search planning, problem follow-up reading, independent analysis, reconsideration, comparison, and final framing all receive this state. Analysis tasks also receive the other problem seeds from the round.

`map.formulation` supports select, synthesize, and reframe. Member IDs point to analyzed cases; synthesis or reframing uses a separate ID and does not overwrite the originals. The program validates references, member links, concern coverage, and required fields while allowing revised hypotheses and adjusted scope; it does not assign scientific scores. The current problem and priority selection are published to the CLI only after formulation updates them, together with relationship judgments and the reason for focusing.

`updated_intent` commits atomically with the discussion draft, original messages, and memory. `research_intent_history` retains before/after versions and message provenance. Temporary formatting belongs to turn memory, not research intent. A changed problem or goal clears the old formulation; final framing reconstructs the relationships from the current discussion and full intent. Resuming an existing pause does not rerun intake or automatically change topics. New research and replanning establish intent when it is missing. Task inputs and framing caches include intent; source texts and reading results remain reusable. Report JSON exports intent and revision history; `/memory` shows the current interpretation and original user wording.

## Paper understanding in targeted reading

Full-text reading with `phase=problem` uses `read_problem_source` instead of the former excerpt-only `inspect_source`, within the same model call. `source_understanding.py` converts `reading_points.observation_indices` into validated evidence IDs and records the operating principle, input sources, actual process, and effect on the research question. Author claims, the paper's accounts of prior work, inferences, and conjectures have separate types. Method, theory, and analysis papers are explained according to their actual content; no algorithm template must be filled artificially.

Quotes still undergo source-location validation with one repair attempt. If the second attempt also fails, invalid quotations and every understanding point that depends on them are removed, and remaining indices are remapped. Existing explanations are never silently reattached to different evidence. Duplicate excerpts map to the same evidence by content so deduplication cannot misalign citations. Scientific correctness still requires research judgment; structural validation checks sources and handoffs.

`source_understandings` stores complete targeted-reading records. `ideation_context` reserves up to 12,000 characters for this added material, measured as serialized JSON characters rather than presented as a token limit. It selects up to 12 currently valid understandings, prioritizing different papers before additional readings of the same paper. Whole explanation points are selected across sources in turn, prioritizing research implications, core intuition, and information sources, without cutting sentences or conditions. Coverage records show available and included counts. Full records stay local; original evidence and user goals continue through their existing paths. When source versions, reading guidance, or research intent changes, old explanations remain historical but no longer represent current judgments; removing evidence also stops the associated record from being passed forward. Problem-reading caches include the new guidance and intent. Background orientation remains lightweight; no automatic extra reading rounds are added. JSON exports full records; the CLI presents implications, intuition, information sources, and processes with paper links.

When the user changes the goal and requests reading in the same turn, the new goal becomes temporary reading context and participates in cache keys and explanation ownership. The post-reading reply receives this temporary goal, the unchanged persistent goal, and new explanations. The goal change commits only after the final reply succeeds. Retries reuse completed reading without interpreting new explanations under the old goal. Other payload paths for reading and reconsideration retain only sources and progress; explanations pass once through the common bounded view to avoid duplicate injection outside its size budget.

The optional follow-up question is stored in `checkpoint.discussion_focus`, attributed to the assistant and linked to the message it answers. It commits with the successful reply, problem revision, and memory. The next model turn receives only the current question, not an accumulating question list. No follow-up or `/continue` clears it; the complete conversation remains searchable. Older checkpoints and completed but uncommitted replies without the field treat it as empty. See [multi-turn discussion evaluation](discussion-evaluation.md).

## Argument-driven source acquisition

`contrast.entry` records a signal, its source and timing, why it distinguishes explanations, the most fragile assumption and source references. Selection reuses that entry. Synthesis and reframing derive a new one for the combined question. `frame_question.why_tractable` summarizes the current starting point in the brief.

New projects use `multi_agent=true` and `team_mode="single"`. `research_teams.brainstorm` keeps the first draft out of the independent prompt. A source allocator uses only citation IDs to highlight complementary results. The chair receives proposals with new identifiers and a shared overview of existing approaches. Each retained direction points back to one or more proposals. `seed_insights` carries hypotheses and evidence into that direction only while its content still matches.

Single mode compares the cases through three independent readings and a fourth review of alternatives. In groups mode, five opening calls each cover all anonymized proposals, with no access to one another's findings. The chair sees the reasoning without marks and assigns at most five teams. Each team runs `group_argument`, `group_brainstorm`, four local reviews, optional reading, `group_revision` and a separate `score_idea`. Local scores never replace the project assessment.

In the [roundtable](teams.md), each lead generates one question per other team in a single `group_exchange` call. The controller collects all questions before any `group_defense` call and joins responses by source and target ID. All replies are available to `panel_brainstorm`, the four central reviewers and `map`. Only the alternatives reviewer gets the preceding reviews and cross-group insight. The chair receives all of them.

`roundtable.py` validates the direction IDs against an actual paired question and answer. Up to one hypothesis earns two independent `group_contribution` turns and a `panel_synthesis`. The resulting question joins the comparison cards only if it survives. `map` chooses one reviewed candidate and explains its choice against the strongest original. A changed source premise invalidates the dependent argument. The historical exchange remains available.

The Web server appends scoped events via `classroom_mail.py`. Each eligible turn freezes an event cutoff before opening a request. Targeted feedback stays with that group. `route_feedback` batches unassigned notes for the central lead. Completion events contain the applied IDs and a compact result for `classroom_log.py`. `agent_budget.py` checks role limits beside the shared project budget. `startup_update.py` checks the official Git checkout before an interactive CLI session or Web server starts.

`team_memory.py` builds a task-specific view from the project ledger. Pin every referenced quote, keep a paper index and distribute an additional 36,000 characters of intact passages across papers, preferring relevant sources. This is an allowance for extra evidence only. The discussion view includes the positions of all current groups and both sides of relevant exchanges. An explicit question about the preceding round can recall the last `team_discussion_archived` event. Changed questions lose the old defense. The index and the chat view never overwrite the underlying sources.

`map` attaches `review_decision` to each reviewed comparison. The judgment and the conditions for revisiting it follow the selected arguments into `frame_question`. Discussion revisions invalidate outdated comparisons. Once the brief is saved, `score_idea` reviews a projection that excludes the choice rationale, earlier reviewers and past scores. A digest of the brief and its provenance keeps a saved mark tied to the matching version. A manual assessment can run separately, without rerunning selection or rewriting the text.

`agent_models.for_stage` resolves the current role, including `g1-lead` through `g5-score`, before lookup and execution. Role-specific cache keys include the effective provider, model and effort. Validation repair uses the same route. Project totals are shared. The active mode selects `max_calls` and `max_seconds` or the corresponding `group_` keys. Only group totals use zero for no cap. No infinite JSON values are persisted. `team_view.classroom` identifies a live speaker only when the running task matches the model event.

`deepen_problem` returns a `contrast` per candidate. The controller checks that cited evidence belongs to the named paper and records the basis of each response in `problem_contrasts`. Title-only leads keep their identifiers but lose any suggested claim about coverage. The `map` task compares the consequences of answering each question in `if_resolved`. A synthesis or reframe retains its source cases separately in `argument_handoff.member_arguments`.

Discussion edits replace the affected reasoning and the active report data in one commit. The checkpoint keeps the original and the revisions. The reading ledger records selection reasons, deferred IDs and per-question coverage. The selected IDs are committed before reading so a retry can reuse them. A fallback to an available original is saved before its first reading.

After direction confirmation, `problem_discovery.py` freezes starting material and independently develops each candidate. `discussion_sources.py` receives the complete `problem_analysis`; source selection also carries causes, derivation, and goal impact. One `reconsider_problems` call considers new readings across candidates and returns complete `case_updates` only for affected arguments. Unchanged analyses are reused by the controller. Missing analyses for new/changed directions, invalid IDs, or unrecorded changes use the existing output-repair path; these are structural checks, not scientific scores or title-based vetoes. `problem_development` persists starting inputs, analyses, and reading progress, with a separate fixed revision context. Before/after analyses are included in reports.
