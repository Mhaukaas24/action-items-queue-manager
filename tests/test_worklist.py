from tests.conftest import read_csv

from src.intake import register_export
from src.classifier import classify_all
from src.worklist import build_worklist, notices_for_new_items, review_needed

DEPARTMENTS = ["Trading", "Cashiering", "Accounts", "Transfers"]


def test_default_worklists_match_expected_order(store, classifications):
    expected = read_csv("expected/day1_worklists.csv")
    for dept in DEPARTMENTS:
        want = [int(r["Item ID"]) for r in expected if r["Department"] == dept]
        got = [row.item_id for row in build_worklist(store, classifications, dept)]
        assert got == want, dept


def test_time_sensitive_items_come_first_oldest_first(store, classifications):
    rows = build_worklist(store, classifications, "Trading")
    flags = [r.time_sensitive for r in rows]
    assert flags == sorted(flags, reverse=True)
    key = lambda r: (not r.time_sensitive, r.date_created, r.item_id)
    assert rows == sorted(rows, key=key)


def test_default_view_hides_unassigned_and_done(store, classifications):
    ids = {r.item_id for r in build_worklist(store, classifications, "Trading")}
    assert 147899489 not in ids and 220000014 not in ids


def test_unassigned_toggle_adds_unassigned_items(store, classifications):
    rows = build_worklist(store, classifications, "Trading", include_unassigned=True)
    unassigned = {r.item_id for r in rows if r.placement == "Unassigned"}
    assert unassigned == {147899489, 220000013, 220000014, 220000015, 220000016}
    key = lambda r: (not r.time_sensitive, r.date_created, r.item_id)
    assert rows == sorted(rows, key=key)


def test_done_toggle(store, classifications):
    store.get(189456311).case_status = "Acknowledged"
    default_ids = [r.item_id for r in build_worklist(store, classifications, "Trading")]
    with_done = [r.item_id for r in build_worklist(store, classifications, "Trading", include_done=True)]
    assert 189456311 not in default_ids and 189456311 in with_done
    assert len(with_done) == len(default_ids) + 1


def test_review_needed_for_overlapping_departments(store, classifications):
    for dept in ("Trading", "Accounts"):
        assert {r.item_id for r in review_needed(store, classifications, dept)} == {147899489, 220000013}
        assert all(r.review_needed for r in review_needed(store, classifications, dept))
    assert review_needed(store, classifications, "Cashiering") == []


def test_review_flag_shown_on_unassigned_toggle_rows(store, classifications):
    rows = build_worklist(store, classifications, "Accounts", include_unassigned=True)
    flagged = {r.item_id for r in rows if r.review_needed}
    assert flagged == {147899489, 220000013}


def test_rows_carry_no_restricted_fields(store, classifications):
    row = build_worklist(store, classifications, "Trading")[0]
    for name in ("contents", "account_number", "firm_name", "rep_code"):
        assert not hasattr(row, name)


def test_notice_for_new_time_sensitive_item(data_dir, day1, store, audit, rules):
    report = register_export(data_dir / "queue" / "day1_update_export.csv", store, audit)
    cls = classify_all(store, rules)
    notices = notices_for_new_items(report.new_ids, store, cls)
    assert [(n.item_id, n.department) for n in notices] == [(330000001, "Trading")]
    assert notices[0].title == "***Day Trade activity***"
    assert not hasattr(notices[0], "contents") and not hasattr(notices[0], "account_number")


def test_unassigned_time_sensitive_notice_goes_to_all(store, classifications):
    notices = notices_for_new_items([220000016], store, classifications)
    assert [(n.item_id, n.department) for n in notices] == [(220000016, "All")]
