from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import sqlite3

import pytest

from schemas import Route
from services.decision_engine import decide
from services.storage import Journal, ScanConflict, ScanNotFound


@pytest.fixture
def journal(tmp_path):
    store = Journal(tmp_path / "journal.sqlite3")
    store.initialize()
    return store


def save(journal, analysis_factory, owner="alice"):
    analysis = analysis_factory()
    return journal.save_scan(owner, analysis, decide(analysis), "test", 23)


def test_action_persists_across_reopening_database(journal, analysis_factory):
    scan_id = save(journal, analysis_factory)
    assert journal.impact("alice")["metrics"]["pending"] == 1
    assert journal.impact("alice")["metrics"]["completed"] == 0
    journal.complete("alice", scan_id, Route.REUSE, Decimal("15.25"), Decimal("0.375"))

    reopened = Journal(journal.path)
    reopened.initialize()
    impact = reopened.impact("alice")
    assert impact["metrics"] == {
        "scanned": 1, "completed": 1, "pending": 0, "hazards": 0,
        "value_inr": 15.25, "weight_kg": .375,
    }
    assert impact["routes"] == [{"route": "reuse", "count": 1}]
    assert impact["history"][0]["completed_route"] == "reuse"


def test_concurrent_duplicate_action_is_rejected(journal, analysis_factory):
    scan_id = save(journal, analysis_factory)

    def complete():
        try:
            journal.complete("alice", scan_id)
        except ScanConflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: complete(), range(2)))
    assert sorted(results) == [False, True]
    assert journal.impact("alice")["metrics"]["completed"] == 1


def test_reset_removes_actions_and_preserves_other_owner(journal, analysis_factory):
    first = save(journal, analysis_factory)
    other = save(journal, analysis_factory, owner="bob")
    journal.complete("alice", first)
    journal.complete("bob", other)

    journal.reset("alice")
    assert not journal.impact("alice")["history"]
    assert journal.impact("bob")["metrics"]["completed"] == 1
    with journal.transaction() as connection:
        assert connection.execute("SELECT COUNT(*) FROM actions").fetchone()[0] == 1
    with pytest.raises(ScanNotFound):
        journal.get_scan("alice", first)


def test_foreign_key_rejects_action_with_wrong_owner(journal, analysis_factory):
    scan_id = save(journal, analysis_factory)
    with pytest.raises(sqlite3.IntegrityError), journal.transaction(write=True) as connection:
        connection.execute(
            "INSERT INTO actions (scan_id, owner, route, completed_at) VALUES (?, ?, ?, ?)",
            (scan_id, "bob", "recycle", "2026-12-08T04:45:00+00:00"),
        )
