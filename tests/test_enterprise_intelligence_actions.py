from datetime import date

import pytest

from enterprise_intelligence.actions import (
    create_action, list_actions, summarize_actions, update_action,
)


def test_create_list_and_filter_actions(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    first = create_action(project_id="MINE-01", title="Resolve critical pump issue",
                          owner="Site Manager", due_date="2026-12-01",
                          priority="CRITICAL", source_record_id=42, db_path=db)
    create_action(project_id="MINE-02", title="Update vendor schedule",
                  owner="Procurement", due_date="2026-12-20", db_path=db)
    rows = list_actions(project_id="MINE-01", db_path=db)
    assert len(rows) == 1
    assert rows[0]["id"] == first
    assert rows[0]["source_record_id"] == 42
    assert rows[0]["status"] == "OPEN"


def test_action_update_requires_evidence_to_close(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    action_id = create_action(project_id="P1", title="Close HSE finding",
                              owner="HSE Lead", due_date="2026-12-06", db_path=db)
    with pytest.raises(ValueError, match="Closure evidence"):
        update_action(action_id, status="CLOSED", db_path=db)
    update_action(action_id, status="CLOSED",
                  closure_evidence="Inspection report HSE-2026-09", db_path=db)
    row = list_actions(db_path=db)[0]
    assert row["status"] == "CLOSED"
    assert row["closure_evidence"]


def test_reject_invalid_values(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    with pytest.raises(ValueError):
        create_action(project_id="P1", title="x", owner="y",
                      due_date="not-a-date", db_path=db)
    action_id = create_action(project_id="P1", title="x", owner="y",
                              due_date="2026-12-31", db_path=db)
    with pytest.raises(ValueError):
        update_action(action_id, status="MAGIC", db_path=db)
    with pytest.raises(ValueError):
        update_action(action_id, project_id="P2", db_path=db)


def test_summary_counts_overdue_and_priority(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    create_action(project_id="P1", title="Urgent", owner="A",
                  due_date="2026-12-01", priority="CRITICAL", db_path=db)
    create_action(project_id="P1", title="Later", owner="B",
                  due_date="2026-12-31", db_path=db)
    summary = summarize_actions(list_actions(db_path=db), as_of=date(2026, 12, 5))
    assert summary == {"total": 2, "open": 2, "in_progress": 0,
                       "blocked": 0, "closed": 0, "overdue": 1, "critical": 1}


def test_actions_use_separate_table_without_mutating_source_records(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    from enterprise_intelligence.store import save_record, list_records
    save_record(domain="hse", project_id="P1", record_date="2026-12-01",
                category="Inspection", item="Unsafe access", metric_2=1, db_path=db)
    before = list_records(db_path=db)
    create_action(project_id="P1", title="Install access platform", owner="Ops",
                  due_date="2026-12-10", source_record_id=before[0]["id"], db_path=db)
    after = list_records(db_path=db)
    assert after == before
