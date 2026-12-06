"""C8 Worklist and Notification Service: ordered worklists and Time-Sensitive notices."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from .classifier import UNASSIGNED, Classification
from .store import CaseStore, Item

DONE = "Acknowledged"  # shown to Associates as Done


@dataclass
class WorkRow:
    """One worklist line. Carries no Contents, Account Number, Firm name, or Rep Code."""
    item_id: int
    title: str
    date_created: datetime
    time_sensitive: bool
    placement: str
    state: str
    case_status: str
    matching_departments: List[str]
    review_needed: bool
    flags: List[str]


@dataclass
class Notice:
    item_id: int
    department: str
    title: str
    message: str


def _row(item: Item, c: Classification, department: Optional[str]) -> WorkRow:
    """department None is the Admin view: every unassigned item with a rule match needs review."""
    review = c.placement == UNASSIGNED and (
        bool(c.matching_departments) if department is None else department in c.matching_departments)
    return WorkRow(item.item_id, item.title, item.date_created, c.time_sensitive, c.placement,
                   c.state, item.case_status, list(c.matching_departments), review,
                   list(item.flags))


def _order(row: WorkRow):
    return (not row.time_sensitive, row.date_created, row.item_id)


def build_worklist(store: CaseStore, classifications: Dict[int, Classification],
                   department: Optional[str], include_done: bool = False,
                   include_unassigned: bool = False) -> List[WorkRow]:
    """Time-Sensitive items first, then the rest, each oldest first, then by Item ID.

    A department of None lists every department, for the Admin Associate.
    """
    rows = []
    for item in store.all():
        c = classifications.get(item.item_id)
        if c is None:
            continue
        if c.placement == UNASSIGNED:
            if not include_unassigned:
                continue
        elif department is not None and c.placement != department:
            continue
        if item.case_status == DONE and not include_done:
            continue
        rows.append(_row(item, c, department))
    return sorted(rows, key=_order)


def review_needed(store: CaseStore, classifications: Dict[int, Classification],
                  department: Optional[str]) -> List[WorkRow]:
    """Unassigned items that match one of the department's rules and need its review."""
    rows = [r for r in build_worklist(store, classifications, department, include_unassigned=True)
            if r.review_needed]
    return rows


def notices_for_new_items(new_ids: Iterable[int], store: CaseStore,
                          classifications: Dict[int, Classification]) -> List[Notice]:
    """One notice per new Time-Sensitive item. Unassigned items notify every department."""
    notices = []
    for item_id in new_ids:
        c = classifications.get(item_id)
        if c is None or not c.time_sensitive:
            continue
        item = store.get(item_id)
        department = "All" if c.placement == UNASSIGNED else c.placement
        notices.append(Notice(item_id, department, item.title,
                              f"Item {item_id}: new Time-Sensitive item, {item.title} ({department})"))
    return notices


@dataclass
class UnassignedRow:
    """One line of the restricted unassigned list. No Contents, Account Number, or Adviser."""
    item_id: int
    title: str
    date_created: datetime
    age_days: int
    time_sensitive: bool
    matching_departments: List[str]
    suggested_department: str
    overdue: bool


def unassigned_rows(store: CaseStore, classifications: Dict[int, Classification], now: datetime,
                    overdue_minutes: int = 60,
                    suggestions: Optional[Dict[int, str]] = None) -> List[UnassignedRow]:
    """Unassigned items, Time-Sensitive first then oldest first, with an overdue highlight."""
    suggestions = suggestions or {}
    rows = []
    for item in store.all():
        c = classifications.get(item.item_id)
        if c is None or c.placement != UNASSIGNED:
            continue
        rows.append(UnassignedRow(
            item.item_id, item.title, item.date_created, (now - item.date_created).days,
            c.time_sensitive, list(c.matching_departments), suggestions.get(item.item_id, ""),
            now - item.first_seen > timedelta(minutes=overdue_minutes)))
    return sorted(rows, key=lambda r: (not r.time_sensitive, r.date_created, r.item_id))
