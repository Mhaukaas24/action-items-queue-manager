"""C5 GenAI Service and C6 Checker: suggestions are candidates, checked, and removable."""
import datetime as dt
import json

import pytest

from src import ai_service, workspace as workspace_module
from src.access import ASSOCIATE, DEMO_USERS, AccessDenied, Gateway, InvalidAction, User
from src.ai_service import (ClaudeProvider, OfflineProvider, ProviderError, RawSuggestion,
                            make_provider)
from src.checker import check_suggestion, check_wording, facts_intact
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.store import Item
from src.workspace import Workspace
from tests.conftest import read_csv

T0 = dt.datetime(2026, 12, 2, 9, 0)
USERS = {d: User(f"{d} Associate", ASSOCIATE, d) for d in ("Trading", "Cashiering", "Accounts", "Transfers")}
TRADING, CASHIERING = USERS["Trading"], USERS["Cashiering"]
ADMIN = next(u for u in DEMO_USERS if u.admin)
OUTSIDER = User("Operations Staff (not an Associate)", "Staff")
WIRE, NO_MATCH, MARGIN = 220000014, 220000015, 220000016
DEPTS = ["Trading", "Cashiering", "Accounts", "Transfers"]


class Fake:
    """A provider that records what it is given."""
    name = "fake"

    def __init__(self, raw=None, wording=None, fail=False):
        self.raw, self.wording, self.fail, self.calls, self.wording_calls = raw, wording, fail, [], []

    def suggest_department(self, title, lists):
        self.calls.append((title, lists))
        if self.fail:
            raise ProviderError("down")
        return self.raw

    def suggest_wording(self, title):
        self.wording_calls.append(title)
        if self.fail:
            raise ProviderError("down")
        return self.wording


def make(data_dir, provider):
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"),
                   directory=AdviserDirectory.from_csv(data_dir / "directory" / "advisers.csv"),
                   provider=provider)
    gw = Gateway(ws)
    gw.upload_export(TRADING, data_dir / "queue" / "day1_export.csv", now=T0)
    return gw


def item(**kw):
    base = dict(item_id=1, title="Some Title", account_number="12345678", contents="Long contents text here",
                date_created=T0, export_status="New", firm_name="Northgate Capital", rep_code="RC4821",
                source_file="x.csv", source_row=2, first_seen=T0, last_seen=T0)
    base.update(kw)
    return Item(**base)


# ------------------------------------------------------------- offline provider
def test_offline_provider_matches_the_expected_results(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(TRADING, now=T0)
    expected = {int(r["Item ID"]): r["Suggested Department (offline provider)"]
                for r in read_csv("expected/day1_classification.csv") if r["Placement"] == "Unassigned"
                and not r["Matching Departments"]}
    got = {i: (gw.ws.suggestions[i].department if i in gw.ws.suggestions else "") for i in expected}
    assert got == expected and expected[WIRE] == "Cashiering"


def test_offline_gives_no_suggestion_when_departments_tie_or_nothing_is_close():
    p = OfflineProvider()
    assert p.suggest_department("Foo Bar", {"A": ["Foo Bar"], "B": ["Foo Bar"]}) is None
    assert p.suggest_department("Quarterly Statement Hold", {"A": ["Misc Debit"], "B": ["Address change"]}) is None
    assert p.suggest_wording("anything") is None


def test_offline_reason_names_the_listed_title():
    raw = OfflineProvider().suggest_department("Wire Notification Update", {"Cashiering": ["Wire notification"],
                                                                           "Trading": ["Uncovered Options"]})
    assert raw.department == "Cashiering" and '"Wire notification"' in raw.reason and 0 < raw.confidence <= 1


# --------------------------------------------------------------- what is shared
def test_provider_receives_only_the_title_and_the_title_lists(data_dir):
    fake = Fake()
    gw = make(data_dir, fake)
    gw.unassigned_list(TRADING, now=T0)
    assert {t for t, _ in fake.calls} == {"Wire Notification Update", "Quarterly Statement Hold",
                                          "***Margin Call Escalation***"}
    for title, lists in fake.calls:
        assert isinstance(title, str) and all(isinstance(v, list) for v in lists.values())
    seen = repr(fake.calls)
    for it in gw.ws.store.all():
        assert it.account_number not in seen
        if it.contents:
            assert it.contents not in seen
        assert it.rep_code not in seen and it.firm_name not in seen


def test_only_unmatched_unassigned_items_are_sent_and_each_only_once(data_dir):
    fake = Fake()
    gw = make(data_dir, fake)
    gw.unassigned_list(TRADING, now=T0)
    gw.unassigned_list(TRADING, now=T0)
    assert len(fake.calls) == 3  # the two overlapping items are never sent, and none is asked twice


def test_refresh_is_bounded_per_call(data_dir, monkeypatch):
    monkeypatch.setattr(workspace_module, "SUGGESTION_BATCH", 1)
    fake = Fake()
    gw = make(data_dir, fake)
    gw.unassigned_list(TRADING, now=T0)
    assert len(fake.calls) == 1
    gw.unassigned_list(TRADING, now=T0)
    assert len(fake.calls) == 2


# ---------------------------------------------------------------- fallback paths
def test_provider_failure_leaves_the_tool_working_without_suggestions(data_dir):
    gw = make(data_dir, Fake(fail=True))
    rows = gw.unassigned_list(TRADING, now=T0)
    assert len(rows) == 5 and all(r.suggested_department == "" for r in rows)
    assert len(gw.ws.audit.by_action("ai_failed")) == 3 and not gw.ws.suggestions


def test_no_provider_means_no_suggestions(data_dir):
    gw = make(data_dir, None)
    assert all(r.suggested_department == "" for r in gw.unassigned_list(TRADING, now=T0))


def test_checker_failure_discards_the_suggestion(data_dir):
    gw = make(data_dir, None)
    acct = gw.ws.store.get(WIRE).account_number
    gw.ws.provider = Fake(RawSuggestion("Cashiering", f"Account {acct} looks like a wire.", 0.9))
    rows = gw.unassigned_list(TRADING, now=T0)
    assert all(r.suggested_department == "" for r in rows)
    assert len(gw.ws.audit.by_action("ai_rejected_by_checker")) == 3


def test_a_clean_suggestion_is_labelled_candidate_and_logged(data_dir):
    gw = make(data_dir, OfflineProvider())
    rows = {r.item_id: r for r in gw.unassigned_list(TRADING, now=T0)}
    assert rows[WIRE].suggested_department == "Cashiering (Candidate)"
    assert rows[NO_MATCH].suggested_department == ""
    assert [e.actor for e in gw.ws.audit.by_action("ai_suggestion")] == ["C5 GenAI Service"]


# -------------------------------------------------------------------- the checker
def test_suggestion_checks():
    it = item()
    ok = RawSuggestion("Cashiering", "Close to a Cashiering Title.", 0.8)
    assert check_suggestion(ok, it, DEPTS).passed
    bad = [RawSuggestion("Legal", "x", 0.8), RawSuggestion("Cashiering", "x", 1.5),
           RawSuggestion("Cashiering", "", 0.8), RawSuggestion("Cashiering", "a" * 300, 0.8),
           RawSuggestion("Cashiering", "write to a.b@example.test", 0.8),
           RawSuggestion("Cashiering", "see https://example.test", 0.8),
           RawSuggestion("Cashiering", "ref 123456789", 0.8),
           RawSuggestion("Cashiering", "account 12345678", 0.8),
           RawSuggestion("Cashiering", "firm northgate capital", 0.8),
           RawSuggestion("Cashiering", "rep RC4821", 0.8),
           RawSuggestion("Cashiering", "says long contents text here", 0.8)]
    for raw in bad:
        assert not check_suggestion(raw, it, DEPTS).passed, raw


def test_wording_checks():
    it = item()
    assert check_wording("An action item needs your review.", it).passed
    for text in ("", "a" * 400, "Line one.\nLine two.", "This alert has been sent to you.",
                 "Please send $500 today.", "Mail a.b@example.test", "Account 12345678 is affected."):
        assert not check_wording(text, it).passed, text


def test_facts_intact():
    it = item(contents=None)
    body = f"Hi\n\nTitle: {it.title}\nAccount Number: {it.account_number}\nContents: Not provided in the export.\n\nBye"
    assert facts_intact(body, it)
    assert not facts_intact(body.replace("Account Number: 12345678", "Account Number: 1"), it)


# ------------------------------------------------- confirm or dismiss (human authority)
def test_confirm_by_the_suggested_department_claims_the_item(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(CASHIERING, now=T0)
    assert gw.suggestion(TRADING, WIRE).department == "Cashiering"
    gw.confirm_suggestion(CASHIERING, WIRE, now=T0)
    assert gw.ws.classifications()[WIRE].placement == "Cashiering"
    assert gw.ws.suggestions[WIRE].status == "Confirmed"
    assert gw.ws.audit.by_action("suggestion_confirmed") and gw.ws.audit.by_action("claim")
    assert gw.suggestion(CASHIERING, WIRE) is None


def test_another_department_cannot_confirm(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(TRADING, now=T0)
    with pytest.raises(AccessDenied):
        gw.confirm_suggestion(TRADING, WIRE, now=T0)
    assert gw.ws.classifications()[WIRE].placement == "Unassigned"
    assert gw.ws.audit.by_action("denied")


def test_admin_confirm_assigns_to_the_suggested_department(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(ADMIN, now=T0)
    gw.confirm_suggestion(ADMIN, WIRE, now=T0)
    assert gw.ws.classifications()[WIRE].placement == "Cashiering"


def test_dismiss_removes_the_label_and_blocks_confirm(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(TRADING, now=T0)
    gw.dismiss_suggestion(TRADING, WIRE, now=T0)
    rows = {r.item_id: r for r in gw.unassigned_list(TRADING, now=T0)}
    assert rows[WIRE].suggested_department == ""
    with pytest.raises(InvalidAction):
        gw.confirm_suggestion(CASHIERING, WIRE, now=T0)
    assert gw.ws.audit.by_action("suggestion_dismissed")
    assert WIRE not in [i for i, s in gw.ws.suggestions.items() if s.status == "Candidate"]


def test_a_claim_made_without_the_suggestion_hides_it(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(TRADING, now=T0)
    gw.claim(TRADING, WIRE, now=T0)
    assert gw.suggestion(TRADING, WIRE) is None


def test_outsider_cannot_see_or_act_on_suggestions(data_dir):
    gw = make(data_dir, OfflineProvider())
    gw.unassigned_list(TRADING, now=T0)
    for call in (lambda: gw.suggestion(OUTSIDER, WIRE), lambda: gw.confirm_suggestion(OUTSIDER, WIRE),
                 lambda: gw.dismiss_suggestion(OUTSIDER, WIRE)):
        with pytest.raises(AccessDenied):
            call()


# ---------------------------------------------------------------- Claude provider
class Block:
    def __init__(self, text): self.text = text


class Client:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.prompts = text, error, []
        self.messages = self

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        if self.error:
            raise self.error
        return type("R", (), {"content": [Block(self.text)]})()


def test_claude_provider_reads_a_json_answer():
    client = Client('Here you go: {"department": "Cashiering", "reason": "Looks like a wire.", "confidence": 0.8}')
    raw = ClaudeProvider(client, "m").suggest_department("Wire Update", {"Cashiering": ["Wire notification"]})
    assert (raw.department, raw.confidence) == ("Cashiering", 0.8)
    assert "Wire Update" in client.prompts[0] and "Wire notification" in client.prompts[0]


def test_claude_provider_null_and_bad_answers():
    assert ClaudeProvider(Client('{"department": null}'), "m").suggest_department("T", {}) is None
    for text in ("no json here", '{"department": "Cashiering"}', '{"department": "A", "reason": "r", "confidence": "high"}'):
        with pytest.raises(ProviderError):
            ClaudeProvider(Client(text), "m").suggest_department("T", {})
    with pytest.raises(ProviderError):
        ClaudeProvider(Client(error=RuntimeError("timeout")), "m").suggest_department("T", {})


def test_claude_provider_wording_and_workspace_fallback(data_dir):
    assert ClaudeProvider(Client("One neutral sentence."), "m").suggest_wording("T") == "One neutral sentence."
    gw = make(data_dir, ClaudeProvider(Client(error=RuntimeError("timeout")), "m"))
    assert all(r.suggested_department == "" for r in gw.unassigned_list(TRADING, now=T0))
    assert gw.ws.audit.by_action("ai_failed")


def test_make_provider_choices(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert isinstance(make_provider("offline")[0], OfflineProvider)
    assert make_provider("none")[0] is None
    provider, status = make_provider("claude")
    assert provider is None and "unavailable" in status
    assert make_provider("mystery")[0] is None
    monkeypatch.setenv("AIQM_AI_PROVIDER", "offline")
    assert isinstance(make_provider()[0], OfflineProvider)


# ------------------------------------------------------------------ alert wording
def test_wording_is_offered_not_applied(data_dir):
    gw = make(data_dir, Fake(wording="A new action item needs your attention."))
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    d = gw.get_draft(TRADING, 189456311).draft
    assert d.ai_wording == "A new action item needs your attention."
    assert d.ai_wording not in d.body and d.state == "Drafted"
    assert gw.ws.audit.by_action("ai_wording_offered")


def test_use_wording_adds_it_and_keeps_the_facts(data_dir):
    gw = make(data_dir, Fake(wording="A new action item needs your attention."))
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    gw.use_wording(TRADING, 189456311, now=T0)
    d = gw.get_draft(TRADING, 189456311).draft
    assert d.ai_wording in d.body and d.state == "Edited" and facts_intact(d.body, gw.ws.store.get(189456311))
    assert gw.ws.audit.by_action("ai_wording_used")
    with pytest.raises(InvalidAction):
        gw.use_wording(TRADING, 189456311, now=T0)


def test_use_wording_refused_when_the_facts_were_edited_out(data_dir):
    gw = make(data_dir, Fake(wording="A new action item needs your attention."))
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    d = gw.get_draft(TRADING, 189456311).draft
    gw.edit_draft(TRADING, 189456311, d.subject, "Edited by hand with no fields.", now=T0)
    with pytest.raises(InvalidAction):
        gw.use_wording(TRADING, 189456311, now=T0)


def test_unchecked_wording_is_never_offered(data_dir):
    gw = make(data_dir, Fake(wording="Please write to x.y@example.test about this."))
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    assert gw.get_draft(TRADING, 189456311).draft.ai_wording == ""
    assert gw.ws.audit.by_action("ai_rejected_by_checker")


def test_wording_failure_does_not_block_the_draft(data_dir):
    gw = make(data_dir, Fake(fail=True))
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    d = gw.get_draft(TRADING, 189456311).draft
    assert d is not None and d.ai_wording == ""


def test_other_departments_cannot_use_wording(data_dir):
    gw = make(data_dir, Fake(wording="A new action item needs your attention."))
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    with pytest.raises(AccessDenied):
        gw.use_wording(CASHIERING, 189456311, now=T0)
