import pytest

from src.rules import RuleLibrary, normalize_title


@pytest.mark.parametrize("raw, normalized, marker", [
    ("Day Trade activity", "day trade activity", 0),
    ("***Trade Activity Violation***", "trade activity violation", 6),
    ("*Account restriction", "account restriction", 1),
    ("**ACH rejected", "ach rejected", 2),
    ("  Misc   Debit  ", "misc debit", 0),
    ("check notification", "check notification", 0),
    ("CHECK Notification", "check notification", 0),
])
def test_normalize_title(raw, normalized, marker):
    assert normalize_title(raw) == (normalized, marker)


def test_library_loads_four_departments_in_file_order(rules):
    assert rules.departments == ["Trading", "Cashiering", "Accounts", "Transfers"]
    assert rules.version == "v1"
    assert len(rules.entries) == 31


def test_lookup_is_case_and_space_insensitive(rules):
    hits = rules.lookup("check notification")
    assert [(e.department, e.priority) for e in hits] == [("Cashiering", "High")]
    assert [e.entry_id for e in rules.lookup("CHECK   Notification")] == [hits[0].entry_id]


def test_lookup_title_in_two_departments(rules):
    assert {e.department for e in rules.lookup("advisory notification")} == {"Trading", "Accounts"}


def test_lookup_unknown_title(rules):
    assert rules.lookup("quarterly statement hold") == []


def test_add_title_creates_new_version_and_keeps_old(rules):
    new = rules.with_added_title("Cashiering", "Quarterly Statement Hold",
                                 time_sensitive=True, author="Associate A")
    assert new.version == "v2"
    hits = new.lookup("quarterly statement hold")
    assert [(e.department, e.priority, e.version) for e in hits] == [("Cashiering", "High", "v2")]
    assert rules.version == "v1" and rules.lookup("quarterly statement hold") == []
    assert new.history[-1]["author"] == "Associate A"
    assert new.history[-1]["action"] == "add"


def test_add_title_without_time_sensitive_has_blank_priority(rules):
    new = rules.with_added_title("Transfers", "Gift of securities", False, "Associate B")
    assert new.lookup("gift of securities")[0].priority == ""


def test_add_duplicate_title_in_same_department_is_rejected(rules):
    with pytest.raises(ValueError):
        rules.with_added_title("Trading", "day trade activity", False, "Associate A")


def test_add_to_unknown_department_is_rejected(rules):
    with pytest.raises(ValueError):
        rules.with_added_title("Legal", "Some Title", False, "Associate A")


def test_remove_title(rules):
    new = rules.with_removed_title("Cashiering", "Misc Debit", "Associate A")
    assert new.version == "v2"
    assert new.lookup("misc debit") == []
    assert rules.lookup("misc debit") != []
    assert new.history[-1]["action"] == "remove"


def test_remove_missing_title_is_rejected(rules):
    with pytest.raises(KeyError):
        rules.with_removed_title("Cashiering", "Not A Title", "Associate A")


def test_csv_round_trip_keeps_version(rules, tmp_path):
    new = rules.with_added_title("Accounts", "Name change", True, "Associate A")
    path = tmp_path / "lists.csv"
    new.to_csv(path)
    loaded = RuleLibrary.from_csv(path)
    assert loaded.version == "v2"
    assert loaded.departments == new.departments
    assert [(e.department, e.title, e.priority) for e in loaded.entries] == \
           [(e.department, e.title, e.priority) for e in new.entries]
