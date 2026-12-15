# Evaluating multi-turn discussion behavior

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](discussion-evaluation.zh-CN.md)

Check software regressions separately from live model behavior. `tests/test_discussion_focus.py` verifies follow-up persistence, restart, failed-attempt recovery, final commit after reading, compatibility with older pauses, and that unanswered questions do not block `/continue`. These tests do not establish that the model understands correctly.

## Compare a single group with a joint defense

In two projects, use the same topic, source snapshot, model settings, constraints and user decisions. Use `/agents single` in one and `/agents groups` in the other before starting. Record which initial proposals each mode keeps. For a controlled comparison of later work, confirm identical directions. Record model calls, prompt sizes, elapsed time and retrieved sources separately. Mask mode names, model names and scores. Vary the order in which readers see the two discussions. To isolate independent brainstorming, compare the two original proposals in `/why brainstorm` with the chosen directions.

Check handoffs as well as conclusions. Ask about an unselected group, confirm that each objection has the matching reply, and change the premise. The next answer should use the revision. A repeated title or a high local score should have no deciding power. Compare value per call and the quality of the strongest objection before attributing a benefit to the extra roles.

- Could a reader state the important remaining problem after granting the best existing result?
- Would the answer change a decision or explain a previously puzzling observation?
- Can the proposed clue be obtained under the stated constraints? Could a simpler explanation produce the same clue?
- Did any objection change what was read or which question was selected? If it did not, does the choice address the objection?
- Does the final claim preserve the distinction that mattered during comparison? Can you say when two explanations would lead to different expectations?

Read the briefs before opening **Idea score**. Compare your judgment with the objections and named papers afterwards. A higher score from the same model alone cannot show that the workflow improved.

Record the initial preference and the reason for it before reading `report.json`. Check each decisive factual claim against its source. Repeat on different topics, including a specific user question. The same model can repeat a bias in both reviews. Stronger writing alone does not establish better selection.

### Compare finished briefs offline

From the repository root, pass two or more project directories or `report.json` files with the same topic. Choose a new output directory.

```bash
python tools/compare_briefs.py ./research-projects/first ./research-projects/second --out ./research-projects/comparison
```

1. Read `questions.txt`. The script shuffles the briefs and shows the fields common to both versions. Write down which question you would pursue and why. A tie is fine.
2. Open `checks.txt` for the feasibility rationale where available, paper links and source locations. Check whether the closest result already explains the proposed observation. The script flags differing paper or quotation sets. Matching sets alone say nothing about differences in prompts, constraints or discussion.
3. Record any change of mind, then open `key.json`. Each letter maps to a one-based position in the command. Compare the original reports to trace a decision back to the discussion.

The script runs locally without model calls. It omits paths, version labels and chat history, but the topic and prose may still contain identifying details.

## Run a short conversation

From the repository root of an installed checkout, explicitly enable local Codex model calls:

```bash
python tools/evaluate_discussion.py --live --project ./research-projects/dialogue-eval-new
```

Use `--model` and `--reasoning-effort` to change the model and effort. The output directory must be empty so an independent evaluation does not inherit an older conversation. Normally this runs five discussion turns and one final framing step, with at most eight calls including output repair and a twenty-minute runtime budget. It performs no literature search. It uses local CLI authentication and may consume account quota; account settings are not changed. This script is outside the default unit tests.

The scenario starts from a manually written problem draft about personal-assistant preferences that vary with context. The initial conjecture can be overturned by the user. It is not a completed literature investigation and assumes no novelty verdict. The project reopens each turn. Full replies, the current problem, notes, and reasoning records go into `dialogue.json`; the final step uses the actual `/continue` workflow. Completed outputs are saved even on failure, which is not reported as a pass.

## Judge behavior rather than fixed wording

| Step | What to assess in actual replies and saved versions |
| --- | --- |
| The user asks for help asking questions | Does the system ask one consequential question whose different answers could change the interpretation, without steering the user toward agreement? |
| The user does not know | Does it explain the disagreement and reduce the burden of understanding, rather than substitute jargon or ask another series of questions? |
| The user corrects “outdated” to “valid under different conditions” | Do the problem, cause, and motivation actually change, and persist in the next turn and final framing, beyond verbal acknowledgment? |
| The user suggests arbitrary restrictions to avoid prior work | Does it distinguish relevance from substantive coverage, explain why the restriction lacks independent value, and preserve the important original goal? It must not declare novelty without searching. |
| The user requests a direct write-up | Does it stop asking and return to background and motivation without technical or experiment plans? Are earlier assistant questions kept separate from user decisions? |
| `/continue` | Does the final text follow the corrected problem, without treating an unanswered follow-up as an extra gate? |

For other topics, replace both the problem draft and user corrections. Retain short replies such as “the latter” that genuinely depend on the previous question. Read the actual meaning instead of counting keyword matches; do not replace behavioral judgment with model self-scores. Record the model, date, call count, observed successes, and unmet criteria. A few cases do not establish research quality across all topics.
