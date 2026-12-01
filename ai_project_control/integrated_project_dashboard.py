"""Integrated project-level dashboard data assembled from the primary SQLite workspace."""
from __future__ import annotations

from datetime import date
import math
from pathlib import Path
from typing import Any

from .boq_schedule_resource_integration import build_boq_schedule_resource_integration
from .cost_forecast import build_cost_forecast
from .evm_engine import calculate_evm
from .project_store import ProjectStore
from .resource_loading_summary import build_resource_loading_summary
from .risk_cost_simulation import build_risk_cost_simulation
from .schedule_engine import calculate_critical_path
from .schedule_forecast import assess_schedule_delays


def _finite(value: Any) -> float | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _select_s_curve_snapshot_rows(
    rows: list[dict[str, Any]], series_kind: str, period: str
) -> list[dict[str, Any]]:
    """Select the latest snapshot independently for each chart series identity."""
    def identity(row: dict[str, Any]) -> tuple[tuple[str, str], ...]:
        if series_kind == "actual_cost":
            # Cost-code is the financial series key even when activity/BOQ
            # links are shared by several cost codes.
            for field in ("cost_code", "record_id", "transaction_id", "id"):
                if row.get(field) not in (None, ""):
                    return ((field, str(row[field]).strip()),)
        for fields in (("activity_id", "boq_id"), ("task_id", "rsrc_id")):
            if all(row.get(field) not in (None, "") for field in fields):
                return tuple((field, str(row[field]).strip()) for field in fields)
        for field in ("record_id", "transaction_id", "id", "activity_id",
                      "cost_code", "resource_id", "task_id"):
            if row.get(field) not in (None, ""):
                return ((field, str(row[field]).strip()),)
        return (("__unidentified__", "__all__"),)

    eligible = [row for row in rows if str(row.get("period", "")).strip() <= period]
    latest: dict[tuple[tuple[str, str], ...], str] = {}
    for row in eligible:
        row_period = str(row.get("period", "")).strip()
        key = identity(row)
        if key not in latest or row_period > latest[key]:
            latest[key] = row_period
    return [
        row for row in eligible
        if str(row.get("period", "")).strip() == latest[identity(row)]
    ]


def _period_series(
    rows: list[dict[str, Any]],
    fields: tuple[str, ...],
    record_mode: str,
    as_of_period: str | None,
    *,
    series_kind: str,
    expected_currency: str | None = None,
) -> list[dict[str, Any]]:
    """Build a period-aligned S-curve without mixing delta and snapshot semantics."""
    grouped: dict[str, dict[str, list[float | None]]] = {}
    currency_mismatch_periods: set[str] = set()
    normalized_currency = str(expected_currency or "").strip().upper()
    for row in rows:
        period = str(row.get("period", "")).strip()
        if not period or (as_of_period and period > as_of_period):
            continue
        row_currency = str(row.get("currency", "")).strip().upper()
        if normalized_currency and row_currency and row_currency != normalized_currency:
            currency_mismatch_periods.add(period)
        bucket = grouped.setdefault(period, {field: [] for field in fields})
        for field in fields:
            bucket[field].append(_finite(row.get(field)))

    totals: dict[str, dict[str, float | None]] = {}
    for period, bucket in grouped.items():
        totals[period] = {}
        for field, values in bucket.items():
            if period in currency_mismatch_periods or not values or any(value is None or value < 0 for value in values):
                totals[period][field] = None
            else:
                try:
                    total = math.fsum(value for value in values if value is not None)
                except OverflowError:
                    total = float("nan")
                totals[period][field] = total if math.isfinite(total) else None

    if record_mode == "period_delta":
        running = {field: 0.0 for field in fields}
        complete = {field: True for field in fields}
        for period in sorted(totals):
            for field in fields:
                value = totals[period][field]
                if value is None:
                    complete[field] = False
                elif complete[field]:
                    running[field] += value
                    if not math.isfinite(running[field]):
                        complete[field] = False
                totals[period][field] = running[field] if complete[field] else None
        return [
            {"period": period, **totals[period]}
            for period in sorted(totals)
        ]

    if record_mode != "cumulative_snapshot":
        raise ValueError("Record mode must be period_delta or cumulative_snapshot")

    # For every chart period, carry forward each entity's latest known snapshot.
    # This mirrors calculate_evm's snapshot selection, rather than dropping
    # entities that did not submit a new row in the current period.
    result: list[dict[str, Any]] = []
    for period in sorted(totals):
        selected = _select_s_curve_snapshot_rows(rows, series_kind, period)
        row_values: dict[str, list[float | None]] = {field: [] for field in fields}
        selected_currency_mismatch = bool(normalized_currency) and any(
            str(row.get("currency", "")).strip()
            and str(row.get("currency", "")).strip().upper() != normalized_currency
            for row in selected
        )
        for row in selected:
            for field in fields:
                row_values[field].append(_finite(row.get(field)))
        point: dict[str, Any] = {"period": period}
        for field, values in row_values.items():
            if selected_currency_mismatch or not values or any(value is None or value < 0 for value in values):
                point[field] = None
            else:
                try:
                    total = math.fsum(value for value in values if value is not None)
                except OverflowError:
                    total = float("nan")
                point[field] = total if math.isfinite(total) else None
        result.append(point)
    return result


def build_integrated_project_dashboard(
    database_path: str | Path,
    project_id: str,
    *,
    as_of_period: str | None = None,
    as_of_date: str | date | None = None,
    iterations: int = 10000,
    seed: int = 42,
) -> dict[str, Any]:
    """Calculate the integrated project view from persisted project records.

    The dashboard deliberately preserves missing data, currency boundaries,
    and the project's declared EVM period-record modes.
    """
    project_id = str(project_id or "").strip()
    if not project_id:
        raise ValueError("project_id is required")

    with ProjectStore(database_path) as store:
        workspace = store.load_project_workspace(project_id)
        if not workspace["project_master"]:
            raise ValueError(f"Project '{project_id}' is not saved in Project Master.")
        project = workspace["project_master"][0]
        progress_mode = str(project.get("progress_record_mode") or "period_delta").strip()
        actual_cost_mode = str(project.get("actual_cost_record_mode") or "period_delta").strip()

        evm = calculate_evm(
            project,
            workspace["progress"],
            workspace["actual_cost"],
            as_of_period=as_of_period,
            progress_record_mode=progress_mode,
            actual_cost_record_mode=actual_cost_mode,
        )
        cost_forecast = build_cost_forecast(evm)
        activities = workspace["activities"]
        cpm = calculate_critical_path(activities)
        schedule_status_date = as_of_date or date.today()
        schedule_early_warning = assess_schedule_delays(
            activities, as_of_date=schedule_status_date
        )
        resource_loading = build_resource_loading_summary(workspace["resources"])
        boq_schedule_resource = build_boq_schedule_resource_integration(
            workspace["boq"], activities, workspace["resources"]
        )

        risk_cost = {
            "status": "NO_RISKS",
            "risk_count": len(workspace["risk"]),
            "message": "No risk records are stored; this is not evidence of zero project risk.",
            "scenarios": [],
        }
        base_cost = _finite(project.get("BAC", project.get("bac", project.get("budget_at_completion"))))
        currency = str(project.get("currency", "")).strip().upper()
        if workspace["risk"]:
            if base_cost is None or not currency:
                risk_cost = {
                    "status": "INSUFFICIENT_DATA",
                    "risk_count": len(workspace["risk"]),
                    "reason": "Valid project BAC and currency are required for cost risk simulation.",
                    "scenarios": [],
                }
            else:
                try:
                    risk_cost = build_risk_cost_simulation(
                        workspace["risk"], base_cost, currency,
                        iterations=iterations, seed=seed,
                    )
                except (TypeError, ValueError) as exc:
                    risk_cost = {
                        "status": "REVIEW_REQUIRED",
                        "risk_count": len(workspace["risk"]),
                        "reason": str(exc),
                        "scenarios": [],
                    }

        s_curve = _period_series(
            workspace["progress"], ("planned_value", "earned_value"),
            progress_mode, as_of_period, series_kind="progress", expected_currency=currency,
        )
        cost_curve = _period_series(
            workspace["actual_cost"], ("actual_cost",),
            actual_cost_mode, as_of_period, series_kind="actual_cost", expected_currency=currency,
        )
        progress_by_period = {row["period"]: row for row in s_curve}
        cost_by_period = {row["period"]: row["actual_cost"] for row in cost_curve}
        # Use the union of progress and cost periods. Both series are cumulative,
        # so a period with no new row in one dataset carries forward its last
        # assessed value instead of disappearing from the shared chart timeline.
        periods = sorted(set(progress_by_period) | set(cost_by_period))
        merged_curve: list[dict[str, Any]] = []
        previous = {"planned_value": None, "earned_value": None, "actual_cost": None}
        for period in periods:
            progress_point = progress_by_period.get(period)
            point: dict[str, Any] = {"period": period}
            for field in ("planned_value", "earned_value"):
                if progress_point is not None:
                    previous[field] = progress_point[field]
                point[field] = previous[field]
            if period in cost_by_period:
                previous["actual_cost"] = cost_by_period[period]
            point["actual_cost"] = previous["actual_cost"]
            merged_curve.append(point)
        s_curve = merged_curve

        return {
            "project": project,
            "project_id": project_id,
            "project_name": str(project.get("project_name") or project_id),
            "currency": currency,
            "as_of_period": as_of_period,
            "evm": evm,
            "cost_forecast": cost_forecast,
            "cpm": cpm,
            "schedule_early_warning": schedule_early_warning,
            "risk_cost": risk_cost,
            "resource_loading": resource_loading,
            "boq_schedule_resource": boq_schedule_resource,
            "s_curve": s_curve,
            "source_counts": {
                dataset: len(workspace[dataset])
                for dataset in ("progress", "actual_cost", "activities", "risk", "resources", "boq", "wbs")
            },
            "validation": store.validate_workspace(project_id),
            "limitations": [
                "Only records saved in this local SQLite project workspace are included.",
                "S-curve uses the project's declared period_delta or cumulative_snapshot convention; missing values remain unavailable.",
                "CPM offsets use nominal duration units and do not apply Primavera calendars, holidays, constraints or resource leveling.",
                "Dated cash-flow transactions remain in the separate Dated Cash Flow module and are not inferred from EVM actual cost.",
                "Cost and risk forecasts are decision-support scenarios, not approved budgets or reserves.",
            ],
        }
