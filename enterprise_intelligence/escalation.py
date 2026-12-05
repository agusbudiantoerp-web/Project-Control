"""Deterministic COO decision and escalation register.

This module translates recorded exceptions and management actions into a
prioritized review queue. It is advisory: it does not execute decisions,
change source records, or update action statuses.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

LEVEL_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def _parsed_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value or ""))
    except ValueError:
        return None


def _exception_level(row: dict[str, Any], as_of: date) -> tuple[str, str, str]:
    reason = str(row.get("risk_reason") or "").upper()
    status = str(row.get("status") or "").upper()
    if reason in {"CRITICAL HSE FINDINGS", "ENVIRONMENTAL NON-COMPLIANCE"}:
        return (
            "CRITICAL",
            reason,
            "Review immediate containment, legal/HSE exposure and accountable executive ownership.",
        )
    if status in {"OVERDUE", "AT_RISK"} or reason in {"PAST DUE", "OVERDUE", "AT RISK"}:
        return (
            "HIGH",
            reason or status,
            "Require a recovery plan, accountable owner and dated management review.",
        )
    due = _parsed_date(row.get("due_date"))
    if due and due < as_of:
        return (
            "HIGH",
            "PAST DUE",
            "Require an overdue recovery plan and confirm whether project commitments are affected.",
        )
    if reason == "BELOW REORDER POINT":
        return (
            "MEDIUM",
            reason,
            "Validate stock coverage, replenishment lead time and production exposure.",
        )
    return (
        "MEDIUM",
        reason or "MANAGEMENT EXCEPTION",
        "Assign an owner, confirm impact and set a review date.",
    )


def build_escalation_register(
    exceptions: Iterable[dict[str, Any]],
    actions: Iterable[dict[str, Any]],
    *,
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    """Build an ordered, read-only escalation queue from exceptions and actions."""
    cutoff = as_of or date.today()
    action_rows = [dict(row) for row in actions]
    exception_rows = [dict(row) for row in exceptions]
    result: list[dict[str, Any]] = []
    attached_action_ids: set[int] = set()

    for exception in exception_rows:
        level, trigger, decision = _exception_level(exception, cutoff)
        project = str(exception.get("project_id") or "")
        source_id = exception.get("id")
        linked = [
            action for action in action_rows
            if action.get("project_id") == project
            and source_id is not None
            and str(action.get("source_record_id")) == str(source_id)
            and str(action.get("status", "OPEN")).upper() != "CLOSED"
        ]
        linked.sort(key=lambda row: (
            LEVEL_ORDER.get(str(row.get("priority", "LOW")).upper(), 4),
            str(row.get("due_date") or ""),
            int(row.get("id") or 0),
        ))
        primary = linked[0] if linked else None
        if primary:
            attached_action_ids.add(int(primary["id"]))
        result.append({
            "item_type": "SOURCE_EXCEPTION",
            "project_id": project,
            "source_record_id": source_id,
            "action_id": primary.get("id") if primary else None,
            "title": str(exception.get("item") or exception.get("category") or "Management exception"),
            "category": str(exception.get("category") or ""),
            "escalation_level": level,
            "trigger": trigger,
            "owner": (primary or {}).get("owner") or exception.get("owner") or "UNASSIGNED",
            "due_date": (primary or {}).get("due_date") or exception.get("due_date") or "",
            "action_status": (primary or {}).get("status") or "NO ACTION LINKED",
            "recommended_decision": decision if not primary else (
                f"{decision} Review linked action #{primary['id']} and its delivery confidence."
            ),
        })

    for action in action_rows:
        action_id = int(action.get("id") or 0)
        status = str(action.get("status") or "OPEN").upper()
        if status == "CLOSED" or action_id in attached_action_ids:
            continue
        due = _parsed_date(action.get("due_date"))
        overdue = bool(due and due < cutoff)
        priority = str(action.get("priority") or "MEDIUM").upper()
        if priority == "CRITICAL":
            level = "CRITICAL"
            trigger = "CRITICAL PRIORITY ACTION"
            decision = "Review executive sponsorship, barriers and adequacy of the recovery plan."
        elif status == "BLOCKED":
            level = "HIGH"
            trigger = "ACTION BLOCKED"
            decision = "Resolve the blocking dependency and confirm an accountable decision owner."
        elif overdue:
            level = "HIGH"
            trigger = "ACTION OVERDUE"
            decision = "Require a revised completion commitment and explain the missed due date."
        elif due and (due - cutoff).days <= 3:
            level = "MEDIUM"
            trigger = "ACTION DUE WITHIN 3 DAYS"
            decision = "Confirm readiness, remaining work and owner commitment before the due date."
        else:
            continue
        result.append({
            "item_type": "MANAGEMENT_ACTION",
            "project_id": str(action.get("project_id") or ""),
            "source_record_id": action.get("source_record_id"),
            "action_id": action_id,
            "title": str(action.get("title") or "Management action"),
            "category": "Management Action",
            "escalation_level": level,
            "trigger": trigger,
            "owner": str(action.get("owner") or "UNASSIGNED"),
            "due_date": str(action.get("due_date") or ""),
            "action_status": status,
            "recommended_decision": decision,
        })

    result.sort(key=lambda row: (
        LEVEL_ORDER.get(row["escalation_level"], 4),
        row["due_date"] or "9999-12-31",
        row["project_id"],
        str(row["title"]).casefold(),
    ))
    return result


def summarize_escalations(rows: Iterable[dict[str, Any]]) -> dict[str, int]:
    items = list(rows)
    return {
        "total": len(items),
        "critical": sum(row.get("escalation_level") == "CRITICAL" for row in items),
        "high": sum(row.get("escalation_level") == "HIGH" for row in items),
        "medium": sum(row.get("escalation_level") == "MEDIUM" for row in items),
        "low": sum(row.get("escalation_level") == "LOW" for row in items),
        "unassigned": sum(str(row.get("owner") or "").upper() == "UNASSIGNED" for row in items),
        "without_action": sum(row.get("item_type") == "SOURCE_EXCEPTION" and not row.get("action_id") for row in items),
    }
