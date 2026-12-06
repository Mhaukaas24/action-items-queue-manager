"""End-to-end scenarios S1 to S8 from the Solution Design Report, section 2.4."""
import datetime as dt

import pytest

from src.access import ASSOCIATE, DEMO_USERS, AccessDenied, Gateway, User
from src.ai_service import OfflineProvider, ProviderError
from src.directory import AdviserDirectory
from src.rules import RuleLibrary
from src.workspace import Workspace
from tests.conftest import read_csv

T0 = dt.datetime(2026, 12, 3, 9, 0)
T1 = T0 + dt.timedelta(minutes=20)
DEPTS = ["Trading", "Cashiering", "Accounts", "Transfers"]
USERS = {d: User(f"{d} Associate", ASSOCIATE, d) for d in DEPTS}
TRADING, CASHIERING, ACCOUNTS = USERS["Trading"], USERS["Cashiering"], USERS["Accounts"]
OUTSIDER = User("Operations Staff (not an Associate)", "Staff")


class Down:
    """A provider that is unavailable."""
    name = "down"

    def suggest_department(self, title, lists):
        raise ProviderError("service unavailable")

    def suggest_wording(self, title):
        raise ProviderError("service unavailable")


def make(data_dir, provider=None):
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"),
                   directory=AdviserDirectory.from_csv(data_dir / "directory" / "advisers.csv"),
                   provider=provider)
    return Gateway(ws)


def first_export(gw, data_dir):
    return gw.upload_export(TRADING, data_dir / "queue" / "day1_export.csv", now=T0)[0]


def test_s1_every_item_is_in_exactly_one_place_and_worklists_are_ordered(data_dir):
    gw = make(data_dir)
    report = first_export(gw, data_dir)
    assert report.accepted and report.reconciles() and report.source_rows == 30
    placed = {}
    for dept in DEPTS:
        rows = gw.worklist(USERS[dept], include_done=True)
        for r in rows:
            assert r.item_id not in placed
            placed[r.item_id] = dept
        keys = [(not r.time_sensitive, r.date_created, r.item_id) for r in rows]
        assert keys == sorted(keys)
    unassigned = {r.item_id for r in gw.unassigned_list(TRADING, now=T0)}
    assert not unassigned & set(placed)
    exceptions = len(report.exceptions)
    assert len(placed) + len(unassigned) + exceptions == report.source_rows


def test_s2_new_asterisk_item_is_flagged_first_and_announced_at_once(data_dir):
    gw = make(data_dir)
    first_export(gw, data_dir)
    report, notices = gw.upload_export(TRADING, data_dir / "queue" / "day1_update_export.csv", now=T1)
    assert 330000001 in report.new_ids and list(report.new_ids).count(330000001) == 1
    assert gw.ws.classifications()[330000001].time_sensitive
    rows = gw.worklist(TRADING)
    flags = [r.time_sensitive for r in rows]
    assert flags == sorted(flags, reverse=True)  # the Time-Sensitive group is at the top
    assert next(r for r in rows if r.item_id == 330000001).time_sensitive
    # FR-8 orders that group oldest first, so this newest item is last in the group, not first
    group = [r.item_id for r in rows if r.time_sensitive]
    assert group[-1] == 330000001
    record = next(r for r in gw.ws.notices if r.notice.item_id == 330000001)
    assert record.notice.department == "Trading" and (record.created_at - report.registered_at).total_seconds() < 60
    assert [n for n in gw.notices(TRADING) if n.item_id == 330000001]
    assert not [n for n in gw.notices(CASHIERING) if n.item_id == 330000001]


def test_s3_a_close_title_is_suggested_then_confirmed_by_that_department(data_dir):
    gw = make(data_dir, OfflineProvider())
    first_export(gw, data_dir)
    item = 220000014  # "Wire Notification Update", not on any list, close to a Cashiering entry
    row = next(r for r in gw.unassigned_list(CASHIERING, now=T0) if r.item_id == item)
    assert row.suggested_department == "Cashiering (Candidate)" and row.matching_departments == []
    assert item not in {r.item_id for r in gw.worklist(CASHIERING)}
    gw.confirm_suggestion(CASHIERING, item, now=T0)
    assert item in {r.item_id for r in gw.worklist(CASHIERING)}


def test_s4_overlap_is_not_assigned_automatically(data_dir):
    gw = make(data_dir)
    first_export(gw, data_dir)
    rows = {r.item_id: r for r in gw.unassigned_list(CASHIERING, now=T0)}
    row = rows[220000013]  # "Advisory Notification" is on both the Trading and Accounts lists
    assert sorted(row.matching_departments) == ["Accounts", "Trading"]
    assert all(220000013 not in {r.item_id for r in gw.worklist(USERS[d], include_done=True)} for d in DEPTS)
    gw.claim(ACCOUNTS, 220000013, now=T0)
    assert 220000013 in {r.item_id for r in gw.worklist(ACCOUNTS)}
    assert 220000013 not in {r.item_id for r in gw.unassigned_list(ACCOUNTS, now=T0)}


def test_s5_no_match_shows_only_unrestricted_fields_until_claimed(data_dir):
    gw = make(data_dir, OfflineProvider())
    first_export(gw, data_dir)
    item = 220000015  # "Quarterly Statement Hold"
    row = next(r for r in gw.unassigned_list(TRADING, now=T0) if r.item_id == item)
    assert row.suggested_department == ""
    assert not {"contents", "account_number", "firm_name", "rep_code"} & set(vars(row))
    with pytest.raises(AccessDenied):
        gw.open_item(TRADING, item)
    gw.claim(CASHIERING, item, now=T0)
    detail = gw.open_item(CASHIERING, item)
    assert detail.account_number and detail.placement == "Cashiering"
    with pytest.raises(AccessDenied):
        gw.open_item(TRADING, item)


def test_s6_two_items_for_one_adviser_get_two_drafts_and_one_is_acknowledged(data_dir):
    gw = make(data_dir)
    first_export(gw, data_dir)
    a, b = 565123489, 998552111  # same account, same Adviser
    for i in (a, b):
        gw.change_status(TRADING, i, "In Progress", now=T0)
    da, db = gw.get_draft(TRADING, a).draft, gw.get_draft(TRADING, b).draft
    assert da.adviser_email == db.adviser_email and da.draft_id != db.draft_id
    assert str(a) in da.subject and str(b) not in da.subject
    assert str(b) in db.subject and str(a) not in db.subject
    gw.edit_draft(TRADING, a, da.subject, da.body + "\n\nThank you.", now=T0)
    gw.discard_draft(TRADING, b, now=T0)
    gw.record_sent(TRADING, a, now=T0)
    gw.change_status(TRADING, a, "Acknowledged", now=T0)
    assert gw.ws.store.get(a).case_status == "Acknowledged"
    assert gw.ws.store.get(b).case_status == "In Progress" and not gw.ws.store.get(b).alert_sent


def test_s7_repeat_export_flags_without_duplicates_or_status_changes(data_dir):
    gw = make(data_dir)
    first_export(gw, data_dir)
    before = {i.item_id: i.case_status for i in gw.ws.store.all()}
    report, _ = gw.upload_export(TRADING, data_dir / "queue" / "day1_update_export.csv", now=T1)
    assert report.reconciles()
    assert report.flags["Not in Latest Export"] == [220000015]
    assert report.flags["Title Changed"] == [220000008]
    assert report.flags["Status Differs"] == [154858696]
    assert len(report.exceptions) == 1 and "330000002" in str(report.exceptions[0])
    assert gw.ws.store.count() == len(set(before) | set(report.new_ids))
    assert all(gw.ws.store.get(i).case_status == s for i, s in before.items())  # no system status change


def test_s8_denials_are_logged_and_classification_continues_without_ai(data_dir):
    gw = make(data_dir, Down())
    first_export(gw, data_dir)
    with pytest.raises(AccessDenied):
        gw.change_status(OUTSIDER, 189456311, "In Progress", now=T0)
    with pytest.raises(AccessDenied):
        gw.open_item(ACCOUNTS, 189456311)  # a Trading item
    denied = gw.ws.audit.by_action("denied")
    assert len(denied) == 2 and {e.actor for e in denied} == {OUTSIDER.name, ACCOUNTS.name}
    rows = gw.unassigned_list(TRADING, now=T0)  # the AI service is down here
    assert len(rows) == 5 and all(r.suggested_department == "" for r in rows)
    classes = gw.ws.classifications()
    expected = {int(r["Item ID"]): r["Placement"] for r in read_csv("expected/day1_classification.csv")}
    assert {i: classes[i].placement for i in expected} == expected
    gw.change_status(TRADING, 189456311, "In Progress", now=T0)
    draft = gw.get_draft(TRADING, 189456311).draft
    assert draft is not None and draft.ai_wording == ""
