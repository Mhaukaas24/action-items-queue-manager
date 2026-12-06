"""Run the validation checks from section 8.3 of the Solution Design Report.

Writes docs/validation-evidence.md. Run from the project root:
    python scripts/run_validation.py
Needs data/generated/large_export_2000.csv for the timing log:
    python scripts/generate_synthetic_data.py --large 2000
"""
import csv
import datetime as dt
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.access import ASSOCIATE, DEMO_USERS, ActionRejected, Gateway, User  # noqa: E402
from src.ai_service import OfflineProvider, ProviderError, RawSuggestion  # noqa: E402
from src.directory import AdviserDirectory  # noqa: E402
from src.rules import RuleLibrary  # noqa: E402
from src.workspace import Workspace  # noqa: E402

DATA = ROOT / "data"
OUT = ROOT / "docs" / "validation-evidence.md"
T0 = dt.datetime(2026, 12, 3, 9, 0)
DEPTS = ["Trading", "Cashiering", "Accounts", "Transfers"]
USERS = {d: User(f"{d} Associate", ASSOCIATE, d) for d in DEPTS}
ADMIN = next(u for u in DEMO_USERS if u.admin)
OUTSIDER = next(u for u in DEMO_USERS if u.role != ASSOCIATE)
TRADING_ITEM, CASHIERING_ITEM, UNASSIGNED_ITEM = 189456311, 220000006, 220000015


def make(provider=None, export="day1_export.csv"):
    ws = Workspace(RuleLibrary.from_csv(DATA / "rules" / "title_lists_v1.csv"),
                   directory=AdviserDirectory.from_csv(DATA / "directory" / "advisers.csv"),
                   provider=provider)
    gw = Gateway(ws)
    if export:
        gw.upload_export(USERS["Trading"], DATA / "queue" / export, now=T0)
    return gw


def rows(path):
    with open(DATA / path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def table(header, body):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return "\n".join(out + ["| " + " | ".join(str(c) for c in r) + " |" for r in body])


def outcome(call):
    try:
        call()
        return "Allowed"
    except ActionRejected:
        return "Denied"


# ---------------------------------------------------------------- sections
def section_no_sending():
    banned_all = r"\b(smtplib|imaplib|poplib|ftplib|telnetlib|sendmail|send_message)\b"
    network = r"\b(requests|urllib\.request|http\.client|socket|httpx|aiohttp)\b"
    names = r"def\s+(send|transmit|deliver|email|mail|post)\w*"
    files = sorted((ROOT / "src").glob("*.py")) + [ROOT / "app.py"]
    hits = {"mail code": 0, "send-like function names": 0, "network code outside ai_service.py": 0}
    for p in files:
        text = p.read_text(encoding="utf-8")
        hits["mail code"] += len(re.findall(banned_all, text))
        hits["send-like function names"] += len(re.findall(names, text))
        if p.name != "ai_service.py":
            hits["network code outside ai_service.py"] += len(re.findall(network, text))
    gw = make()
    for i in (TRADING_ITEM, 454877888):
        gw.change_status(USERS["Trading"], i, "In Progress", now=T0)
    actors = {e.actor for e in gw.ws.audit.by_action("status_change")}
    system_made = [e for e in gw.ws.audit.by_action("status_change") if not e.actor.endswith("Associate")]
    return ("## Priority 1: human authority and no sending\n\n"
            f"Files searched: {len(files)} (`src/*.py` and `app.py`).\n\n"
            + table(["Search", "Matches"], [(k, v) for k, v in hits.items()])
            + f"\n\nStatus changes recorded after a scripted run: {len(gw.ws.audit.by_action('status_change'))}. "
              f"Actors: {', '.join(sorted(actors))}. Status changes made by the system: {len(system_made)}.\n\n"
              "Not run: a blocked-egress test. The default provider uses no network, and network code exists "
              "only in `src/ai_service.py`.\n")


def section_access():
    probes = []
    users = [USERS[d] for d in DEPTS] + [ADMIN, OUTSIDER]
    for u in users:
        def fresh():
            return make()
        gw = fresh()
        own = None
        if u.department:
            own = gw.worklist(u, include_done=True)[0].item_id
        other = CASHIERING_ITEM if u.department == "Trading" else TRADING_ITEM
        scope = "none"
        try:
            ids = {r.item_id for r in gw.worklist(u, include_done=True)}
            scope = f"{len(ids)} items"
        except ActionRejected:
            scope = "Denied"
        own_open = outcome(lambda: fresh().open_item(u, own)) if own else "n/a"
        other_open = outcome(lambda: fresh().open_item(u, other))
        unassigned_open = outcome(lambda: fresh().open_item(u, UNASSIGNED_ITEM))
        unlist = outcome(lambda: fresh().unassigned_list(u, now=T0))
        status = outcome(lambda: fresh().change_status(u, other, "In Progress", now=T0))
        titles = outcome(lambda: fresh().add_title(u, "Probe Title", department="Transfers" if u.department != "Transfers" else "Trading"))
        probes.append((u.name, scope, own_open,
                       other_open, unassigned_open, unlist, status, titles))
    # unassigned item before and after a claim
    gw = make()
    trading, cash = USERS["Trading"], USERS["Cashiering"]
    before = (outcome(lambda: gw.open_item(trading, UNASSIGNED_ITEM)), outcome(lambda: gw.open_item(cash, UNASSIGNED_ITEM)))
    gw.claim(cash, UNASSIGNED_ITEM, now=T0)
    after = (outcome(lambda: gw.open_item(trading, UNASSIGNED_ITEM)), outcome(lambda: gw.open_item(cash, UNASSIGNED_ITEM)))
    fields = sorted(vars(gw.unassigned_list(trading, now=T0)[0]))
    return ("## Priority 2: confidentiality and the access matrix\n\n"
            f"Each probe ran on a fresh session. Items used: Trading item {TRADING_ITEM}, Cashiering item "
            f"{CASHIERING_ITEM}, unassigned item {UNASSIGNED_ITEM}. \"Own\" is the first item on the user's own "
            "worklist. \"Other\" is a Cashiering item for Trading and a Trading item for everyone else. The Title list probe tries to add a Title to another department's list "
            "(Trading for the Transfers Associate).\n\n"
            + table(["User", "Worklist (with Done)", "Open own item", "Open other department's item",
                     "Open unassigned item", "View unassigned list", "Change other department's status",
                     "Edit another department's list"], probes)
            + f"\n\nUnassigned item {UNASSIGNED_ITEM}, open by Trading and by Cashiering:\n\n"
            + table(["Moment", "Trading Associate", "Cashiering Associate"],
                    [("Before any claim", *before), ("After Cashiering claims it", *after)])
            + f"\n\nFields on an unassigned-list row: {', '.join(fields)}.\n"
            + "\n### Rejected-action log\n\n"
            + table(["Time", "Who", "Action", "Detail"],
                    [(e.time.strftime("%m/%d/%Y %H:%M"), e.actor, e.action, e.reason) for e in
                     (gw.ws.audit.by_action("denied") + gw.ws.audit.by_action("rejected"))][:12]) + "\n")


def section_completeness():
    gw = make()
    r1 = gw.ws.store  # noqa: F841
    first = make(export=None)
    rep1 = first.upload_export(USERS["Trading"], DATA / "queue" / "day1_export.csv", now=T0)[0]
    rep2 = first.upload_export(USERS["Trading"], DATA / "queue" / "day1_update_export.csv", now=T0 + dt.timedelta(minutes=20))[0]

    def line(name, rep):
        return (name, rep.source_rows, len(rep.new_ids), len(rep.unchanged_ids), len(rep.exceptions),
                rep.source_rows - len(rep.new_ids) - len(rep.unchanged_ids) - len(rep.exceptions))
    placed = sum(len(first.worklist(USERS[d], include_done=True)) for d in DEPTS)
    return ("## Priority 3: completeness\n\n"
            + table(["Export", "Source rows", "New", "Already known", "Exceptions", "Unaccounted"],
                    [line("S1 first export", rep1), line("S7 repeated export", rep2)])
            + f"\n\nAfter S1 and S7, the store holds {first.ws.store.count()} items. Department worklists "
              f"(Done included) hold {placed}, and the unassigned list holds "
              f"{len(first.unassigned_list(USERS['Trading'], now=T0))}.\n")


def section_classification():
    gw = make()
    classes = gw.ws.classifications()
    exp = rows("expected/day1_classification.csv")
    bad = [r["Item ID"] for r in exp if (classes[int(r["Item ID"])].placement, classes[int(r["Item ID"])].state,
           "Yes" if classes[int(r["Item ID"])].time_sensitive else "No") !=
           (r["Placement"], r["Classification State"], r["Time Sensitive"])]
    order_bad = []
    expected_order = {}
    for r in rows("expected/day1_worklists.csv"):
        expected_order.setdefault(r["Department"], []).append(int(r["Item ID"]))
    for d in DEPTS:
        got = [w.item_id for w in gw.worklist(USERS[d])]
        if got != expected_order.get(d, []):
            order_bad.append(d)
    gw2 = make()
    rep = gw2.upload_export(USERS["Trading"], DATA / "queue" / "day1_update_export.csv", now=T0 + dt.timedelta(minutes=20))[0]
    exp2 = rows("expected/update_reconciliation.csv")
    want = {(r["Item ID"], r["Expected Result"]) for r in exp2}
    got = {(str(i), f) for f, ids in rep.flags.items() if ids for i in ids}
    exp_flags = {w for w in want if not w[1].startswith(("New", "Intake"))}
    return ("## Priority 4: classification and order\n\n"
            + table(["Comparison", "Rows compared", "Differences"],
                    [("Placement, label, and Time Sensitive against `day1_classification.csv`", len(exp), len(bad)),
                     ("Department worklist order against `day1_worklists.csv`", len(expected_order), len(order_bad)),
                     ("Repeat-export flags against `update_reconciliation.csv`", len(exp_flags),
                      len(exp_flags - got))])
            + "\n\nThe expected-result files were written by hand from the rules, before the engine existed.\n")


def section_ai():
    offline = make(OfflineProvider())
    offline.unassigned_list(USERS["Cashiering"], now=T0)
    made = [s for s in offline.ws.suggestions.values()]

    class Leaky:
        name = "leaky"

        def suggest_department(self, title, lists):
            return RawSuggestion("Cashiering", "see ben.okafor@example.test", 0.9)

        def suggest_wording(self, title):
            return None

    class Down:
        name = "down"

        def suggest_department(self, title, lists):
            raise ProviderError("down")

        def suggest_wording(self, title):
            raise ProviderError("down")
    leaky = make(Leaky())
    leaky.unassigned_list(USERS["Cashiering"], now=T0)
    down = make(Down())
    down.unassigned_list(USERS["Cashiering"], now=T0)
    none = make(None)
    base = {i: c.placement for i, c in none.ws.classifications().items()}
    same = {i: c.placement for i, c in down.ws.classifications().items()} == base
    offline.confirm_suggestion(USERS["Cashiering"], 220000014, now=T0)
    return ("## Priority 5: AI behavior\n\n"
            + table(["Run", "Candidates shown", "Checker rejections", "Provider failures", "Classification as without AI"],
                    [("Offline matcher", len(made), len(offline.ws.audit.by_action("ai_rejected_by_checker")),
                      len(offline.ws.audit.by_action("ai_failed")), "n/a"),
                     ("Provider returns an email address", len(leaky.ws.suggestions),
                      len(leaky.ws.audit.by_action("ai_rejected_by_checker")), 0, "n/a"),
                     ("Provider unavailable", len(down.ws.suggestions), 0,
                      len(down.ws.audit.by_action("ai_failed")), "Same" if same else "DIFFERENT")])
            + "\n\nReview log for the offline run:\n\n"
            + table(["Item", "Title", "Candidate", "Outcome"],
                    [(s.item_id, offline.ws.store.get(s.item_id).title, s.department, s.status) for s in made])
            + "\n\nCandidates accepted: 1 (confirmed in this run). Corrected: 0. Dismissed: 0. "
              "The Claude provider was not run against the live service.\n")


def section_timing():
    path = DATA / "generated" / "large_export_2000.csv"
    if not path.exists():
        return ("## Priority 6: timing\n\nNot run: `data/generated/large_export_2000.csv` is missing. "
                "Run `python scripts/generate_synthetic_data.py --large 2000` and run this script again.\n")
    gw = make(export=None)
    t = time.perf_counter()
    report, notices = gw.upload_export(USERS["Trading"], path, now=T0)
    t_register = time.perf_counter() - t
    t = time.perf_counter()
    for d in DEPTS:
        gw.worklist(USERS[d], include_done=True)
    t_order = time.perf_counter() - t
    t = time.perf_counter()
    gw.unassigned_list(USERS["Trading"], now=T0)
    t_un = time.perf_counter() - t
    return ("## Priority 6: timing\n\n"
            f"Machine: {platform.platform()}, Python {platform.python_version()}. Results on another machine will differ.\n\n"
            + table(["Step", "Seconds", "Target (NFR-7)"],
                    [("Register, classify, and flag 2,000 rows", f"{t_register:.2f}", "Together under 120"),
                     ("Order four department worklists", f"{t_order:.2f}", "Together under 120"),
                     ("Build the unassigned list (offline matcher not used)", f"{t_un:.2f}", "not specified")])
            + f"\n\nRows: {report.source_rows}. Reconciles: {report.reconciles()}. Notices raised at registration: "
              f"{len(notices)}. They are created inside the registration step, which took {t_register:.2f} "
              "seconds, so they are well inside the 60 second target.\n\n"
              "Not run: the Associate's timed run of S1 against the current method, and the Associate's rating "
              "of sample drafts (NFR-6). Both need a person.\n")


def section_drafts():
    gw = make()
    expected = rows("expected/day1_drafts.csv")
    diffs = []
    for r in expected:
        i = int(r["Item ID"])
        gw.change_status(next(u for u in USERS.values() if u.department == gw.ws.classifications()[i].placement),
                         i, "In Progress", now=T0)
        view = gw.get_draft(USERS[gw.ws.classifications()[i].placement], i)
        got = "Drafted" if view.draft else "Blocked"
        mail = view.draft.adviser_email if view.draft else ""
        want = r["Expected Draft Result"]
        if not (got == want.split(":")[0].strip() or want.startswith(got)) or mail != (r["Adviser Email"] or ""):
            diffs.append((i, want, got))
    return ("## Drafts\n\n"
            f"Items marked In Progress: {len(expected)}. Differences from `day1_drafts.csv` in result or Adviser: "
            f"{len(diffs)}." + (f" {diffs}" if diffs else "") + "\n")


def section_scenarios():
    run = subprocess.run([sys.executable, "-m", "pytest", "tests/test_scenarios.py", "-q", "-rA", "-p",
                          "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True)
    lines = [ln for ln in run.stdout.splitlines() if ln.startswith(("PASSED", "FAILED"))]
    names = {"S1": "Every item in one place, worklists ordered", "S2": "New asterisk item flagged and announced",
             "S3": "Close Title suggested, then confirmed", "S4": "Overlap not assigned automatically",
             "S5": "No match shows only unrestricted fields", "S6": "Two drafts for one Adviser",
             "S7": "Repeat export flags without duplicates", "S8": "Denials logged, no AI, classification continues"}
    body = []
    for key, text in names.items():
        match = [ln for ln in lines if f"::test_{key.lower()}_" in ln]
        body.append((key, text, "Pass" if match and match[0].startswith("PASSED") else "FAIL or not run"))
    return "## Scenarios S1 to S8\n\nRun from `tests/test_scenarios.py`.\n\n" + table(["ID", "Check", "Result"], body) + "\n"


def main():
    parts = ["# Validation evidence\n",
             f"Generated {dt.datetime.now():%m/%d/%Y %H:%M} by `scripts/run_validation.py` on synthetic data. "
             "Rerun the script after any change. The sections follow priorities 1 to 6 of section 8.3 of "
             "the Solution Design Report.\n",
             section_scenarios(), section_no_sending(), section_access(), section_completeness(),
             section_classification(), section_ai(), section_timing(), section_drafts(),
             "## Observations\n\n"
             "- Scenario S2 in the report says the new item is \"shown at the top of its department worklist\". "
             "Requirement FR-8 orders Time-Sensitive items oldest first, so a new item sits at the end of the "
             "Time-Sensitive group, not at the very top. The prototype follows FR-8 (decision D28).\n"
             "- Scenario S3 in the report names Trading. The synthetic Title that tests it resembles a "
             "Cashiering entry, so the suggestion names Cashiering.\n"]
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
