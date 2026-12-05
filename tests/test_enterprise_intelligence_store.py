from __future__ import annotations

import sqlite3

import pytest

from enterprise_intelligence.store import count_records, list_records, save_record


def test_records_are_persisted_and_filtered(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    first = save_record(
        domain="operations", project_id="MINE-01", record_date="2026-12-05",
        category="Production", item="Pit A", metric_1=950, metric_2=1000,
        unit="BCM", db_path=db,
    )
    save_record(
        domain="hse", project_id="MINE-01", record_date="2026-12-05",
        category="Inspection", item="Plant inspection", metric_1=2,
        metric_2=0, metric_3=8, metric_4=10, db_path=db,
    )
    assert first == 1
    assert count_records(db) == 2
    assert len(list_records(domain="operations", db_path=db)) == 1
    assert list_records(domain="operations", db_path=db)[0]["metric_1"] == 950


def test_invalid_domain_and_dates_are_rejected(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    with pytest.raises(ValueError):
        save_record(domain="unknown", project_id="P1", record_date="2026-12-05",
                    category="x", item="y", db_path=db)
    with pytest.raises(ValueError):
        save_record(domain="operations", project_id="P1", record_date="05/12/2026",
                    category="x", item="y", db_path=db)


def test_existing_project_database_is_not_modified(tmp_path):
    legacy = tmp_path / "project_control.sqlite3"
    with sqlite3.connect(legacy) as connection:
        connection.execute("CREATE TABLE legacy_marker (value TEXT)")
        connection.execute("INSERT INTO legacy_marker VALUES ('preserve-me')")
    isolated = tmp_path / "enterprise.sqlite3"
    save_record(domain="corporate", project_id="CORP", record_date="2026-12-05",
                category="Strategic KPI", item="Margin", metric_1=10, metric_2=8,
                db_path=isolated)
    with sqlite3.connect(legacy) as connection:
        assert connection.execute("SELECT value FROM legacy_marker").fetchone()[0] == "preserve-me"
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    assert tables == [("legacy_marker",)]
