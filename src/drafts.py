"""C7 Alert Draft Service: one unsent Adviser alert per item.

A draft is text for the Associate to review. Nothing in this project transmits it.
"""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional, Tuple

from .directory import AdviserDirectory
from .store import Item

ACTOR = "C7 Alert Draft Service"
NO_CONTENTS = "Not provided in the export."
ACTIVE_STATES = ("Drafted", "Edited")


@dataclass
class Draft:
    draft_id: int
    item_id: int
    adviser_name: str
    adviser_email: str
    directory_as_of: Optional[date]
    subject: str
    body: str
    created_at: datetime
    state: str = "Drafted"  # Drafted, Edited, Discarded, Recorded as Sent
    last_editor: str = ""
    ai_wording: str = ""    # reserved for checked AI wording; empty for a template-only draft


def compose(item: Item, adviser_name: str) -> Tuple[str, str]:
    """Template text. Title, Account Number, and Contents are copied exactly as recorded."""
    subject = f"Action item {item.item_id}: {item.title}"
    body = (f"Dear {adviser_name},\n\n"
            "An action item was received for an account linked to you.\n\n"
            f"Title: {item.title}\n"
            f"Account Number: {item.account_number}\n"
            f"Contents: {item.contents or NO_CONTENTS}\n\n"
            "Please review the item and let us know how you would like to proceed.")
    return subject, body


def build_draft(item: Item, directory: Optional[AdviserDirectory], draft_id: int,
                now: datetime) -> Tuple[Optional[Draft], str]:
    """Return (draft, "") or (None, reason). Blocks when the directory gives zero or several Advisers."""
    if directory is None:
        return None, f"Blocked: no Adviser directory is loaded for account {item.account_number}"
    found = directory.lookup(item.account_number)
    if not found:
        return None, f"Blocked: no Adviser found for account {item.account_number}"
    if len(found) > 1:
        return None, f"Blocked: several Advisers found for account {item.account_number}"
    adviser = found[0]
    subject, body = compose(item, adviser.name)
    return Draft(draft_id, item.item_id, adviser.name, adviser.email, directory.as_of,
                 subject, body, now), ""
