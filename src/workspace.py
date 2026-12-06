"""Shared state for one working session: items, rules, notices, and the audit log.

The Workspace holds data and applies changes. It does not decide who may make them.
The Gateway in access.py checks permissions before it calls the Workspace.
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .ai_service import ACTOR as AI_ACTOR, ProviderError, Suggestion
from .audit import AuditLog
from .directory import AdviserDirectory
from .drafts import ACTOR as DRAFT_ACTOR, Draft, build_draft
from .checker import check_suggestion, check_wording
from .classifier import (UNASSIGNED, Change, Classification, apply_assignments, change_report,
                         classify_all)
from .intake import IntakeReport, register_export
from .rules import RuleLibrary
from .store import Assignment, CaseStore, Item
from .worklist import Notice, notices_for_new_items

SYSTEM_CLASSIFIER = "C4 Rule Classification Engine"
SUGGESTION_BATCH = 25  # most items sent to a provider in one refresh


@dataclass
class NoticeRecord:
    notice: Notice
    created_at: datetime
    seen_by: Set[str] = field(default_factory=set)


@dataclass
class ChangeReportRecord:
    version: str
    description: str
    author: str
    time: datetime
    changes: List[Change]


class Workspace:
    """Items, rules, notices, and logs for one session."""

    def __init__(self, rules: RuleLibrary, rules_path: Optional[Path] = None,
                 stale_minutes: int = 30, overdue_minutes: int = 60,
                 directory: Optional[AdviserDirectory] = None, provider=None,
                 ai_status: str = "") -> None:
        self.rules = rules
        self.provider = provider
        self.ai_status = ai_status
        self.suggestions: Dict[int, Suggestion] = {}
        self._ai_tried: Set[int] = set()
        self.directory = directory
        self.drafts: Dict[int, Draft] = {}
        self.draft_blocks: Dict[int, str] = {}
        self._draft_counter = 0
        self.rules_path = Path(rules_path) if rules_path else None
        self.stale_minutes = stale_minutes
        self.overdue_minutes = overdue_minutes
        self.store = CaseStore()
        self.audit = AuditLog()
        self.notices: List[NoticeRecord] = []
        self.change_reports: List[ChangeReportRecord] = []
        self._cache: Optional[Dict[int, Classification]] = None

    def invalidate(self) -> None:
        """Drop cached classifications after any change that affects them."""
        self._cache = None

    def classifications(self) -> Dict[int, Classification]:
        """Current classification of every item, including human claims."""
        if self._cache is None:
            base = classify_all(self.store, self.rules)
            self._cache = apply_assignments(self.store, base, self.rules)
        return self._cache

    def upload(self, source, source_name: Optional[str] = None,
               now: Optional[datetime] = None) -> Tuple[IntakeReport, List[Notice]]:
        """Register an export and raise notices for new Time-Sensitive items."""
        now = now or datetime.now()
        report = register_export(source, self.store, self.audit, source_name, now)
        notices: List[Notice] = []
        if report.accepted:
            self.invalidate()
            notices = notices_for_new_items(report.new_ids, self.store, self.classifications())
            self.notices += [NoticeRecord(n, now) for n in notices]
        return report, notices

    def freshness(self, now: Optional[datetime] = None) -> Tuple[Optional[datetime], bool]:
        """Return (time of last export, True when it is missing or older than the limit)."""
        now = now or datetime.now()
        last = self.store.last_export_at
        if last is None:
            return None, True
        return last, (now - last).total_seconds() > self.stale_minutes * 60

    def claim(self, item_id: int, by: str, department: str, now: datetime) -> None:
        """Record that a department claimed an unassigned item."""
        self.store.assignments[item_id] = Assignment(department, "Claimed", by, now)
        self.invalidate()

    def set_rules(self, new_rules: RuleLibrary, author: str, description: str,
                  now: Optional[datetime] = None) -> List[Change]:
        """Apply a new list version now, re-evaluate items, log and return what moved."""
        now = now or datetime.now()
        before = self.classifications()
        self.rules = new_rules
        self._ai_tried.clear()  # new lists may change what a provider suggests
        self.invalidate()
        changes = change_report(self.store, before, self.classifications())
        for c in changes:
            self.audit.record(SYSTEM_CLASSIFIER, "reclassified", c.item_id,
                              before=c.old.placement, after=c.new.placement,
                              reason=f"{new_rules.version}: {description}", time=now)
        self.change_reports.append(
            ChangeReportRecord(new_rules.version, description, author, now, changes))
        if self.rules_path:
            new_rules.to_json(self.rules_path)
        return changes

    def reassign(self, item_id: int, by: str, department: str, now: datetime) -> None:
        """Move an item to another department. A Time-Sensitive item notifies that department."""
        self.store.assignments[item_id] = Assignment(department, "Reassigned", by, now)
        self.invalidate()
        c = self.classifications()[item_id]
        if c.time_sensitive:
            title = self.store.get(item_id).title
            self.notices.append(NoticeRecord(Notice(
                item_id, department, title,
                f"Item {item_id}: reassigned to {department}, Time Sensitive, {title}"), now))

    def create_draft(self, item: Item, now: datetime) -> Optional[Draft]:
        """Draft the Adviser alert for an item. A blocked draft raises a notice for the department."""
        self._draft_counter += 1
        draft, reason = build_draft(item, self.directory, self._draft_counter, now)
        if draft is None:
            self.draft_blocks[item.item_id] = reason
            self.audit.record(DRAFT_ACTOR, "draft_blocked", item.item_id, reason=reason, time=now)
            dept = self.classifications()[item.item_id].placement
            self.notices.append(NoticeRecord(Notice(
                item.item_id, dept, item.title, f"Item {item.item_id}: draft {reason[0].lower()}{reason[1:]}"), now))
            return None
        self.draft_blocks.pop(item.item_id, None)
        self.drafts[item.item_id] = draft
        self._offer_wording(item, draft, now)
        self.audit.record(DRAFT_ACTOR, "draft_created", item.item_id, after=draft.state,
                          reason=f"to {draft.adviser_email}", time=now)
        return draft

    # -- C5 and C6: candidate suggestions, checked before anyone sees them ---------------
    def refresh_suggestions(self, now: Optional[datetime] = None) -> None:
        """Ask the provider once for each unassigned item that matches no list.

        The provider sees the Title and the Title lists only. An answer that fails the checker,
        or a provider that fails, leaves the item without a suggestion.
        """
        if self.provider is None:
            return
        now = now or datetime.now()
        lists = {d: [e.title for e in self.rules.entries if e.department == d]
                 for d in self.rules.departments}
        asked = 0
        for item in self.store.all():
            c = self.classifications().get(item.item_id)
            if (c is None or c.placement != UNASSIGNED or c.matching_departments
                    or item.item_id in self.suggestions or item.item_id in self._ai_tried):
                continue
            if asked >= SUGGESTION_BATCH:
                break
            asked += 1
            self._ai_tried.add(item.item_id)
            try:
                raw = self.provider.suggest_department(item.title, lists)
            except ProviderError as exc:
                self.audit.record(AI_ACTOR, "ai_failed", item.item_id, reason=str(exc), time=now)
                continue
            if raw is None:
                continue
            result = check_suggestion(raw, item, self.rules.departments)
            if not result.passed:
                self.audit.record(AI_ACTOR, "ai_rejected_by_checker", item.item_id,
                                  reason="; ".join(result.problems), time=now)
                continue
            self.suggestions[item.item_id] = Suggestion(
                item.item_id, raw.department, raw.reason, raw.confidence,
                self.provider.name, now)
            self.audit.record(AI_ACTOR, "ai_suggestion", item.item_id, after=raw.department,
                              reason=f"Candidate from {self.provider.name}", time=now)

    def _offer_wording(self, item: Item, draft: Draft, now: datetime) -> None:
        """Attach checked suggested wording to a new draft. The draft text is left as the template."""
        if self.provider is None:
            return
        try:
            text = self.provider.suggest_wording(item.title)
        except ProviderError as exc:
            self.audit.record(AI_ACTOR, "ai_failed", item.item_id, reason=str(exc), time=now)
            return
        if not text:
            return
        result = check_wording(text, item)
        if result.passed:
            draft.ai_wording = text.strip()
            self.audit.record(AI_ACTOR, "ai_wording_offered", item.item_id,
                              reason=f"Candidate from {self.provider.name}", time=now)
        else:
            self.audit.record(AI_ACTOR, "ai_rejected_by_checker", item.item_id,
                              reason="; ".join(result.problems), time=now)
