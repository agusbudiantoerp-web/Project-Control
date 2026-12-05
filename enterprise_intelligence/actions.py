"""COO management action register with append-only audit history.

The action and audit tables live in the isolated Enterprise Intelligence database.
They never write to source records or the legacy Project Control database.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from enterprise_intelligence.store import _session, initialize_database

STATUSES = {"OPEN", "IN_PROGRESS", "BLOCKED", "CLOSED"}
PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
EDITABLE_FIELDS = {
    "title", "description", "priority", "owner", "due_date", "status",
    "closure_evidence",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_actions_table(db_path: str | Path | None = None) -> None:
    initialize_database(db_path)
    with _session(db_path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS coo_management_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL,
                source_record_id INTEGER,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL CHECK(priority IN ('LOW','MEDIUM','HIGH','CRITICAL')),
                owner TEXT NOT NULL,
                due_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('OPEN','IN_PROGRESS','BLOCKED','CLOSED')),
                closure_evidence TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_coo_actions_project_status "
            "ON coo_management_actions(project_id, status, due_date)"
        )
        connection.execute("""
            CREATE TABLE IF NOT EXISTS coo_action_audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action_id INTEGER NOT NULL,
                event_type TEXT NOT NULL CHECK(event_type IN ('CREATED','UPDATED')),
                actor TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                before_json TEXT NOT NULL DEFAULT '{}',
                after_json TEXT NOT NULL
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_coo_action_audit_action_time "
            "ON coo_action_audit_events(action_id, changed_at, id)"
        )


def _validate_date(value: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError as exc:
        raise ValueError("Due date must use YYYY-MM-DD format.") from exc


def _audit_snapshot(row: Any) -> dict[str, Any]:
    fields = (
        "project_id", "source_record_id", "title", "description", "priority",
        "owner", "due_date", "status", "closure_evidence",
    )
    return {field: row[field] for field in fields}


def create_action(
    *, project_id: str, title: str, owner: str, due_date: str,
    priority: str = "MEDIUM", description: str = "",
    source_record_id: int | None = None, actor: str = "Unspecified",
    db_path: str | Path | None = None,
) -> int:
    project_id, title, owner = str(project_id).strip(), str(title).strip(), str(owner).strip()
    if not project_id or not title or not owner:
        raise ValueError("Project, action title, and owner are required.")
    priority = str(priority).upper()
    if priority not in PRIORITIES:
        raise ValueError("Unsupported action priority.")
    due_date = _validate_date(due_date)
    if source_record_id is not None:
        source_record_id = int(source_record_id)
        if source_record_id <= 0:
            raise ValueError("Source record ID must be positive.")
    actor = str(actor).strip() or "Unspecified"
    _ensure_actions_table(db_path)
    now = _now()
    with _session(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO coo_management_actions
            (project_id, source_record_id, title, description, priority, owner,
             due_date, status, closure_evidence, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN', '', ?, ?)""",
            (project_id, source_record_id, title, str(description).strip(),
             priority, owner, due_date, now, now),
        )
        action_id = int(cursor.lastrowid)
        row = connection.execute(
            "SELECT * FROM coo_management_actions WHERE id = ?", (action_id,)
        ).fetchone()
        connection.execute(
            """INSERT INTO coo_action_audit_events
            (action_id, event_type, actor, changed_at, before_json, after_json)
            VALUES (?, 'CREATED', ?, ?, '{}', ?)""",
            (action_id, actor, now, json.dumps(_audit_snapshot(row), sort_keys=True)),
        )
        return action_id


def update_action(
    action_id: int, *, db_path: str | Path | None = None,
    actor: str = "Unspecified", **changes: Any
) -> None:
    unknown = set(changes) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Unsupported fields: {', '.join(sorted(unknown))}")
    if not changes:
        raise ValueError("At least one action field must be supplied.")
    values = dict(changes)
    if "title" in values and not str(values["title"]).strip():
        raise ValueError("Action title cannot be blank.")
    if "owner" in values and not str(values["owner"]).strip():
        raise ValueError("Action owner cannot be blank.")
    if "priority" in values:
        values["priority"] = str(values["priority"]).upper()
        if values["priority"] not in PRIORITIES:
            raise ValueError("Unsupported action priority.")
    if "status" in values:
        values["status"] = str(values["status"]).upper()
        if values["status"] not in STATUSES:
            raise ValueError("Unsupported action status.")
    if "due_date" in values:
        values["due_date"] = _validate_date(values["due_date"])
    for key in ("title", "owner", "description", "closure_evidence"):
        if key in values:
            values[key] = str(values[key]).strip()
    actor = str(actor).strip() or "Unspecified"

    _ensure_actions_table(db_path)
    now = _now()
    with _session(db_path) as connection:
        existing = connection.execute(
            "SELECT * FROM coo_management_actions WHERE id = ?", (int(action_id),)
        ).fetchone()
        if existing is None:
            raise ValueError("Management action not found.")
        before = _audit_snapshot(existing)
        after_candidate = {**before, **values}
        if after_candidate["status"] == "CLOSED" and not str(
            after_candidate["closure_evidence"]
        ).strip():
            raise ValueError("Closure evidence is required before closing an action.")
        assignments = ", ".join(f"{key} = ?" for key in values)
        params = list(values.values()) + [now, int(action_id)]
        connection.execute(
            f"UPDATE coo_management_actions SET {assignments}, updated_at = ? WHERE id = ?",
            params,
        )
        updated = connection.execute(
            "SELECT * FROM coo_management_actions WHERE id = ?", (int(action_id),)
        ).fetchone()
        after = _audit_snapshot(updated)
        connection.execute(
            """INSERT INTO coo_action_audit_events
            (action_id, event_type, actor, changed_at, before_json, after_json)
            VALUES (?, 'UPDATED', ?, ?, ?, ?)""",
            (
                int(action_id), actor, now,
                json.dumps(before, sort_keys=True),
                json.dumps(after, sort_keys=True),
            ),
        )


def list_actions(
    *, project_id: str | None = None, status: str | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    _ensure_actions_table(db_path)
    clauses, params = [], []
    if project_id and project_id != "ALL":
        clauses.append("project_id = ?")
        params.append(str(project_id))
    if status and status != "ALL":
        normalized = str(status).upper()
        if normalized not in STATUSES:
            raise ValueError("Unsupported action status.")
        clauses.append("status = ?")
        params.append(normalized)
    sql = "SELECT * FROM coo_management_actions"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY CASE priority WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, due_date, id"
    with _session(db_path) as connection:
        return [dict(row) for row in connection.execute(sql, params).fetchall()]


def list_action_history(
    action_id: int, *, db_path: str | Path | None = None
) -> list[dict[str, Any]]:
    _ensure_actions_table(db_path)
    with _session(db_path) as connection:
        rows = connection.execute(
            """SELECT id, action_id, event_type, actor, changed_at,
                      before_json, after_json
               FROM coo_action_audit_events
               WHERE action_id = ?
               ORDER BY changed_at, id""",
            (int(action_id),),
        ).fetchall()
    return [
        {
            **dict(row),
            "before": json.loads(row["before_json"]),
            "after": json.loads(row["after_json"]),
        }
        for row in rows
    ]


def summarize_actions(actions: list[dict[str, Any]], *, as_of: date | None = None) -> dict[str, int]:
    cutoff = as_of or date.today()
    result = {"total": len(actions), "open": 0, "in_progress": 0, "blocked": 0,
              "closed": 0, "overdue": 0, "critical": 0}
    for action in actions:
        status = str(action.get("status", "OPEN")).upper()
        result[{"OPEN": "open", "IN_PROGRESS": "in_progress",
                "BLOCKED": "blocked", "CLOSED": "closed"}.get(status, "open")] += 1
        if str(action.get("priority", "")).upper() == "CRITICAL":
            result["critical"] += 1
        if status != "CLOSED":
            try:
                if date.fromisoformat(str(action.get("due_date", ""))) < cutoff:
                    result["overdue"] += 1
            except ValueError:
                continue
    return result
