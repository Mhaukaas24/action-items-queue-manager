"""C11 Audit Log: an append-only record of every change and denial."""
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional


@dataclass
class AuditEvent:
    event_id: int
    time: datetime
    actor: str
    item_id: Optional[int]
    action: str
    before: str
    after: str
    reason: str


class AuditLog:
    """Append-only list of audit events."""

    def __init__(self) -> None:
        self.events: List[AuditEvent] = []

    def record(self, actor: str, action: str, item_id: Optional[int] = None,
               before: str = "", after: str = "", reason: str = "",
               time: Optional[datetime] = None) -> AuditEvent:
        """Append one event and return it."""
        event = AuditEvent(len(self.events) + 1, time or datetime.now(), actor,
                           item_id, action, before, after, reason)
        self.events.append(event)
        return event

    def by_action(self, action: str) -> List[AuditEvent]:
        """Return the events with the given action."""
        return [e for e in self.events if e.action == action]

    def for_item(self, item_id: int) -> List[AuditEvent]:
        """Return the events recorded for one item."""
        return [e for e in self.events if e.item_id == item_id]

    def to_jsonl(self, path) -> None:
        """Write one JSON object per event."""
        with open(Path(path), "w", encoding="utf-8") as f:
            for e in self.events:
                row = asdict(e)
                row["time"] = e.time.isoformat()
                f.write(json.dumps(row) + "\n")
