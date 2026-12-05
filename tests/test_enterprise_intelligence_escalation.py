from datetime import date

from enterprise_intelligence.escalation import (
    build_escalation_register, summarize_escalations,
)


def test_critical_hse_exception_is_first_and_links_active_action():
    exceptions = [{
        "id": 12, "project_id": "P1", "item": "Critical guarding issue",
        "category": "Inspection", "risk_reason": "CRITICAL HSE FINDINGS",
        "owner": "HSE", "due_date": "2026-12-01",
    }]
    actions = [{
        "id": 8, "project_id": "P1", "source_record_id": 12,
        "title": "Install machine guard", "owner": "Maintenance",
        "due_date": "2026-12-08", "status": "IN_PROGRESS", "priority": "HIGH",
    }]
    rows = build_escalation_register(exceptions, actions, as_of=date(2026, 12, 5))
    assert len(rows) == 1
    assert rows[0]["escalation_level"] == "CRITICAL"
    assert rows[0]["action_id"] == 8
    assert rows[0]["owner"] == "Maintenance"


def test_overdue_and_inventory_exceptions_have_different_levels():
    exceptions = [
        {"id": 1, "project_id": "P1", "risk_reason": "PAST DUE", "item": "Delayed work"},
        {"id": 2, "project_id": "P1", "risk_reason": "BELOW REORDER POINT", "item": "Diesel"},
    ]
    rows = build_escalation_register(exceptions, [], as_of=date(2026, 12, 5))
    assert [row["escalation_level"] for row in rows] == ["HIGH", "MEDIUM"]


def test_action_blocked_overdue_and_critical_are_escalated():
    actions = [
        {"id": 1, "project_id": "P1", "title": "Blocked", "owner": "A",
         "status": "BLOCKED", "priority": "MEDIUM", "due_date": "2026-12-20"},
        {"id": 2, "project_id": "P1", "title": "Late", "owner": "B",
         "status": "IN_PROGRESS", "priority": "HIGH", "due_date": "2026-12-01"},
        {"id": 3, "project_id": "P1", "title": "Critical", "owner": "C",
         "status": "OPEN", "priority": "CRITICAL", "due_date": "2026-12-20"},
        {"id": 4, "project_id": "P1", "title": "Normal", "owner": "D",
         "status": "OPEN", "priority": "LOW", "due_date": "2026-12-30"},
    ]
    rows = build_escalation_register([], actions, as_of=date(2026, 12, 5))
    assert {row["action_id"]: row["escalation_level"] for row in rows} == {
        1: "HIGH", 2: "HIGH", 3: "CRITICAL"
    }


def test_closed_linked_action_does_not_count_as_active_link():
    exceptions = [{"id": 5, "project_id": "P2", "item": "Shortage",
                   "risk_reason": "BELOW REORDER POINT"}]
    actions = [{"id": 9, "project_id": "P2", "source_record_id": 5,
                "status": "CLOSED", "priority": "MEDIUM", "owner": "Store",
                "due_date": "2026-12-01"}]
    rows = build_escalation_register(exceptions, actions, as_of=date(2026, 12, 5))
    assert len(rows) == 1
    assert rows[0]["action_id"] is None
    assert rows[0]["owner"] == "UNASSIGNED"


def test_escalation_summary_counts_unassigned_and_missing_actions():
    rows = build_escalation_register(
        [{"id": 2, "project_id": "P1", "risk_reason": "ENVIRONMENTAL NON-COMPLIANCE"}],
        [],
        as_of=date(2026, 12, 5),
    )
    assert summarize_escalations(rows) == {
        "total": 1, "critical": 1, "high": 0, "medium": 0,
        "low": 0, "unassigned": 1, "without_action": 1,
    }


def test_builder_does_not_mutate_input_records_or_actions():
    exception = {"id": 1, "project_id": "P1", "risk_reason": "PAST DUE", "item": "Road"}
    action = {"id": 2, "project_id": "P1", "source_record_id": 1, "status": "OPEN",
              "priority": "HIGH", "owner": "Ops", "due_date": "2026-12-01"}
    before_exception, before_action = dict(exception), dict(action)
    build_escalation_register([exception], [action], as_of=date(2026, 12, 5))
    assert exception == before_exception
    assert action == before_action
