"""Generate the synthetic data bundle used for the prototype and its tests.

Every row below is invented. The expected placement of each item is written by
hand in ROWS so the tests compare the engine against an independent source.
Only the worklist order is computed here, with a plain sort.

Usage:
    python scripts/generate_synthetic_data.py            # small bundle
    python scripts/generate_synthetic_data.py --large 2000   # adds data/generated/
"""
import argparse
import csv
import random
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# ---------------------------------------------------------------- Title lists
# (department, entry prefix, [(title, priority)])
TITLE_LISTS = [
    ("Trading", "TRD", [
        ("Advisory Notification", ""), ("Managed Account Contribution", ""),
        ("Day Trade activity", "High"), ("Tender Fund Notice", ""),
        ("ACAT reject Liquidation", ""), ("Trade Activity Violation", "High"),
        ("Technical Liquidation Violation", "High"), ("Technical Liquidation Freeze", "High"),
        ("Regulatory Liquidation Freeze", "High"), ("Mutual Fund Order cancellation", ""),
        ("Alternative Trading Notice", ""), ("Uncovered Options", "High")]),
    ("Cashiering", "CSH", [
        ("Misc Debit", ""), ("Periodic Update", ""), ("Wire notification", "High"),
        ("check notification", "High"), ("Trade Date Deficit", ""),
        ("Roth Conversion Notice", ""), ("IRA limit reached", ""), ("ACH rejected", "High")]),
    ("Accounts", "ACC", [
        ("Advisory Notification", ""), ("Address change", ""), ("Documents received", ""),
        ("AOM notice", ""), ("Account restriction", "High"), ("Mailing not on file", "")]),
    ("Transfers", "TRF", [
        ("ACAT accepted", ""), ("ACAT rejected", "High"), ("Free gifting", ""),
        ("Stock transferred", ""), ("Restricted Stock", "High")]),
]

# ------------------------------------------------------------------ Contents
CONTENTS = {
    "managed account contribution/advisory notification": "A contribution was posted to a managed account and an advisory notice was generated. Please review the contribution and confirm the notice.",
    "day trade activity": "The account made four same-day round trips in equities. Please review the activity against the account's trading permissions.",
    "tender fund notice": "A tender offer was announced for a fund held in the account. Please confirm the client's election before the deadline.",
    "acat reject liquidation": "An account transfer request was rejected and the position was queued for liquidation. Please contact the client about the rejected transfer.",
    "trade activity violation": "A trade activity rule was breached on the account. Please review the trades and respond with a corrective plan.",
    "technical liquidation violation": "The account fell below a technical requirement and positions may be liquidated. Please review and respond today.",
    "technical liquidation freeze": "A technical freeze was placed on the account pending review. Please confirm the account's standing.",
    "regulatory liquidation freeze": "A regulatory freeze was placed on the account. No liquidation will occur until the freeze is cleared.",
    "mutual fund order cancellation": "A mutual fund order was cancelled before settlement. Please confirm whether the client wants to reorder.",
    "alternative trading notice": "A notice was issued about an alternative trading venue used for a recent order. Please review the order details.",
    "uncovered options": "An options position is not fully covered. Please review the position and add coverage or close it.",
    "address change": "The mailing address on the account was changed. Please confirm the change with the client.",
    "account restriction": "A restriction was placed on the account and activity is limited. Please review the reason and respond.",
    "documents received": "Supporting documents were received for the account. Please confirm they are complete.",
    "wire notification": "An incoming wire was posted to the account. Please confirm the source with the client.",
    "check notification": "A check deposit was received and is on hold. Please confirm the expected funds date.",
    "misc debit": "A miscellaneous debit was posted to the account. Please review the charge with the client.",
    "ira limit reached": "The annual contribution limit was reached for a retirement account. Please advise the client.",
    "ach rejected": "An ACH transfer was rejected by the receiving bank. Please contact the client to correct the bank details.",
    "acat accepted": "An account transfer was accepted and assets will move this week. Please inform the client.",
    "acat rejected": "An account transfer was rejected for a mismatch in account details. Please contact the client.",
    "restricted stock": "A restricted stock position was received and has a holding period. Please review the restriction.",
    "advisory notification": "An advisory notice was generated for the account. Please review and acknowledge it.",
    "wire notification update": "An update was posted to an earlier wire notice. Please review the new details.",
    "quarterly statement hold": "The quarterly statement was placed on hold. Please confirm the delivery preference with the client.",
    "margin call escalation": "A margin call was escalated after no response. Please contact the client today.",
    "ira limit exceeded": "A retirement contribution exceeded the annual limit. Please advise the client on a correction.",
    "managed account contribution": "A contribution was posted to a managed account. Please confirm the amount with the client.",
    "periodic update": "A periodic update is due on the account. Please review and send the update to the client.",
    "trade date deficit": "A trade date deficit was found on the account. Please review the funds needed to settle.",
    "roth conversion notice": "A Roth conversion was processed on the account. Please confirm the tax details with the client.",
    "aom notice": "An account opening notice was issued. Please confirm the account details with the client.",
    "mailing not on file": "No mailing address is on file for the account. Please collect the address from the client.",
    "free gifting": "A free gift of securities was requested between accounts. Please review the request.",
    "stock transferred": "Shares were transferred out of the account. Please confirm the transfer with the client.",
}

# ---------------------------------------------------------------------- Rows
# item_id, raw title, date, account, rep, firm, placement, state, time_sensitive,
# matching departments (for Needs Assignment), suggestion (offline provider)
D = "Needs Assignment"
R = "Rule-Matched"
ROWS = [
    # The eleven items from the supplied queue
    (147899489, "Managed Account Contribution/Advisory Notification", "12/01/2026", 85851213, "BOB1", "Bob's Investors", "Unassigned", D, "No", "Trading;Accounts", ""),
    (154858696, "Day Trade activity", "12/02/2026", 31251545, "STAR", "Star Wealth", "Trading", R, "Yes", "", ""),
    (565123489, "Tender Fund Notice", "12/01/2026", 45489636, "OBI1", "Obi-ONE Financial", "Trading", R, "No", "", ""),
    (112145874, "ACAT reject Liquidation", "12/02/2026", 45489642, "OBI2", "Obi-ONE Financial", "Trading", R, "No", "", ""),
    (998552111, "***Trade Activity Violation***", "12/02/2026", 45489636, "OBI1", "Obi-ONE Financial", "Trading", R, "Yes", "", ""),
    (189456311, "Technical Liquidation Violation", "12/01/2026", 59563525, "DAAD", "Darth Advisors", "Trading", R, "Yes", "", ""),
    (454877888, "Technical Liquidation Freeze", "12/01/2026", 12120077, "TRTA", "Trading Tauntauns", "Trading", R, "Yes", "", ""),
    (569414555, "Regulatory Liquidation Freeze", "12/01/2026", 58963232, "HOHO", "Hobbit Holdings", "Trading", R, "Yes", "", ""),
    (111885460, "Mutual Fund Order cancellation", "12/01/2026", 69666552, "NUY1", "Invest In the Nu You", "Trading", R, "No", "", ""),
    (89915550, "Alternative Trading Notice", "12/01/2026", 89563214, "COPY", "Copy of a Copy Advisors", "Trading", R, "No", "", ""),
    (665655225, "Uncovered Options", "12/01/2026", 23569696, "CONT", "Control your Finances", "Trading", R, "Yes", "", ""),
    # Accounts
    (220000001, "Address change", "12/01/2026", 71000001, "HOTH", "Hoth Wealth Partners", "Accounts", R, "No", "", ""),
    (220000002, "Account restriction", "12/02/2026", 71000002, "ENDR", "Endor Advisory Group", "Accounts", R, "Yes", "", ""),
    (220000003, "Documents received", "12/01/2026", 71000003, "NABO", "Naboo Capital", "Accounts", R, "No", "", ""),
    (220000004, "*Account restriction", "12/02/2026", 71000001, "HOTH", "Hoth Wealth Partners", "Accounts", R, "Yes", "", ""),
    # Cashiering (includes lower-case and extra-space titles)
    (220000005, "Wire notification", "12/02/2026", 71000004, "TATO", "Tatooine Trust", "Cashiering", R, "Yes", "", ""),
    (220000006, "check notification", "12/01/2026", 71000005, "DAGO", "Dagobah Holdings", "Cashiering", R, "Yes", "", ""),
    (220000007, "  Misc   Debit  ", "12/01/2026", 71000004, "TATO", "Tatooine Trust", "Cashiering", R, "No", "", ""),
    (220000008, "IRA limit reached", "12/01/2026", 71000005, "DAGO", "Dagobah Holdings", "Cashiering", R, "No", "", ""),
    (220000009, "**ACH rejected", "12/02/2026", 71000006, "BESP", "Bespin Financial", "Cashiering", R, "Yes", "", ""),
    # Transfers
    (220000010, "ACAT accepted", "12/01/2026", 71000006, "BESP", "Bespin Financial", "Transfers", R, "No", "", ""),
    (220000011, "ACAT rejected", "12/02/2026", 71000007, "KAMI", "Kamino Wealth", "Transfers", R, "Yes", "", ""),
    (220000012, "Restricted Stock", "12/01/2026", 71000007, "KAMI", "Kamino Wealth", "Transfers", R, "Yes", "", ""),
    # Overlap, renamed, and unmatched titles
    (220000013, "Advisory Notification", "12/02/2026", 71000008, "JAKU", "Jakku Investments", "Unassigned", D, "No", "Trading;Accounts", ""),
    (220000014, "Wire Notification Update", "12/02/2026", 71000004, "TATO", "Tatooine Trust", "Unassigned", D, "No", "", "Cashiering"),
    (220000015, "Quarterly Statement Hold", "12/01/2026", 71000008, "JAKU", "Jakku Investments", "Unassigned", D, "No", "", ""),
    (220000016, "***Margin Call Escalation***", "12/02/2026", 71000003, "NABO", "Naboo Capital", "Unassigned", D, "Yes", "", ""),
    # Same Adviser as item 154858696 (two separate drafts)
    (220000017, "Uncovered Options", "12/02/2026", 31251545, "STAR", "Star Wealth", "Trading", R, "Yes", "", ""),
    # Draft lookup failures
    (220000018, "Tender Fund Notice", "12/02/2026", 99999999, "ZZZZ", "Missing Directory Firm", "Trading", R, "No", "", ""),
    (220000019, "Mutual Fund Order cancellation", "12/02/2026", 77777777, "DUPE", "Duplicate Directory Firm", "Trading", R, "No", "", ""),
]

NAMES = ["Ada Whitfield", "Ben Okafor", "Cora Lindqvist", "Dev Raman", "Elena Voss",
         "Felix Marrow", "Gwen Abara", "Hugo Pellerin", "Iris Tanaka", "Jonas Keller",
         "Kira Nowak", "Liam Duarte", "Mina Castellan", "Noel Varga", "Opal Reyes",
         "Pavel Iliev", "Quinn Hartley", "Rosa Delgado", "Sami Haddad", "Tessa Brandt"]

EXPORT_HEADER = ["Action Item Title", "Action item number", "Date", "Account number",
                 "Status", "Firm name", "Rep code", "Contents"]


def contents_for(raw_title):
    key = " ".join(raw_title.strip().strip("*").split()).lower()
    return CONTENTS[key]


def export_row(r, status="New", title=None):
    return [title if title is not None else r[1], r[0], r[2], r[3], status, r[5], r[4],
            contents_for(r[1])]


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def check_one_rep_per_account(rows):
    """An Account Number belongs to exactly one Rep Code and one Firm."""
    owners = {}
    for r in rows:
        owner = (r[4], r[5])
        if owners.setdefault(r[3], owner) != owner:
            raise ValueError(f"Account {r[3]} appears with more than one Rep Code or Firm")


def main(large):
    check_one_rep_per_account(ROWS)
    # Title lists
    rows = []
    for dept, prefix, titles in TITLE_LISTS:
        for n, (title, prio) in enumerate(titles, 1):
            rows.append([f"{prefix}-{n:03d}", dept, title, prio, "v1"])
    write_csv(DATA / "rules" / "title_lists_v1.csv",
              ["Entry ID", "Department", "Title", "Priority", "Version"], rows)

    # Adviser directory (one Adviser per Account Number; Rep Code kept for reference)
    seen, directory = {}, []
    for r in ROWS:
        key = r[3]
        if key in seen or r[3] == 99999999:
            continue
        seen[key] = NAMES[len(seen) % len(NAMES)]
        name = seen[key]
        directory.append([r[3], r[4], r[5], name, name.lower().replace(" ", ".") + "@example.test"])
    directory.append([77777777, "DUPE", "Duplicate Directory Firm", "Rory Quill", "rory.quill@example.test"])
    write_csv(DATA / "directory" / "advisers.csv",
              ["Account Number", "Rep Code", "Firm Name", "Adviser Name", "Adviser Email"], directory)

    # Day 1 export
    day1 = [export_row(r) for r in ROWS]
    write_csv(DATA / "queue" / "day1_export.csv", EXPORT_HEADER, day1)

    # Update export: omits 220000015, retitles 220000008, status differs on 154858696,
    # adds a new asterisk item and a new plain item, repeats an Item ID.
    upd = []
    for r in ROWS:
        if r[0] == 220000015:
            continue
        if r[0] == 220000008:
            upd.append(export_row(r, title="IRA limit exceeded"))
        elif r[0] == 154858696:
            upd.append(export_row(r, status="In Progress"))
        else:
            upd.append(export_row(r))
    upd.append(["***Day Trade activity***", 330000001, "12/03/2026", 31251545, "New",
                "Star Wealth", "STAR", CONTENTS["day trade activity"]])
    upd.append(["Free gifting", 330000002, "12/03/2026", 71000007, "New",
                "Kamino Wealth", "KAMI", CONTENTS["free gifting"]])
    upd.append(["Stock transferred", 330000002, "12/03/2026", 71000007, "New",
                "Kamino Wealth", "KAMI", CONTENTS["stock transferred"]])
    write_csv(DATA / "queue" / "day1_update_export.csv", EXPORT_HEADER, upd)

    # Invalid files
    missing = [[c for i, c in enumerate(row) if i != 3] for row in [EXPORT_HEADER] + day1[:4]]
    write_csv(DATA / "queue" / "invalid_missing_column.csv", missing[0], missing[1:])
    blank = [row[:] for row in day1[:5]]
    blank[2][3] = ""  # blank Account number
    write_csv(DATA / "queue" / "invalid_blank_value.csv", EXPORT_HEADER, blank)

    # Expected results
    exp = [[r[0], r[6], r[7], r[8], r[9], r[10]] for r in ROWS]
    write_csv(DATA / "expected" / "day1_classification.csv",
              ["Item ID", "Placement", "Classification State", "Time Sensitive",
               "Matching Departments", "Suggested Department (offline provider)"], exp)

    order = []
    for dept, _, _ in TITLE_LISTS:
        items = [r for r in ROWS if r[6] == dept]
        items.sort(key=lambda r: (0 if r[8] == "Yes" else 1,
                                  datetime.strptime(r[2], "%m/%d/%Y"), r[0]))
        order += [[dept, pos, r[0], r[8]] for pos, r in enumerate(items, 1)]
    write_csv(DATA / "expected" / "day1_worklists.csv",
              ["Department", "Position", "Item ID", "Time Sensitive"], order)

    recon = [[330000001, "New"], [330000002, "New"], [330000002, "Intake exception: repeated Item ID, second row"],
             [220000015, "Not in Latest Export"], [220000008, "Title Changed"],
             [154858696, "Status Differs"]]
    write_csv(DATA / "expected" / "update_reconciliation.csv", ["Item ID", "Expected Result"], recon)

    drafts = []
    for r in ROWS:
        if r[6] == "Unassigned":
            continue
        matches = [d for d in directory if d[0] == r[3]]
        if r[3] == 99999999:
            matches = []
        if len(matches) == 1:
            drafts.append([r[0], "Drafted", matches[0][4]])
        elif not matches:
            drafts.append([r[0], "Blocked: no Adviser found", ""])
        else:
            drafts.append([r[0], "Blocked: several Advisers found", ""])
    write_csv(DATA / "expected" / "day1_drafts.csv",
              ["Item ID", "Expected Draft Result", "Adviser Email"], drafts)

    if large:
        rng = random.Random(4010)
        titles = [t for _, _, ts in TITLE_LISTS for t, _ in ts]
        extra = ["Quarterly Statement Hold", "Wire Notification Update", "Margin Call Escalation"]
        out = []
        for n in range(large):
            t = rng.choice(titles + extra)
            if rng.random() < 0.08:
                t = "***" + t + "***"
            acct = 60000000 + rng.randint(0, 400)
            out.append([t, 500000000 + n, f"12/{rng.randint(1, 5):02d}/2026", acct, "New",
                        f"Synthetic Firm {acct % 40:02d}", f"S{acct % 40:03d}", contents_for(t)])
        write_csv(DATA / "generated" / f"large_export_{large}.csv", EXPORT_HEADER, out)

    print("Synthetic data written to", DATA)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--large", type=int, default=0)
    main(ap.parse_args().large)
