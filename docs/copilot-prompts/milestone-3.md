# Milestone 3: Core engine (Copilot prompts)

The tests in `tests/` are already written and define the required behavior. Copilot writes the modules, you run the tests, and Claude reviews the result.

## One-time setup in VS Code

1. Open the folder `action-items-queue-manager` in VS Code (File, Open Folder).
2. Open a terminal (Terminal, New Terminal) and run `.\.venv\Scripts\Activate.ps1`. Check that the prompt shows `(.venv)`.
3. Open Copilot Chat and switch it to **Agent** mode using the mode dropdown in the chat box. Agent mode can create files and run the tests.
4. Copilot reads `.github/copilot-instructions.md` on its own. No action is needed.

## How to run each prompt

1. Start a **new chat** for each prompt so earlier context does not pile up.
2. Attach the files named under "Attach" by typing `#` and the file name in the chat box, or by dragging them in.
3. Paste the prompt and send it.
4. Review every file Copilot proposes before choosing **Keep**. Reject any change to `tests/` or `data/`.
5. Run the test command shown under "Check" in the terminal. If tests fail, paste the failure output back into the same chat and ask Copilot to fix the module, not the test.
6. Do the prompts in order. When all four are done, tell Claude and paste the final `python -m pytest -q` output.

---

## Prompt 1: audit log and rule library

**Attach:** `tests/test_rules.py`, `tests/conftest.py`, `data/rules/title_lists_v1.csv`

```text
Create src/audit.py and src/rules.py so that every test in tests/test_rules.py passes. Do not edit the tests.

src/audit.py
- @dataclass AuditEvent: event_id:int, time:datetime, actor:str, item_id:int|None, action:str, before:str, after:str, reason:str.
- class AuditLog with: events (list, append-only); record(actor, action, item_id=None, before="", after="", reason="", time=None) -> AuditEvent (event_id counts up from 1; time defaults to datetime.now()); by_action(action) -> list[AuditEvent]; to_jsonl(path) writing one JSON object per event.

src/rules.py
- normalize_title(raw:str) -> tuple[str, int]. Trim, collapse repeated spaces to one, lower-case, and remove asterisks from BOTH ends. Return (normalized, marker) where marker is the total number of asterisks removed.
- @dataclass(frozen=True) Entry: entry_id, department, title, priority ("High" or ""), version.
- class RuleLibrary:
  - from_csv(path) classmethod. Columns: Entry ID, Department, Title, Priority, Version. departments is the list of departments in order of first appearance. version is the highest version in the file, like "v1".
  - entries (list[Entry]), departments (list[str]), version (str), history (list[dict] with keys version, action, department, title, author, time).
  - lookup(title) -> list[Entry]: entries whose normalized title equals normalize_title(title)[0]. Matching is case and space insensitive.
  - with_added_title(department, title, time_sensitive, author) -> RuleLibrary: returns a NEW library with the next version ("v1" becomes "v2"), a new entry whose id continues the department prefix numbering (for example CSH-009), priority "High" when time_sensitive else "", and a history record with action "add". Raise ValueError for an unknown department or a title that already exists in that department. The original library must not change.
  - with_removed_title(department, title, author) -> RuleLibrary: same idea, action "remove". Raise KeyError when the title is not in that department.
  - to_csv(path): write the same columns, so from_csv(to_csv(x)) gives an equal library.
- Use only the standard library.

Then run: python -m pytest tests/test_rules.py -q and fix src/ until all tests pass.
```

**Check:** `python -m pytest tests/test_rules.py -q`

---

## Prompt 2: case store and export intake

**Attach:** `tests/test_intake.py`, `tests/conftest.py`, `src/audit.py`, `data/queue/day1_export.csv`, `data/queue/day1_update_export.csv`, `docs/design-decisions.md`

```text
Create src/store.py and src/intake.py so that every test in tests/test_intake.py passes. Do not edit the tests. (The last test needs data/generated/large_export_2000.csv and is skipped if the file is missing.)

src/store.py
- @dataclass Item: item_id:int, title:str, account_number:str, contents:str, date_created:datetime, export_status:str, firm_name:str, rep_code:str, source_file:str, source_row:int, first_seen:datetime, last_seen:datetime, case_status:str="New", in_latest_export:bool=True, flags:list[str] (default empty list).
- @dataclass IntakeException: source_file:str, row:int, reason:str, raw:dict.
- class CaseStore: add(item), get(item_id) (KeyError when missing), has(item_id), all() -> list[Item] in insertion order, count(), last_export_at (datetime or None), exceptions (list[IntakeException]).

src/intake.py
- Column names in the supplied exports: "Action Item Title", "Action item number", "Date", "Account number", "Status", "Firm name", "Rep code", "Contents". Also accept the schema names "Title", "Item ID", "Date Created", "Account Number", "Status", "Contents" (header match is case-insensitive and ignores surrounding spaces).
- Required values: Title, Item ID, Account Number, Date Created, Status, Contents. Firm name and Rep code are kept but optional.
- @dataclass IntakeReport: source_name, source_rows, accepted, error, registered_at, new_ids (list[int]), unchanged_ids (list[int]), exceptions (list[IntakeException]), flags (dict with the three keys "Title Changed", "Status Differs", "Not in Latest Export", each a list[int]). Method reconciles() returns source_rows == len(new_ids)+len(unchanged_ids)+len(exceptions).
- register_export(source, store, audit, source_name=None, now=None) -> IntakeReport. source is a path or a file-like object (text or bytes; decode bytes as utf-8-sig). source_name defaults to the file name. now defaults to datetime.now().
  1. A file missing any required column is rejected whole: accepted=False, error names the missing column(s) using the name found in the standard column list above, nothing is registered, and audit gets one "file_rejected" event.
  2. A row with a blank required value, a non-integer Item ID, or a date that is not MM/DD/YYYY or YYYY-MM-DD becomes an IntakeException (row = file line number, header is line 1; reason names the column). It is also appended to store.exceptions and logged with action "intake_exception". Other rows continue.
  3. A repeated Item ID inside one file: keep the first row, make the later row an exception with reason containing "repeated Item ID".
  4. New Item ID: add an Item (title stored exactly as exported, source_row = file line number, case_status "New") and log audit action "register" with actor "C1 Export Intake", the item_id, after="New", reason=f"{source_name} row {line}".
  5. Known Item ID present in the file: leave it unchanged except last_seen and in_latest_export=True, and add it to unchanged_ids. If the exported title differs from the stored title, add flag "Title Changed" to the item. If the exported Status differs from the item's case_status, add flag "Status Differs". Never change title or case_status. Remove the flag "Not in Latest Export" and set in_latest_export True when the item is back. Each flag added is logged with action "flag".
  6. Known item absent from this file: set in_latest_export False, add flag "Not in Latest Export" (once), log it. Never delete anything.
  7. flags in the report lists the item IDs flagged in this run. Set store.last_export_at and report.registered_at to now.
  8. Validate the whole file first and apply changes only after every row has been parsed.
- Use only the standard library (csv, io, datetime, pathlib).

Then run: python -m pytest tests/test_intake.py -q and fix src/ until all tests pass.
```

**Check:** `python -m pytest tests/test_intake.py -q`

---

## Prompt 3: classification engine

**Attach:** `tests/test_classifier.py`, `tests/conftest.py`, `src/rules.py`, `src/store.py`, `data/expected/day1_classification.csv`

```text
Create src/classifier.py so that every test in tests/test_classifier.py passes. Do not edit the tests.

- @dataclass Classification: item_id:int, placement:str (a department name or "Unassigned"), state:str ("Rule-Matched" or "Needs Assignment"), time_sensitive:bool, ts_causes:list[str], marker:int, matching_departments:list[str], matched_entry_ids:list[str], list_version:str.
- classify(item, rules) -> Classification:
  1. (normalized, marker) = normalize_title(item.title).
  2. entries = rules.lookup(item.title). If there are none and the normalized title contains "/", split on "/" and use the union of rules.lookup(part) for each part.
  3. matching_departments = the departments of the entries, listed in the order of rules.departments, without duplicates. matched_entry_ids = the entry ids.
  4. Exactly one department: placement = that department, state "Rule-Matched". Two or more departments: placement "Unassigned", state "Needs Assignment", and choose nothing. No entries: placement "Unassigned", state "Needs Assignment", matching_departments empty.
  5. Time sensitive: causes include "asterisks" when marker > 0, plus the entry_id of every matched entry with priority "High" but ONLY when the item is placed in a department. An unassigned item is time sensitive only through asterisks. time_sensitive = bool(ts_causes).
  6. list_version = rules.version.
- classify_all(store, rules) -> dict[int, Classification] for every item in the store.
- @dataclass Change: item_id, old, new (both Classification).
- change_report(store, old, new) -> list[Change]: items whose placement, state, or time_sensitive differ between the two dicts, skipping items whose case_status is "Acknowledged". Ordered by item_id. It must not modify the store or either dict.
- Use only the standard library.

Then run: python -m pytest tests/test_classifier.py -q and fix src/ until all tests pass.
```

**Check:** `python -m pytest tests/test_classifier.py -q`

---

## Prompt 4: worklists and notices

**Attach:** `tests/test_worklist.py`, `tests/conftest.py`, `src/store.py`, `src/classifier.py`, `data/expected/day1_worklists.csv`

```text
Create src/worklist.py so that every test in tests/test_worklist.py passes. Do not edit the tests.

- @dataclass WorkRow: item_id:int, title:str, date_created:datetime, time_sensitive:bool, placement:str, state:str, case_status:str, matching_departments:list[str], review_needed:bool, flags:list[str]. It must NOT contain contents, account number, Firm name, or Rep code.
- build_worklist(store, classifications, department, include_done=False, include_unassigned=False) -> list[WorkRow]:
  - Include items placed in the department. When include_unassigned is True also include every item placed in "Unassigned". Items whose case_status is "Acknowledged" (shown to Associates as Done) are left out unless include_done is True.
  - Sort with Time Sensitive items first, then oldest date_created, then lowest item_id: key = (not time_sensitive, date_created, item_id). Unassigned rows are sorted in with the rest by the same key.
  - review_needed is True for an unassigned row whose matching_departments contains the department.
- review_needed(store, classifications, department) -> list[WorkRow]: unassigned items whose matching_departments contain the department, not Acknowledged, same sort order, with review_needed True.
- @dataclass Notice: item_id:int, department:str, title:str, message:str. No other item fields.
- notices_for_new_items(new_ids, store, classifications) -> list[Notice]: one notice for each new item that is time sensitive. department is the item's placement, or "All" when the item is Unassigned. title is the item's title as exported. message is a short plain sentence naming the Title and department.
- Use only the standard library.

Then run: python -m pytest -q (the whole suite) and fix src/ until every test passes.
```

**Check:** `python -m pytest -q`

---

## After the four prompts

Tell Claude it is done and paste the last `pytest` output. Claude will read each module, check it against the requirements, look for gaps the tests do not cover, and record what Copilot got right or wrong in `ai_interactions.md`.
