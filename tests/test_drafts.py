import datetime as dt

import pytest

from src.access import ASSOCIATE, AccessDenied, Gateway, InvalidAction, User
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.workspace import Workspace
from tests.conftest import read_csv

T0 = dt.datetime(2026, 12, 2, 9, 0)
USERS = {d: User(f"{d} Associate", ASSOCIATE, d) for d in ("Trading", "Cashiering", "Accounts", "Transfers")}
TRADING, CASHIERING, ACCOUNTS = USERS["Trading"], USERS["Cashiering"], USERS["Accounts"]
OUTSIDER = User("Operations Staff (not an Associate)", "Staff")


def make_gateway(data_dir, directory_file="advisers.csv", queue="day1_export.csv"):
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"),
                   directory=AdviserDirectory.from_csv(data_dir / "directory" / directory_file))
    gw = Gateway(ws)
    gw.upload_export(TRADING, data_dir / "queue" / queue, now=T0)
    return gw


@pytest.fixture
def gw(data_dir):
    return make_gateway(data_dir)


def start(gw, user, item_id):
    gw.change_status(user, item_id, "In Progress", now=T0)
    return gw.get_draft(user, item_id)


# ------------------------------------------------------------------ directory
def test_directory_lookup(data_dir):
    d = AdviserDirectory.from_csv(data_dir / "directory" / "advisers.csv")
    assert [a.email for a in d.lookup("31251545")] == ["ben.okafor@example.test"]
    assert d.lookup("99999999") == []
    assert len(d.lookup("77777777")) == 2
    assert d.as_of is not None and d.source == "advisers.csv"


# ---------------------------------------------------------- expected outcomes
def test_every_assigned_item_drafts_or_blocks_as_expected(gw):
    expected = read_csv("expected/day1_drafts.csv")
    assert len(expected) == 25  # 30 items minus the 5 on the unassigned list
    for row in expected:
        item_id = int(row["Item ID"])
        owner = gw.ws.classifications()[item_id].placement
        view = start(gw, USERS[owner], item_id)
        if row["Expected Draft Result"] == "Drafted":
            assert view.draft and view.draft.state == "Drafted", item_id
            assert view.draft.adviser_email == row["Adviser Email"], item_id
        else:
            assert view.draft is None, item_id
            assert view.blocked_reason.startswith(row["Expected Draft Result"]), item_id


def test_no_draft_before_the_item_is_in_progress(gw):
    view = gw.get_draft(TRADING, 154858696)
    assert view.draft is None and view.blocked_reason == ""


# --------------------------------------------------------------- draft content
def test_draft_carries_the_three_fields_exactly(gw):
    item = gw.ws.store.get(154858696)
    draft = start(gw, TRADING, 154858696).draft
    assert f"Title: {item.title}\n" in draft.body
    assert f"Account Number: {item.account_number}\n" in draft.body
    assert f"Contents: {item.contents}\n" in draft.body
    assert "Ben Okafor" in draft.body and draft.adviser_email == "ben.okafor@example.test"
    assert draft.subject == f"Action item {item.item_id}: {item.title}"
    assert draft.ai_wording == "" and draft.directory_as_of is not None


def test_title_is_copied_as_exported_including_asterisks(gw):
    draft = start(gw, TRADING, 998552111).draft
    assert "Title: ***Trade Activity Violation***\n" in draft.body


def test_draft_fits_on_one_screen(gw):
    draft = start(gw, TRADING, 154858696).draft
    assert len(draft.body.split()) < 150 and len(draft.body.splitlines()) < 15


def test_missing_contents_is_stated_plainly(data_dir):
    gw = make_gateway(data_dir, queue="original_export_no_contents.csv")
    # that export's accounts exist in the directory, except the corrected 45489642
    draft = start(gw, TRADING, 154858696).draft
    assert "Contents: Not provided in the export.\n" in draft.body
    assert "Title: Day Trade activity\n" in draft.body


def test_draft_creation_is_logged_by_the_draft_service(gw):
    start(gw, TRADING, 154858696)
    event = gw.ws.audit.by_action("draft_created")[-1]
    assert event.item_id == 154858696 and event.actor.startswith("C7")


# ---------------------------------------------------- one draft per item (S6)
def test_two_items_for_one_adviser_get_two_separate_drafts(gw):
    a = start(gw, TRADING, 154858696).draft          # Day Trade activity
    b = start(gw, TRADING, 220000017).draft          # Uncovered Options, same Adviser
    assert a.adviser_email == b.adviser_email
    assert a.draft_id != b.draft_id and a.item_id != b.item_id
    assert "220000017" not in a.body and "154858696" not in b.body
    assert "Uncovered Options" not in a.body and "Day Trade activity" not in b.body


def test_edit_discard_and_record_sent_stay_with_their_own_item(gw):
    start(gw, TRADING, 154858696)
    start(gw, TRADING, 220000017)
    gw.edit_draft(TRADING, 154858696, "Edited subject", "Edited body", now=T0)
    gw.discard_draft(TRADING, 220000017, now=T0)
    gw.record_sent(TRADING, 154858696, now=T0)
    first, second = gw.ws.store.get(154858696), gw.ws.store.get(220000017)
    assert first.alert_sent and not second.alert_sent
    assert gw.get_draft(TRADING, 154858696).draft.state == "Recorded as Sent"
    assert gw.get_draft(TRADING, 154858696).draft.body == "Edited body"
    assert gw.get_draft(TRADING, 220000017).draft.state == "Discarded"
    gw.change_status(TRADING, 154858696, "Acknowledged", now=T0)      # now allowed
    with pytest.raises(InvalidAction):
        gw.change_status(TRADING, 220000017, "Acknowledged")           # no recorded alert


# --------------------------------------------------------------- draft actions
def test_edit_saves_text_and_editor(gw):
    start(gw, TRADING, 154858696)
    gw.edit_draft(TRADING, 154858696, "New subject", "New body", now=T0)
    d = gw.get_draft(TRADING, 154858696).draft
    assert (d.state, d.subject, d.body, d.last_editor) == ("Edited", "New subject", "New body", TRADING.name)
    assert gw.ws.audit.by_action("draft_edit")[-1].actor == TRADING.name


def test_an_edited_draft_can_still_be_recorded_as_sent(gw):
    start(gw, TRADING, 154858696)
    gw.edit_draft(TRADING, 154858696, "S", "B", now=T0)
    gw.record_sent(TRADING, 154858696, now=T0)
    assert gw.ws.store.get(154858696).alert_sent


def test_recording_does_not_acknowledge_by_itself(gw):
    start(gw, TRADING, 154858696)
    gw.record_sent(TRADING, 154858696, now=T0)
    assert gw.ws.store.get(154858696).case_status == "In Progress"


def test_a_discarded_or_recorded_draft_cannot_be_used_again(gw):
    start(gw, TRADING, 154858696)
    gw.discard_draft(TRADING, 154858696, now=T0)
    for action in (lambda: gw.record_sent(TRADING, 154858696),
                   lambda: gw.edit_draft(TRADING, 154858696, "a", "b"),
                   lambda: gw.discard_draft(TRADING, 154858696)):
        with pytest.raises(InvalidAction):
            action()
    assert not gw.ws.store.get(154858696).alert_sent


def test_new_draft_after_discard_and_not_while_one_is_open(gw):
    start(gw, TRADING, 154858696)
    with pytest.raises(InvalidAction):
        gw.retry_draft(TRADING, 154858696)
    gw.discard_draft(TRADING, 154858696, now=T0)
    gw.retry_draft(TRADING, 154858696, now=T0)
    assert gw.get_draft(TRADING, 154858696).draft.state == "Drafted"


def test_no_draft_for_an_item_that_is_not_in_progress(gw):
    with pytest.raises(InvalidAction):
        gw.retry_draft(TRADING, 154858696)
    with pytest.raises(InvalidAction):
        gw.record_sent(TRADING, 154858696)


# ----------------------------------------------------------------- blocked
def test_blocked_draft_raises_a_notice_naming_the_item_and_problem(gw):
    gw.mark_notices_seen(TRADING)
    view = start(gw, TRADING, 220000018)             # account 99999999: not in the directory
    assert view.draft is None and "no Adviser found" in view.blocked_reason
    notes = gw.notices(TRADING)
    assert [n.item_id for n in notes] == [220000018]
    assert "220000018" in notes[0].message and "no Adviser found" in notes[0].message
    assert gw.ws.audit.by_action("draft_blocked")[-1].item_id == 220000018


def test_several_advisers_block_the_draft(gw):
    assert "several Advisers found" in start(gw, TRADING, 220000019).blocked_reason


def test_a_blocked_item_gets_a_draft_once_the_directory_is_fixed(gw, data_dir):
    start(gw, TRADING, 220000018)
    gw.ws.directory = AdviserDirectory.from_csv(data_dir / "directory" / "advisers.csv")
    gw.ws.directory.advisers.append(type(gw.ws.directory.advisers[0])(
        "99999999", "ZZZZ", "Missing Directory Firm", "Zoe Fixer", "zoe.fixer@example.test"))
    gw.retry_draft(TRADING, 220000018, now=T0)
    view = gw.get_draft(TRADING, 220000018)
    assert view.draft.adviser_email == "zoe.fixer@example.test" and view.blocked_reason == ""


def test_no_directory_loaded_blocks_every_draft(data_dir):
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"))
    gw = Gateway(ws)
    gw.upload_export(TRADING, data_dir / "queue" / "day1_export.csv", now=T0)
    assert "no Adviser directory" in start(gw, TRADING, 154858696).blocked_reason


# -------------------------------------------------------------------- access
def test_drafts_are_restricted_to_the_owning_department(gw):
    start(gw, TRADING, 154858696)
    for user in (CASHIERING, ACCOUNTS):
        with pytest.raises(AccessDenied):
            gw.get_draft(user, 154858696)
        with pytest.raises(AccessDenied):
            gw.edit_draft(user, 154858696, "a", "b")
        with pytest.raises(AccessDenied):
            gw.record_sent(user, 154858696)
    with pytest.raises(AccessDenied):
        gw.get_draft(OUTSIDER, 154858696)
    assert gw.get_draft(TRADING, 154858696).draft.state == "Drafted"
    assert len(gw.ws.audit.by_action("denied")) == 7  # three refusals each for two departments, one outsider


def test_every_draft_action_is_attributed_to_a_person(gw):
    start(gw, TRADING, 154858696)
    gw.edit_draft(TRADING, 154858696, "S", "B", now=T0)
    gw.record_sent(TRADING, 154858696, now=T0)
    for action in ("draft_edit", "record_sent"):
        assert [e.actor for e in gw.ws.audit.by_action(action)] == [TRADING.name]
