"""C5 GenAI Service: candidate suggestions for the Associate. Never decisions.

Two things can be suggested:
  * a department for an unassigned item whose Title matches no list, and
  * one sentence of wording for an Adviser alert draft.

What a provider may see is fixed here: the Title and the Title lists. It never receives
Contents, Account Number, Firm name, Rep Code, or any Adviser detail. Every output is passed
through the C6 checker before it is shown. If a provider is missing or fails, the tool
carries on without a suggestion.

This is the only module allowed to reach a network, and only when the `claude` provider is
chosen. The default `offline` provider uses no network and no key.
"""
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from .rules import normalize_title

ACTOR = "C5 GenAI Service"
CANDIDATE, CONFIRMED, REJECTED = "Candidate", "Confirmed", "Dismissed"
OFFLINE_THRESHOLD = 0.75   # lowest similarity that earns a suggestion
OFFLINE_MARGIN = 0.10      # best department must beat the next by this much
DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"


class ProviderError(Exception):
    """A provider could not produce a usable answer."""


@dataclass
class RawSuggestion:
    """What a provider returns, before the checker has looked at it."""
    department: str
    reason: str
    confidence: float


@dataclass
class Suggestion:
    """A checked suggestion. It stays a Candidate until an Associate confirms or dismisses it."""
    item_id: int
    department: str
    reason: str
    confidence: float
    provider: str
    created_at: datetime
    status: str = CANDIDATE


# ---- providers ---------------------------------------------------------------------------
class OfflineProvider:
    """Fuzzy matching against the Title lists. No network, no key, same answer every time."""

    name = "offline matcher"

    def suggest_department(self, title: str, lists: Dict[str, List[str]]) -> Optional[RawSuggestion]:
        wanted = _parts(title)
        best: Dict[str, Tuple[float, str]] = {}
        for department, titles in lists.items():
            for entry in titles:
                score = max((_similarity(part, entry) for part in wanted), default=0.0)
                if score > best.get(department, (0.0, ""))[0]:
                    best[department] = (score, entry)
        ranked = sorted(best.items(), key=lambda kv: -kv[1][0])
        if not ranked or ranked[0][1][0] < OFFLINE_THRESHOLD:
            return None
        if len(ranked) > 1 and ranked[0][1][0] - ranked[1][1][0] < OFFLINE_MARGIN:
            return None  # two departments look equally close, so there is no honest suggestion
        department, (score, entry) = ranked[0]
        return RawSuggestion(department, f'Similar to "{entry}" on the {department} list '
                                         f'({round(score * 100)}% alike).', round(score, 2))

    def suggest_wording(self, title: str) -> Optional[str]:
        return None  # wording is offered only by a language model


class ClaudeProvider:
    """Asks a Claude model. Needs the `anthropic` package and ANTHROPIC_API_KEY in the environment.

    Only the Title and the Title lists are placed in the prompt.
    """

    name = "Claude"

    def __init__(self, client=None, model: Optional[str] = None) -> None:
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise ProviderError("ANTHROPIC_API_KEY is not set.")
            try:
                import anthropic
            except ImportError as exc:
                raise ProviderError("The anthropic package is not installed.") from exc
            client = anthropic.Anthropic()
        self.client = client
        self.model = model or os.environ.get("AIQM_CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL)

    def _ask(self, prompt: str) -> str:
        try:
            reply = self.client.messages.create(
                model=self.model, max_tokens=300,
                messages=[{"role": "user", "content": prompt}])
            return "".join(getattr(b, "text", "") for b in reply.content).strip()
        except Exception as exc:  # any failure of the service falls back to no suggestion
            raise ProviderError(f"The Claude service failed: {exc}") from exc

    def suggest_department(self, title: str, lists: Dict[str, List[str]]) -> Optional[RawSuggestion]:
        listing = "\n".join(f"{d}: " + "; ".join(t) for d, t in lists.items())
        text = self._ask(
            "A broker-dealer sorts Clearing House action items into departments by Title.\n"
            f"Department Title lists:\n{listing}\n\n"
            f"New Title that matches none of them: {title}\n\n"
            'Reply with JSON only: {"department": one of the department names or null, '
            '"reason": one short sentence, "confidence": number from 0 to 1}. '
            "Use null when you are not reasonably sure.")
        match = re.search(r"\{.*\}", text, re.S)
        try:
            data = json.loads(match.group(0)) if match else None
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
            if data.get("department") in (None, "null", ""):
                return None
            return RawSuggestion(str(data["department"]), str(data["reason"]), float(data["confidence"]))
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError(f"The answer could not be read: {exc}") from exc

    def suggest_wording(self, title: str) -> Optional[str]:
        text = self._ask(
            "Write one neutral sentence, at most 35 words, that opens a note to a financial "
            f"Adviser about a Clearing House action item titled: {title}\n"
            "State no facts other than the Title. Include no numbers, names, or deadlines. "
            "Do not say anything has been sent. Reply with the sentence only.")
        return text or None


def make_provider(name: Optional[str] = None) -> Tuple[Optional[object], str]:
    """Return (provider, status text). A provider that cannot start yields (None, reason)."""
    name = (name or os.environ.get("AIQM_AI_PROVIDER", "offline")).strip().lower()
    if name in ("none", "off"):
        return None, "Suggestions are switched off."
    if name == "offline":
        return OfflineProvider(), "Suggestions come from the offline matcher."
    if name == "claude":
        try:
            return ClaudeProvider(), "Suggestions come from Claude."
        except ProviderError as exc:
            return None, f"Claude is unavailable ({exc}) so no suggestions are shown."
    return None, f'Unknown provider "{name}", so no suggestions are shown.'


# ---- helpers -----------------------------------------------------------------------------
def _parts(title: str) -> List[str]:
    return [p for p in (normalize_title(part)[0] for part in title.split("/")) if p]


def _similarity(title: str, entry: str) -> float:
    entry = normalize_title(entry)[0]
    score = SequenceMatcher(None, title, entry).ratio()
    words = entry.split()
    if len(words) >= 2:  # a longer Title that fully contains a listed Title is a close relative
        score = max(score, sum(w in title.split() for w in words) / len(words))
    return score
