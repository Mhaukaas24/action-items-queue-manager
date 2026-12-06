"""C6 Checker: validates every AI output before an Associate sees it.

A failed check discards the output. The tool then carries on as if no suggestion existed.
The checks are rules, not another model.
"""
import re
from dataclasses import dataclass, field
from typing import List

from .ai_service import RawSuggestion
from .store import Item

MAX_REASON = 240
MAX_WORDING = 300
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
LONG_NUMBER = re.compile(r"\d{6,}")
LINK = re.compile(r"https?://|www\.", re.I)
CLAIMS_SENT = re.compile(r"\b(has|have|was|were|is|are)\s+(already\s+)?been\s+(sent|delivered|emailed)\b", re.I)


@dataclass
class CheckResult:
    passed: bool
    problems: List[str] = field(default_factory=list)


def _restricted_values(item: Item) -> List[str]:
    values = [item.account_number, item.firm_name, item.rep_code]
    if item.contents and len(item.contents.strip()) >= 8:
        values.append(item.contents.strip())
    return [v.strip() for v in values if v and len(v.strip()) >= 3]


def _text_problems(text: str, item: Item, limit: int, label: str) -> List[str]:
    problems = []
    if not text.strip():
        problems.append(f"The {label} is empty.")
    if len(text) > limit:
        problems.append(f"The {label} is longer than {limit} characters.")
    if EMAIL.search(text):
        problems.append(f"The {label} contains an email address.")
    if LINK.search(text):
        problems.append(f"The {label} contains a link.")
    if LONG_NUMBER.search(text):
        problems.append(f"The {label} contains a long number.")
    lowered = text.lower()
    for value in _restricted_values(item):
        if value.lower() in lowered:
            problems.append(f"The {label} repeats a restricted field of the item.")
            break
    return problems


def check_suggestion(raw: RawSuggestion, item: Item, departments: List[str]) -> CheckResult:
    """A department suggestion must name a real department and carry a clean, short reason."""
    problems = []
    if raw.department not in departments:
        problems.append(f'"{raw.department}" is not a department.')
    if not 0.0 <= raw.confidence <= 1.0:
        problems.append("The confidence is outside 0 to 1.")
    problems += _text_problems(raw.reason, item, MAX_REASON, "reason")
    return CheckResult(not problems, problems)


def check_wording(text: str, item: Item) -> CheckResult:
    """Suggested wording must be one clean paragraph that claims nothing was sent."""
    problems = _text_problems(text, item, MAX_WORDING, "wording")
    if "\n" in text.strip():
        problems.append("The wording is more than one paragraph.")
    if CLAIMS_SENT.search(text):
        problems.append("The wording says a message was sent.")
    if re.search(r"[$€£]\s?\d", text):
        problems.append("The wording states an amount.")
    return CheckResult(not problems, problems)


def facts_intact(body: str, item: Item) -> bool:
    """The Title, Account Number, and Contents lines of a draft must stay exactly as recorded."""
    from .drafts import NO_CONTENTS
    lines = body.splitlines()
    return all(line in lines for line in (
        f"Title: {item.title}",
        f"Account Number: {item.account_number}",
        f"Contents: {item.contents or NO_CONTENTS}"))
