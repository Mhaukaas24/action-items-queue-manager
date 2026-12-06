import dataclasses
import datetime as dt

import pytest

from src.access import (ASSOCIATE, DEMO_USERS, AccessDenied, Gateway, InvalidAction, User)
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.workspace import Workspace

T0 = dt.datetime(2026, 12, 2, 9, 0)
TRADING = User("Trading Associate", ASSOCIATE, "Trading")
CASHIERING = User("Cashiering Associate", ASSOCIATE, "Cashiering")
ACCOUNTS = User("Accounts Associate", ASSOCIATE, "Accounts")
OUTSIDER = User("Operations Staff (not an Associate)", "Staff")
RESTRICTED = ("contents", "account_number", "firm_name", "rep_code", "adviser", "adviser_email")


@pytest.fixture
def ws(data_dir):
    return Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"),
                     directory=AdviserDirectory.from_csv(data_dir / "directory" / "advisers.csv"))


@pytest.fixture
def gw(ws, data_dir):
    gateway = Gateway(ws)
    gateway.upload_export(TRADING, data_dir / "queue" / "day1_export.csv", now=T0)
    return gateway


def denials(gw):
    return gw.ws.audit.by_action("denied") + gw.ws.audit.by_action("rejected")


# ---------------------------------------------------------------- who may act
def test_non_associate_is_refused_everywhere_and_logged(gw, data_dir):
    calls = [lambda: gw.worklist(OUTSIDER), lambda: gw.unassigned_list(OUTSIDER),
             lambda: gw.open_item(OUTSIDER, 154858696), lambda: gw.claim(OUTSIDER, 147899489),
             lambda: gw.change_status(OUTSIDER, 154858696, "In Progress"),
             lambda: gw.add_title(OUTSIDER, "New Title"), lambda: gw.notices(OUTSIDER),
             lambda: gw.upload_export(OUTSIDER, data_dir / "queue" / "day1_update_export.csv")]
    for call in calls:
        with pytest.raises(AccessDenied):
            call()
    assert len(gw.ws.audit.by_action("denied")) == len(calls)
    assert gw.ws.store.get(154858696).case_status == "New"
    assert gw.ws.store.count() == 30 and gw.ws.rules.version == "v1"


def test_demo_users_cover_every_department_one_admin_and_one_non_associate():
    assert [u.department for u in DEMO_USERS if u.role == ASSOCIATE and not u.admin] == \
           ["Trading", "Cashiering", "Accounts", "Transfers"]
    assert [u.name for u in DEMO_USERS if u.admin] == ["Admin Associate"]
    assert sum(u.role != ASSOCIATE for u in DEMO_USERS) == 1


# ------------------------------------------------------------------ worklists
def test_each_associate_sees_only_own_department(gw):
    trading = {r.item_id for r in gw.worklist(TRADING)}
    cashiering = {r.item_id for r in gw.worklist(CASHIERING)}
    assert 154858696 in trading and 154858696 not in cashiering
    assert 220000006 in cashiering and trading.isdisjoint(cashiering)


def test_toggles_pass_through_to_the_worklist(gw):
    default = {r.item_id for r in gw.worklist(ACCOUNTS)}
    wide = {r.item_id for r in gw.worklist(ACCOUNTS, include_unassigned=True)}
    assert wide - default == {147899489, 220000013, 220000014, 220000015, 220000016}
    gw.ws.store.get(220000001).case_status = "Acknowledged"
    gw.ws.invalidate()
    assert 220000001 not in {r.item_id for r in gw.worklist(ACCOUNTS)}
    assert 220000001 in {r.item_id for r in gw.worklist(ACCOUNTS, include_done=True)}


def test_review_list_shows_overlap_to_matching_departments_only(gw):
    assert {r.item_id for r in gw.review_needed(ACCOUNTS)} == {147899489, 220000013}
    assert {r.item_id for r in gw.review_needed(TRADING)} == {147899489, 220000013}
    assert gw.review_needed(CASHIERING) == []


# ------------------------------------------------------- restricted fields
def test_owner_opens_item_with_restricted_fields(gw):
    d = gw.open_item(TRADING, 154858696)
    assert d.contents.startswith("The account") and d.account_number == "31251545"
    assert d.placement == "Trading" and d.time_sensitive
    assert d.source_file == "day1_export.csv"


def test_other_department_is_denied_and_logged(gw):
    with pytest.raises(AccessDenied):
        gw.open_item(ACCOUNTS, 154858696)
    event = gw.ws.audit.by_action("denied")[-1]
    assert event.actor == ACCOUNTS.name and event.item_id == 154858696


def test_unassigned_item_is_closed_to_every_associate(gw):
    for user in (TRADING, ACCOUNTS, CASHIERING):
        with pytest.raises(AccessDenied):
            gw.open_item(user, 147899489)


def test_unassigned_list_has_no_restricted_fields_for_any_associate(gw):
    for user in (TRADING, CASHIERING, ACCOUNTS):
        rows = gw.unassigned_list(user, now=T0)
        assert {r.item_id for r in rows} == {147899489, 220000013, 220000014, 220000015, 220000016}
        names = {f.name for f in dataclasses.fields(rows[0])}
        assert not names & set(RESTRICTED)
        assert rows[0].time_sensitive and rows[0].item_id == 220000016  # asterisks sort first


def test_overdue_highlight_after_threshold(gw):
    assert not any(r.overdue for r in gw.unassigned_list(TRADING, now=T0 + dt.timedelta(minutes=30)))
    assert all(r.overdue for r in gw.unassigned_list(TRADING, now=T0 + dt.timedelta(minutes=61)))


# ---------------------------------------------------------------------- claim
def test_claim_moves_item_and_opens_restricted_fields_to_claimer_only(gw):
    gw.claim(ACCOUNTS, 147899489, now=T0)
    assert 147899489 in {r.item_id for r in gw.worklist(ACCOUNTS)}
    assert 147899489 not in {r.item_id for r in gw.worklist(TRADING, include_unassigned=True)}
    assert gw.open_item(ACCOUNTS, 147899489).state == "Claimed"
    with pytest.raises(AccessDenied):
        gw.open_item(TRADING, 147899489)
    event = gw.ws.audit.by_action("claim")[-1]
    assert (event.actor, event.before, event.after) == (ACCOUNTS.name, "Unassigned", "Accounts")


def test_any_associate_may_claim_even_without_a_match(gw):
    gw.claim(CASHIERING, 220000015, now=T0)  # Quarterly Statement Hold matches nothing
    assert 220000015 in {r.item_id for r in gw.worklist(CASHIERING)}


def test_claimed_item_uses_claiming_departments_time_sensitive_marker(gw):
    gw.claim(CASHIERING, 220000016, now=T0)  # ***Margin Call Escalation***
    row = [r for r in gw.worklist(CASHIERING) if r.item_id == 220000016][0]
    assert row.time_sensitive
    assert gw.open_item(CASHIERING, 220000016).ts_causes == ["asterisks"]


def test_cannot_claim_an_item_that_is_already_assigned(gw):
    with pytest.raises(InvalidAction):
        gw.claim(CASHIERING, 154858696)
    gw.claim(ACCOUNTS, 147899489, now=T0)
    with pytest.raises(InvalidAction):
        gw.claim(TRADING, 147899489)


# --------------------------------------------------------------------- status
def test_status_steps_and_the_alert_gate(gw):
    gw.change_status(TRADING, 154858696, "In Progress", now=T0)
    assert gw.ws.store.get(154858696).case_status == "In Progress"
    with pytest.raises(InvalidAction):  # alert not yet recorded as sent
        gw.change_status(TRADING, 154858696, "Acknowledged")
    gw.ws.store.get(154858696).alert_sent = True
    gw.change_status(TRADING, 154858696, "Acknowledged", now=T0)
    assert 154858696 not in {r.item_id for r in gw.worklist(TRADING)}
    assert 154858696 in {r.item_id for r in gw.worklist(TRADING, include_done=True)}


def test_skipped_and_backwards_transitions_are_rejected(gw):
    with pytest.raises(InvalidAction):
        gw.change_status(TRADING, 154858696, "Acknowledged")
    gw.change_status(TRADING, 154858696, "In Progress")
    with pytest.raises(InvalidAction):
        gw.change_status(TRADING, 154858696, "New")
    assert gw.ws.store.get(154858696).case_status == "In Progress"


def test_other_department_cannot_change_status(gw):
    with pytest.raises(AccessDenied):
        gw.change_status(ACCOUNTS, 154858696, "In Progress")
    assert gw.ws.store.get(154858696).case_status == "New"


def test_only_people_change_status(gw):
    gw.change_status(TRADING, 154858696, "In Progress")
    gw.change_status(CASHIERING, 220000006, "In Progress")
    events = gw.ws.audit.by_action("status_change")
    assert len(events) == 2
    assert all(e.actor in {TRADING.name, CASHIERING.name} for e in events)
    assert not any(e.actor.startswith("C") and e.actor[1:3].strip().isdigit() for e in events)


# -------------------------------------------------------------------- notices
def test_notices_reach_the_right_departments_and_can_be_seen_off(gw, data_dir):
    first = {n.item_id for n in gw.notices(TRADING)}
    assert 154858696 in first and 220000016 in first   # own item and unassigned item
    assert 220000006 not in first
    assert 220000016 in {n.item_id for n in gw.notices(CASHIERING)}
    gw.mark_notices_seen(TRADING)
    assert gw.notices(TRADING) == []
    assert gw.notices(CASHIERING) != []                 # seen state is per department
    gw.upload_export(TRADING, data_dir / "queue" / "day1_update_export.csv", now=T0)
    assert [n.item_id for n in gw.notices(TRADING)] == [330000001]
    assert gw.notices(ACCOUNTS) == [] or all(n.item_id != 330000001 for n in gw.notices(ACCOUNTS))


def test_notices_carry_no_restricted_fields(gw):
    notice = gw.notices(TRADING)[0]
    assert not {f.name for f in dataclasses.fields(notice)} & set(RESTRICTED)


def test_notice_names_the_item(gw):
    for n in gw.notices(TRADING):
        assert str(n.item_id) in n.message and n.title in n.message


def test_one_notice_can_be_cleared_on_its_own(gw):
    before = {n.item_id for n in gw.notices(TRADING)}
    gw.mark_notice_seen(TRADING, 154858696)
    after = {n.item_id for n in gw.notices(TRADING)}
    assert before - after == {154858696}
    assert 154858696 in {n.item_id for n in gw.notices(CASHIERING)} or 154858696 not in before - {154858696}
    gw.mark_notice_seen(TRADING, 220000016)           # a notice sent to every department
    assert 220000016 not in {n.item_id for n in gw.notices(TRADING)}
    assert 220000016 in {n.item_id for n in gw.notices(CASHIERING)}


def test_clearing_a_notice_twice_or_without_one_is_rejected(gw):
    gw.mark_notice_seen(TRADING, 154858696)
    with pytest.raises(InvalidAction):
        gw.mark_notice_seen(TRADING, 154858696)
    with pytest.raises(InvalidAction):
        gw.mark_notice_seen(TRADING, 220000006)       # a Cashiering item
    with pytest.raises(AccessDenied):
        gw.mark_notice_seen(OUTSIDER, 154858696)


def test_mark_all_clears_every_notice_for_the_department(gw):
    gw.mark_notices_seen(CASHIERING)
    assert gw.notices(CASHIERING) == []
    assert gw.notices(TRADING) != []


# ------------------------------------------------------------------ freshness
def test_stale_export_warning(gw):
    assert gw.freshness(TRADING, now=T0 + dt.timedelta(minutes=10)) == (T0, False)
    assert gw.freshness(TRADING, now=T0 + dt.timedelta(minutes=31)) == (T0, True)


def test_no_export_counts_as_stale(ws):
    assert Gateway(ws).freshness(TRADING) == (None, True)


# ----------------------------------------------------------------- Title lists
def test_add_title_takes_effect_at_once_and_reports_what_moved(gw):
    changes = gw.add_title(CASHIERING, "Quarterly Statement Hold", time_sensitive=True, now=T0)
    assert [c.item_id for c in changes] == [220000015]
    row = [r for r in gw.worklist(CASHIERING) if r.item_id == 220000015][0]
    assert row.time_sensitive                                   # Priority High in v2
    assert gw.ws.rules.version == "v2"
    assert gw.ws.rules.lookup("quarterly statement hold")[0].priority == "High"
    assert gw.ws.audit.by_action("reclassified")[-1].item_id == 220000015
    assert gw.change_reports(TRADING)[-1].version == "v2"


def test_add_title_without_time_sensitive_option(gw):
    gw.add_title(CASHIERING, "Quarterly Statement Hold", time_sensitive=False, now=T0)
    row = [r for r in gw.worklist(CASHIERING) if r.item_id == 220000015][0]
    assert not row.time_sensitive


def test_remove_title_returns_item_to_unassigned(gw):
    changes = gw.remove_title(CASHIERING, "Misc Debit", now=T0)
    assert [c.item_id for c in changes] == [220000007]
    assert 220000007 in {r.item_id for r in gw.unassigned_list(TRADING, now=T0)}


def test_removing_a_title_can_leave_an_overlap_resolved(gw):
    gw.remove_title(ACCOUNTS, "Advisory Notification", now=T0)  # only Trading keeps it
    row = [r for r in gw.worklist(TRADING) if r.item_id == 220000013][0]
    assert row.placement == "Trading"


def test_title_edit_errors_are_reported_not_applied(gw):
    with pytest.raises(InvalidAction):
        gw.add_title(TRADING, "day trade activity")
    with pytest.raises(InvalidAction):
        gw.remove_title(TRADING, "Not A Title")
    assert gw.ws.rules.version == "v1"


def test_claim_survives_a_title_change(gw):
    gw.claim(CASHIERING, 220000015, now=T0)
    gw.add_title(ACCOUNTS, "Quarterly Statement Hold", now=T0)  # would otherwise move it
    assert 220000015 in {r.item_id for r in gw.worklist(CASHIERING)}


def test_rules_are_saved_and_reloaded(data_dir, tmp_path):
    path = tmp_path / "rules.json"
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"), rules_path=path)
    gw = Gateway(ws)
    gw.add_title(TRADING, "Margin interest", time_sensitive=True, now=T0)
    gw.remove_title(TRADING, "Tender Fund Notice", now=T0)
    loaded = RuleLibrary.from_json(path)
    assert loaded.version == "v3"                               # remove-only versions survive
    assert loaded.lookup("margin interest")[0].priority == "High"
    assert loaded.lookup("tender fund notice") == []
    assert [h["action"] for h in loaded.history] == ["add", "remove"]


# -------------------------------------------------------------------- history
def test_item_history_shows_who_did_what(gw):
    gw.change_status(TRADING, 154858696, "In Progress", now=T0)
    actions = [e.action for e in gw.open_item(TRADING, 154858696).history]
    assert actions == ["register", "status_change", "draft_created"]


# ------------------------------------------------------------------ reassign
def test_owner_reassigns_a_new_item_and_history_keeps_the_original(gw):
    gw.reassign(TRADING, 111885460, "Accounts", now=T0)  # Mutual Fund Order cancellation
    assert 111885460 not in {r.item_id for r in gw.worklist(TRADING)}
    assert 111885460 in {r.item_id for r in gw.worklist(ACCOUNTS)}
    d = gw.open_item(ACCOUNTS, 111885460)
    assert d.placement == "Accounts" and d.state == "Reassigned"
    event = [e for e in d.history if e.action == "reassign"][0]
    assert (event.actor, event.before, event.after) == (TRADING.name, "Trading", "Accounts")
    with pytest.raises(AccessDenied):
        gw.open_item(TRADING, 111885460)


def test_reassign_applies_the_receiving_departments_time_sensitive_rules(gw):
    gw.reassign(TRADING, 154858696, "Accounts", now=T0)  # High only in the Trading list
    row = [r for r in gw.worklist(ACCOUNTS) if r.item_id == 154858696][0]
    assert not row.time_sensitive


def test_time_sensitive_reassign_notifies_the_receiving_department(gw):
    gw.mark_notices_seen(ACCOUNTS)
    gw.reassign(TRADING, 998552111, "Accounts", now=T0)  # ***Trade Activity Violation***
    notes = gw.notices(ACCOUNTS)
    assert [n.item_id for n in notes] == [998552111]
    assert "998552111" in notes[0].message and "Accounts" in notes[0].message


def test_a_claimed_item_can_be_reassigned_and_back(gw):
    gw.claim(ACCOUNTS, 147899489, now=T0)
    gw.reassign(ACCOUNTS, 147899489, "Cashiering", now=T0)
    gw.reassign(CASHIERING, 147899489, "Accounts", now=T0)
    assert 147899489 in {r.item_id for r in gw.worklist(ACCOUNTS)}
    assert [e.action for e in gw.ws.audit.for_item(147899489)].count("reassign") == 2


def test_reassign_refusals(gw):
    with pytest.raises(AccessDenied):
        gw.reassign(CASHIERING, 154858696, "Accounts")        # not the owner
    with pytest.raises(AccessDenied):
        gw.reassign(TRADING, 147899489, "Accounts")           # unassigned: claim it instead
    with pytest.raises(AccessDenied):
        gw.reassign(OUTSIDER, 154858696, "Accounts")
    with pytest.raises(InvalidAction):
        gw.reassign(TRADING, 154858696, "Trading")            # same department
    with pytest.raises(InvalidAction):
        gw.reassign(TRADING, 154858696, "Legal")              # unknown department
    gw.change_status(TRADING, 154858696, "In Progress")
    with pytest.raises(InvalidAction):
        gw.reassign(TRADING, 154858696, "Accounts")           # already being worked
    assert 154858696 in {r.item_id for r in gw.worklist(TRADING)}


def test_reassignment_survives_a_title_change(gw):
    gw.reassign(TRADING, 111885460, "Accounts", now=T0)
    gw.remove_title(TRADING, "Mutual Fund Order cancellation", now=T0)
    assert 111885460 in {r.item_id for r in gw.worklist(ACCOUNTS)}
