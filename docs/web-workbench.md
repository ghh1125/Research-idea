# Local research workbench

**English** | [![简体中文](https://img.shields.io/badge/Language-%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-blue)](web-workbench.zh-CN.md)

Start the service once in a terminal, then use the browser for research:

```sh
research-idea web
```

The browser opens `http://127.0.0.1:8769/`. Keep the terminal running the service open. If the port is occupied, use `research-idea web --port 8770`. Add `--no-browser` to start without opening a browser. Run only one Web service per project root at a time.

## Getting started

1. Open the project menu or choose **新建研究** at the top left. Enter a direction, observation or question. The example buttons place an editable draft in the input.
2. Select single or multiple groups in the room. Choose each member's model and effort in **设置 → 成员与模型**. Send a first message to discuss the goal.
3. Once the goal is clear, click **Start literature research** above the input. The six steps above the discussion show your progress.
4. At **Direction discussion**, open the background and existing approaches, then expand individual questions. Ask for changes as often as you like. Click **Continue deeper analysis** when ready.
5. At **Problem discussion**, expand a priority question to see its rationale and closest papers. Open **复核意见** to inspect the decision, then switch among prior work, access to evidence, importance and rival explanations. **带回讨论，编辑后发送** appends an objection to your draft for you to edit. Only sending it starts a new turn.
6. Open the short idea in the log. Choose **主张** for the full argument, score, sources and Markdown download.

**A normal message revises the current step. Continue advances it.** Send or clear drafts before continuing. The browser stores the draft and destination separately for each project. If a group finishes or the topic changes, choose the destination again.

Click **?** beside the input for the guide. The Web app uses Chinese controls. The most important labels appear below alongside the English descriptions.

## Follow the seminar and join in

The main view is the seminar room. Active participants light up together. Click a member for their argument or a colored area for the team's question. **研讨日志** shows research actions, skills, papers and messages. Click a row to inspect it. **全部记录** opens the longer history.

Under **设置 → 预算与存储 → 同时运行的任务数**, choose a limit of 1 to 5 for independent model requests in multi-group mode. Start with 3. Choose 1 if the provider only allows one request at a time. Stop the research before changing the setting, then resume in the same project.

When **发给** appears, you can leave a note of up to 2,000 characters. **主研分派** lets the central lead choose relevant teams. **主研究者** reaches the lead alone, **所有组** includes the central group, and the numbered options address individual teams. While the direction discussion is paused, **直接讨论** is the default. The other options queue feedback for the next stage after you click Continue.

**已排队** means queued. **已带入** records who received the note in a completed turn. The note cannot edit a running call and does not directly influence quote extraction or independent scores. For a lasting correction, send a regular discussion message.

Open **主研圆桌** to see the original recommendations, cross-group analysis and questions with replies. Selecting an individual lead at the table filters both directions of the exchange. With five groups, this shows eight of the twenty pairs. The central reviewers read the debate afterward. The discussion can still change the recommendation. [Team guide](teams.md).

1. Click **调整模型** in a member’s details or go to **设置 → 成员与模型**. You can set the lead, independent author, four reviewers and scorer separately.
2. In group mode choose **第 1 组** through **第 5 组**, then select the member. Unassigned members follow the local lead. An unassigned lead uses the project model. Only teams with a topic run.
3. Choose a connection, model and supported effort. Click **保存设置** to apply changes or **取消** to discard. A new connection clears that row's former model and effort.
4. Expand **个人上限** to cap this member's calls or model time in minutes. Leave it blank for the project budget alone. Changes affect future calls. Existing statements retain the model originally used.

The browser requests model lists for selected connections. Codex reads the local catalog and Claude Code offers common aliases. API choices need the corresponding environment variable in the process that launched the Web service. After changing it, restart the service and use **刷新所选模型列表**. Only choose providers you want to receive that role’s research material. [See the connection options](advanced-usage.md#backend-configuration).

## Where to find each feature

| What you want to do | Web control | How it works |
| --- | --- | --- |
| Change the lead model or effort | Settings → Members and models → Lead | Select from the provider's list, then save. |
| Refresh models or check sign-in method | Settings → General → Refresh models / Sign-in method | Reads the current connection’s catalog or checks local setup without revealing keys. |
| Change call and time limits | Settings → Budget and storage, or Adjust in the sidebar | Enter time in minutes. Raising limits preserves usage already recorded. |
| Change paper dates and venues | Settings → Literature scope and reading | Use rolling months or fixed dates; venues can independently use their latest public edition. |
| Adjust paper and problem counts | Settings → Literature scope and reading | The first pass covers up to 40 abstracts. Full texts are read as needed, within the same budget. |
| Specify hardware, data or time constraints | Settings → General → Resources and research constraints | Leave unknown conditions blank. |
| Switch research mode | **单课题组** or **多课题组** in the room | Switching at the first pause keeps existing directions. Choose groups before research for a full opening review. |
| See who is speaking | Click a member or the activity log | Reading recorded statements costs no calls. |
| Understand a decision | Expand **为什么这样判断** in a question, review, claim or score | Check the evidence and the assumption behind it. **追问这条判断 · 放入草稿** puts a follow-up in the composer for you to edit and send. |
| Assess a completed idea | **给 Idea 打分**, then **Idea 评分** | Usually 1 call for a new assessment. Viewing a saved score is free. |
| Compare teams after completion | **主张 → 比较各组原案**, then **查看原案对照** | The central scorer compares at least two anonymous pre-defense claims. One call usually covers all teams. See which question to pursue, which could have the biggest impact, and what would change that choice. |
| Add local papers | **＋** beside the input → Paper materials | Supports PDF, TXT, Markdown, and paper JSON. Imported materials become available to subsequent research. |
| Provide a long research brief | **＋** → Research brief | UTF-8 TXT/Markdown enters the input for review before sending. |
| Inspect search, skills and analysis | Activity log → All records → Process | Search entries by keyword or category and open their details. |
| Check papers and sources | Literature → Search or filter → Details | Search by title, author, venue, abstract or notes. Filter for notes, full text or evidence. Click a paper title to open its source when a link is available. |
| Revisit the current discussion or latest analysis | Top-right Records → Current discussion / Latest analysis | Reads saved content only. |
| Find earlier conversations | All records → Find | Search the project by keyword or leave the search blank for recent messages. |
| Inspect ongoing requirements and revision reasons | All records → Research notes | Send changes during the discussion. |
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
