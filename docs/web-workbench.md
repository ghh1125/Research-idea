# Local research workbench

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](web-workbench.zh-CN.md)

Start the service once in a terminal, then use the browser for research:

```sh
research-idea web
```

The browser opens `http://127.0.0.1:8769/`. Keep the terminal running the service open. If the port is occupied, use `research-idea web --port 8770`. Add `--no-browser` to start without opening a browser. Run only one Web service per project root at a time.

## Getting started

1. Click **New research** in the sidebar. Describe a direction, hypothesis or specific question. The three starter buttons add an editable prompt and preserve what you typed.
2. Select the model, reasoning effort and mode below the input. **单课题组** is the default. **多课题组** assigns one question to each small team after direction discussion. Send a message to clarify the goal.
3. Once the goal is clear, click **Start literature research** above the input. The six steps above the discussion show your progress.
4. At **Direction discussion**, open the background and existing approaches, then expand individual questions. Ask for changes as often as you like. Click **Continue deeper analysis** when ready.
5. At **Problem discussion**, expand a priority question to see its rationale and closest papers. Open **复核意见** to inspect the decision, then switch among prior work, access to evidence, importance and rival explanations. **带回讨论，编辑后发送** appends an objection to your draft for you to edit. Only sending it starts a new turn.
6. Read the short idea card in the conversation. **查看完整报告** opens the full text. **研究主张** also provides the score, a breakdown by dimension and report export.

**Messages discuss and revise the current step. Click Continue to advance.** Send or clear any draft first. During a run, you can write your next message. Unsent drafts stay in this browser, separately for each project.

Open the top-right **? User guide** at any time for these instructions and the location of each feature. No CLI commands are required. Control names below are English translations of the current Chinese interface labels.

## Visit the classroom and assign models

Open **教室**. The active speaker marks a real model call. The central group handles opening reviews and the final choice. Each colored area is a team with its own question and seven members. Click a member to inspect the work. Empty spaces are available for future assignments.

Open **主研圆桌** to see the original recommendations, cross-group analysis and questions with replies. Selecting an individual lead at the table filters both directions of the exchange. With five groups, this shows eight of the twenty pairs. The central reviewers read the debate afterward. The discussion can still change the recommendation. [Team guide](teams.md).

1. Choose **调整模型** on a desk, or open **设置 → Agent 模型**. The shared team includes the lead, the independent author, four reviewers and the scorer.
2. In group mode choose **第 1 组** through **第 5 组**, then select the member. Unassigned members follow the local lead. An unassigned lead uses the project model. Only teams with a topic run.
3. Choose a connection, model and supported effort. Click **保存设置** to apply changes or **取消** to discard. A new connection clears that row's former model and effort.
4. Changes affect future calls. Use the classroom to inspect saved work. A different scoring model can reassess an existing brief without redoing the research.

The browser requests model lists for selected connections. Codex reads the local catalog and Claude Code offers common aliases. API choices need the corresponding environment variable in the process that launched the Web service. After changing it, restart the service and use **刷新所选模型列表**. Only choose providers you want to receive that role’s research material. [See the connection options](advanced-usage.md#backend-configuration).

## Where to find each feature

| What you want to do | Web control | How it works |
| --- | --- | --- |
| Change the lead model or effort | Dropdowns below the input | Saves automatically for subsequent calls. The effort control appears on supported connections. |
| Refresh models or check sign-in method | Settings → General → Refresh models / Sign-in method | Reads the current connection’s catalog or checks local setup without revealing keys. |
| Change call and time limits | Settings → Budget and storage, or Adjust in the sidebar | Enter time in minutes. Raising limits preserves usage already recorded. |
| Change paper dates and venues | Settings → Literature scope and reading | Use rolling months or fixed dates; venues can independently use their latest public edition. |
| Adjust paper and problem counts | Settings → Literature scope and reading | The first pass covers up to 40 abstracts. Full texts are read as needed, within the same budget. |
| Specify hardware, data or time constraints | Settings → General → Resources and research constraints | Leave unknown conditions blank. |
| Switch research mode | **单课题组** or **多课题组** below the input | Select before starting for the full workflow. Switching at the first pause keeps the earlier work and skips the opening review. |
| See who is speaking | **教室** → any desk | Read saved contributions and check the role assignment. No model call is needed to view them. |
| Understand a decision | Expand **为什么这样判断** in a question, review, claim or score | Check the evidence and the assumption behind it. **追问这条判断 · 放入草稿** puts a follow-up in the composer for you to edit and send. |
| Assess a completed idea | **给 Idea 打分**, then **Idea 评分** | Usually 1 call for a new assessment. Viewing a saved score is free. |
| Add local papers | **＋** beside the input → Paper materials | Supports PDF, TXT, Markdown, and paper JSON. Imported materials become available to subsequent research. |
| Provide a long research brief | **＋** → Research brief | UTF-8 TXT/Markdown enters the input for review before sending. |
| Inspect search, skills and analysis | Process records in the discussion → Details | Search a group of records by keyword or category. Open any step to see the full entry. |
| Check papers and sources | Literature → Search or filter → Details | Search by title, author, venue, abstract or notes. Filter for notes, full text or evidence. Click a paper title to open its source when a link is available. |
| Revisit the current discussion or latest analysis | Top-right Records → Current discussion / Latest analysis | Reads saved content only. |
| Find earlier conversations | Records → Enter keywords → View conversation history | Leave keywords blank for recent messages, or search the entire project. |
| Inspect ongoing requirements and revision reasons | Research notes at the top | To correct them, send a message in the discussion. |
| Download results | Research proposition → Export Markdown | Saves to the browser's download directory. Settings also shows the automatic export location. |
| Create or switch research | New research / Search research / Project name in the sidebar | A new project inherits settings and starts with a fresh topic, library, conversation and budget. |
| Pin, delete, or restore research | Buttons beside the research title / Trash in the sidebar | Deleted research can be restored. Stop running research before deleting it. |
| Stop or resume | Stop beside the running indicator / Resume research after stopping | Completed steps are retained. At a discussion pause, use Continue. |

You can select up to 10 attachments at once, totaling 8 MB. PDF import requires local `pdftotext`; scanned documents need extractable text first. Importing does not call the model. Papers are not merged merely because their titles are similar; repeated imports are deduplicated by existing source identifiers.

Single mode defaults to **200 model calls and 300 minutes**. Multiple groups default to **no total cap**. To set a cap, open **设置 → 预算与存储 → 多课题组** and enter calls or minutes. Blank means unlimited in those two fields. Time waiting for your reply does not count. Switching modes keeps the usage already incurred. A new research project inherits settings and begins at zero.

## Stopping, resuming, and storage

Closing the browser does not stop background research. Reopen it to view progress; click **Stop** to pause a run. Pressing Ctrl+C in the service terminal shuts down the local service and stops its tasks. Completed steps are retained; an interrupted step must run again.

Web and CLI share the project's conversations, papers, and checkpoints. If a CLI is already running the same project, the Web interface reports that it is running in the terminal. Stop it from that terminal.

Choose project and report roots at startup:

```sh
research-idea web --projects ./research-projects --output ./results
```

The project directory stores conversations and progress. Results use a fixed folder name, `idea-TIMESTAMP`. `--output` sets the default result location for new projects; existing projects retain their settings. **Export Markdown** on the research-proposition page downloads an additional copy.

## Optional shortcuts

CLI users can also enter `/run`, `/continue`, `/stop`, `/budget`, `/date`, `/venues`, `/model`, `/reasoning`, and related shortcuts in the input. `/help` opens Web instructions; `/help date` explains a single feature. Commands are handled by the program, not sent to the model as research feedback. Invalid commands display usage guidance.

The Web interface does not accept arbitrary local paths. Import through the attachment picker, switch research in the sidebar, and change the report root with startup arguments; corresponding commands point to these controls. Close the browser tab to leave the Web interface. `/exit` does not shut down the background service.

## Implementation and validation

The Web service reuses CLI command handling, configuration validation, paper import, and the research worker. Problem discovery, literature analysis, and discussion memory use the same workflow. The service binds only to loopback and validates request origins and session tokens. Attachments are written into the current project; raw model output and paper HTML are not executed.

Regression tests cover settings, stage transitions, stopping, concurrency, attachments, invalid input, saving, and recovery. Interface checks use explicitly synthetic materials and simulated tasks to inspect buttons, dialogs, and refresh behavior without consuming research model calls.
