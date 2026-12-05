"""Read-only executive aggregation for the five Enterprise Intelligence domains."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from typing import Any, Iterable

DOMAIN_LABELS = {
    "operations": "Mining & Construction",
    "procurement": "Procurement & Supply Chain",
    "hse": "HSE & Compliance",
    "commercial": "Commercial & Contract",
    "corporate": "Corporate Performance",
}


def _sum(rows: list[dict[str, Any]], key: str) -> float:
    return sum(float(row.get(key) or 0) for row in rows)


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator <= 0:
        return None
    return numerator / denominator * 100.0


def build_cockpit_snapshot(
    records: Iterable[dict[str, Any]], *, as_of: date | None = None
) -> dict[str, Any]:
    """Build transparent portfolio KPIs and exception lists without mutating records."""
    cutoff = as_of or date.today()
    rows = [dict(row) for row in records]
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_domain[str(row.get("domain", ""))].append(row)

    statuses = Counter(str(row.get("status", "OPEN")).upper() for row in rows)
    overdue = []
    for row in rows:
        due = str(row.get("due_date") or "").strip()
        if not due or str(row.get("status", "")).upper() == "CLOSED":
            continue
        try:
            due_date = date.fromisoformat(due)
        except ValueError:
            continue
        if due_date < cutoff:
            overdue.append(row)

    ops = by_domain["operations"]
    production = [r for r in ops if r.get("category") == "Production"]
    equipment = [r for r in ops if r.get("category") == "Equipment"]
    procurement = by_domain["procurement"]
    purchase = [r for r in procurement if r.get("category") == "Procurement"]
    inventory = [r for r in procurement if r.get("category") == "Inventory"]
    vendors = [r for r in procurement if r.get("category") == "Vendor Performance"]
    hse = by_domain["hse"]
    incidents = [r for r in hse if r.get("category") == "Safety Incident"]
    inspections = [r for r in hse if r.get("category") == "Inspection"]
    environment = [r for r in hse if r.get("category") == "Environment"]
    commercial = by_domain["commercial"]
    revenue = [r for r in commercial if r.get("category") == "Revenue"]
    corporate = by_domain["corporate"]
    kpis = [r for r in corporate if r.get("category") in {"Strategic KPI", "Department KPI"}]

    weighted = []
    for row in kpis:
        target, actual, weight = (float(row.get(k) or 0) for k in ("metric_1", "metric_2", "metric_3"))
        if target <= 0 or weight <= 0:
            continue
        if row.get("direction") == "LOWER_IS_BETTER":
            attainment = target / actual if actual > 0 else (2.0 if target > 0 else 0.0)
        else:
            attainment = actual / target
        weighted.append((min(max(attainment, 0.0), 2.0), weight))
    kpi_score = (
        sum(score * weight for score, weight in weighted) / sum(weight for _, weight in weighted) * 100
        if weighted else None
    )

    currency_totals = []
    for currency in sorted({str(r.get("currency") or "UNSPECIFIED") for r in commercial}):
        group = [r for r in commercial if str(r.get("currency") or "UNSPECIFIED") == currency]
        rev = [r for r in group if r.get("category") == "Revenue"]
        currency_totals.append({
            "currency": currency,
            "revenue": _sum(rev, "metric_1"),
            "cost_of_revenue": _sum(rev, "metric_2"),
            "gross_contribution": _sum(rev, "metric_1") - _sum(rev, "metric_2"),
        })

    risks = []
    for row in rows:
        status = str(row.get("status", "OPEN")).upper()
        if status in {"AT_RISK", "OVERDUE"}:
            risks.append({**row, "risk_reason": status.replace("_", " ")})
    for row in overdue:
        if str(row.get("status", "")).upper() not in {"AT_RISK", "OVERDUE"}:
            risks.append({**row, "risk_reason": "PAST DUE"})
    for row in inventory:
        if float(row.get("metric_1") or 0) < float(row.get("metric_2") or 0):
            risks.append({**row, "risk_reason": "BELOW REORDER POINT"})
    for row in inspections:
        if float(row.get("metric_2") or 0) > 0:
            risks.append({**row, "risk_reason": "CRITICAL HSE FINDINGS"})
    for row in environment:
        if float(row.get("metric_1") or 0) > 0:
            risks.append({**row, "risk_reason": "ENVIRONMENTAL NON-COMPLIANCE"})

    return {
        "as_of": cutoff.isoformat(),
        "total_records": len(rows),
        "domain_counts": {key: len(by_domain.get(key, [])) for key in DOMAIN_LABELS},
        "status_counts": dict(statuses),
        "overdue_count": len(overdue),
        "risk_count": len(risks),
        "production_attainment_pct": _ratio(_sum(production, "metric_1"), _sum(production, "metric_2")),
        "equipment_utilization_pct": _ratio(_sum(equipment, "metric_1"), _sum(equipment, "metric_2")),
        "procurement_fulfillment_pct": _ratio(_sum(purchase, "metric_3"), _sum(purchase, "metric_1")),
        "vendor_on_time_pct": _ratio(_sum(vendors, "metric_1"), _sum(vendors, "metric_2")),
        "inventory_below_reorder_count": sum(
            float(r.get("metric_1") or 0) < float(r.get("metric_2") or 0) for r in inventory
        ),
        "safety_incidents": _sum(incidents, "metric_1"),
        "inspection_closure_pct": _ratio(_sum(inspections, "metric_3"), _sum(inspections, "metric_4")),
        "environmental_non_compliance": _sum(environment, "metric_1"),
        "gross_contribution_by_currency": currency_totals,
        "weighted_kpi_achievement_pct": kpi_score,
        "risks": risks,
    }


def filter_records_by_period(
    records: Iterable[dict[str, Any]], start_date: date, end_date: date
) -> list[dict[str, Any]]:
    """Return records whose reporting date is inside the inclusive period."""
    if start_date > end_date:
        raise ValueError("Start date must not be after end date.")
    selected = []
    for source in records:
        row = dict(source)
        try:
            record_date = date.fromisoformat(str(row.get("record_date", "")))
        except ValueError:
            continue
        if start_date <= record_date <= end_date:
            selected.append(row)
    return selected
