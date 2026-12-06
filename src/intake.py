"""C1 Export Intake Service: validates an export file and reconciles it with the store."""
import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .audit import AuditLog
from .store import CaseStore, IntakeException, Item

ACTOR = "C1 Export Intake"

# Accepted header names (lower-case) mapped to field keys.
ALIASES = {
    "action item title": "title", "title": "title",
    "action item number": "item_id", "item id": "item_id",
    "account number": "account_number",
    "date": "date_created", "date created": "date_created",
    "status": "export_status",
    "firm name": "firm_name", "rep code": "rep_code",
    "contents": "contents",
}
# Required values and the column name shown to the Associate. Contents is optional:
# the Clearing House export may not carry it, and the item then shows it as not provided.
REQUIRED = [("title", "Action Item Title"), ("item_id", "Action item number"),
            ("account_number", "Account number"), ("date_created", "Date"),
            ("export_status", "Status")]
FLAGS = ("Title Changed", "Status Differs", "Not in Latest Export")


@dataclass
class IntakeReport:
    source_name: str
    source_rows: int = 0
    accepted: bool = False
    error: str = ""
    registered_at: Optional[datetime] = None
    new_ids: List[int] = field(default_factory=list)
    unchanged_ids: List[int] = field(default_factory=list)
    exceptions: List[IntakeException] = field(default_factory=list)
    flags: Dict[str, List[int]] = field(default_factory=lambda: {f: [] for f in FLAGS})

    def reconciles(self) -> bool:
        """Every source row is a new item, a known item, or an exception."""
        return self.source_rows == len(self.new_ids) + len(self.unchanged_ids) + len(self.exceptions)


def _parse_date(text: str) -> datetime:
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    raise ValueError("not MM/DD/YYYY or YYYY-MM-DD")


def _open(source):
    if hasattr(source, "read"):
        data = source.read()
        if isinstance(data, bytes):
            data = data.decode("utf-8-sig")
        name = Path(getattr(source, "name", "") or "upload.csv").name
        return io.StringIO(data), name
    path = Path(source)
    return io.StringIO(path.read_text(encoding="utf-8-sig")), path.name


def _same_text(a: str, b: str) -> bool:
    return " ".join(a.split()) == " ".join(b.split())


def register_export(source, store: CaseStore, audit: AuditLog,
                    source_name: Optional[str] = None,
                    now: Optional[datetime] = None) -> IntakeReport:
    """Register an exported queue file, reconcile it with known items, and report the result."""
    now = now or datetime.now()
    stream, default_name = _open(source)
    name = source_name or default_name
    report = IntakeReport(source_name=name)
    reader = csv.reader(stream)
    header = next(reader, [])
    columns = {}
    for index, title in enumerate(header):
        key = ALIASES.get(title.strip().lower())
        if key and key not in columns:
            columns[key] = index
    missing = [shown for key, shown in REQUIRED if key not in columns]
    rows = [(reader.line_num, r) for r in reader if any(c.strip() for c in r)]
    report.source_rows = len(rows)
    if missing:
        report.error = "Missing required column(s): " + ", ".join(missing)
        audit.record(ACTOR, "file_rejected", reason=f"{name}: {report.error}", time=now)
        return report

    # Parse every row first, then apply, so a bad file changes nothing.
    parsed, seen = [], set()
    for line, cells in rows:
        values = {k: (cells[i].strip() if i < len(cells) else "") for k, i in columns.items()}
        values.setdefault("contents", "")
        raw = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header)}
        reason = None
        for key, shown in REQUIRED:
            if not values[key]:
                reason = f"Blank value in column {shown}"
                break
        if reason is None:
            try:
                values["item_id"] = int(values["item_id"])
            except ValueError:
                reason = "Action item number is not a whole number"
        if reason is None:
            try:
                values["date_created"] = _parse_date(values["date_created"])
            except ValueError as exc:
                reason = f"Date {exc}"
        if reason is None and values["item_id"] in seen:
            reason = "repeated Item ID in this file; first row kept"
        if reason:
            exc_row = IntakeException(name, line, reason, raw)
            report.exceptions.append(exc_row)
            store.exceptions.append(exc_row)
            audit.record(ACTOR, "intake_exception", reason=f"{name} row {line}: {reason}", time=now)
            continue
        seen.add(values["item_id"])
        # Keep the title exactly as exported (the strip above only guards the blank check).
        values["title"] = cells[columns["title"]]
        parsed.append((line, values))

    def flag(item, name_of_flag):
        report.flags[name_of_flag].append(item.item_id)
        if name_of_flag not in item.flags:
            item.flags.append(name_of_flag)
            audit.record(ACTOR, "flag", item.item_id, after=name_of_flag,
                         reason=f"{name} row", time=now)

    for line, v in parsed:
        item_id = v["item_id"]
        if not store.has(item_id):
            store.add(Item(item_id, v["title"], v["account_number"], v.get("contents", ""),
                           v["date_created"], v["export_status"], v.get("firm_name", ""),
                           v.get("rep_code", ""), name, line, now, now))
            report.new_ids.append(item_id)
            audit.record(ACTOR, "register", item_id, after="New",
                         reason=f"{name} row {line}", time=now)
            continue
        item = store.get(item_id)
        item.last_seen = now
        item.in_latest_export = True
        if "Not in Latest Export" in item.flags:
            item.flags.remove("Not in Latest Export")
        item.export_status = v["export_status"]
        report.unchanged_ids.append(item_id)
        if not _same_text(v["title"], item.title):
            flag(item, "Title Changed")
        if v["export_status"] != item.case_status:
            flag(item, "Status Differs")

    for item in store.all():
        if item.item_id not in seen:
            item.in_latest_export = False
            flag(item, "Not in Latest Export")

    store.last_export_at = now
    report.accepted = True
    report.registered_at = now
    return report
