"""C9 Access Control Gateway: every view and every change passes through here.

Sign-in is simulated (a role selector). The permission rules are real:
department and field restrictions, Associate-only changes, and permitted
status transitions. Every denial and every change is written to the audit log.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple

from .ai_service import CANDIDATE, CONFIRMED, REJECTED, Suggestion
from .audit import AuditEvent
from .checker import facts_intact
from .drafts import ACTIVE_STATES, Draft
from .classifier import UNASSIGNED
from .intake import IntakeReport
from .worklist import (Notice, UnassignedRow, WorkRow, build_worklist, review_needed,
                       unassigned_rows)
from .workspace import ChangeReportRecord, Workspace

ASSOCIATE = "Associate"
ADMIN_SEEN_KEY = "Admin"
DEPARTMENTS = ["Trading", "Cashiering", "Accounts", "Transfers"]
TRANSITIONS = {"New": "In Progress", "In Progress": "Acknowledged"}


@dataclass(frozen=True)
class User:
    name: str
    role: str
    department: Optional[str] = None
    admin: bool = False  # the Admin Associate works across every department


DEMO_USERS = [User(f"{d} Associate", ASSOCIATE, d) for d in DEPARTMENTS] + \
             [User("Admin Associate", ASSOCIATE, None, True),
              User("Operations Staff (not an Associate)", "Staff")]


class ActionRejected(Exception):
    """An action that was refused. The reason is shown to the person and logged."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class AccessDenied(ActionRejected):
    """The person is not allowed to do this."""


class InvalidAction(ActionRejected):
    """The person may act, but not in the item's current state."""


@dataclass
class DraftView:
    """An item's Adviser alert draft, or the reason none could be made."""
    draft: Optional[Draft]
    blocked_reason: str = ""


@dataclass
class ItemDetail:
    """The restricted view of an item. Only the owning department's Associates can open it."""
    item_id: int
    title: str
    contents: str
    account_number: str
    firm_name: str
    rep_code: str
    date_created: datetime
    case_status: str
    placement: str
    state: str
    time_sensitive: bool
    ts_causes: List[str]
    flags: List[str]
    source_file: str
    source_row: int
    alert_sent: bool
    history: List[AuditEvent]


class Gateway:
    """The only way the workbench reads or changes data."""

    def __init__(self, workspace: Workspace) -> None:
        self.ws = workspace

    # -- checks ---------------------------------------------------------------
    def _refuse(self, user: User, action: str, reason: str, item_id: Optional[int] = None,
                kind=AccessDenied):
        log_action = "denied" if kind is AccessDenied else "rejected"
        self.ws.audit.record(user.name, log_action, item_id, reason=f"{action}: {reason}")
        raise kind(reason)

    def _associate(self, user: User, action: str) -> Optional[str]:
        """Return the user's department, or None for the Admin Associate. Refuse anyone else."""
        if user.role != ASSOCIATE or (not user.admin and user.department not in DEPARTMENTS):
            self._refuse(user, action, "Only an Associate of the Introducing Broker-Dealer may do this.")
        return None if user.admin else user.department

    def _item(self, user: User, item_id: int, action: str):
        if not self.ws.store.has(item_id):
            self._refuse(user, action, f"Item {item_id} does not exist.", item_id, InvalidAction)
        return self.ws.store.get(item_id), self.ws.classifications()[item_id]

    def _own_item(self, user: User, item_id: int, action: str):
        dept = self._associate(user, action)
        item, c = self._item(user, item_id, action)
        if dept is not None and c.placement != dept:
            where = "the unassigned list; claim it first" if c.placement == UNASSIGNED \
                else "another department"
            self._refuse(user, action, f"Item {item_id} is in {where}.", item_id)
        return item, c

    # -- views ------------------------------------------------------------------
    def worklist(self, user: User, include_done: bool = False,
                 include_unassigned: bool = False) -> List[WorkRow]:
        """The user's department worklist, with the two optional widenings."""
        dept = self._associate(user, "view worklist")
        return build_worklist(self.ws.store, self.ws.classifications(), dept,
                              include_done, include_unassigned)

    def review_needed(self, user: User) -> List[WorkRow]:
        """Unassigned items that match one of the user's department rules."""
        dept = self._associate(user, "view review list")
        return review_needed(self.ws.store, self.ws.classifications(), dept)

    def unassigned_list(self, user: User, now: Optional[datetime] = None) -> List[UnassignedRow]:
        """The restricted unassigned list. Any Associate may see it."""
        self._associate(user, "view unassigned list")
        now = now or datetime.now()
        self.ws.refresh_suggestions(now)
        labels = {i: f"{s.department} (Candidate)" for i, s in self.ws.suggestions.items()
                  if s.status == CANDIDATE}
        return unassigned_rows(self.ws.store, self.ws.classifications(), now,
                               self.ws.overdue_minutes, labels)

    # -- Candidate suggestions: only an Associate can confirm or dismiss one -------------
    def suggestion(self, user: User, item_id: int) -> Optional[Suggestion]:
        """The open Candidate suggestion for an unassigned item. Contains no restricted field."""
        self._associate(user, "view suggestion")
        s = self.ws.suggestions.get(item_id)
        c = self.ws.classifications().get(item_id)
        if s is None or s.status != CANDIDATE or c is None or c.placement != UNASSIGNED:
            return None
        return s

    def confirm_suggestion(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Accept a Candidate. An Associate of the suggested department claims the item for it.
        The Admin Associate assigns it there. Anyone else is refused."""
        dept = self._associate(user, "confirm suggestion")
        s = self.suggestion(user, item_id)
        if s is None:
            self._refuse(user, "confirm suggestion", f"Item {item_id} has no open suggestion.",
                         item_id, InvalidAction)
        if dept is not None and dept != s.department:
            self._refuse(user, "confirm suggestion",
                         f"Only an Associate of {s.department} or the Admin Associate can confirm it.",
                         item_id, AccessDenied)
        now = now or datetime.now()
        if dept is None:
            self.reassign(user, item_id, s.department, now)
        else:
            self.claim(user, item_id, now)
        s.status = CONFIRMED
        self.ws.audit.record(user.name, "suggestion_confirmed", item_id, after=s.department,
                             reason=f"Candidate from {s.provider} confirmed", time=now)

    def dismiss_suggestion(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Set a Candidate aside. The item stays on the unassigned list."""
        s = self.suggestion(user, item_id)
        if s is None:
            self._refuse(user, "dismiss suggestion", f"Item {item_id} has no open suggestion.",
                         item_id, InvalidAction)
        s.status = REJECTED
        self.ws.audit.record(user.name, "suggestion_dismissed", item_id, before=s.department,
                             reason=f"Candidate from {s.provider} dismissed", time=now or datetime.now())

    def open_item(self, user: User, item_id: int) -> ItemDetail:
        """Open an item with its restricted fields. Owning department only."""
        item, c = self._own_item(user, item_id, "open item")
        return ItemDetail(item.item_id, item.title, item.contents, item.account_number,
                          item.firm_name, item.rep_code, item.date_created, item.case_status,
                          c.placement, c.state, c.time_sensitive, list(c.ts_causes),
                          list(item.flags), item.source_file, item.source_row, item.alert_sent,
                          self.ws.audit.for_item(item_id))

    def freshness(self, user: User, now: Optional[datetime] = None) -> Tuple[Optional[datetime], bool]:
        """Time of the last export and whether it is older than the limit."""
        self._associate(user, "view export time")
        return self.ws.freshness(now)

    def notices(self, user: User) -> List[Notice]:
        """Unseen notices for the user's department, including those for every department."""
        dept = self._associate(user, "view notices")
        key = dept or ADMIN_SEEN_KEY
        return [r.notice for r in self.ws.notices
                if (dept is None or r.notice.department in (dept, "All")) and key not in r.seen_by]

    def mark_notice_seen(self, user: User, item_id: int) -> None:
        """Clear one item's notice for the user's department."""
        dept = self._associate(user, "mark notice seen")
        key = dept or ADMIN_SEEN_KEY
        records = [r for r in self.ws.notices if r.notice.item_id == item_id
                   and (dept is None or r.notice.department in (dept, "All")) and key not in r.seen_by]
        if not records:
            self._refuse(user, "mark notice seen", f"No unseen notice for item {item_id}.",
                         item_id, InvalidAction)
        for r in records:
            r.seen_by.add(key)

    def mark_notices_seen(self, user: User) -> None:
        """Mark all of the user's department's notices as seen."""
        dept = self._associate(user, "mark notices seen")
        for r in self.ws.notices:
            if dept is None or r.notice.department in (dept, "All"):
                r.seen_by.add(dept or ADMIN_SEEN_KEY)

    def activity(self, user: User, limit: int = 200) -> List[AuditEvent]:
        """Recent events for the user's own actions and the items of the user's department."""
        dept = self._associate(user, "view activity")
        cls = self.ws.classifications()
        mine = [e for e in self.ws.audit.events
                if dept is None or e.actor == user.name
                or (e.item_id in cls and cls[e.item_id].placement == dept)]
        return mine[-limit:][::-1]

    def change_reports(self, user: User) -> List[ChangeReportRecord]:
        """Reports of what moved when a Title list changed."""
        self._associate(user, "view change reports")
        return list(self.ws.change_reports)

    # -- changes ----------------------------------------------------------------
    def upload_export(self, user: User, source, source_name: Optional[str] = None,
                      now: Optional[datetime] = None) -> Tuple[IntakeReport, List[Notice]]:
        """Register an exported queue file."""
        self._associate(user, "upload export")
        return self.ws.upload(source, source_name, now)

    def claim(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Claim an unassigned item for the user's department."""
        dept = self._associate(user, "claim item")
        if dept is None:
            self._refuse(user, "claim item", "The Admin Associate assigns items to a department instead.",
                         item_id, InvalidAction)
        item, c = self._item(user, item_id, "claim item")
        if c.placement != UNASSIGNED:
            self._refuse(user, "claim item", f"Item {item_id} is not on the unassigned list.",
                         item_id, InvalidAction)
        now = now or datetime.now()
        self.ws.claim(item_id, user.name, dept, now)
        self.ws.audit.record(user.name, "claim", item_id, before=UNASSIGNED, after=dept,
                             reason="claimed from the unassigned list", time=now)

    def change_status(self, user: User, item_id: int, new_status: str,
                      now: Optional[datetime] = None) -> None:
        """Move an item one step: New to In Progress, then In Progress to Acknowledged."""
        item, c = self._own_item(user, item_id, "change status")
        if c.placement == UNASSIGNED:
            self._refuse(user, "change status", "Assign the item to a department first.",
                         item_id, InvalidAction)
        if TRANSITIONS.get(item.case_status) != new_status:
            self._refuse(user, "change status",
                         f"{item.case_status} cannot move to {new_status}.", item_id, InvalidAction)
        if new_status == "Acknowledged" and not item.alert_sent:
            self._refuse(user, "change status",
                         "Record the Adviser alert as sent before marking the item Acknowledged.",
                         item_id, InvalidAction)
        now = now or datetime.now()
        before, item.case_status = item.case_status, new_status
        self.ws.invalidate()
        self.ws.audit.record(user.name, "status_change", item_id, before=before, after=new_status,
                             time=now)
        if new_status == "In Progress":
            self.ws.create_draft(item, now)

    def _title_department(self, user: User, action: str, department: Optional[str]) -> str:
        """The list being edited: the user's own, or any list for the Admin Associate."""
        dept = self._associate(user, action)
        if dept is None:
            if department not in DEPARTMENTS:
                self._refuse(user, action, "Choose a department.", kind=InvalidAction)
            return department
        if department not in (None, dept):
            self._refuse(user, action, f"You can change only the {dept} list.")
        return dept

    def add_title(self, user: User, title: str, time_sensitive: bool = False,
                  now: Optional[datetime] = None, department: Optional[str] = None) -> List:
        """Add a Title to a department list, effective immediately."""
        dept = self._title_department(user, "add title", department)
        try:
            new = self.ws.rules.with_added_title(dept, title, time_sensitive, user.name)
        except ValueError as exc:
            self._refuse(user, "add title", str(exc), kind=InvalidAction)
        return self.ws.set_rules(new, user.name, f"added {title!r} to {dept}"
                                 + (" as Time-Sensitive" if time_sensitive else ""), now)

    def remove_title(self, user: User, title: str, now: Optional[datetime] = None,
                     department: Optional[str] = None) -> List:
        """Remove a Title from a department list, effective immediately."""
        dept = self._title_department(user, "remove title", department)
        try:
            new = self.ws.rules.with_removed_title(dept, title, user.name)
        except KeyError as exc:
            self._refuse(user, "remove title", str(exc.args[0]), kind=InvalidAction)
        return self.ws.set_rules(new, user.name, f"removed {title!r} from {dept}", now)

    def reassign(self, user: User, item_id: int, department: str,
                 now: Optional[datetime] = None) -> None:
        """Move an item to another department.

        An Associate may move a New item out of their own department. The Admin Associate
        may place any item in any department, whatever its status, including an unassigned one.
        """
        dept = self._associate(user, "reassign item")
        item, c = self._own_item(user, item_id, "reassign item")
        if department not in DEPARTMENTS or department == c.placement:
            self._refuse(user, "reassign item", f"Choose a department other than {c.placement}.",
                         item_id, InvalidAction)
        if dept is not None and item.case_status != "New":
            self._refuse(user, "reassign item", "Only an item that is still New can be reassigned.",
                         item_id, InvalidAction)
        now = now or datetime.now()
        self.ws.reassign(item_id, user.name, department, now)
        self.ws.audit.record(user.name, "reassign", item_id, before=c.placement, after=department,
                             reason=f"moved from {c.placement} to {department}", time=now)

    # -- Adviser alert drafts (drafted only; this tool has no way to transmit them) ----
    def get_draft(self, user: User, item_id: int) -> DraftView:
        """The item's draft with its recipient, or why there is none. Owning department only."""
        self._own_item(user, item_id, "view draft")
        return DraftView(self.ws.drafts.get(item_id), self.ws.draft_blocks.get(item_id, ""))

    def _active_draft(self, user: User, item_id: int, action: str) -> Draft:
        self._own_item(user, item_id, action)
        draft = self.ws.drafts.get(item_id)
        if draft is None or draft.state not in ACTIVE_STATES:
            self._refuse(user, action, "There is no open draft for this item.", item_id, InvalidAction)
        return draft

    def retry_draft(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Make a draft for an In Progress item that has none, or whose draft was discarded."""
        item, _ = self._own_item(user, item_id, "create draft")
        existing = self.ws.drafts.get(item_id)
        if item.case_status != "In Progress":
            self._refuse(user, "create draft", "Drafts are made for items that are In Progress.",
                         item_id, InvalidAction)
        if existing is not None and existing.state != "Discarded":
            self._refuse(user, "create draft", "This item already has a draft.", item_id, InvalidAction)
        self.ws.create_draft(item, now or datetime.now())

    def edit_draft(self, user: User, item_id: int, subject: str, body: str,
                   now: Optional[datetime] = None) -> None:
        """Save the Associate's edits to an open draft."""
        draft = self._active_draft(user, item_id, "edit draft")
        draft.subject, draft.body = subject, body
        draft.state, draft.last_editor = "Edited", user.name
        self.ws.audit.record(user.name, "draft_edit", item_id, after=draft.state,
                             time=now or datetime.now())

    def use_wording(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Add the checked AI wording to the open draft. The Title, Account Number, and Contents
        lines are re-checked, and the Associate can still edit the result."""
        draft = self._active_draft(user, item_id, "use suggested wording")
        item = self.ws.store.get(item_id)
        if not draft.ai_wording or draft.ai_wording in draft.body:
            self._refuse(user, "use suggested wording", "There is no suggested wording to add.",
                         item_id, InvalidAction)
        body = draft.body.replace("Title:", draft.ai_wording + "\n\nTitle:", 1)
        if draft.ai_wording not in body or not facts_intact(body, item):
            self._refuse(user, "use suggested wording",
                         "The draft no longer has the Title, Account Number, and Contents lines as "
                         "recorded, so wording was not added.", item_id, InvalidAction)
        draft.body, draft.state, draft.last_editor = body, "Edited", user.name
        self.ws.audit.record(user.name, "ai_wording_used", item_id, after=draft.state,
                             time=now or datetime.now())

    def discard_draft(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Discard an open draft. The Associate may make a new one afterwards."""
        draft = self._active_draft(user, item_id, "discard draft")
        before, draft.state, draft.last_editor = draft.state, "Discarded", user.name
        self.ws.audit.record(user.name, "draft_discard", item_id, before=before, after=draft.state,
                             time=now or datetime.now())

    def record_sent(self, user: User, item_id: int, now: Optional[datetime] = None) -> None:
        """Record that the Associate sent the alert from their own email client.

        This does not transmit anything. It is the only step that lets the item be Acknowledged.
        """
        draft = self._active_draft(user, item_id, "record alert as sent")
        before, draft.state, draft.last_editor = draft.state, "Recorded as Sent", user.name
        self.ws.store.get(item_id).alert_sent = True
        self.ws.audit.record(user.name, "record_sent", item_id, before=before, after=draft.state,
                             reason=f"to {draft.adviser_email}", time=now or datetime.now())
