"""Isolated append-only data store for Enterprise Operations Intelligence.

This database is deliberately separate from the legacy Project Control workspace.
It does not migrate, alter, or write to the existing project_control.sqlite3 file.
"""
from __future__ import annotations

import math
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DOMAINS = {"operations", "procurement", "hse", "commercial", "corporate"}
FIELDS = ("metric_1", "metric_2", "metric_3", "metric_4")


def get_database_path() -> Path:
    configured = os.getenv("ENTERPRISE_INTELLIGENCE_DB", "").strip()
    if configured:
        return Path(configured).expanduser()
    return Path(".project_control") / "enterprise_intelligence.sqlite3"


def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path is not None else get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 20000")
    return connection


@contextmanager
def _session(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    connection = _connect(db_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(db_path: str | Path | None = None) -> None:
    with _session(db_path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS enterprise_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL CHECK(domain IN
                    ('operations','procurement','hse','commercial','corporate')),
                project_id TEXT NOT NULL,
                record_date TEXT NOT NULL,
                category TEXT NOT NULL,
                item TEXT NOT NULL,
                metric_1 REAL NOT NULL DEFAULT 0,
                metric_2 REAL NOT NULL DEFAULT 0,
                metric_3 REAL NOT NULL DEFAULT 0,
                metric_4 REAL NOT NULL DEFAULT 0,
                unit TEXT NOT NULL DEFAULT '',
                currency TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'OPEN',
                direction TEXT NOT NULL DEFAULT 'HIGHER_IS_BETTER',
                owner TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_enterprise_domain_project_date "
            "ON enterprise_records(domain, project_id, record_date)"
        )


def save_record(
    *, domain: str, project_id: str, record_date: str, category: str, item: str,
    metric_1: float = 0, metric_2: float = 0, metric_3: float = 0, metric_4: float = 0,
    unit: str = "", currency: str = "", status: str = "OPEN",
    direction: str = "HIGHER_IS_BETTER", owner: str = "", due_date: str = "",
    notes: str = "", db_path: str | Path | None = None,
) -> int:
    if domain not in DOMAINS:
        raise ValueError("Unknown enterprise domain.")
    project_id = str(project_id).strip()
    category, item = str(category).strip(), str(item).strip()
    if not project_id or not category or not item:
        raise ValueError("Project ID, category, and item are required.")
    try:
        date.fromisoformat(str(record_date))
        if due_date:
            date.fromisoformat(str(due_date))
    except ValueError as exc:
        raise ValueError("Dates must use YYYY-MM-DD format.") from exc
    values = [float(metric_1), float(metric_2), float(metric_3), float(metric_4)]
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Metrics must be finite numbers.")
    direction = direction if direction in {"HIGHER_IS_BETTER", "LOWER_IS_BETTER"} else "HIGHER_IS_BETTER"
    initialize_database(db_path)
    with _connect(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO enterprise_records
            (domain, project_id, record_date, category, item,
             metric_1, metric_2, metric_3, metric_4, unit, currency,
             status, direction, owner, due_date, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (domain, project_id, record_date, category, item, *values,
             str(unit).strip(), str(currency).strip().upper(), str(status).strip().upper(),
             direction, str(owner).strip(), str(due_date).strip(), str(notes).strip(),
             datetime.now(timezone.utc).isoformat()),
        )
        return int(cursor.lastrowid)


def list_records(
    domain: str | None = None, project_id: str | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    initialize_database(db_path)
    clauses, params = [], []
    if domain is not None:
        if domain not in DOMAINS:
            raise ValueError("Unknown enterprise domain.")
        clauses.append("domain = ?")
        params.append(domain)
    if project_id:
        clauses.append("project_id = ?")
        params.append(str(project_id).strip())
    sql = "SELECT * FROM enterprise_records"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY record_date DESC, id DESC"
    with _connect(db_path) as connection:
        return [dict(row) for row in connection.execute(sql, params).fetchall()]


def count_records(db_path: str | Path | None = None) -> int:
    initialize_database(db_path)
    with _connect(db_path) as connection:
        return int(connection.execute("SELECT COUNT(*) FROM enterprise_records").fetchone()[0])
