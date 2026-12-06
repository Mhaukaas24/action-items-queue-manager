"""E2 Adviser directory: a read-only lookup from Account Number to Adviser."""
import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, Optional


@dataclass(frozen=True)
class Adviser:
    account_number: str
    rep_code: str
    firm_name: str
    name: str
    email: str


class AdviserDirectory:
    """Advisers linked to Account Numbers. The tool never changes it."""

    def __init__(self, advisers: List[Adviser], as_of: Optional[date] = None,
                 source: str = "") -> None:
        self.advisers = list(advisers)
        self.as_of = as_of
        self.source = source

    @classmethod
    def from_csv(cls, path) -> "AdviserDirectory":
        """Load Account Number, Rep Code, Firm Name, Adviser Name, Adviser Email."""
        path = Path(path)
        with open(path, newline="", encoding="utf-8-sig") as f:
            advisers = [Adviser(r["Account Number"].strip(), r["Rep Code"].strip(),
                                r["Firm Name"].strip(), r["Adviser Name"].strip(),
                                r["Adviser Email"].strip()) for r in csv.DictReader(f)]
        return cls(advisers, date.fromtimestamp(path.stat().st_mtime), path.name)

    def lookup(self, account_number: str) -> List[Adviser]:
        """Every Adviser linked to the Account Number."""
        key = str(account_number).strip()
        return [a for a in self.advisers if a.account_number == key]
