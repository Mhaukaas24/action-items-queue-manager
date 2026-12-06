"""C10 Associate Workbench: Streamlit screens for the Action Items Queue Manager.

Run with:  python -m streamlit run app.py
All data shown here is synthetic. Sign-in is simulated with the selector in the sidebar.
"""
import hashlib
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import streamlit as st

from src.ai_service import make_provider
from src.access import ASSOCIATE, DEMO_USERS, DEPARTMENTS, ActionRejected, Gateway
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.workspace import Workspace

ROOT = Path(__file__).parent
DATA = ROOT / "data"
RUNTIME_RULES = DATA / "runtime" / "title_lists.json"
VIEWS = ["Worklist", "Unassigned", "Item", "Notices", "Title lists", "Activity"]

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
    provider, status = make_provider()
    return Workspace(rules, rules_path=RUNTIME_RULES, directory=directory, provider=provider,
                     ai_status=status)


if "ws" not in st.session_state:
    st.session_state.ws = new_workspace()
    st.session_state.last_report = None
st.session_state.setdefault("dismissed", set())
st.session_state.setdefault("table_gen", 0)
ws: Workspace = st.session_state.ws
gw = Gateway(ws)


def bump_tables() -> None:
    """Start the tables with no selected row, so a stale selection cannot point at another item."""
    st.session_state.table_gen += 1


class _Failed:
    """Falsy marker returned when the gateway refused an action."""

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())


FAILED = _Failed()


def refresh(message: str) -> None:
    """Keep a success message across a refresh, and show the new data."""
    st.session_state.flash = message
    bump_tables()
    st.rerun()


def run(action, *args, success=None, rerun=False, **kwargs):
    """Call a gateway action. A refusal is shown as a message and returns FAILED."""
    try:
        result = action(*args, **kwargs)
    except ActionRejected as exc:
        st.error(exc.reason)
        return FAILED
    if success and rerun:
        refresh(success)
    elif success:
        st.success(success)
    return result


def register(source, name=None):
    """Register an export and keep its report for the page."""
    result = run(gw.upload_export, user, source, name)
    st.session_state.last_report = result[0] if result else None
    bump_tables()


def go_to_item(item_id: int) -> None:
    """Open the Item view for one item. Runs before the page redraws."""
    st.session_state.item_pick = item_id
    st.session_state.view = "Item"


def dismiss(key: str) -> None:
    st.session_state.dismissed.add(key)


def banner(kind: str, text: str) -> None:
    """Show a message above the views with a button to dismiss it."""
    key = hashlib.md5(f"{kind}|{text}".encode()).hexdigest()[:12]
    if key in st.session_state.dismissed:
        return
    body, close = st.columns([30, 1])
    getattr(body, kind)(text)
    close.button("✕", key=f"dismiss_{key}", on_click=dismiss, args=(key,), help="Dismiss")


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
    if "item_id" in df:
        df["item_id"] = df["item_id"].astype(str)
    df = df.drop(columns=[c for c in hide if c in df])
    return df.rename(columns=rename or {})


def selected_row(rows, key):
    """Show a table where clicking any cell selects its row. Return the chosen row, or None."""
    event = st.dataframe(table(rows, LABELS), hide_index=True, on_select="rerun",
                         selection_mode="single-cell", key=f"{key}_{st.session_state.table_gen}")
    picked = event.selection.cells
    return rows[picked[0][0]] if picked and picked[0][0] < len(rows) else None


# ------------------------------------------------------------------ sidebar
st.sidebar.title("Action Items Queue Manager")
names = [u.name for u in DEMO_USERS]
user = DEMO_USERS[names.index(st.sidebar.selectbox("Signed in as (simulated)", names))]
st.sidebar.caption("Synthetic data only. This tool drafts alerts and never sends them.")
st.sidebar.caption(ws.ai_status)
is_associate = user.role == ASSOCIATE
scope = "All departments" if user.admin else user.department

if is_associate:
    st.sidebar.subheader(f"{scope} view")
    include_done = st.sidebar.toggle("Include Done items", value=False, on_change=bump_tables,
                                     help="Done means Acknowledged.")
    include_unassigned = st.sidebar.toggle("Include items on the unassigned list", value=False,
                                           on_change=bump_tables)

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
        st.session_state.dismissed = set()
        bump_tables()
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

if "flash" in st.session_state:
    banner("success", st.session_state.pop("flash"))

last, stale = gw.freshness(user)
if last is None:
    banner("warning", "No export has been registered yet. Upload one or load a sample from the sidebar.")
elif stale:
    banner("warning", f"The last export was registered at {last:%m/%d/%Y %H:%M}, which is older than "
                      f"{ws.stale_minutes} minutes. Upload a new export.")
else:
    st.caption(f"Last export registered at {last:%m/%d/%Y %H:%M}.")

report = st.session_state.last_report
if report:
    if not report.accepted:
        banner("error", f"{report.source_name} was rejected and nothing was registered. {report.error}")
    else:
        banner("info", f"{report.source_name}: {len(report.new_ids)} new, {len(report.unchanged_ids)} "
                       f"already known, {len(report.exceptions)} on the exceptions list. "
                       f"Reconciles with the file: {'yes' if report.reconciles() else 'NO'}.")
        flagged = {k: v for k, v in report.flags.items() if v}
        if flagged:
            banner("warning", "Review flags: " + "; ".join(f"{k}: {len(v)}" for k, v in flagged.items()))

review = run(gw.review_needed, user) or []
if review:
    who = "a department rule" if user.admin else f"a {user.department} rule"
    banner("info", f"{len(review)} unassigned item(s) match {who} and need review. "
                   "Open the Unassigned view.")

# Tabs keep the selected tab in session state, so a rerun stays on the same tab.
tabs = st.tabs(VIEWS, key="view", on_change="rerun")
view = next(v for v, tab in zip(VIEWS, tabs) if tab.open)

LABELS = {"item_id": "Item ID", "title": "Title", "date_created": "Date Created",
          "time_sensitive": "Time Sensitive", "placement": "Placement", "state": "Label",
          "case_status": "Status", "matching_departments": "Matches", "review_needed": "Review needed",
          "flags": "Flags", "age_days": "Age (days)", "suggested_department": "Suggested",
          "overdue": "Unclaimed too long"}

with tabs[VIEWS.index(view)]:
    # ------------------------------------------------------------------ Worklist
    if view == "Worklist":
        rows = run(gw.worklist, user, include_done, include_unassigned) or []
        st.subheader(f"{scope} worklist ({len(rows)})")
        st.caption("Time Sensitive items first, oldest first, then all other items, oldest first. "
                   "Click any cell in a row to select it, then copy its Item ID or open the item.")
        if rows:
            row = selected_row(rows, "work_table")
            if row:
                left, right = st.columns([1, 3])
                left.caption("Item ID (use the copy icon)")
                left.code(str(row.item_id), language=None)
                if row.placement == "Unassigned" and not user.admin:
                    right.info("This item is unassigned. Claim it in the Unassigned view to open it.")
                else:
                    right.button("Open in Item view", on_click=go_to_item, args=(row.item_id,))
        else:
            st.write("Nothing to show.")

    # ---------------------------------------------------------------- Unassigned
    elif view == "Unassigned":
        un = run(gw.unassigned_list, user) or []
        st.subheader(f"Unassigned list ({len(un)})")
        st.caption("Titles only. Contents, Account Number, and Adviser stay hidden until a department "
                   "claims an item. Click any cell in a row to select it, then copy its Item ID or act on it.")
        if un:
            row = selected_row(un, "un_table")
            if row:
                left, right = st.columns([1, 3])
                left.caption("Item ID (use the copy icon)")
                left.code(str(row.item_id), language=None)
                if user.admin:
                    target = right.selectbox("Assign to department", DEPARTMENTS, key="assign_to")
                    if right.button("Assign item"):
                        run(gw.reassign, user, row.item_id, target,
                            success=f"Item {row.item_id} assigned to {target}.", rerun=True)
                elif right.button(f"Claim for {user.department}"):
                    run(gw.claim, user, row.item_id,
                        success=f"Item {row.item_id} claimed for {user.department}.", rerun=True)
                tip = gw.suggestion(user, row.item_id)
                if tip:
                    st.info(f"Candidate: {tip.department}. {tip.reason} "
                            f"Source: {tip.provider}, confidence {tip.confidence:.0%}. "
                            "A suggestion is not a decision.")
                    c1, c2, _ = st.columns([1, 1, 3])
                    if user.admin or user.department == tip.department:
                        if c1.button("Confirm suggestion", help=f"Assigns the item to {tip.department}."):
                            run(gw.confirm_suggestion, user, row.item_id,
                                success=f"Item {row.item_id} assigned to {tip.department}.", rerun=True)
                    if c2.button("Dismiss suggestion"):
                        run(gw.dismiss_suggestion, user, row.item_id,
                            success=f"Suggestion for item {row.item_id} dismissed.", rerun=True)
        else:
            st.write("The unassigned list is empty.")

    # ---------------------------------------------------------------------- Item
    elif view == "Item":
        st.subheader("Item details")
        ids = [r.item_id for r in (run(gw.worklist, user, True, user.admin) or [])]
        if st.session_state.get("item_pick") not in ids:
            st.session_state.pop("item_pick", None)
        if ids:
            item_id = st.selectbox("Item (type or paste an Item ID to search)", ids, key="item_pick")
            d = run(gw.open_item, user, item_id)
            if d:
                c1, c2 = st.columns(2)
                c1.markdown(f"**Title:** {d.title}  \n**Item ID:** {d.item_id}  \n"
                            f"**Department:** {d.placement}  \n"
                            f"**Date Created:** {d.date_created:%m/%d/%Y}  \n"
                            f"**Status:** {d.case_status}  \n**Label:** {d.state}  \n"
                            f"**Time Sensitive:** {'Yes (' + ', '.join(d.ts_causes) + ')' if d.time_sensitive else 'No'}  \n"
                            f"**Flags:** {', '.join(d.flags) or 'None'}")
                c2.markdown(f"**Account Number:** {d.account_number}  \n**Firm:** {d.firm_name}  \n"
                            f"**Rep Code:** {d.rep_code}  \n**Source:** {d.source_file}, line {d.source_row}")
                st.markdown("**Contents**")
                st.write(d.contents or "Not provided in the export.")

                if d.case_status == "New" and d.placement != "Unassigned":
                    if st.button("Mark In Progress"):
                        run(gw.change_status, user, d.item_id, "In Progress",
                            success="Marked In Progress. An Adviser alert draft was prepared.", rerun=True)
                if d.case_status == "New" or user.admin:
                    r1, r2 = st.columns([2, 1])
                    options = [x for x in DEPARTMENTS if x != d.placement]
                    target = r1.selectbox("Reassign to", options, key=f"reassign_to_{d.item_id}")
                    if r2.button("Reassign item"):
                        run(gw.reassign, user, d.item_id, target,
                            success=f"Item {d.item_id} reassigned to {target}.", rerun=True)

                if d.case_status == "In Progress":
                    st.markdown("**Adviser alert draft**")
                    st.caption("This tool only drafts. Review the draft, send it yourself from your email "
                               "client, then record it as sent.")
                    view_draft = run(gw.get_draft, user, d.item_id)
                    if view_draft and view_draft.draft is None:
                        if view_draft.blocked_reason:
                            st.error(view_draft.blocked_reason)
                        if st.button("Create draft"):
                            run(gw.retry_draft, user, d.item_id, success="Draft created.", rerun=True)
                    elif view_draft:
                        dr = view_draft.draft
                        st.markdown(f"**To:** {dr.adviser_name} <{dr.adviser_email}>  \n"
                                    f"**Directory as of:** {dr.directory_as_of:%m/%d/%Y}  \n"
                                    f"**Draft status:** {dr.state}")
                        if dr.state in ("Drafted", "Edited"):
                            if dr.ai_wording and dr.ai_wording not in dr.body:
                                st.info(f"Suggested wording (AI, checked, optional): {dr.ai_wording}")
                                if st.button("Use this wording"):
                                    run(gw.use_wording, user, d.item_id,
                                        success="Wording added to the draft.", rerun=True)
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
            st.write("No items to show.")

    # ------------------------------------------------------------------- Notices
    elif view == "Notices":
        notes = run(gw.notices, user) or []
        st.subheader(f"Notices ({len(notes)})")
        if notes and st.button("Mark all as seen"):
            run(gw.mark_notices_seen, user, success="All notices marked as seen.", rerun=True)
        for n in notes:
            text, action = st.columns([30, 1])
            text.warning(n.message)
            if action.button("✕", key=f"seen_{n.item_id}_{n.message}", help="Dismiss (mark as seen)"):
                run(gw.mark_notice_seen, user, n.item_id, success=f"Notice for item {n.item_id} cleared.",
                    rerun=True)
        if not notes:
            st.write("No unseen notices.")

    # --------------------------------------------------------------- Title lists
    elif view == "Title lists":
        st.subheader("Title lists")
        st.caption(f"Version {ws.rules.version}. Changes take effect at once, and items are re-evaluated.")
        for dept in ws.rules.departments:
            entries = [e for e in ws.rules.entries if e.department == dept]
            with st.expander(f"{dept} ({len(entries)} Titles)", expanded=(dept == user.department)):
                st.dataframe(pd.DataFrame([{"Entry": e.entry_id, "Title": e.title,
                                            "Time Sensitive": "Yes" if e.priority == "High" else "",
                                            "Version": e.version} for e in entries]), hide_index=True)
        if user.admin:
            edit_dept = st.selectbox("Department to edit", DEPARTMENTS, key="edit_dept")
        else:
            edit_dept = user.department
        st.markdown(f"**Edit the {edit_dept} list**")
        with st.form("add_title", clear_on_submit=True):
            new_title = st.text_input("Title to add")
            new_ts = st.checkbox("Mark as Time Sensitive (sets Priority to High)")
            if st.form_submit_button("Add Title") and new_title.strip():
                changes = run(gw.add_title, user, new_title.strip(), new_ts, department=edit_dept)
                if changes is not FAILED:
                    refresh(f"Added to the {edit_dept} list. {len(changes)} item(s) changed placement.")
        mine = [e.title for e in ws.rules.entries if e.department == edit_dept]
        drop = st.selectbox("Title to remove", [""] + mine, key=f"drop_{edit_dept}")
        if drop and st.button("Remove Title"):
            changes = run(gw.remove_title, user, drop, department=edit_dept)
            if changes is not FAILED:
                refresh(f"Removed from the {edit_dept} list. {len(changes)} item(s) changed placement.")
        reports = run(gw.change_reports, user) or []
        if reports:
            st.markdown("**What changed after each edit**")
            for r in reversed(reports):
                st.write(f"{r.version} by {r.author}: {r.description}. {len(r.changes)} item(s) moved"
                         + (": " + ", ".join(f"{c.item_id} ({c.old.placement} to {c.new.placement})"
                                             for c in r.changes) if r.changes else "."))

    # ------------------------------------------------------------------ Activity
    elif view == "Activity":
        st.subheader("Activity")
        events = run(gw.activity, user) or []
        if events:
            st.dataframe(table(events, {"event_id": "#", "time": "Time", "actor": "Who",
                                        "item_id": "Item ID", "action": "Action", "before": "From",
                                        "after": "To", "reason": "Detail"}), hide_index=True)
        else:
            st.write("No activity yet.")
