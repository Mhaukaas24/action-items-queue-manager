"""C4 Rule Classification Engine: department, overlap, and Time-Sensitive results."""
from dataclasses import dataclass, replace
from typing import Dict, List

from .rules import RuleLibrary, normalize_title
from .store import CaseStore, Item

UNASSIGNED = "Unassigned"


@dataclass
class Classification:
    item_id: int
    placement: str
    state: str
    time_sensitive: bool
    ts_causes: List[str]
    marker: int
    matching_departments: List[str]
    matched_entry_ids: List[str]
    list_version: str


@dataclass
class Change:
    item_id: int
    old: Classification
    new: Classification


def classify(item: Item, rules: RuleLibrary) -> Classification:
    """Classify one item against the Title lists. Chooses a department only on a single match."""
    normalized, marker = normalize_title(item.title)
    entries = rules.lookup(item.title)
    if not entries and "/" in normalized:
        for part in item.title.split("/"):
            entries += [e for e in rules.lookup(part) if e not in entries]
    departments = [d for d in rules.departments if any(e.department == d for e in entries)]
    ids = [e.entry_id for e in entries]
    if len(departments) == 1:
        placement, state = departments[0], "Rule-Matched"
    else:
        placement, state = UNASSIGNED, "Needs Assignment"
    causes = ["asterisks"] if marker > 0 else []
    if placement != UNASSIGNED:
        causes += [e.entry_id for e in entries if e.priority == "High"]
    return Classification(item.item_id, placement, state, bool(causes), causes, marker,
                          departments, ids, rules.version)


def classify_all(store: CaseStore, rules: RuleLibrary) -> Dict[int, Classification]:
    """Classify every item in the store."""
    return {item.item_id: classify(item, rules) for item in store.all()}


def change_report(store: CaseStore, old: Dict[int, Classification],
                  new: Dict[int, Classification]) -> List[Change]:
    """List items whose result differs between two classification runs. Applies nothing."""
    changes = []
    for item_id in sorted(new):
        if item_id not in old or store.get(item_id).case_status == "Acknowledged":
            continue
        a, b = old[item_id], new[item_id]
        if (a.placement, a.state, a.time_sensitive) != (b.placement, b.state, b.time_sensitive):
            changes.append(Change(item_id, a, b))
    return changes


def apply_assignments(store: CaseStore, classifications: Dict[int, Classification],
                      rules: RuleLibrary) -> Dict[int, Classification]:
    """Place claimed items in the claiming department and apply that department's rules."""
    entries = {e.entry_id: e for e in rules.entries}
    result = dict(classifications)
    for item_id, a in store.assignments.items():
        c = classifications.get(item_id)
        if c is None:
            continue
        causes = ["asterisks"] if c.marker > 0 else []
        causes += [i for i in c.matched_entry_ids
                   if i in entries and entries[i].department == a.department
                   and entries[i].priority == "High"]
        result[item_id] = replace(c, placement=a.department, state=a.kind,
                                  time_sensitive=bool(causes), ts_causes=causes)
    return result
