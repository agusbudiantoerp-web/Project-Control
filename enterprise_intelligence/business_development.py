"""COO business development pipeline and investment evaluation.

This module stores new-business opportunities and due-diligence evidence in the
isolated Enterprise Intelligence database. It is management decision support,
not a valuation opinion or automatic investment approval.
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from enterprise_intelligence.store import _session, initialize_database

STAGES = {"LEAD", "QUALIFICATION", "FEASIBILITY", "DUE_DILIGENCE", "INVESTMENT_COMMITTEE", "WON", "LOST", "ON_HOLD"}
OPPORTUNITY_TYPES = {"NEW_MARKET", "BUSINESS_EXPANSION", "CONTRACT_BID", "ACQUISITION", "JOINT_VENTURE", "STRATEGIC_PARTNERSHIP"}
DD_STATUSES = {"NOT_STARTED", "IN_PROGRESS", "SATISFIED", "WAIVED"}
DD_CATEGORIES = {"MARKET", "TECHNICAL", "FINANCIAL", "LEGAL", "TAX", "HSE", "ESG", "OPERATIONAL", "COMMERCIAL", "PARTNER"}
UPDATE_FIELDS = {
    "stage", "owner", "probability_pct", "target_decision_date", "strategic_fit",
    "risk_rating", "estimated_contract_value", "expected_revenue_annual",
    "estimated_capex", "expected_ebitda_annual", "notes",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _finite(value: Any, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric.") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite.")
    return number


def _currency(value: str) -> str:
    code = str(value).strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise ValueError("Currency must be a three-letter code, for example IDR or USD.")
    return code


def _date(value: str, label: str = "Date") -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must use YYYY-MM-DD format.") from exc


def _metrics(row: dict[str, Any]) -> dict[str, Any]:
    probability = float(row["probability_pct"]) / 100.0
    revenue = float(row["expected_revenue_annual"])
    ebitda = float(row["expected_ebitda_annual"])
    capex = float(row["estimated_capex"])
    contract_value = float(row["estimated_contract_value"])
    margin = (ebitda / revenue * 100.0) if revenue > 0 else None
    capex_intensity = (capex / revenue * 100.0) if revenue > 0 else None
    # A simple weighted screening index, not a credit rating or investment recommendation.
    score = (
        float(row["strategic_fit"]) / 5 * 35
        + probability * 25
        + (6 - float(row["risk_rating"])) / 5 * 20
        + (min(max(margin or 0.0, 0.0), 40.0) / 40.0) * 20
    )
    return {
        "probability_weighted_contract_value": contract_value * probability,
        "probability_weighted_annual_revenue": revenue * probability,
        "probability_weighted_annual_ebitda": ebitda * probability,
        "indicative_ebitda_margin_pct": margin,
        "capex_to_revenue_pct": capex_intensity,
        "screening_score": round(score, 2),
    }


def _ensure_tables(db_path: str | Path | None = None) -> None:
    initialize_database(db_path)
    with _session(db_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_bd_opportunities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_code TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            opportunity_type TEXT NOT NULL CHECK(opportunity_type IN
              ('NEW_MARKET','BUSINESS_EXPANSION','CONTRACT_BID','ACQUISITION','JOINT_VENTURE','STRATEGIC_PARTNERSHIP')),
            business_unit TEXT NOT NULL,
            market TEXT NOT NULL,
            counterparty TEXT NOT NULL DEFAULT '',
            owner TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT '',
            currency TEXT NOT NULL,
            estimated_contract_value REAL NOT NULL DEFAULT 0 CHECK(estimated_contract_value >= 0),
            expected_revenue_annual REAL NOT NULL DEFAULT 0 CHECK(expected_revenue_annual >= 0),
            estimated_capex REAL NOT NULL DEFAULT 0 CHECK(estimated_capex >= 0),
            expected_ebitda_annual REAL NOT NULL DEFAULT 0,
            probability_pct REAL NOT NULL CHECK(probability_pct BETWEEN 0 AND 100),
            target_decision_date TEXT NOT NULL,
            strategic_fit INTEGER NOT NULL CHECK(strategic_fit BETWEEN 1 AND 5),
            risk_rating INTEGER NOT NULL CHECK(risk_rating BETWEEN 1 AND 5),
            stage TEXT NOT NULL CHECK(stage IN
              ('LEAD','QUALIFICATION','FEASIBILITY','DUE_DILIGENCE','INVESTMENT_COMMITTEE','WON','LOST','ON_HOLD')),
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_bd_stage_date ON coo_bd_opportunities(stage,target_decision_date)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_bd_unit_currency ON coo_bd_opportunities(business_unit,currency)")
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_bd_stage_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_id INTEGER NOT NULL,
            from_stage TEXT NOT NULL,
            to_stage TEXT NOT NULL,
            changed_by TEXT NOT NULL,
            rationale TEXT NOT NULL DEFAULT '',
            changed_at TEXT NOT NULL,
            FOREIGN KEY(opportunity_id) REFERENCES coo_bd_opportunities(id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_bd_stage_history_opportunity ON coo_bd_stage_history(opportunity_id,changed_at)")
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_bd_due_diligence (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_id INTEGER NOT NULL,
            category TEXT NOT NULL CHECK(category IN
              ('MARKET','TECHNICAL','FINANCIAL','LEGAL','TAX','HSE','ESG','OPERATIONAL','COMMERCIAL','PARTNER')),
            requirement TEXT NOT NULL,
            mandatory INTEGER NOT NULL DEFAULT 1 CHECK(mandatory IN (0,1)),
            status TEXT NOT NULL CHECK(status IN ('NOT_STARTED','IN_PROGRESS','SATISFIED','WAIVED')),
            owner TEXT NOT NULL,
            evidence_reference TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            reviewed_at TEXT NOT NULL,
            FOREIGN KEY(opportunity_id) REFERENCES coo_bd_opportunities(id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_bd_dd_opportunity_status ON coo_bd_due_diligence(opportunity_id,status)")


def create_opportunity(
    *, opportunity_code: str, title: str, opportunity_type: str, business_unit: str,
    market: str, owner: str, currency: str, target_decision_date: str,
    probability_pct: float = 10, estimated_contract_value: float = 0,
    expected_revenue_annual: float = 0, estimated_capex: float = 0,
    expected_ebitda_annual: float = 0, strategic_fit: int = 3, risk_rating: int = 3,
    counterparty: str = "", source: str = "", stage: str = "LEAD",
    notes: str = "", db_path: str | Path | None = None,
) -> int:
    code, name, unit, target_market, accountable = (
        str(v).strip() for v in (opportunity_code, title, business_unit, market, owner)
    )
    if not all((code, name, unit, target_market, accountable)):
        raise ValueError("Opportunity code, title, business unit, market and owner are required.")
    kind, normalized_stage = str(opportunity_type).upper(), str(stage).upper()
    if kind not in OPPORTUNITY_TYPES:
        raise ValueError("Unsupported opportunity type.")
    if normalized_stage not in STAGES:
        raise ValueError("Unsupported pipeline stage.")
    currency_code = _currency(currency)
    target_date = _date(target_decision_date, "Target decision date")
    probability = _finite(probability_pct, "Probability")
    contract_value = _finite(estimated_contract_value, "Contract value")
    revenue = _finite(expected_revenue_annual, "Expected annual revenue")
    capex = _finite(estimated_capex, "Estimated capex")
    ebitda = _finite(expected_ebitda_annual, "Expected annual EBITDA")
    if not 0 <= probability <= 100:
        raise ValueError("Probability must be between 0 and 100.")
    if min(contract_value, revenue, capex) < 0:
        raise ValueError("Contract value, annual revenue and capex cannot be negative.")
    fit, risk = int(strategic_fit), int(risk_rating)
    if fit not in range(1, 6) or risk not in range(1, 6):
        raise ValueError("Strategic fit and risk rating must be integers from 1 to 5.")
    _ensure_tables(db_path)
    now = _now()
    with _session(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO coo_bd_opportunities
            (opportunity_code,title,opportunity_type,business_unit,market,counterparty,owner,source,
             currency,estimated_contract_value,expected_revenue_annual,estimated_capex,
             expected_ebitda_annual,probability_pct,target_decision_date,strategic_fit,risk_rating,
             stage,notes,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code, name, kind, unit, target_market, str(counterparty).strip(), accountable,
             str(source).strip(), currency_code, contract_value, revenue, capex, ebitda,
             probability, target_date, fit, risk, normalized_stage, str(notes).strip(), now, now),
        )
        opportunity_id = int(cursor.lastrowid)
        connection.execute(
            """INSERT INTO coo_bd_stage_history
            (opportunity_id,from_stage,to_stage,changed_by,rationale,changed_at)
            VALUES(?,?,?,?,?,?)""",
            (opportunity_id, "CREATED", normalized_stage, accountable, "Initial pipeline registration", now),
        )
        return opportunity_id


def list_opportunities(*, stage: str | None = None, currency: str | None = None,
                       business_unit: str | None = None, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    _ensure_tables(db_path)
    clauses, params = [], []
    if stage and stage != "ALL":
        normalized = str(stage).upper()
        if normalized not in STAGES:
            raise ValueError("Unsupported pipeline stage.")
        clauses.append("stage=?")
        params.append(normalized)
    if currency and currency != "ALL":
        clauses.append("currency=?")
        params.append(_currency(currency))
    if business_unit and business_unit != "ALL":
        clauses.append("business_unit=?")
        params.append(str(business_unit))
    query = "SELECT * FROM coo_bd_opportunities"
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY target_decision_date,id DESC"
    with _session(db_path) as connection:
        rows = [dict(row) for row in connection.execute(query, params).fetchall()]
        for row in rows:
            row.update(_metrics(row))
            row["due_diligence"] = _dd_summary(connection, row["id"])
    return rows


def update_opportunity(opportunity_id: int, *, changed_by: str, rationale: str = "",
                       db_path: str | Path | None = None, **changes: Any) -> None:
    if not changes or set(changes) - UPDATE_FIELDS:
        raise ValueError("Provide supported opportunity fields only.")
    actor = str(changed_by).strip()
    if not actor:
        raise ValueError("Changed by is required for accountability.")
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        current = connection.execute("SELECT * FROM coo_bd_opportunities WHERE id=?", (int(opportunity_id),)).fetchone()
        if current is None:
            raise ValueError("Opportunity not found.")
        normalized = dict(changes)
        if "stage" in normalized:
            new_stage = str(normalized["stage"]).upper()
            if new_stage not in STAGES:
                raise ValueError("Unsupported pipeline stage.")
            normalized["stage"] = new_stage
        if "owner" in normalized and not str(normalized["owner"]).strip():
            raise ValueError("Owner cannot be blank.")
        if "target_decision_date" in normalized:
            normalized["target_decision_date"] = _date(normalized["target_decision_date"], "Target decision date")
        for field in ("probability_pct", "estimated_contract_value", "expected_revenue_annual", "estimated_capex", "expected_ebitda_annual"):
            if field in normalized:
                normalized[field] = _finite(normalized[field], field.replace("_", " ").title())
        if "probability_pct" in normalized and not 0 <= normalized["probability_pct"] <= 100:
            raise ValueError("Probability must be between 0 and 100.")
        for field in ("estimated_contract_value", "expected_revenue_annual", "estimated_capex"):
            if field in normalized and normalized[field] < 0:
                raise ValueError(f"{field} cannot be negative.")
        for field in ("strategic_fit", "risk_rating"):
            if field in normalized:
                normalized[field] = int(str(normalized[field]))
                if normalized[field] not in range(1, 6):
                    raise ValueError(f"{field} must be an integer from 1 to 5.")
        if "notes" in normalized:
            normalized["notes"] = str(normalized["notes"]).strip()
        if "owner" in normalized:
            normalized["owner"] = str(normalized["owner"]).strip()
        assignments = ", ".join(f"{field}=?" for field in normalized)
        values = list(normalized.values()) + [_now(), int(opportunity_id)]
        connection.execute(f"UPDATE coo_bd_opportunities SET {assignments},updated_at=? WHERE id=?", values)
        old_stage = current["stage"]
        new_stage = normalized.get("stage", old_stage)
        if new_stage != old_stage:
            connection.execute(
                """INSERT INTO coo_bd_stage_history
                (opportunity_id,from_stage,to_stage,changed_by,rationale,changed_at)
                VALUES(?,?,?,?,?,?)""",
                (int(opportunity_id), old_stage, new_stage, actor, str(rationale).strip(), _now()),
            )


def add_due_diligence_item(*, opportunity_id: int, category: str, requirement: str,
                           owner: str, mandatory: bool = True, status: str = "NOT_STARTED",
                           evidence_reference: str = "", notes: str = "",
                           db_path: str | Path | None = None) -> int:
    kind, state = str(category).upper(), str(status).upper()
    text = str(requirement).strip()
    accountable = str(owner).strip()
    if kind not in DD_CATEGORIES:
        raise ValueError("Unsupported due-diligence category.")
    if state not in DD_STATUSES:
        raise ValueError("Unsupported due-diligence status.")
    if not text or not accountable:
        raise ValueError("Requirement and owner are required.")
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        if connection.execute("SELECT 1 FROM coo_bd_opportunities WHERE id=?", (int(opportunity_id),)).fetchone() is None:
            raise ValueError("Opportunity not found.")
        cursor = connection.execute(
            """INSERT INTO coo_bd_due_diligence
            (opportunity_id,category,requirement,mandatory,status,owner,evidence_reference,notes,reviewed_at)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (int(opportunity_id), kind, text, 1 if mandatory else 0, state, accountable,
             str(evidence_reference).strip(), str(notes).strip(), _now()),
        )
        return int(cursor.lastrowid)


def update_due_diligence_item(item_id: int, *, status: str, owner: str | None = None,
                              evidence_reference: str | None = None, notes: str | None = None,
                              db_path: str | Path | None = None) -> None:
    state = str(status).upper()
    if state not in DD_STATUSES:
        raise ValueError("Unsupported due-diligence status.")
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        row = connection.execute("SELECT id FROM coo_bd_due_diligence WHERE id=?", (int(item_id),)).fetchone()
        if row is None:
            raise ValueError("Due-diligence item not found.")
        fields = ["status=?", "reviewed_at=?"]
        values: list[Any] = [state, _now()]
        if owner is not None:
            if not str(owner).strip():
                raise ValueError("Owner cannot be blank.")
            fields.append("owner=?")
            values.append(str(owner).strip())
        if evidence_reference is not None:
            fields.append("evidence_reference=?")
            values.append(str(evidence_reference).strip())
        if notes is not None:
            fields.append("notes=?")
            values.append(str(notes).strip())
        values.append(int(item_id))
        connection.execute(f"UPDATE coo_bd_due_diligence SET {', '.join(fields)} WHERE id=?", values)


def _dd_summary(connection, opportunity_id: int) -> dict[str, Any]:
    rows = [dict(r) for r in connection.execute(
        "SELECT * FROM coo_bd_due_diligence WHERE opportunity_id=? ORDER BY category,id",
        (int(opportunity_id),),
    ).fetchall()]
    mandatory = [r for r in rows if r["mandatory"]]
    outstanding = [r for r in mandatory if r["status"] not in {"SATISFIED", "WAIVED"}]
    return {
        "dd_total": len(rows),
        "dd_mandatory": len(mandatory),
        "dd_satisfied_or_waived": len(mandatory) - len(outstanding),
        "dd_outstanding_mandatory": len(outstanding),
        "dd_readiness_pct": ((len(mandatory) - len(outstanding)) / len(mandatory) * 100) if mandatory else None,
        "dd_items": rows,
    }


def due_diligence_summary(opportunity_id: int, *, db_path: str | Path | None = None) -> dict[str, Any]:
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        if connection.execute("SELECT 1 FROM coo_bd_opportunities WHERE id=?", (int(opportunity_id),)).fetchone() is None:
            raise ValueError("Opportunity not found.")
        return _dd_summary(connection, opportunity_id)


def list_stage_history(opportunity_id: int, *, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        return [dict(r) for r in connection.execute(
            "SELECT * FROM coo_bd_stage_history WHERE opportunity_id=? ORDER BY id",
            (int(opportunity_id),),
        ).fetchall()]


def pipeline_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    currencies = sorted({r["currency"] for r in rows})
    by_currency = []
    for currency in currencies:
        scoped = [r for r in rows if r["currency"] == currency]
        by_currency.append({
            "currency": currency,
            "opportunities": len(scoped),
            "weighted_contract_value": sum(r["probability_weighted_contract_value"] for r in scoped),
            "weighted_annual_revenue": sum(r["probability_weighted_annual_revenue"] for r in scoped),
            "weighted_annual_ebitda": sum(r["probability_weighted_annual_ebitda"] for r in scoped),
        })
    return {
        "opportunities": len(rows),
        "active_pipeline": sum(r["stage"] not in {"WON", "LOST"} for r in rows),
        "due_diligence_gaps": sum(r["dd_outstanding_mandatory"] for r in rows),
        "by_currency": by_currency,
        "by_stage": {stage: sum(r["stage"] == stage for r in rows) for stage in sorted(STAGES)},
    }
