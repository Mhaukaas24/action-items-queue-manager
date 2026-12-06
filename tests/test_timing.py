"""NFR-7: a 2,000-row export is registered, classified, flagged, and ordered within 2 minutes."""
import datetime as dt
import time

import pytest

from src.access import ASSOCIATE, Gateway, User
from src.rules import RuleLibrary
from src.workspace import Workspace



def test_two_thousand_rows_within_two_minutes(data_dir):
    path = data_dir / "generated" / "large_export_2000.csv"
    if not path.exists():
        pytest.skip("run: python scripts/generate_synthetic_data.py --large 2000")
    ws = Workspace(RuleLibrary.from_csv(data_dir / "rules" / "title_lists_v1.csv"))
    gw = Gateway(ws)
    started = time.perf_counter()
    report, notices = gw.upload_export(User("Trading Associate", ASSOCIATE, "Trading"), path,
                                       now=dt.datetime(2026, 12, 3, 9, 0))
    for dept in ("Trading", "Cashiering", "Accounts", "Transfers"):
        gw.worklist(User(f"{dept} Associate", ASSOCIATE, dept), include_done=True)
    elapsed = time.perf_counter() - started
    assert report.accepted and report.source_rows == 2000 and report.reconciles()
    assert elapsed < 120, f"took {elapsed:.1f} seconds"
