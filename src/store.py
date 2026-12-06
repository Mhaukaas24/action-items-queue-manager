"""C2 Case Record and State Store: the only place item data is kept."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class Item:
    item_id: int
    title: str
    account_number: str
    contents: str
    date_created: datetime
    export_status: str
    firm_name: str
    rep_code: str
    source_file: str
    source_row: int
    first_seen: datetime
    last_seen: datetime
    case_status: str = "New"
    in_latest_export: bool = True
    flags: List[str] = field(default_factory=list)
    alert_sent: bool = False  # set when an Associate records the Adviser alert as sent


@dataclass
class IntakeException:
    source_file: str
    row: int
    reason: str
    raw: dict


@dataclass
class Assignment:
    """A human decision that places an unassigned item in a department."""
    department: str
    kind: str  # "Claimed"
    by: str
    at: datetime


class CaseStore:
    """In-memory case records and the intake exceptions list."""

    def __init__(self) -> None:
        self._items: Dict[int, Item] = {}
        self.exceptions: List[IntakeException] = []
        self.assignments: Dict[int, Assignment] = {}
        self.last_export_at: Optional[datetime] = None

    def add(self, item: Item) -> None:
        """Register a new item. An existing Item ID is never replaced."""
        if item.item_id in self._items:
            raise ValueError(f"Item {item.item_id} is already registered")
        self._items[item.item_id] = item

    def get(self, item_id: int) -> Item:
        """Return the item, or raise KeyError."""
        return self._items[item_id]

    def has(self, item_id: int) -> bool:
        """True when the Item ID is registered."""
        return item_id in self._items

    def all(self) -> List[Item]:
        """All items in the order they were registered."""
        return list(self._items.values())

    def count(self) -> int:
        """Number of registered items."""
        return len(self._items)
