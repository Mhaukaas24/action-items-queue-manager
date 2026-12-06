# Action Items Queue Manager

A Streamlit prototype that turns an exported Clearing House action-item queue into an ordered worklist for each department of an Introducing Broker-Dealer. It drafts, but never sends, one Adviser alert per item. Every decision stays with the Associate.

**Status:** Under construction. See [Project status](#project-status).

**Repository:** https://github.com/Mhaukaas24/action-items-queue-manager

## The problem

Each week one Associate per department exports the Firm-wide queue to a spreadsheet and filters it, Title by Title, against the department's list. The filter is repeated all day to catch New items. An item is missed when the Clearing House renames or adds a Title, and an item that matches no list goes unworked. Time-Sensitive items must be worked first, but finding them depends on the same manual filter.

![Current manual workflow](diagrams/current-workflow.png)

## What the prototype does

1. Accepts an exported queue file and registers each row once, even across repeated exports.
2. Classifies each item to a department with exact Title rules, and flags Time-Sensitive items.
3. Shows each department a worklist: Time-Sensitive items first, then all others, oldest first.
4. Keeps unmatched and overlapping items on a restricted unassigned list until an Associate claims them.
5. Alerts the department when a new Time-Sensitive item arrives.
6. Drafts one unsent Adviser alert per item once an Associate marks it In Progress.
7. Suggests a department for renamed Titles. A suggestion is a Candidate until an Associate confirms it.

## What it will never do

- Send a message to anyone outside the Introducing Broker-Dealer.
- Create an action item.
- Change an item's status without an Associate's action.
- Combine alerts for different items, or show one Adviser another Adviser's item.

## Architecture summary

![Solution architecture](diagrams/architecture.png)

| Component | Responsibility | Module |
|-----------|----------------|--------|
| C1 Export Intake Service | Validates the file, reconciles repeated exports, and registers items. | `src/intake.py` |
| C2 Case Record and State Store | Holds items, status, classification, flags, and drafts. | `src/store.py` |
| C3 Rule Library | Holds versioned Title lists and Time-Sensitive rules. | `src/rules.py` |
| C4 Rule Classification Engine | Normalizes Titles, matches them, and detects overlaps. | `src/classifier.py` |
| C5 GenAI Service | Proposes a department for unmatched Titles and alert wording. | `src/ai_service.py` |
| C6 Checker | Validates every AI output before display. | `src/checker.py` |
| C7 Alert Draft Service | Looks up the Adviser and builds one draft per item. | `src/drafts.py`, `src/directory.py` |
| C8 Worklist and Notification Service | Orders worklists and raises Time-Sensitive notices. | `src/worklist.py` |
| C9 Access Control Gateway | Applies department and field rules to every request. | `src/access.py` |
| C10 Associate Workbench | Streamlit screens for Associates. | `app.py` |
| Shared state | Items, rules, notices, and drafts for a session. | `src/workspace.py` |
| C11 Audit Log | Records every change and denial. | `src/audit.py` |

## Prerequisites

- Python 3.10 or newer
- Git
- Visual Studio Code (recommended)

## Setup

```powershell
git clone https://github.com/Mhaukaas24/action-items-queue-manager.git
cd action-items-queue-manager
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\.venv\Scripts\Activate.ps1
```

`setup.ps1` creates `.venv` and installs `requirements.txt`. To do the same by hand: `python -m venv .venv`, activate it, then `pip install -r requirements.txt`.

## Run

```powershell
python -m streamlit run app.py
```

Open the local address Streamlit prints (usually http://localhost:8501).

**Demonstration path**

1. Choose **Trading Associate** in the sidebar and load **First export of the day**. The worklist shows Time-Sensitive items first, oldest first. The Notices tab lists new Time-Sensitive items.
2. Open the **Unassigned** tab. It shows Titles only. Click any cell in a row and choose **Claim** as a different Associate to see it move and its details open to the claiming department alone. The view stays where it is.
3. Switch on **Include Done items** and **Include items on the unassigned list** in the sidebar to widen the worklist.
4. Load **Later export with changes** to see the Title Changed, Status Differs, and Not in Latest Export flags, and a new Time-Sensitive notice.
5. In **Title lists**, add a Title and mark it Time-Sensitive. Items that now match move at once, and the change is listed.
6. In the **Item** tab, open a Trading item and choose **Mark In Progress**. A draft Adviser alert appears with the Adviser's name and address. Edit it, discard it, or record it as sent. Recording does not send anything: you send it yourself from your email client. Then **Mark Acknowledged** becomes available.
7. Mark a Trading item for an account that is not in the directory (account 99999999, Item ID 220000018) In Progress to see a blocked draft and the notice that names the problem.
8. Open any New item and use **Reassign item** to move it to another department.
9. In the **Worklist**, click any cell in a row to select it (click again to clear), then copy its Item ID with the copy icon, or choose **Open in Item view**. Close any banner above the views with its **✕**.
10. Choose **Admin Associate**. The worklist covers every department. In the **Unassigned** tab, click an item and assign it to a department. In the **Item** view, reassign an item in any status. In **Title lists**, pick a department and add or remove its Titles.
11. In the **Unassigned** tab, click *Wire Notification Update*. It matches no list, so the offline matcher offers a **Candidate** (Cashiering) with its reason. Nothing moves until a Cashiering Associate (or the Admin) chooses **Confirm suggestion**. Anyone can **Dismiss suggestion**. *Quarterly Statement Hold* and the two overlapping items get no suggestion.
12. Choose **Operations Staff** to see every view refused, and check the Activity tab for the logged denial.

Sample exports are synthetic and load from `data/queue/`. **Reset demo** clears the session and any saved Title list changes.

## Test

```powershell
python -m pytest -q
```

The tests compare the code with the hand-written expected results in `data/expected/`. They also check access rules, status changes, notices, Title list changes, the 2,000-row timing target, and that no source file can send a message. For the timing test, first run `python scripts/generate_synthetic_data.py --large 2000`. The test is skipped without that file.

## Solution Design Report

The report that traces the problem, requirements, architecture, implementation, and validation evidence is in [docs/report/report.pdf](docs/report/report.pdf). Its source is `docs/report/report.md`. Rebuild it with `python build.py` from `docs/report` (needs pandoc and xelatex).

## Validation

`python scripts/run_validation.py` runs scenarios S1 to S8, the no-sending search, the access matrix, the reconciliation counts, the comparison with the expected-result files, the AI fallback runs, and the 2,000-row timing. It writes [docs/validation-evidence.md](docs/validation-evidence.md). Two checks need a person and are listed there as not run: the Associate's rating of sample drafts, and a timed Associate run of S1 against the current method.

## Configuration

| Setting | Default | Purpose |
|---------|---------|---------|
| `AIQM_AI_PROVIDER` | `offline` | Selects the suggestion provider: `offline`, `claude`, or `none`. If `claude` cannot start, the tool runs with no suggestions and the sidebar says why. |
| `AIQM_CLAUDE_MODEL` | `claude-sonnet-5-5` | Model used by the `claude` provider. |
| `ANTHROPIC_API_KEY` | not set | Needed only for the `claude` provider. Set it in the environment. Never commit it. Install the package with `pip install -r requirements-ai.txt`. |

A provider is shown only the Title and the Title lists. It never receives Contents, Account Number, Firm name, Rep Code, or Adviser details. Every output passes the checker (C6) before an Associate sees it, and a suggestion is a Candidate until an Associate confirms it.

## Data

All data in this repository is synthetic. It contains no real client, Account, or Adviser information. Use only synthetic or authorized data when you try the prototype.

## Known limitations

- The prototype reads exported files and does not see the live queue.
- Associates are simulated with a role selector instead of real sign-in.
- Item data lives in memory for the session. Only Title list changes are saved, to `data/runtime/`, which is not committed.
- Response-time targets and a few data assumptions still need confirmation. See [docs/design-decisions.md](docs/design-decisions.md).

## Project status

| Milestone | Scope | State |
|-----------|-------|-------|
| 1 | Repository scaffold and decision log | Done |
| 2 | Synthetic data and expected results | Done, pending review |
| 3 | Intake, rules, classification, ordering | Done |
| 4 | Access control and workbench | Done |
| 5 | Draft alerts and reassign | Done, pending review |
| 6 | GenAI suggestions and checker | Done, pending review |
| 7 | Validation evidence | Done, pending review |
| 8 | Report and final documentation | Done, pending review |
| 9 | Publish | Not started |

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). Released under the license in [LICENSE](LICENSE). AI assistance is logged in [ai_interactions.md](ai_interactions.md).
