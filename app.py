"""C10 Associate Workbench: Streamlit screens for the Action Items Queue Manager.

Run with:  python -m streamlit run app.py
All data shown here is synthetic. Sign-in is simulated with the selector in the sidebar.
"""
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from src.access import ASSOCIATE, DEMO_USERS, DEPARTMENTS, ActionRejected, Gateway
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.workspace import Workspace

ROOT = Path(__file__).parent
DATA = ROOT / "data"
RUNTIME_RULES = DATA / "runtime" / "title_lists.json"

st.set_page_config(page_title="Action Items Queue Manager", layout="wide")


# ------------------------------------------------------------------ session
def new_workspace(reset: bool = False) -> Workspace:
    if reset and RUNTIME_RULES.exists():
        RUNTIME_RULES.unlink()
    if RUNTIME_RULES.exists():
        rules = RuleLibrary.from_json(RUNTIME_RULES)
    else:
        rules = RuleLibrary.from_csv(DATA / "rules" / "title_lists_v1.csv")
    directory = AdviserDirectory.from_csv(DATA / "directory" / "advisers.csv")
    return Workspace(rules, rules_path=RUNTIME_RULES, directory=directory)


if "ws" not in st.session_state:
    st.session_state.ws = new_workspace()
    st.session_state.last_report = None
ws: Workspace = st.session_state.ws
gw = Gateway(ws)


class _Failed:
    """Falsy marker returned when the gateway refused an action."""

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())


FAILED = _Failed()


def run(action, *args, success=None, rerun=False, **kwargs):
    """Call a gateway action. A refusal is shown as a message and returns FAILED.

    With rerun=True a success message is kept across the refresh so the screen shows new data.
    """
    try:
        result = action(*args, **kwargs)
    except ActionRejected as exc:
        st.error(exc.reason)
        return FAILED
    if success and rerun:
        st.session_state.flash = success
        st.rerun()
    elif success:
        st.success(success)
    return result


def register(source, name=None):
    """Register an export and keep its report for the page."""
    result = run(gw.upload_export, user, source, name)
    st.session_state.last_report = result[0] if result else None


def table(rows, rename=None, hide=()):
    df = pd.DataFrame([asdict(r) for r in rows])
    if df.empty:
        return df
    for col in ("matching_departments", "flags", "ts_causes"):
        if col in df:
            df[col] = df[col].apply(lambda v: ", ".join(v))
    for col in ("date_created", "time", "created_at"):
        if col in df:
            df[col] = pd.to_datetime(df[col]).dt.strftime(
                "%m/%d/%Y" if col == "date_created" else "%m/%d/%Y %H:%M")
    for col in ("time_sensitive", "review_needed", "overdue"):
        if col in df:
            df[col] = df[col].map({True: "Yes", False: ""})
    df = df.drop(columns=[c for c in hide if c in df])
    return df.rename(columns=rename or {})


# ------------------------------------------------------------------ sidebar
st.sidebar.title("Action Items Queue Manager")
names = [u.name for u in DEMO_USERS]
user = DEMO_USERS[names.index(st.sidebar.selectbox("Signed in as (simulated)", names))]
st.sidebar.caption("Synthetic data only. This tool drafts alerts and never sends them.")
is_associate = user.role == ASSOCIATE

if is_associate:
    st.sidebar.subheader(f"{user.department} view")
    include_done = st.sidebar.toggle("Include Done items", value=False,
                                     help="Done means Acknowledged.")
    include_unassigned = st.sidebar.toggle("Include items on the unassigned list", value=False)

    st.sidebar.subheader("Queue export")
    upload = st.sidebar.file_uploader("Upload an exported queue (CSV)", type="csv")
    if upload is not None and st.sidebar.button("Register uploaded file"):
        register(upload, upload.name)
    st.sidebar.caption("Or load a sample export:")
    for label, file in (("First export of the day", "day1_export.csv"),
                        ("Later export with changes", "day1_update_export.csv")):
        if st.sidebar.button(label):
            register(DATA / "queue" / file)
    if st.sidebar.button("Reset demo"):
        st.session_state.ws = new_workspace(reset=True)
        st.session_state.last_report = None
        st.rerun()

# -------------------------------------------------------------------- header
st.title("Action Items Queue Manager")
if not is_associate:
    st.error("Only an Associate of the Introducing Broker-Dealer can use this workbench. "
             "Choose an Associate in the sidebar.")
    try:
        gw.worklist(user)  # records the refused attempt in the audit log
    except ActionRejected:
        pass
    st.stop()

last, stale = gw.freshness(user)
if last is None:
    st.warning("No export has been registered yet. Upload one or load a sample from the sidebar.")
elif stale:
    st.warning(f"The last export was registered at {last:%m/%d/%Y %H:%M}, which is older than "
               f"{ws.stale_minutes} minutes. Upload a new export.")
else:
    st.caption(f"Last export registered at {last:%m/%d/%Y %H:%M}.")

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

report = st.session_state.last_report
if report:
    if not report.accepted:
        st.error(f"{report.source_name} was rejected and nothing was registered. {report.error}")
    else:
        st.info(f"{report.source_name}: {len(report.new_ids)} new, {len(report.unchanged_ids)} "
                f"already known, {len(report.exceptions)} on the exceptions list. "
                f"Reconciles with the file: {'yes' if report.reconciles() else 'NO'}.")
        flagged = {k: v for k, v in report.flags.items() if v}
        if flagged:
            st.warning("Review flags: " + "; ".join(f"{k}: {len(v)}" for k, v in flagged.items()))

review = run(gw.review_needed, user) or []
if review:
    st.info(f"{len(review)} unassigned item(s) match a {user.department} rule and need your review. "
            "Open the Unassigned tab to claim them.")

# ---------------------------------------------------------------------- tabs
tab_work, tab_un, tab_item, tab_notice, tab_titles, tab_log = st.tabs(
    ["Worklist", "Unassigned", "Item", "Notices", "Title lists", "Activity"])

LABELS = {"item_id": "Item ID", "title": "Title", "date_created": "Date Created",
          "time_sensitive": "Time Sensitive", "placement": "Placement", "state": "Label",
          "case_status": "Status", "matching_departments": "Matches", "review_needed": "Review needed",
          "flags": "Flags", "age_days": "Age (days)", "suggested_department": "Suggested",
          "overdue": "Unclaimed too long"}

with tab_work:
    rows = run(gw.worklist, user, include_done, include_unassigned) or []
    st.subheader(f"{user.department} worklist ({len(rows)})")
    st.caption("Time Sensitive items first, oldest first, then all other items, oldest first.")
    if rows:
        st.dataframe(table(rows, LABELS), hide_index=True)
    else:
        st.write("Nothing to show.")

with tab_un:
    un = run(gw.unassigned_list, user) or []
    st.subheader(f"Unassigned list ({len(un)})")
    st.caption("Titles only. Contents, Account Number, and Adviser stay hidden until a department claims an item.")
    if un:
        st.dataframe(table(un, LABELS), hide_index=True)
        pick = st.selectbox("Item to claim for " + user.department, [r.item_id for r in un])
        if st.button("Claim item"):
            run(gw.claim, user, pick, success=f"Item {pick} claimed for {user.department}.",
                rerun=True)
    else:
        st.write("The unassigned list is empty.")

with tab_item:
    ids = [r.item_id for r in (run(gw.worklist, user, True, False) or [])]
    st.subheader("Item details")
    if ids:
        item_id = st.selectbox("Item", ids)
        d = run(gw.open_item, user, item_id)
        if d:
            c1, c2 = st.columns(2)
            c1.markdown(f"**Title:** {d.title}  \n**Item ID:** {d.item_id}  \n"
                        f"**Date Created:** {d.date_created:%m/%d/%Y}  \n"
                        f"**Status:** {d.case_status}  \n**Label:** {d.state}  \n"
                        f"**Time Sensitive:** {'Yes (' + ', '.join(d.ts_causes) + ')' if d.time_sensitive else 'No'}  \n"
                        f"**Flags:** {', '.join(d.flags) or 'None'}")
            c2.markdown(f"**Account Number:** {d.account_number}  \n**Firm:** {d.firm_name}  \n"
                        f"**Rep Code:** {d.rep_code}  \n**Source:** {d.source_file}, line {d.source_row}")
            st.markdown("**Contents**")
            st.write(d.contents or "Not provided in the export.")
            b1, b2 = st.columns(2)
            if d.case_status == "New":
                if b1.button("Mark In Progress"):
                    run(gw.change_status, user, d.item_id, "In Progress",
                        success="Marked In Progress. An Adviser alert draft was prepared.", rerun=True)
                others = [x for x in DEPARTMENTS if x != user.department]
                target = b2.selectbox("Reassign to", others, key=f"reassign_to_{d.item_id}")
                if b2.button("Reassign item"):
                    run(gw.reassign, user, d.item_id, target,
                        success=f"Item {d.item_id} reassigned to {target}.", rerun=True)
            if d.case_status == "In Progress":
                st.markdown("**Adviser alert draft**")
                st.caption("This tool only drafts. Review the draft, send it yourself from your email "
                           "client, then record it as sent.")
                view = run(gw.get_draft, user, d.item_id)
                if view and view.draft is None:
                    if view.blocked_reason:
                        st.error(view.blocked_reason)
                    if st.button("Create draft"):
                        run(gw.retry_draft, user, d.item_id, success="Draft created.", rerun=True)
                elif view:
                    dr = view.draft
                    st.markdown(f"**To:** {dr.adviser_name} <{dr.adviser_email}>  \n"
                                f"**Directory as of:** {dr.directory_as_of:%m/%d/%Y}  \n"
                                f"**Draft status:** {dr.state}")
                    if dr.state in ("Drafted", "Edited"):
                        subject = st.text_input("Subject", dr.subject, key=f"subj_{dr.draft_id}")
                        body = st.text_area("Message", dr.body, height=300, key=f"body_{dr.draft_id}")
                        e1, e2, e3 = st.columns(3)
                        if e1.button("Save edits"):
                            run(gw.edit_draft, user, d.item_id, subject, body,
                                success="Draft saved.", rerun=True)
                        if e2.button("Discard draft"):
                            run(gw.discard_draft, user, d.item_id, success="Draft discarded.", rerun=True)
                        if e3.button("Record as sent"):
                            run(gw.record_sent, user, d.item_id,
                                success="Recorded as sent. You can now mark the item Acknowledged.",
                                rerun=True)
                    elif dr.state == "Discarded":
                        st.info("This draft was discarded.")
                        if st.button("Create new draft"):
                            run(gw.retry_draft, user, d.item_id, success="New draft created.", rerun=True)
                    else:
                        st.write(dr.subject)
                        st.text(dr.body)
                if st.button("Mark Acknowledged", disabled=not d.alert_sent,
                             help="Available after the Adviser alert is recorded as sent."):
                    run(gw.change_status, user, d.item_id, "Acknowledged",
                        success="Marked Acknowledged (Done).", rerun=True)
            st.markdown("**History**")
            st.dataframe(table(d.history, hide=("event_id",)), hide_index=True)
    else:
        st.write("No items in this department yet.")

with tab_notice:
    notes = run(gw.notices, user) or []
    st.subheader(f"New Time Sensitive items ({len(notes)})")
    if notes and st.button("Mark all as seen"):
        run(gw.mark_notices_seen, user, success="All notices marked as seen.", rerun=True)
    for n in notes:
        text, action = st.columns([6, 1])
        text.warning(n.message)
        if action.button("Mark seen", key=f"seen_{n.item_id}"):
            run(gw.mark_notice_seen, user, n.item_id, success=f"Notice for item {n.item_id} cleared.",
                rerun=True)
    if not notes:
        st.write("No unseen notices.")

with tab_titles:
    st.subheader("Title lists")
    st.caption(f"Version {ws.rules.version}. Changes to your department's list take effect at once, "
               "and items are re-evaluated.")
    for dept in ws.rules.departments:
        entries = [e for e in ws.rules.entries if e.department == dept]
        with st.expander(f"{dept} ({len(entries)} Titles)", expanded=(dept == user.department)):
            st.dataframe(pd.DataFrame([{"Entry": e.entry_id, "Title": e.title,
                                        "Time Sensitive": "Yes" if e.priority == "High" else "",
                                        "Version": e.version} for e in entries]),
                         hide_index=True)
    st.markdown(f"**Edit the {user.department} list**")
    with st.form("add_title", clear_on_submit=True):
        new_title = st.text_input("Title to add")
        new_ts = st.checkbox("Mark as Time Sensitive (sets Priority to High)")
        if st.form_submit_button("Add Title") and new_title.strip():
            changes = run(gw.add_title, user, new_title.strip(), new_ts)
            if changes is not FAILED:
                st.session_state.flash = (f"Added to the {user.department} list. "
                                          f"{len(changes)} item(s) changed placement.")
                st.rerun()
    mine = [e.title for e in ws.rules.entries if e.department == user.department]
    drop = st.selectbox("Title to remove", [""] + mine)
    if drop and st.button("Remove Title"):
        changes = run(gw.remove_title, user, drop)
        if changes is not FAILED:
            st.session_state.flash = (f"Removed from the {user.department} list. "
                                      f"{len(changes)} item(s) changed placement.")
            st.rerun()
    reports = run(gw.change_reports, user) or []
    if reports:
        st.markdown("**What changed after each edit**")
        for r in reversed(reports):
            st.write(f"{r.version} by {r.author}: {r.description}. "
                     f"{len(r.changes)} item(s) moved"
                     + (": " + ", ".join(f"{c.item_id} ({c.old.placement} to {c.new.placement})"
                                         for c in r.changes) if r.changes else "."))

with tab_log:
    st.subheader("Activity")
    events = run(gw.activity, user) or []
    if events:
        df = table(events, {"event_id": "#", "time": "Time", "actor": "Who", "item_id": "Item ID",
                            "action": "Action", "before": "From", "after": "To", "reason": "Detail"})
        st.dataframe(df, hide_index=True)
    else:
        st.write("No activity yet.")
