"""COO portfolio screening and capital allocation scenarios.

All records live in the isolated Enterprise Intelligence database. Currency values
are never aggregated across currencies; screening metrics are decision support only.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from enterprise_intelligence.store import _session, initialize_database

STATUSES = {"PROPOSED", "UNDER_REVIEW", "APPROVED", "DEFERRED", "CANCELLED"}
ALLOCATION_STATUSES = {"DRAFT", "APPROVED", "DEFERRED"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _finite(value: Any, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric.") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite.")
    return result


def _currency(value: str) -> str:
    code = str(value).strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise ValueError("Currency must be a three-letter ISO-style code, e.g. IDR or USD.")
    return code


def calculate_metrics(capex: float, annual_cashflows: list[float], discount_rate_pct: float) -> dict[str, Any]:
    capex = _finite(capex, "Capex")
    rate = _finite(discount_rate_pct, "Discount rate") / 100.0
    flows = [_finite(v, "Annual cash flow") for v in annual_cashflows]
    if capex <= 0:
        raise ValueError("Capex must be greater than zero.")
    if not 0 <= rate <= 1:
        raise ValueError("Discount rate must be between 0% and 100%.")
    if not 1 <= len(flows) <= 30:
        raise ValueError("Provide between 1 and 30 annual cash flows.")
    if any(v < 0 for v in flows):
        raise ValueError("Annual cash flows must be non-negative; enter net inflows after operating costs.")

    pv_inflows = sum(value / ((1 + rate) ** year) for year, value in enumerate(flows, 1))
    npv = pv_inflows - capex
    pi = pv_inflows / capex
    cumulative = 0.0
    payback = None
    for year, value in enumerate(flows, 1):
        previous = cumulative
        cumulative += value
        if cumulative >= capex and value > 0:
            payback = (year - 1) + (capex - previous) / value
            break

    def npv_at(candidate: float) -> float:
        return -capex + sum(value / ((1 + candidate) ** year) for year, value in enumerate(flows, 1))

    irr = None
    low, high = -0.9999, 10.0
    low_value, high_value = npv_at(low), npv_at(high)
    if low_value == 0:
        irr = low * 100
    elif low_value * high_value < 0:
        for _ in range(200):
            mid = (low + high) / 2
            mid_value = npv_at(mid)
            if abs(mid_value) < 1e-9:
                low = high = mid
                break
            if low_value * mid_value > 0:
                low, low_value = mid, mid_value
            else:
                high = mid
        irr = ((low + high) / 2) * 100

    return {
        "npv": npv,
        "irr_pct": irr,
        "payback_years": payback,
        "profitability_index": pi,
        "pv_inflows": pv_inflows,
        "financially_viable": npv > 0 and pi > 1,
    }


def _ensure(db_path: str | Path | None = None) -> None:
    initialize_database(db_path)
    with _session(db_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_capital_opportunities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            opportunity_code TEXT NOT NULL UNIQUE,
            business_unit TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            owner TEXT NOT NULL,
            currency TEXT NOT NULL,
            capex REAL NOT NULL CHECK(capex > 0),
            discount_rate_pct REAL NOT NULL CHECK(discount_rate_pct BETWEEN 0 AND 100),
            annual_cashflows_json TEXT NOT NULL,
            strategic_fit INTEGER NOT NULL CHECK(strategic_fit BETWEEN 1 AND 5),
            risk_rating INTEGER NOT NULL CHECK(risk_rating BETWEEN 1 AND 5),
            readiness INTEGER NOT NULL CHECK(readiness BETWEEN 1 AND 5),
            status TEXT NOT NULL CHECK(status IN ('PROPOSED','UNDER_REVIEW','APPROVED','DEFERRED','CANCELLED')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_capital_opportunity_unit_status ON coo_capital_opportunities(business_unit,status,currency)")
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_capital_scenarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scenario_code TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            currency TEXT NOT NULL,
            budget REAL NOT NULL CHECK(budget >= 0),
            owner TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_capital_allocations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scenario_id INTEGER NOT NULL,
            opportunity_id INTEGER NOT NULL,
            proposed_amount REAL NOT NULL CHECK(proposed_amount > 0),
            status TEXT NOT NULL CHECK(status IN ('DRAFT','APPROVED','DEFERRED')),
            rationale TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(scenario_id, opportunity_id),
            FOREIGN KEY(scenario_id) REFERENCES coo_capital_scenarios(id),
            FOREIGN KEY(opportunity_id) REFERENCES coo_capital_opportunities(id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_capital_allocations_scenario ON coo_capital_allocations(scenario_id,status)")


def _priority_score(row: dict[str, Any], metrics: dict[str, Any]) -> float:
    # Transparent management-screening weights: strategic fit 35%, readiness 25%,
    # risk control 20%, positive NPV/PI 20%. This is not an automated approval.
    financial = 1.0 if metrics["financially_viable"] else 0.0
    return round(
        (row["strategic_fit"] / 5) * 35
        + (row["readiness"] / 5) * 25
        + ((6 - row["risk_rating"]) / 5) * 20
        + financial * 20,
        2,
    )


def create_opportunity(
    *, opportunity_code: str, business_unit: str, title: str, owner: str,
    currency: str, capex: float, discount_rate_pct: float,
    annual_cashflows: list[float], strategic_fit: int, risk_rating: int,
    readiness: int, description: str = "", status: str = "PROPOSED",
    db_path: str | Path | None = None,
) -> int:
    code, unit, name, accountable = (str(v).strip() for v in (opportunity_code, business_unit, title, owner))
    if not all((code, unit, name, accountable)):
        raise ValueError("Opportunity code, business unit, title and owner are required.")
    currency_code = _currency(currency)
    metrics = calculate_metrics(capex, annual_cashflows, discount_rate_pct)
    fit, risk, ready = int(strategic_fit), int(risk_rating), int(readiness)
    if fit not in range(1, 6) or risk not in range(1, 6) or ready not in range(1, 6):
        raise ValueError("Strategic fit, risk rating and readiness must be integers from 1 to 5.")
    status = str(status).upper()
    if status not in STATUSES:
        raise ValueError("Unsupported opportunity status.")
    _ensure(db_path)
    now = _now()
    with _session(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO coo_capital_opportunities
            (opportunity_code,business_unit,title,description,owner,currency,capex,
             discount_rate_pct,annual_cashflows_json,strategic_fit,risk_rating,readiness,
             status,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code, unit, name, str(description).strip(), accountable, currency_code,
             float(capex), float(discount_rate_pct), json.dumps([float(v) for v in annual_cashflows]),
             fit, risk, ready, status, now, now),
        )
        return int(cursor.lastrowid)


def list_opportunities(*, currency: str | None = None, business_unit: str | None = None,
                       status: str | None = None, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    _ensure(db_path)
    clauses, params = [], []
    if currency and currency != "ALL":
        clauses.append("currency = ?")
        params.append(_currency(currency))
    if business_unit and business_unit != "ALL":
        clauses.append("business_unit = ?")
        params.append(str(business_unit))
    if status and status != "ALL":
        normalized = str(status).upper()
        if normalized not in STATUSES:
            raise ValueError("Unsupported opportunity status.")
        clauses.append("status = ?")
        params.append(normalized)
    sql = "SELECT * FROM coo_capital_opportunities" + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY currency, opportunity_code"
    with _session(db_path) as connection:
        rows = [dict(row) for row in connection.execute(sql, params).fetchall()]
    for row in rows:
        row["annual_cashflows"] = json.loads(row.pop("annual_cashflows_json"))
        row.update(calculate_metrics(row["capex"], row["annual_cashflows"], row["discount_rate_pct"]))
        row["priority_score"] = _priority_score(row, row)
    return rows


def create_scenario(*, scenario_code: str, title: str, currency: str, budget: float,
                    owner: str, notes: str = "", db_path: str | Path | None = None) -> int:
    code, name, accountable = (str(v).strip() for v in (scenario_code, title, owner))
    if not all((code, name, accountable)):
        raise ValueError("Scenario code, title and owner are required.")
    amount = _finite(budget, "Scenario budget")
    if amount < 0:
        raise ValueError("Scenario budget cannot be negative.")
    _ensure(db_path)
    with _session(db_path) as connection:
        cursor = connection.execute(
            "INSERT INTO coo_capital_scenarios(scenario_code,title,currency,budget,owner,notes,created_at) VALUES(?,?,?,?,?,?,?)",
            (code, name, _currency(currency), amount, accountable, str(notes).strip(), _now()),
        )
        return int(cursor.lastrowid)


def list_scenarios(*, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    _ensure(db_path)
    with _session(db_path) as connection:
        rows = [dict(r) for r in connection.execute("SELECT * FROM coo_capital_scenarios ORDER BY id DESC").fetchall()]
    for row in rows:
        summary = scenario_summary(row["id"], db_path=db_path)
        row.update(summary)
    return rows


def allocate_opportunity(*, scenario_id: int, opportunity_id: int, proposed_amount: float,
                          status: str = "DRAFT", rationale: str = "",
                          db_path: str | Path | None = None) -> int:
    amount = _finite(proposed_amount, "Proposed allocation")
    if amount <= 0:
        raise ValueError("Proposed allocation must be greater than zero.")
    normalized = str(status).upper()
    if normalized not in ALLOCATION_STATUSES:
        raise ValueError("Unsupported allocation status.")
    _ensure(db_path)
    now = _now()
    with _session(db_path) as connection:
        scenario = connection.execute("SELECT * FROM coo_capital_scenarios WHERE id=?", (int(scenario_id),)).fetchone()
        opportunity = connection.execute("SELECT * FROM coo_capital_opportunities WHERE id=?", (int(opportunity_id),)).fetchone()
        if scenario is None or opportunity is None:
            raise ValueError("Scenario or capital opportunity not found.")
        if scenario["currency"] != opportunity["currency"]:
            raise ValueError("Scenario and opportunity currencies must match.")
        if normalized == "APPROVED":
            used = connection.execute(
                "SELECT COALESCE(SUM(proposed_amount),0) FROM coo_capital_allocations WHERE scenario_id=? AND status='APPROVED'",
                (int(scenario_id),),
            ).fetchone()[0]
            if float(used) + amount > float(scenario["budget"]) + 1e-9:
                raise ValueError("Approved allocations would exceed the scenario budget.")
        cursor = connection.execute(
            """INSERT INTO coo_capital_allocations
            (scenario_id,opportunity_id,proposed_amount,status,rationale,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?)""",
            (int(scenario_id), int(opportunity_id), amount, normalized, str(rationale).strip(), now, now),
        )
        return int(cursor.lastrowid)


def update_allocation_status(allocation_id: int, *, status: str, rationale: str | None = None,
                             db_path: str | Path | None = None) -> None:
    normalized = str(status).upper()
    if normalized not in ALLOCATION_STATUSES:
        raise ValueError("Unsupported allocation status.")
    _ensure(db_path)
    with _session(db_path) as connection:
        row = connection.execute(
            """SELECT a.*,s.budget FROM coo_capital_allocations a
            JOIN coo_capital_scenarios s ON s.id=a.scenario_id WHERE a.id=?""",
            (int(allocation_id),),
        ).fetchone()
        if row is None:
            raise ValueError("Allocation not found.")
        if normalized == "APPROVED":
            used = connection.execute(
                "SELECT COALESCE(SUM(proposed_amount),0) FROM coo_capital_allocations WHERE scenario_id=? AND status='APPROVED' AND id<>?",
                (row["scenario_id"], int(allocation_id)),
            ).fetchone()[0]
            if float(used) + float(row["proposed_amount"]) > float(row["budget"]) + 1e-9:
                raise ValueError("Approved allocations would exceed the scenario budget.")
        if rationale is None:
            connection.execute("UPDATE coo_capital_allocations SET status=?,updated_at=? WHERE id=?",
                               (normalized, _now(), int(allocation_id)))
        else:
            connection.execute("UPDATE coo_capital_allocations SET status=?,rationale=?,updated_at=? WHERE id=?",
                               (normalized, str(rationale).strip(), _now(), int(allocation_id)))


def scenario_summary(scenario_id: int, *, db_path: str | Path | None = None) -> dict[str, Any]:
    _ensure(db_path)
    with _session(db_path) as connection:
        scenario = connection.execute("SELECT * FROM coo_capital_scenarios WHERE id=?", (int(scenario_id),)).fetchone()
        if scenario is None:
            raise ValueError("Scenario not found.")
        allocations = [dict(r) for r in connection.execute(
            """SELECT a.*,o.opportunity_code,o.title AS opportunity_title,o.business_unit,o.currency
            FROM coo_capital_allocations a JOIN coo_capital_opportunities o ON o.id=a.opportunity_id
            WHERE a.scenario_id=? ORDER BY a.id""", (int(scenario_id),)
        ).fetchall()]
    approved = sum(r["proposed_amount"] for r in allocations if r["status"] == "APPROVED")
    proposed = sum(r["proposed_amount"] for r in allocations if r["status"] in {"APPROVED", "DRAFT"})
    return {
        "currency": scenario["currency"], "budget": float(scenario["budget"]),
        "approved_allocations": approved, "draft_plus_approved": proposed,
        "remaining_budget": float(scenario["budget"]) - approved,
        "budget_utilization_pct": (approved / float(scenario["budget"]) * 100) if scenario["budget"] else 0.0,
        "allocation_count": len(allocations), "allocations": allocations,
    }
