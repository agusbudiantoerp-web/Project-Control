"""Read-only consolidated COO enterprise performance review."""
from __future__ import annotations
from datetime import date
from typing import Any, Iterable

from enterprise_intelligence.cockpit import build_cockpit_snapshot, filter_records_by_period
from enterprise_intelligence.escalation import build_escalation_register, summarize_escalations
from enterprise_intelligence.finance import build_financial_snapshot
from enterprise_intelligence.strategy import summarize_strategy


def _in_period(rows: Iterable[dict[str, Any]], start_date: date, end_date: date) -> list[dict[str, Any]]:
    selected=[]
    for source in rows:
        row=dict(source)
        try:
            recorded=date.fromisoformat(str(row.get("record_date","")))
        except ValueError:
            continue
        if start_date <= recorded <= end_date:
            selected.append(row)
    return selected


def build_enterprise_review(
    *, operational_records: Iterable[dict[str, Any]],
    financial_records: Iterable[dict[str, Any]],
    objectives: list[dict[str, Any]], kpis: list[dict[str, Any]],
    initiatives: list[dict[str, Any]], actions: list[dict[str, Any]],
    start_date: date, end_date: date, as_of: date | None = None,
) -> dict[str, Any]:
    """Combine existing COO registers into a period-aware read-only review.

    Operational and financial records are period-filtered. Strategy KPI scoring
    uses KPI measurements whose complete period ends within the selected window.
    Strategy registers and management actions remain their own authoritative
    records; this function never mutates any input.
    """
    if start_date > end_date:
        raise ValueError("Start date must not be after end date.")
    cutoff=as_of or end_date
    ops=filter_records_by_period(operational_records,start_date,end_date)
    finance=_in_period(financial_records,start_date,end_date)
    selected_kpis=[]
    for row in kpis:
        try:
            period_start=date.fromisoformat(str(row.get("period_start","")))
            period_end=date.fromisoformat(str(row.get("period_end","")))
        except ValueError:
            continue
        if start_date <= period_end and period_start <= end_date:
            selected_kpis.append(dict(row))
    op_snapshot=build_cockpit_snapshot(ops,as_of=cutoff)
    finance_snapshot=build_financial_snapshot(finance)
    strategy_snapshot=summarize_strategy(objectives,selected_kpis,initiatives,as_of=cutoff)
    queue=build_escalation_register(op_snapshot["risks"],actions,as_of=cutoff)
    escalation_summary=summarize_escalations(queue)
    active_actions=[r for r in actions if str(r.get("status","OPEN")).upper()!="CLOSED"]
    blocked=sum(str(r.get("status","")).upper()=="BLOCKED" for r in active_actions)
    overdue_actions=[]
    for row in active_actions:
        try:
            if date.fromisoformat(str(row.get("due_date","")))<cutoff:
                overdue_actions.append(dict(row))
        except ValueError:
            continue
    return {
        "period_start":start_date.isoformat(),"period_end":end_date.isoformat(),
        "as_of":cutoff.isoformat(),"operational_record_count":len(ops),
        "financial_record_count":len(finance),"operational":op_snapshot,
        "financial":finance_snapshot,"strategy":strategy_snapshot,
        "actions":{"total":len(actions),"active":len(active_actions),"blocked":blocked,
                   "overdue":len(overdue_actions),"overdue_rows":overdue_actions},
        "escalations":escalation_summary,"decision_queue":queue,
        "coverage":{
            "operations":bool(ops),"finance":bool(finance),
            "strategy":bool(objectives or selected_kpis or initiatives),
            "management_actions":bool(actions),
        },
        "management_attention_count":(
            escalation_summary["critical"]+escalation_summary["high"]
            +strategy_snapshot["off_track_kpis"]+strategy_snapshot["overdue_initiatives"]
            +blocked
        ),
    }
