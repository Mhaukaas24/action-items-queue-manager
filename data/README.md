# Synthetic Data

Everything in this folder is invented. It contains no real client, Account, Adviser, or Firm information, and the email addresses use the reserved `example.test` domain. Regenerate the files with `python scripts/generate_synthetic_data.py`. Add `--large 2000` to build the performance file in `data/generated/`, which is not committed.

| File | Purpose |
|------|---------|
| `rules/title_lists_v1.csv` | Title lists for Trading, Cashiering, Accounts, and Transfers. Priority High marks a Time-Sensitive Title. |
| `directory/advisers.csv` | Read-only Adviser directory, keyed by Account Number. Each Account Number has one Rep Code. |
| `queue/day1_export.csv` | First export of the day, 30 items covering every department and exception path. |
| `queue/day1_update_export.csv` | Later export that adds, omits, retitles, and repeats items. |
| `queue/original_export_no_contents.csv` | The supplied export as it comes, with no Contents column. It must be accepted. |
| `queue/invalid_missing_column.csv` | Export missing the Account number column. It must be rejected whole. |
| `queue/invalid_blank_value.csv` | Export with one blank Account number. That row must land on the intake exceptions list. |
| `expected/day1_classification.csv` | Hand-written placement, state, and Time-Sensitive result for each item. |
| `expected/day1_worklists.csv` | Expected worklist order for each department. |
| `expected/update_reconciliation.csv` | Expected result for each difference in the update export. |
| `expected/day1_drafts.csv` | Expected draft outcome and recipient for each assigned item. |

## What the day-1 export exercises

| Case | Items |
|------|-------|
| Exact match, one department | Most items |
| Time-Sensitive by list rule | Day Trade activity, Wire notification, and others marked High |
| Time-Sensitive by asterisks, leading, trailing, or both | `***Trade Activity Violation***`, `*Account restriction`, `**ACH rejected` |
| Case and spacing differences | `check notification`, `  Misc   Debit  ` |
| Combined Title split on a slash, overlapping departments | `Managed Account Contribution/Advisory Notification` |
| Title listed in two departments | `Advisory Notification` |
| Renamed Title with a close list entry | `Wire Notification Update` |
| Unmatched Title with no suggestion | `Quarterly Statement Hold` |
| Unmatched Title with asterisks | `***Margin Call Escalation***` |
| Two items for one Adviser | `Day Trade activity` and `Uncovered Options` for account 31251545 |
| Draft blocked, no Adviser found | Account 99999999 |
| Draft blocked, several Advisers found | Account 77777777 |

The expected-result files were written by hand from these cases and must be reviewed by the author. Only the worklist order is produced by a plain sort in the generator.
