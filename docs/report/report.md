**Project title: Introducing Broker-Dealer - Action Item Queue Manager**

**Author: Meghan Haukaas (mhaukaas2026@fau.edu)**

**GitHub repository:** https://github.com/Mhaukaas24/action-items-queue-manager

**Running prototype:** The prototype runs locally with Streamlit. It is not hosted. Setup, run, and test steps are in the README, together with a twelve-step demonstration path that covers the normal and exception paths (Section 7).

# Summary

Each week one Associate in each department of an Introducing Broker-Dealer exports a Firm-wide action-item queue from a Clearing House and filters it, Title by Title, against the department's list. The filter is repeated all day to catch New items. An item is missed when a Title is renamed or matches no list, and Time-Sensitive items are found only through the same manual filter.

The prototype turns one uploaded export into an ordered worklist for each department. Rules classify every Title that appears in a department list. Overlapping and unmatched Titles go to a restricted unassigned list, where a checked suggestion may be offered but never applied. When an Associate marks an item In Progress, the tool drafts one Adviser alert and leaves it unsent. The Associate sends it from their own email client and records that it was sent. The tool never sends a message and never changes a status on its own.

The prototype is built and tested on synthetic data only: 174 automated tests pass, scenarios S1 to S8 pass, and every source row in the test exports is accounted for. Section 3 lists where the build differs from the plan, and Section 6 lists what was not measured.

# 1. Problem Scenario

The Introducing Broker-Dealer receives action items from an external Clearing House into a single Firm-wide queue. Each item is tied to an Account Number belonging to an Adviser who does business with the Firm. An item enters as New, becomes In Progress when an Associate begins work, and becomes Acknowledged once the required alert has been sent to the Adviser. The work is divided by department, and each department keeps its own Title list and its own rules for which Titles are Time Sensitive.

The designated Associate in each department, a role rotated weekly, exports the full queue to a spreadsheet and filters it against the department's list. An item is Time Sensitive when the Clearing House prepends asterisks to its Title or when the department's own rules say so. After marking an item In Progress, the Associate emails the linked Adviser the Title, the Account Number, and the relevant Contents. Sending that alert moves the item to Acknowledged. The figure shows the current workflow. The dashed red paths are the two ways an item is missed today.

```{=latex}
\begin{figure}[H]
\centering
\includegraphics[width=0.72\textwidth,height=0.8\textheight,keepaspectratio]{current-workflow.png}
\caption{Current, as-is queue classification and alerting workflow.}
\end{figure}
```

| Role | Part in the work |
|----------------------|------------------------------------------------------------------------------|
| Clearing House | Provides items and their Titles. Can rename or add a Title without notice. |
| Designated Associate | Uses the worklist, reviews suggestions and drafts, owns each status change, and decides whether and when to send an alert. |
| Adviser | Receives the alert for an item linked to the Adviser's account. Never receives details of another Adviser's item. |
| Introducing Broker-Dealer | Holds the list of Advisers linked to Account Numbers and sets the confidentiality boundary. |

**Proof of demand.** A discovery conversation was held with an Associate who has worked in more than one of the affected departments. The Associate described the routine and its pain points: the number of Titles to check, the risk of a missed item when a Title changes, and the time the process takes from higher-value work. The Associate also noted that the department is encouraged to bring AI into workflows like this one. Because of the confidentiality boundary, the conversation is summarized and not reproduced. The Associate supplied an example export, which is the basis of the synthetic queue.

**Boundaries.** The Associate keeps sole authority to contact Advisers. A tool may draft a message but may never send one. Only an Associate may change an item's status, and only the Clearing House creates items. Item details stay inside the Firm except for the alert to the linked Adviser.

# 2. Solution Architecture

The tool treats each action item as a case with a state, an owner, an age, and a human-gated next step. Responsibilities are separated so that each constraint has one place to be enforced. Classification is deterministic and sits in C4. AI work sits in C5, and nothing it produces reaches an Associate before the C6 checker has looked at it. Access rules sit only in C9, which every view and every change passes through. No component can contact an Adviser: the Associate does that in a separate email client (E3). The figure shows the implemented architecture. Dashed gold paths are AI paths, and the green path is the only route to an Adviser.

```{=latex}
\begin{figure}[H]
\centering
\includegraphics[width=1.0\textwidth,height=0.8\textheight,keepaspectratio]{architecture.png}
\caption{Implemented architecture with interfaces, control points, human review, and external dependencies.}
\end{figure}
```

```{=latex}
\clearpage
\small
```

| Component | Responsibility | Module |
|---------------|-----------------------------------------------------|-----------------------|
| C1 Export Intake | Validates the file, applies the Item ID rule, reconciles repeated exports, and registers items. | `src/intake.py` |
| C2 Case Record and State Store | Holds items, status, flags, assignments, and drafts for the session. | `src/store.py`, `src/workspace.py` |
| C3 Rule Library | Holds versioned Title lists and Time-Sensitive rules. | `src/rules.py` |
| C4 Rule Classification Engine | Normalizes Titles, matches them, detects overlaps, and flags Time Sensitive. | `src/classifier.py` |
| C5 GenAI Service | Suggests a department for an unmatched Title and one sentence of alert wording. An offline matcher is the default, and a Claude provider is optional. | `src/ai_service.py` |
| C6 Checker | Validates every AI output before display. | `src/checker.py` |
| C7 Alert Draft Service | Looks up the Adviser and builds one unsent draft per item. | `src/drafts.py`, `src/directory.py` |
| C8 Worklist and Notification Service | Orders worklists and raises notices. | `src/worklist.py` |
| C9 Access Control Gateway | Applies department and field rules to every request and every change. | `src/access.py` |
| C10 Associate Workbench | Streamlit screens for Associates. | `app.py` |
| C11 Audit Log | Records every change, refusal, and AI event. | `src/audit.py` |

```{=latex}
\normalsize
```

Four approaches were compared before this design was chosen.

| Alternative | Strength | Why it falls short here |
|-------------------------|------------------------------|---------------------------------------------|
| Better spreadsheet filters and macros | Cheap and familiar. | Cannot detect a changed or overlapping Title, cannot restrict fields by department, and still needs a manual re-export. |
| Rules only, with no AI | Exact, fast, and fully auditable. | A renamed Title lands on the unassigned list with no hint, which is the failure the Associates described. |
| AI classifies every item | Handles wording variation. | Results can differ between runs, are hard to audit, and expose item data to a model when exact rules already match. |
| Rules first, AI on the remainder (chosen) | Exact where Titles are known, helpful where they are not, and keeps working when the AI is down. | Needs a checker and a confirmation step, which the design provides. |

**What changed from the plan.** Implementation exposed gaps in the design. Each change is recorded in `docs/design-decisions.md` with its reason.

```{=latex}
\small
```

| Area | Planned | Built | Decision |
|-----------------|--------------------------|-----------------------------------------------|------|
| Departments | Three: Trading, Cashiering, and Accounts. | Four. Transfers was added. | D1 |
| Export columns | Contents required. | Contents optional, because the supplied export has none. Supplied column names are mapped on intake. | D5, D14 |
| Title list changes | A rule owner approves each new version before it applies. | An Associate edits the list in the workbench and the change applies at once. Every version records author and date, and a change report lists each item that moved. A claim is never undone by a list change. | D12 |
| Asterisk urgency | Leading asterisks. | Leading or trailing asterisks. | D7 |
| Combined Titles | Not covered. | A Title such as "A/B" is split on the slash, and a match in more than one department is an overlap. | D9 |
| Claims | A claim is final. | An Associate may reassign a New item to another department as a correction. | D16, D21 |
| Roles | Associate only. | An Admin Associate may see every department, assign or reassign any item, and edit any department's Title list. | D23 |
| AI wording input | Title and Contents of one item. | Title only. | D24, D27 |
| Sign-in | Authenticated Associates. | Simulated with a role selector. The permission rules are real. | D8 |
| Storage | Not specified. | In memory for a session. Title list changes are saved to a local file. | D18 |

```{=latex}
\normalsize
```

# 3. Requirement Analysis

Six goals guide the work. Each is tied to the scenarios that test it.

| Goal | Statement | Validated by |
|-------|---------------------------------------------------------------|-------------------------|
| G1 | Replace the repeated export-and-filter cycle with a ready worklist after one upload. | S1, timing run |
| G2 | No item goes unseen, including renamed, overlapping, and unmatched Titles. | S3, S4, S5, S7 |
| G3 | Time-Sensitive items are worked first, oldest first. | S1, S2 |
| G4 | Associates learn promptly of a new Time-Sensitive item. | S2 |
| G5 | Draft alerts are ready and correct, and every decision stays with the Associate. | S6, S8 |
| G6 | Item details stay confidential. | S5, S6, S8 |

```{=latex}
\clearpage
```

The status of each functional requirement after implementation is below. Evidence refers to Section 6.

```{=latex}
\small
```

| ID | Requirement | Status | Evidence |
|---------|------------------------------------------|-------------------------------|-------------------------------|
| FR-1 | Accept an export, register each row, show the time of the last export, reject a file with a missing column, and list a bad row as an exception. | Implemented. Contents is optional. | S1. 30 of 30 rows registered. Invalid files rejected in tests. |
| FR-2 | Reconcile repeated exports without duplicates, and flag Title Changed, Status Differs, and Not in Latest Export. | Implemented. | S7. 32 rows gave 2 new, 29 known, 1 exception, and 0 unaccounted. |
| FR-3 | Classify by normalized Title and record the list entry and version. | Implemented. | 30 of 30 items match the expected results. |
| FR-4 | Do not assign an overlapping Title automatically. | Implemented. | S4. |
| FR-5 | Suggest a department for an unmatched Title as a Candidate that takes effect only on Associate confirmation. | Implemented. The Claude provider is tested only against a stand-in. | S3. Checker tests. |
| FR-6 | Keep unassigned items on a restricted list until a claim, and highlight an item left unclaimed too long. | Implemented. | S5. Access matrix. |
| FR-7 | Flag Time Sensitive from asterisks or a department rule and record the cause. | Implemented. | Expected-result comparison. |
| FR-8 | Order each worklist Time-Sensitive first, then oldest first, then lowest Item ID. | Implemented. | Order matches for all four departments. |
| FR-9 | Notify the owning department of a new Time-Sensitive item, or every Associate if it is unassigned. | Implemented. A notice shows Item ID and Title and can be dismissed one at a time or all at once. | S2. |
| FR-10 | Restrict Contents, Account Number, and Adviser to the item's department and log every refusal. | Implemented. | Access matrix. S8. |
| FR-11 | Allow only the department's Associate to move a status one step at a time, with Acknowledged only after the alert is recorded as sent. | Implemented. The Admin Associate may also act on any item that has a department. | S6, S8. |
| FR-12 | Draft an alert with Title, Account Number, and Contents exactly as recorded, addressed to the directory's Adviser, and leave it unsent. | Implemented. | 25 of 25 drafts match the expected results. |
| FR-13 | One draft per item. Block a draft when the directory returns no Adviser or several. | Implemented. | S6. One blocked case in the synthetic queue. |
| FR-14 | Let the Associate edit, discard, or record a draft as sent, with no function that transmits it. | Implemented. | Code search finds 0 matches. |
| FR-15 | Version each list, apply a change only after owner approval, and show a change report. | Changed. Versioned and reported, but applied at once without an approval step. | D12. Open question 2 in Section 6. |

```{=latex}
\normalsize
```

Three requirements were added during the build. FR-16 gives the Associate two sidebar toggles, to include Done items and to include items on the unassigned list (D11). FR-17 lets an Associate reassign a New item (D16). FR-18 adds the Admin Associate (D23).

```{=latex}
\small
```

| ID | Category | Status | Evidence or gap |
|-----------|-------------|--------------------------|--------------------------------------------------------------|
| NFR-1 | Privacy | Met | No restricted field reaches a non-owning role in the access matrix, including the unassigned list before and after a claim. The Admin Associate sees restricted fields of unassigned items by design (D23). |
| NFR-2 | Security | Met in code | No mail code, send-like function, or network code outside `src/ai_service.py`. A test with network egress blocked was not run. |
| NFR-3 | Source traceability | Partly met | Every item records its export file and row. Every classification records its entry and list version. AI suggestions record the provider but not a request ID or model version. |
| NFR-4 | Review status labels | Met | Worklists show a classification label. Candidates are labeled. Drafts show their state. |
| NFR-5 | Retained human authority | Met | Zero status changes made by a system component in the scripted run. |
| NFR-6 | Alert readability | Not measured | Needs the Associate's rating of sample drafts. |
| NFR-7 | Response time | Met on the development machine | A 2,000-row export is registered, classified, flagged, and ordered in well under one second against a 2-minute target. Rerun on the target machine. |
| NFR-8 | AI operating conditions | Partly met | Only the Title is sent. Output is structure-checked, and failures fall back to rules and templates. Model and prompt version are not recorded. |
| NFR-9 | Reliability and completeness | Met | Zero unaccounted rows in every test run. Every failure shows a message and a log entry. |
| NFR-10 | Change control | Changed | Every list version records author and date. There is no approver (D12). |
| NFR-11 | Data freshness | Met | The last-export time is always shown, with a warning after 30 minutes. |

```{=latex}
\normalsize
```

# 4. Solution Design

## 4.1 Item lifecycle

An item moves along one path, and every branch that does not lead forward ends visibly: a rejected file, an exception, an unassigned item, or a blocked draft. The figure shows the path. Green boxes are the normal route, gold boxes are suggestions or items waiting for a person, and red boxes are the exception paths.

```{=latex}
\begin{figure}[H]
\centering
\includegraphics[width=0.62\textwidth,height=0.8\textheight,keepaspectratio]{item-lifecycle.png}
\caption{Path of an action item from upload to Acknowledged, with exception paths.}
\end{figure}
```

## 4.2 Processing rules as built

```{=latex}
\small
```

| Rule | Behavior |
|----------------|------------------------------------------------------------------------------------|
| Normalize | Trim spaces, collapse repeated spaces, ignore letter case, and remove asterisks from both ends of the Title. The number of asterisks removed is the urgency marker. A combined Title is split on a slash and each part is matched. |
| Match | Exactly one department matching gives Rule-Matched. More than one department, or none, gives Needs Assignment and the item goes to the unassigned list. |
| Time Sensitive | Asterisks always count. A list entry with Priority High counts only once the item is in that department. An unassigned item is Time Sensitive by asterisks only. |
| Order | Time-Sensitive items first, then all others. Within each group, oldest Date Created first, then lowest Item ID. |
| Reconcile | A new Item ID is registered. A known Item ID is left untouched, and a changed Title or Status is flagged. A known item missing from the latest export is flagged and kept. A repeated Item ID in one file keeps the first row and lists the other as an exception. Every source row is new, known, or an exception. |
| Suggest | An unassigned item that matches no list is sent to the provider once, with its Title and the Title lists only. The checker validates the answer. A valid answer becomes a Candidate. A failure leaves the item without a suggestion. |
| Confirm | A Candidate takes effect only when an Associate of the suggested department confirms it, which claims the item, or the Admin Associate assigns it. Any Associate may dismiss it. |
| Status | New, then In Progress, then Acknowledged, one step at a time. Acknowledged requires that the alert was recorded as sent. |
| Draft | Created when an Associate marks an item In Progress. Title, Account Number, and Contents are copied exactly. One draft per item. A missing or ambiguous Adviser blocks the draft and raises a notice, and the Associate can retry. |
| List change | Adding or removing a Title creates a new list version, applies at once, and produces a change report of every item that moved. |

```{=latex}
\normalsize
```

## 4.3 Access rules

Every view and every change passes through the gateway. A refusal is shown to the user and written to the audit log.

```{=latex}
\small
```

| Capability | Department Associate | Admin Associate | Anyone else |
|------------------------|---------------------------------|---------------------------------|------------|
| Worklist | Own department only. | Every department. | Denied. |
| Open an item | Own department's items. | Any item, including unassigned. | Denied. |
| Unassigned list | Item ID, Title, Date Created, age, Time-Sensitive flag, and matching or suggested departments. | Same rows. | Denied. |
| Place an unassigned item | Claim it for own department. | Assign it to any department. | Denied. |
| Reassign | A New item of own department. | Any item, any status. | Denied. |
| Change status | Own department's items, one step at a time. | Any item that has a department. | Denied. |
| Title lists | Add or remove in own department's list. | Add or remove in any department's list. | Denied. |
| Drafts | Edit, discard, or record as sent for own items. | Same for any item. | Denied. |

```{=latex}
\normalsize
```

## 4.4 Control logic and exceptions

```{=latex}
\small
```

| Condition | Tool behavior | Resolved by |
|------------------------------|---------------------------------------------|-------------------------|
| Export missing a required column | Whole file rejected with the column named. Nothing registered. | Associate re-exports. |
| Row with a blank required value or a repeated Item ID | Row listed on the intake exceptions list. Other rows proceed. | Associate corrects the source. |
| Overlapping Title match | Unassigned list with the matching departments shown, and a review prompt for each of those departments. | An Associate claims the item. |
| Title matches nothing | Unassigned list, with a Candidate if one passes the checker. | Associate confirms, claims, or dismisses. |
| Title or Status differs in a later export | Flag on the item. Placement and case status unchanged. | Associate reviews. |
| Item missing from the latest export | Flag Not in Latest Export. Item and history kept. | Associate checks the source queue. |
| AI service unavailable, wrong, or rejected by the checker | Rules and templates continue. The event is logged. | Automatic fallback. |
| Adviser lookup returns none or several | Draft blocked and a notice raised. | Associate fixes the directory and retries. |
| Status change by a non-Associate, a skipped step, or access outside the department | Rejected and logged. | None needed. |
| Export older than 30 minutes | Warning on every worklist. | Associate uploads a new export. |

```{=latex}
\normalsize
```

## 4.5 Risks and the controls built

```{=latex}
\small
```

| Risk | Control as built | Residual |
|-----------------------------------------|-------------------------------------------------|----------------------------|
| An AI suggestion sends an item to the wrong team. | Title only, a Candidate label, and confirmation by the suggested department. | Associates may accept without checking. Acceptance is not yet measured with real users. |
| An AI draft adds or distorts a fact. | Template text copied verbatim. Optional wording is one checked sentence, added only on request, and the three field lines are re-checked after it is added. | Wording quality is unmeasured. The Claude provider has not run live. |
| Item details reach the wrong person. | Gateway rules, a single-match Adviser lookup, and synthetic data. | The Admin Associate sees more by design. |
| A stale Title list causes a miss. | Unmatched items stay visible. Every edit is versioned and reported. | List edits are not approved by a rule owner. |
| Repeated exports cause duplicates or losses. | Item ID rule and a count that must reconcile. | Item ID uniqueness is an assumption awaiting confirmation. |
| A Time-Sensitive notice is overlooked. | Time-Sensitive items sort to the top, notices persist until dismissed, and unclaimed unassigned items are highlighted. | Items arriving between exports are seen only after the next upload. |
| The directory is out of date. | Exact single match required, directory date shown on the draft. | The Associate must confirm the recipient. |

```{=latex}
\normalsize
```

```{=latex}
\clearpage
```

# 5. Implementation Process

The prototype was built in nine milestones. Each milestone ended with a review by the author before the next began. Tests were written from the requirements and from expected-result files that were written by hand before the engine existed.

```{=latex}
\small
```

| Step | What was built | Evidence at the end |
|-----------|----------------------------------------------------|----------------------------------------|
| 1 | Repository layout, contributor guide, and decision log. | Decisions D1 to D12 reviewed. |
| 2 | Synthetic Title lists, queue exports, Adviser directory, and hand-written expected results. | Generator checks that an Account Number has one Rep Code. |
| 3 | Intake, rule library, classifier, and worklist ordering. | 52 tests passing. |
| 4 | Access gateway, shared session state, and workbench. | 82 tests passing. |
| 5 | Adviser directory, drafts, and reassign. | 118 tests passing. |
| 5b | Tabs that keep their place, row selection with a copyable Item ID, dismissible banners and notices, and the Admin Associate. | 136 tests passing. |
| 6 | AI service, checker, candidate suggestions, and optional wording. | 165 tests passing. |
| 7 | Scenario tests S1 to S8, the 2,000-row timing test, and the evidence script. | 174 tests passing. |
| 8 | This report and the final documentation. | Report PDF, README, and demonstration path updated. |
| 9 | Publish the repository. | Pending. |

```{=latex}
\normalsize
```

**Tools.** Python, Streamlit, pandas, and pytest, with git and GitHub for history and publishing. Claude wrote the code and the tests from the requirements. An earlier plan to have Copilot write the code was dropped (D4), and the prompts prepared for it are kept in `docs/copilot-prompts/` as a record.

**AI boundaries.** AI may draft code, tests, synthetic data variants, and documentation from approved requirements. It may not define requirements, Title lists, or access rules, and it may not be the only check on its own output. Every module was run against the expected-result files and reviewed before it was kept. `ai_interactions.md` lists each assistance step and its outcome.

**What review changed.** Several defects and conflicts were found by running and reading the output and not by the generator.

- The first intake treated Contents as a required column, so the author's own export was rejected. Contents became optional (D14).
- The first workbench stored a pair where a report was expected. A run against a stand-in for Streamlit caught it.
- Notices did not name the item they referred to, and the view jumped back to the Worklist after some actions. Both were found in the author's own use and fixed.
- The README described a timing test that did not exist. The test was written and the claim now matches.
- Scenario S2 said a new item is shown at the top of its worklist, which conflicts with the oldest-first rule. The rule governs, and the scenario text is corrected here (D28).
- Several early tests held wrong expected counts. The values were checked against the data and the tests were corrected, not the code.

**Repository.** `src/` holds the components, `tests/` the 174 tests, `data/` the synthetic inputs and expected results, `docs/` the decision log, validation evidence, and this report, `diagrams/` the diagram sources, and `scripts/` the data generator and the validation script. The README, LICENSE, and CONTRIBUTING files are at the root.

# 6. Validation Evidence

Validation follows the priorities set in the design. The full record is in `docs/validation-evidence.md`, which `scripts/run_validation.py` regenerates from the code. All data is synthetic.

**Scenarios.** Each scenario is a passing automated test.

| ID | Check | Result |
|------|-----------------------------------------------------|---------|
| S1 | Every item is in exactly one place, and worklists are ordered. | Pass |
| S2 | A new asterisk item is flagged, announced, and in the Time-Sensitive group. | Pass |
| S3 | A close Title is suggested, then confirmed by that department. | Pass |
| S4 | An overlapping Title is not assigned automatically. | Pass |
| S5 | An unmatched Title shows only unrestricted fields until claimed. | Pass |
| S6 | Two items for one Adviser get two drafts, and one is acknowledged. | Pass |
| S7 | A repeated export flags without duplicates or status changes. | Pass |
| S8 | Denials are logged, and classification continues with the AI down. | Pass |

**Evidence by priority.**

| Priority | Focus | Result |
|-----------|-----------------------|----------------------------------------------------------------|
| 1 | Human authority and no sending | Search of 14 source files finds no mail code, no send-like function, and no network code outside the AI module. Zero status changes made by the system in the scripted run. |
| 2 | Confidentiality | Access matrix for every role and department. Other departments and non-Associates are denied. An unassigned item is denied to every department until claimed, then open only to the claiming department. Each denial is logged. |
| 3 | Completeness | S1: 30 rows, 30 new, 0 unaccounted. S7: 32 rows, 2 new, 29 known, 1 exception, 0 unaccounted. |
| 4 | Classification and order | 0 differences in 30 classifications, 4 worklist orders, and 3 repeat-export flags against the hand-written files. |
| 5 | AI behavior | The offline matcher offers one Candidate in the synthetic queue, and the Associate confirms it. A provider that returns an email address is rejected by the checker in all 3 cases. With the provider down, classification is identical to a run with no AI. |
| 6 | Performance | A 2,000-row export is processed well under the 2-minute target. |
| Drafts | Draft comparison | 25 of 25 results and Advisers match the expected file. |

**Not measured.** The Associate's rating of sample drafts against NFR-6, a timed Associate run of S1 against the current method, and a test with network egress blocked were not done. The Claude provider has been tested only against a stand-in client, so the quality of live suggestions and wording is unknown. The timing was taken on the development machine.

**Limitations.** The tool reads exported files and does not see the live queue, so items arriving between exports appear after the next upload. Item data is held in memory for a session. Sign-in is simulated. Item ID uniqueness, immediate Title list changes without an approval step, and the Admin Associate's view of unassigned items need the Associate's confirmation.

**Open questions for the Associate.**

1. Is the action item number unique across exports?
2. May an Associate's Title list change take effect at once in production, given that the original design required rule-owner approval?
3. Should the Admin Associate see Contents and Account Numbers of unassigned items?

# 7. How the System Works

The workbench has a sidebar and six tabs. The sidebar holds the simulated sign-in, the two toggles for Done items and unassigned items, the file upload, two sample exports, and a reset. A banner above the tabs shows the time of the last export, a warning when it is old, a summary of the last upload, and a prompt when unassigned items match the user's department. Each banner has a button to dismiss it.

**Normal path.** The Associate loads an export. The worklist shows the department's items with Time-Sensitive items first, oldest first. Selecting any cell in a row shows the Item ID in a box that copies with one click, and a button opens the item. The Item tab shows the item's details and history. Choosing Mark In Progress creates the draft. The Associate reviews it, edits it, sends it from their own email client, and chooses Record as sent. Only then can the item be marked Acknowledged.

**Exception paths.** Each of these can be shown with the supplied data.

```{=latex}
\small
```

| Situation | What the Associate sees |
|----------------------------|--------------------------------------------------------------------|
| A file with a missing column | A banner names the column and states that nothing was registered. |
| A later export with a retitled item, a missing item, and a repeated Item ID | Flags on the first two and an entry on the exceptions list for the third, with counts that add up to the file. |
| A Title on two department lists | The item appears only on the unassigned list, naming both departments, and each department is asked to review it. |
| A Title on no list that resembles a listed Title | The unassigned list shows a Candidate with its reason and source. Only the suggested department, or the Admin Associate, can confirm it. Anyone can dismiss it. |
| A Title on no list with no resemblance | The unassigned list shows the Title only until a department claims it. |
| An account missing from the directory | The draft is blocked, a notice names the problem, and the Associate can retry once the directory is fixed. |
| A new Time-Sensitive item | A notice with the Item ID and Title appears for the owning department, and the Associate dismisses it when read. |
| A user who is not an Associate | Every view is refused and the attempt appears in the Activity tab. |
| The AI service is unavailable | The tool carries on with rules and templates, and the sidebar says why no suggestions appear. |

```{=latex}
\normalsize
```

**Title lists.** An Associate adds or removes a Title in their department's list and may mark an added Title Time Sensitive. The change applies at once, items are reclassified, and the tab lists every item that moved. The Admin Associate chooses the department to edit.

**Running it.** The README gives the setup script, the command to start the app, the command to run the tests, and the demonstration path. The sample exports and expected results are in `data/`, and `python scripts/run_validation.py` rebuilds the validation evidence.

# AI-Assistance Note

This report was drafted with GenAI (Claude) assistance. The author reviewed and revised it against the working prototype, the decision log, and the validation evidence, and made the final decisions on scope, changes to the plan, and open questions.
