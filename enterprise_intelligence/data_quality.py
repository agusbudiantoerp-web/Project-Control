"""Read-only data quality assessment for COO Enterprise Intelligence registers."""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Iterable

DATE_FIELDS = {
    "operations": ("record_date",),
    "finance": ("record_date",),
    "strategy_kpi": ("period_start", "period_end"),
    "initiative": ("due_date",),
    "action": ("due_date",),
}
REQUIRED = {
    "operations": ("project_id", "record_date", "domain", "category", "item"),
    "finance": ("record_date", "record_type", "currency", "project_id", "business_unit"),
    "strategy_kpi": ("kpi_name", "period_start", "period_end", "target_value", "actual_value"),
    "initiative": ("initiative_name", "due_date", "owner"),
    "action": ("title", "due_date", "owner", "status"),
}


def _present(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def _valid_date(value: Any) -> bool:
    try:
        date.fromisoformat(str(value))
        return True
    except (TypeError, ValueError):
        return False


def assess_register_quality(registers: dict[str, Iterable[dict[str, Any]]]) -> dict[str, Any]:
    """Assess completeness, validity, duplicates and freshness without mutating input rows.

    Scores are completeness/validity indicators, not audit opinions or compliance ratings.
    """
    details: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    total_rows = total_issues = 0

    for register, source_rows in registers.items():
        rows = [dict(row) for row in source_rows]
        required = REQUIRED.get(register, ())
        date_fields = DATE_FIELDS.get(register, ())
        issue_count = 0
        missing_count = invalid_count = duplicate_count = 0
        seen: set[tuple[Any, ...]] = set()

        for index, row in enumerate(rows, start=1):
            for field in required:
                if not _present(row.get(field)):
                    missing_count += 1
                    issue_count += 1
                    details.append({"register": register, "row": index, "severity": "MEDIUM",
                                    "issue": "MISSING_REQUIRED_FIELD", "field": field,
                                    "record": str(row.get("id") or row.get("code") or index)})
            for field in date_fields:
                value = row.get(field)
                if _present(value) and not _valid_date(value):
                    invalid_count += 1
                    issue_count += 1
                    details.append({"register": register, "row": index, "severity": "HIGH",
                                    "issue": "INVALID_DATE", "field": field,
                                    "record": str(row.get("id") or row.get("code") or index)})
            if register == "strategy_kpi":
                try:
                    start = date.fromisoformat(str(row.get("period_start")))
                    end = date.fromisoformat(str(row.get("period_end")))
                    if start > end:
                        raise ValueError
                except (TypeError, ValueError):
                    if _present(row.get("period_start")) and _present(row.get("period_end")):
                        invalid_count += 1
                        issue_count += 1
                        details.append({"register": register, "row": index, "severity": "HIGH",
                                        "issue": "REVERSED_KPI_PERIOD", "field": "period_start/period_end",
                                        "record": str(row.get("id") or row.get("code") or index)})
                for field in ("target_value", "actual_value", "weight"):
                    if field in row and _present(row[field]):
                        try:
                            if not math.isfinite(float(row[field])):
                                raise ValueError
                        except (TypeError, ValueError):
                            invalid_count += 1
                            issue_count += 1
                            details.append({"register": register, "row": index, "severity": "HIGH",
                                            "issue": "NON_FINITE_NUMERIC", "field": field,
                                            "record": str(row.get("id") or row.get("code") or index)})
            if register == "finance":
                for field in ("budget_amount", "actual_amount", "forecast_amount"):
                    if field in row and _present(row[field]):
                        try:
                            if not math.isfinite(float(row[field])):
                                raise ValueError
                        except (TypeError, ValueError):
                            invalid_count += 1
                            issue_count += 1
                            details.append({"register": register, "row": index, "severity": "HIGH",
                                            "issue": "NON_FINITE_NUMERIC", "field": field,
                                            "record": str(row.get("id") or row.get("code") or index)})
                currency = str(row.get("currency") or "").strip()
                if currency and currency != currency.upper():
                    invalid_count += 1
                    issue_count += 1
                    details.append({"register": register, "row": index, "severity": "LOW",
                                    "issue": "CURRENCY_NOT_UPPERCASE", "field": "currency",
                                    "record": str(row.get("id") or row.get("code") or index)})
            fingerprint_fields = ("project_id", "record_date", "category", "item") if register == "operations" else (
                ("project_id", "record_date", "record_type", "currency", "business_unit") if register == "finance" else ()
            )
            if fingerprint_fields:
                fingerprint = tuple(str(row.get(field) or "").strip().casefold() for field in fingerprint_fields)
                if fingerprint in seen:
                    duplicate_count += 1
                    issue_count += 1
                    details.append({"register": register, "row": index, "severity": "MEDIUM",
                                    "issue": "POSSIBLE_DUPLICATE", "field": ",".join(fingerprint_fields),
                                    "record": str(row.get("id") or row.get("code") or index)})
                else:
                    seen.add(fingerprint)

        possible_fields = len(rows) * len(required)
        missing_ratio = missing_count / possible_fields if possible_fields else 0.0
        score = round(max(0.0, 100.0 * (1.0 - (missing_count + invalid_count + duplicate_count) /
                                           max(1, possible_fields + len(rows)))), 1)
        summary.append({
            "register": register, "records": len(rows), "quality_score_pct": score,
            "missing_fields": missing_count, "invalid_values": invalid_count,
            "possible_duplicates": duplicate_count, "issues": issue_count,
            "completeness_pct": round(100.0 * (1.0 - missing_ratio), 1) if rows else None,
            "assessment": "NO DATA" if not rows else ("REVIEW REQUIRED" if issue_count else "NO ISSUES DETECTED"),
        })
        total_rows += len(rows)
        total_issues += issue_count

    assessed = [row["quality_score_pct"] for row in summary if row["records"]]
    return {
        "registers": summary,
        "issues": details,
        "total_records": total_rows,
        "total_issues": total_issues,
        "overall_quality_score_pct": round(sum(assessed) / len(assessed), 1) if assessed else None,
        "registers_with_data": len(assessed),
        "registers_without_data": sum(row["records"] == 0 for row in summary),
    }
