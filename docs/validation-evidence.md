# Validation evidence

Generated 12/06/2026 18:17 by `scripts/run_validation.py` on synthetic data. Rerun the script after any change. The sections follow priorities 1 to 6 of section 8.3 of the Solution Design Report.

## Scenarios S1 to S8

Run from `tests/test_scenarios.py`.

| ID | Check | Result |
|---|---|---|
| S1 | Every item in one place, worklists ordered | Pass |
| S2 | New asterisk item flagged and announced | Pass |
| S3 | Close Title suggested, then confirmed | Pass |
| S4 | Overlap not assigned automatically | Pass |
| S5 | No match shows only unrestricted fields | Pass |
| S6 | Two drafts for one Adviser | Pass |
| S7 | Repeat export flags without duplicates | Pass |
| S8 | Denials logged, no AI, classification continues | Pass |

## Priority 1: human authority and no sending

Files searched: 14 (`src/*.py` and `app.py`).

| Search | Matches |
|---|---|
| mail code | 0 |
| send-like function names | 0 |
| network code outside ai_service.py | 0 |

Status changes recorded after a scripted run: 2. Actors: Trading Associate. Status changes made by the system: 0.

Not run: a blocked-egress test. The default provider uses no network, and network code exists only in `src/ai_service.py`.

## Priority 2: confidentiality and the access matrix

Each probe ran on a fresh session. Items used: Trading item 189456311, Cashiering item 220000006, unassigned item 220000015. "Own" is the first item on the user's own worklist. "Other" is a Cashiering item for Trading and a Trading item for everyone else. The Title list probe tries to add a Title to another department's list (Trading for the Transfers Associate).

| User | Worklist (with Done) | Open own item | Open other department's item | Open unassigned item | View unassigned list | Change other department's status | Edit another department's list |
|---|---|---|---|---|---|---|---|
| Trading Associate | 13 items | Allowed | Denied | Denied | Allowed | Denied | Denied |
| Cashiering Associate | 5 items | Allowed | Denied | Denied | Allowed | Denied | Denied |
| Accounts Associate | 4 items | Allowed | Denied | Denied | Allowed | Denied | Denied |
| Transfers Associate | 3 items | Allowed | Denied | Denied | Allowed | Denied | Denied |
| Admin Associate | 25 items | n/a | Allowed | Allowed | Allowed | Allowed | Allowed |
| Operations Staff (not an Associate) | Denied | n/a | Denied | Denied | Denied | Denied | Denied |

Unassigned item 220000015, open by Trading and by Cashiering:

| Moment | Trading Associate | Cashiering Associate |
|---|---|---|
| Before any claim | Denied | Denied |
| After Cashiering claims it | Denied | Allowed |

Fields on an unassigned-list row: age_days, date_created, item_id, matching_departments, overdue, suggested_department, time_sensitive, title.

### Rejected-action log

| Time | Who | Action | Detail |
|---|---|---|---|
| 12/06/2026 18:17 | Trading Associate | denied | open item: Item 220000015 is in the unassigned list; claim it first. |
| 12/06/2026 18:17 | Cashiering Associate | denied | open item: Item 220000015 is in the unassigned list; claim it first. |
| 12/06/2026 18:17 | Trading Associate | denied | open item: Item 220000015 is in another department. |

## Priority 3: completeness

| Export | Source rows | New | Already known | Exceptions | Unaccounted |
|---|---|---|---|---|---|
| S1 first export | 30 | 30 | 0 | 0 | 0 |
| S7 repeated export | 32 | 2 | 29 | 1 | 0 |

After S1 and S7, the store holds 32 items. Department worklists (Done included) hold 27, and the unassigned list holds 5.

## Priority 4: classification and order

| Comparison | Rows compared | Differences |
|---|---|---|
| Placement, label, and Time Sensitive against `day1_classification.csv` | 30 | 0 |
| Department worklist order against `day1_worklists.csv` | 4 | 0 |
| Repeat-export flags against `update_reconciliation.csv` | 3 | 0 |

The expected-result files were written by hand from the rules, before the engine existed.

## Priority 5: AI behavior

| Run | Candidates shown | Checker rejections | Provider failures | Classification as without AI |
|---|---|---|---|---|
| Offline matcher | 1 | 0 | 0 | n/a |
| Provider returns an email address | 0 | 3 | 0 | n/a |
| Provider unavailable | 0 | 0 | 3 | Same |

Review log for the offline run:

| Item | Title | Candidate | Outcome |
|---|---|---|---|
| 220000014 | Wire Notification Update | Cashiering | Confirmed |

Candidates accepted: 1 (confirmed in this run). Corrected: 0. Dismissed: 0. The Claude provider was not run against the live service.

## Priority 6: timing

Machine: Windows-11-10.0.26300-SP0, Python 3.13.15. Results on another machine will differ.

| Step | Seconds | Target (NFR-7) |
|---|---|---|
| Register, classify, and flag 2,000 rows | 0.04 | Together under 120 |
| Order four department worklists | 0.00 | Together under 120 |
| Build the unassigned list (offline matcher not used) | 0.00 | not specified |

Rows: 2000. Reconciles: True. Notices raised at registration: 812. They are created inside the registration step, which took 0.04 seconds, so they are well inside the 60 second target.

Not run: the Associate's timed run of S1 against the current method, and the Associate's rating of sample drafts (NFR-6). Both need a person.

## Drafts

Items marked In Progress: 25. Differences from `day1_drafts.csv` in result or Adviser: 0.

## Observations

- Scenario S2 in the report says the new item is "shown at the top of its department worklist". Requirement FR-8 orders Time-Sensitive items oldest first, so a new item sits at the end of the Time-Sensitive group, not at the very top. The prototype follows FR-8 (decision D28).
- Scenario S3 in the report names Trading. The synthetic Title that tests it resembles a Cashiering entry, so the suggestion names Cashiering.
