from tests.conftest import read_csv

from src.classifier import change_report, classify_all


def test_matches_expected_results_for_every_item(classifications):
    expected = read_csv("expected/day1_classification.csv")
    assert len(classifications) == len(expected) == 30
    for row in expected:
        c = classifications[int(row["Item ID"])]
        assert c.placement == row["Placement"], row["Item ID"]
        assert c.state == row["Classification State"], row["Item ID"]
        assert c.time_sensitive == (row["Time Sensitive"] == "Yes"), row["Item ID"]
        if c.state == "Needs Assignment":
            assert ";".join(c.matching_departments) == row["Matching Departments"], row["Item ID"]
        else:
            assert c.matching_departments == [c.placement], row["Item ID"]


def test_every_result_records_its_source(classifications):
    for c in classifications.values():
        assert c.list_version == "v1"
        if c.state == "Rule-Matched":
            assert c.matched_entry_ids
        if c.time_sensitive:
            assert c.ts_causes


def test_asterisk_cause_is_recorded(classifications):
    c = classifications[998552111]  # ***Trade Activity Violation***
    assert c.marker == 6
    assert "asterisks" in c.ts_causes
    assert any(cause.startswith("TRD-") for cause in c.ts_causes)  # list rule too


def test_rule_only_cause(classifications):
    c = classifications[154858696]  # Day Trade activity, High
    assert c.marker == 0 and c.ts_causes and "asterisks" not in c.ts_causes


def test_unassigned_item_is_time_sensitive_only_by_asterisks(classifications):
    c = classifications[220000016]  # ***Margin Call Escalation***
    assert c.placement == "Unassigned" and c.time_sensitive
    assert c.ts_causes == ["asterisks"]


def test_overlap_names_both_departments_and_picks_none(classifications):
    for item_id in (147899489, 220000013):
        c = classifications[item_id]
        assert c.placement == "Unassigned" and c.state == "Needs Assignment"
        assert c.matching_departments == ["Trading", "Accounts"]


def test_combined_title_is_split_on_slash(classifications):
    c = classifications[147899489]
    assert len(c.matched_entry_ids) >= 2


def test_change_report_lists_items_that_move(store, rules, classifications):
    new_rules = rules.with_added_title("Cashiering", "Quarterly Statement Hold", True, "Associate A")
    new_cls = classify_all(store, new_rules)
    changes = change_report(store, classifications, new_cls)
    assert [c.item_id for c in changes] == [220000015]
    assert changes[0].old.placement == "Unassigned"
    assert changes[0].new.placement == "Cashiering"
    assert changes[0].new.list_version == "v2"
    # reporting changes does not apply them
    assert classifications[220000015].placement == "Unassigned"


def test_change_report_skips_acknowledged_items(store, rules, classifications):
    store.get(220000015).case_status = "Acknowledged"
    new_rules = rules.with_added_title("Cashiering", "Quarterly Statement Hold", True, "Associate A")
    assert change_report(store, classifications, classify_all(store, new_rules)) == []


def test_export_without_contents_classifies_like_the_full_export(data_dir, store, audit, rules):
    from src.intake import register_export
    register_export(data_dir / "queue" / "original_export_no_contents.csv", store, audit)
    result = classify_all(store, rules)
    expected = {int(r["Item ID"]): r for r in read_csv("expected/day1_classification.csv")}
    assert len(result) == 11
    for item_id, c in result.items():
        assert c.placement == expected[item_id]["Placement"]
        assert c.time_sensitive == (expected[item_id]["Time Sensitive"] == "Yes")
