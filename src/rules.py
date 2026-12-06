"""C3 Rule Library: versioned Title lists and Time-Sensitive rules."""
import csv
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

COLUMNS = ["Entry ID", "Department", "Title", "Priority", "Version"]


def normalize_title(raw: str) -> Tuple[str, int]:
    """Return (normalized title, number of asterisks removed from both ends)."""
    spaced = " ".join(raw.split())
    stripped = spaced.strip("*")
    marker = len(spaced) - len(stripped)
    return " ".join(stripped.split()).lower(), marker


@dataclass(frozen=True)
class Entry:
    entry_id: str
    department: str
    title: str
    priority: str
    version: str


def _version_number(version: str) -> int:
    return int(version.lstrip("vV"))


class RuleLibrary:
    """An immutable snapshot of the Title lists at one version."""

    def __init__(self, entries: List[Entry], version: str, history: List[dict] = None) -> None:
        self.entries: List[Entry] = list(entries)
        self.version = version
        self.history: List[dict] = list(history or [])
        self.departments: List[str] = []
        self._index: Dict[str, List[Entry]] = {}
        for e in self.entries:
            if e.department not in self.departments:
                self.departments.append(e.department)
            self._index.setdefault(normalize_title(e.title)[0], []).append(e)

    @classmethod
    def from_csv(cls, path) -> "RuleLibrary":
        """Load Title lists from a CSV with Entry ID, Department, Title, Priority, Version."""
        with open(Path(path), newline="", encoding="utf-8-sig") as f:
            entries = [Entry(r["Entry ID"], r["Department"], r["Title"],
                             r["Priority"].strip(), r["Version"]) for r in csv.DictReader(f)]
        version = max((e.version for e in entries), key=_version_number)
        return cls(entries, version)

    def lookup(self, title: str) -> List[Entry]:
        """Entries whose normalized Title equals the normalized given Title."""
        return list(self._index.get(normalize_title(title)[0], []))

    def _next_version(self) -> str:
        return f"v{_version_number(self.version) + 1}"

    def _find(self, department: str, title: str) -> List[Entry]:
        key = normalize_title(title)[0]
        return [e for e in self.entries
                if e.department == department and normalize_title(e.title)[0] == key]

    def _record(self, version, action, department, title, author) -> dict:
        return {"version": version, "action": action, "department": department,
                "title": title, "author": author, "time": datetime.now().isoformat()}

    def with_added_title(self, department: str, title: str, time_sensitive: bool,
                         author: str) -> "RuleLibrary":
        """Return a new library, one version higher, with the Title added."""
        if department not in self.departments:
            raise ValueError(f"Unknown department: {department}")
        if self._find(department, title):
            raise ValueError(f"{title!r} is already in the {department} list")
        ids = [e.entry_id for e in self.entries if e.department == department]
        prefix = ids[0].rsplit("-", 1)[0]
        number = max(int(i.rsplit("-", 1)[1]) for i in ids) + 1
        version = self._next_version()
        entry = Entry(f"{prefix}-{number:03d}", department, title.strip(),
                      "High" if time_sensitive else "", version)
        history = self.history + [self._record(version, "add", department, title, author)]
        return RuleLibrary(self.entries + [entry], version, history)

    def with_removed_title(self, department: str, title: str, author: str) -> "RuleLibrary":
        """Return a new library, one version higher, with the Title removed."""
        found = self._find(department, title)
        if not found:
            raise KeyError(f"{title!r} is not in the {department} list")
        version = self._next_version()
        kept = [e for e in self.entries if e not in found]
        history = self.history + [self._record(version, "remove", department, title, author)]
        return RuleLibrary(kept, version, history)

    @classmethod
    def from_json(cls, path) -> "RuleLibrary":
        """Load a library saved with to_json, keeping its version and history."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls([Entry(**e) for e in data["entries"]], data["version"], data["history"])

    def to_json(self, path) -> None:
        """Save entries, version, and history so a reload loses nothing."""
        data = {"version": self.version, "history": self.history,
                "entries": [e.__dict__ for e in self.entries]}
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")

    def to_csv(self, path) -> None:
        """Write the Title lists in the same format that from_csv reads."""
        with open(Path(path), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(COLUMNS)
            for e in self.entries:
                w.writerow([e.entry_id, e.department, e.title, e.priority, e.version])
