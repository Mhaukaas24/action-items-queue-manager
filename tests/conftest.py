"""Shared fixtures. Engine modules are imported inside fixtures so that each
test file can run as soon as the modules it needs exist."""
import csv
import pathlib

import pytest

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


def read_csv(relative):
    with open(DATA / relative, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def data_dir():
    return DATA


@pytest.fixture
def rules():
    from src.rules import RuleLibrary
    return RuleLibrary.from_csv(DATA / "rules" / "title_lists_v1.csv")


@pytest.fixture
def audit():
    from src.audit import AuditLog
    return AuditLog()


@pytest.fixture
def store():
    from src.store import CaseStore
    return CaseStore()


@pytest.fixture
def day1(store, audit):
    from src.intake import register_export
    return register_export(DATA / "queue" / "day1_export.csv", store, audit)


@pytest.fixture
def classifications(day1, store, rules):
    from src.classifier import classify_all
    return classify_all(store, rules)
