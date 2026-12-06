import datetime as dt
import time

import pytest

from src.intake import register_export

NOW = dt.datetime(2026, 12, 2, 9, 30)


def test_day1_registers_every_row(data_dir, store, audit):
    report = register_export(data_dir / "queue" / "day1_export.csv", store, audit, now=NOW)
    assert report.accepted and report.source_rows == 30
    assert len(report.new_ids) == 30 and not report.exceptions
    assert report.reconciles()
    assert store.count() == 30
    assert store.last_export_at == NOW and report.registered_at == NOW


def test_item_fields_and_source_trail(day1, store):
    item = store.get(154858696)
    assert item.title == "Day Trade activity"
    assert item.account_number == "31251545"
    assert item.rep_code == "STAR" and item.firm_name == "Star Wealth"
    assert item.contents.startswith("The account")
    assert item.date_created == dt.datetime(2026, 12, 2)
    assert item.case_status == "New"
    assert item.source_file == "day1_export.csv"
    assert item.source_row == 3  # file line number; the header is line 1


def test_title_is_stored_as_exported(day1, store):
    assert store.get(220000007).title == "  Misc   Debit  "


def test_missing_column_rejects_whole_file(data_dir, store, audit):
    report = register_export(data_dir / "queue" / "invalid_missing_column.csv", store, audit)
    assert not report.accepted
    assert "Account number" in report.error
    assert store.count() == 0


def test_blank_value_row_goes_to_exceptions(data_dir, store, audit):
    report = register_export(data_dir / "queue" / "invalid_blank_value.csv", store, audit)
    assert report.accepted and report.source_rows == 5
    assert len(report.new_ids) == 4
    assert len(report.exceptions) == 1
    assert report.exceptions[0].row == 4
    assert "Account number" in report.exceptions[0].reason
    assert report.reconciles()
    assert len(store.exceptions) == 1


def test_update_export_reconciles_without_duplicates(data_dir, day1, store, audit):
    report = register_export(data_dir / "queue" / "day1_update_export.csv", store, audit)
    assert report.accepted and report.source_rows == 32
    assert set(report.new_ids) == {330000001, 330000002}
    assert len(report.exceptions) == 1 and "repeated" in report.exceptions[0].reason.lower()
    assert report.reconciles()
    assert set(report.flags["Title Changed"]) == {220000008}
    assert set(report.flags["Status Differs"]) == {154858696}
    assert set(report.flags["Not in Latest Export"]) == {220000015}
    assert store.count() == 32  # union of both exports
    assert store.get(330000002).title == "Free gifting"  # first row kept


def test_flags_do_not_change_case_data(data_dir, day1, store, audit):
    register_export(data_dir / "queue" / "day1_update_export.csv", store, audit)
    assert store.get(154858696).case_status == "New"
    assert store.get(220000008).title == "IRA limit reached"
    gone = store.get(220000015)
    assert gone.in_latest_export is False
    assert "Not in Latest Export" in gone.flags
    assert "Title Changed" in store.get(220000008).flags
    assert "Status Differs" in store.get(154858696).flags


def test_same_file_twice_adds_nothing(data_dir, day1, store, audit):
    report = register_export(data_dir / "queue" / "day1_export.csv", store, audit)
    assert report.new_ids == [] and len(report.unchanged_ids) == 30
    assert store.count() == 30 and report.reconciles()


def test_missing_item_returns_and_flag_clears(data_dir, day1, store, audit):
    register_export(data_dir / "queue" / "day1_update_export.csv", store, audit)
    register_export(data_dir / "queue" / "day1_export.csv", store, audit)
    back = store.get(220000015)
    assert back.in_latest_export is True
    assert "Not in Latest Export" not in back.flags


def test_audit_records_one_event_per_new_item(day1, audit):
    events = audit.by_action("register")
    assert len(events) == 30
    assert all(e.actor.startswith("C1") for e in events)
    assert len({e.item_id for e in events}) == 30


def test_rejected_file_is_logged(data_dir, store, audit):
    register_export(data_dir / "queue" / "invalid_missing_column.csv", store, audit)
    assert len(audit.by_action("file_rejected")) == 1


def test_accepts_file_like_object(data_dir, store, audit):
    with open(data_dir / "queue" / "day1_export.csv", "rb") as f:
        report = register_export(f, store, audit, source_name="upload.csv")
    assert report.accepted and store.get(154858696).source_file == "upload.csv"


def test_two_thousand_rows_within_two_minutes(data_dir, store, audit, rules):
    path = data_dir / "generated" / "large_export_2000.csv"
    if not path.exists():
        pytest.skip("run scripts/generate_synthetic_data.py --large 2000 first")
    from src.classifier import classify_all
    start = time.perf_counter()
    report = register_export(path, store, audit)
    classify_all(store, rules)
    assert report.reconciles() and store.count() == 2000
    assert time.perf_counter() - start < 120


def test_export_without_contents_column_is_accepted(data_dir, store, audit):
    report = register_export(data_dir / "queue" / "original_export_no_contents.csv", store, audit)
    assert report.accepted and report.source_rows == 11 and len(report.new_ids) == 11
    assert not report.exceptions and report.reconciles()
    assert store.get(154858696).contents == ""
    assert store.get(154858696).title == "Day Trade activity"


def test_blank_contents_value_is_not_an_exception(data_dir, store, audit, tmp_path):
    rows = (data_dir / "queue" / "day1_export.csv").read_text(encoding="utf-8").splitlines()
    path = tmp_path / "blank_contents.csv"
    path.write_text("\n".join(rows[:3]).rsplit(",", 1)[0] + ",\n", encoding="utf-8")
    report = register_export(path, store, audit)
    assert report.accepted and not report.exceptions
