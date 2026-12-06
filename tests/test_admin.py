import datetime as dt

import pytest

from src.access import ASSOCIATE, DEMO_USERS, AccessDenied, Gateway, InvalidAction, User
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.workspace import Workspace

T0 = dt.datetime(2026, 12, 2, 9, 0)
ADMIN = User("Admin Associate", ASSOCIATE, None, True)
TRADING = User("Trading Associate", ASSOCIATE, "Trading")
ACCOUNTS = User("Accounts Associate", ASSOCIATE, "Accounts")
CASHIERING = User("Cashiering Associate", ASSOCIATE, "Cashiering")
OUTSIDER = User("Operations Staff (not an Associate)", "Staff")
UNASSIGNED_IDS = {147899489, 220000013, 220000014, 220000015, 220000016}


@pytest.fixture
def gw(data_dir):
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"),
                   directory=AdviserDirectory.from_csv(data_dir / "directory" / "advisers.csv"))
    gateway = Gateway(ws)
    gateway.upload_export(TRADING, data_dir / "queue" / "day1_export.csv", now=T0)
    return gateway


def test_admin_is_in_the_demo_users():
    assert ADMIN in DEMO_USERS


# -------------------------------------------------------------- worklist
def test_admin_worklist_holds_every_departments_items(gw):
    ids = {r.item_id for r in gw.worklist(ADMIN)}
    assert len(ids) == 25 and not ids & UNASSIGNED_IDS
    assert {r.placement for r in gw.worklist(ADMIN)} == {"Trading", "Cashiering", "Accounts", "Transfers"}
    everything = gw.worklist(ADMIN, include_unassigned=True)
    assert len(everything) == 30
    key = lambda r: (not r.time_sensitive, r.date_created, r.item_id)
    assert everything == sorted(everything, key=key)


def test_admin_done_toggle_still_works(gw):
    gw.ws.store.get(220000001).case_status = "Acknowledged"
    gw.ws.invalidate()
    assert 220000001 not in {r.item_id for r in gw.worklist(ADMIN)}
    assert 220000001 in {r.item_id for r in gw.worklist(ADMIN, include_done=True)}


def test_admin_review_list_covers_all_overlap_items(gw):
    assert {r.item_id for r in gw.review_needed(ADMIN)} == {147899489, 220000013}


# ------------------------------------------------------------ opening items
def test_admin_opens_items_in_any_department_and_unassigned_ones(gw):
    assert gw.open_item(ADMIN, 154858696).account_number == "31251545"
    assert gw.open_item(ADMIN, 220000006).placement == "Cashiering"
    assert gw.open_item(ADMIN, 147899489).placement == "Unassigned"


def test_admin_works_items_like_an_associate(gw):
    gw.change_status(ADMIN, 154858696, "In Progress", now=T0)
    assert gw.get_draft(ADMIN, 154858696).draft.state == "Drafted"
    gw.record_sent(ADMIN, 154858696, now=T0)
    gw.change_status(ADMIN, 154858696, "Acknowledged", now=T0)
    assert gw.ws.audit.by_action("status_change")[-1].actor == ADMIN.name


def test_admin_cannot_start_work_on_an_unassigned_item(gw):
    with pytest.raises(InvalidAction):
        gw.change_status(ADMIN, 147899489, "In Progress")
    assert gw.ws.store.get(147899489).case_status == "New"


def test_admin_cannot_claim_but_assigns_instead(gw):
    with pytest.raises(InvalidAction):
        gw.claim(ADMIN, 147899489)


# --------------------------------------------------------------- assigning
def test_admin_assigns_an_unassigned_item(gw):
    gw.reassign(ADMIN, 147899489, "Accounts", now=T0)
    assert 147899489 in {r.item_id for r in gw.worklist(ACCOUNTS)}
    assert gw.open_item(ACCOUNTS, 147899489).state == "Reassigned"
    event = gw.ws.audit.by_action("reassign")[-1]
    assert (event.actor, event.before, event.after) == (ADMIN.name, "Unassigned", "Accounts")


def test_admin_reassigns_in_progress_and_done_items(gw):
    gw.change_status(TRADING, 154858696, "In Progress", now=T0)
    gw.reassign(ADMIN, 154858696, "Accounts", now=T0)                # In Progress
    assert 154858696 in {r.item_id for r in gw.worklist(ACCOUNTS)}
    assert gw.get_draft(ACCOUNTS, 154858696).draft.state == "Drafted"  # the draft goes with it
    gw.record_sent(ACCOUNTS, 154858696, now=T0)
    gw.change_status(ACCOUNTS, 154858696, "Acknowledged", now=T0)
    gw.reassign(ADMIN, 154858696, "Cashiering", now=T0)              # Acknowledged
    assert 154858696 in {r.item_id for r in gw.worklist(CASHIERING, include_done=True)}


def test_admin_reassign_refusals(gw):
    with pytest.raises(InvalidAction):
        gw.reassign(ADMIN, 154858696, "Trading")                     # already there
    with pytest.raises(InvalidAction):
        gw.reassign(ADMIN, 154858696, "Legal")
    with pytest.raises(InvalidAction):
        gw.reassign(ADMIN, 999, "Accounts")                          # no such item


def test_department_associates_keep_their_limits(gw):
    gw.change_status(TRADING, 154858696, "In Progress", now=T0)
    with pytest.raises(InvalidAction):
        gw.reassign(TRADING, 154858696, "Accounts")                  # not New
    with pytest.raises(AccessDenied):
        gw.reassign(ACCOUNTS, 220000006, "Trading")                  # not theirs


# ------------------------------------------------------------- Title lists
def test_admin_adds_and_removes_titles_in_any_department(gw):
    changes = gw.add_title(ADMIN, "Quarterly Statement Hold", True, now=T0, department="Cashiering")
    assert [c.item_id for c in changes] == [220000015]
    assert gw.ws.rules.lookup("quarterly statement hold")[0].department == "Cashiering"
    assert gw.ws.rules.lookup("quarterly statement hold")[0].priority == "High"
    gw.remove_title(ADMIN, "Periodic Update", now=T0, department="Cashiering")
    gw.remove_title(ADMIN, "Tender Fund Notice", now=T0, department="Trading")
    assert gw.ws.rules.lookup("periodic update") == []
    assert gw.ws.rules.lookup("tender fund notice") == []
    assert gw.ws.rules.version == "v4"
    assert gw.ws.rules.history[0]["author"] == ADMIN.name


def test_admin_must_name_a_department_for_title_edits(gw):
    with pytest.raises(InvalidAction):
        gw.add_title(ADMIN, "Some Title")
    with pytest.raises(InvalidAction):
        gw.remove_title(ADMIN, "Misc Debit", department="Legal")


def test_department_associate_edits_only_their_own_list(gw):
    with pytest.raises(AccessDenied):
        gw.add_title(TRADING, "Some Title", department="Accounts")
    with pytest.raises(AccessDenied):
        gw.remove_title(TRADING, "Misc Debit", department="Cashiering")
    gw.add_title(TRADING, "Some Title", department="Trading", now=T0)   # naming their own is fine
    assert gw.ws.rules.lookup("some title")[0].department == "Trading"


# ------------------------------------------------------- notices and activity
def test_admin_sees_notices_for_every_department_and_clears_its_own_copy(gw):
    ids = {n.item_id for n in gw.notices(ADMIN)}
    assert {154858696, 220000006, 220000016} <= ids                  # Trading, Cashiering, unassigned
    gw.mark_notice_seen(ADMIN, 154858696)
    assert 154858696 not in {n.item_id for n in gw.notices(ADMIN)}
    assert 154858696 in {n.item_id for n in gw.notices(TRADING)}     # the department's copy is separate
    gw.mark_notices_seen(ADMIN)
    assert gw.notices(ADMIN) == [] and gw.notices(TRADING) != []


def test_admin_sees_all_activity(gw):
    gw.change_status(TRADING, 154858696, "In Progress", now=T0)
    gw.change_status(CASHIERING, 220000006, "In Progress", now=T0)
    actors = {e.actor for e in gw.activity(ADMIN, limit=1000) if e.action == "status_change"}
    assert actors == {TRADING.name, CASHIERING.name}


def test_non_associates_are_still_refused(gw):
    for call in (lambda: gw.worklist(OUTSIDER), lambda: gw.reassign(OUTSIDER, 154858696, "Accounts"),
                 lambda: gw.add_title(OUTSIDER, "X", department="Trading")):
        with pytest.raises(AccessDenied):
            call()
