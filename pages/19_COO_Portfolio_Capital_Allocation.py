"""COO portfolio screening and capital allocation scenario workspace."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.capital_allocation import (
    ALLOCATION_STATUSES, STATUSES, allocate_opportunity, create_opportunity,
    create_scenario, list_opportunities, list_scenarios, scenario_summary,
    update_allocation_status,
)
from enterprise_intelligence.store import get_database_path

st.set_page_config(page_title="COO Portfolio & Capital Allocation", page_icon="🏗️", layout="wide")
require_access()
st.title("COO Portfolio & Capital Allocation Intelligence")
st.caption("Portfolio screening, capital efficiency, strategic fit and budget-constrained allocation scenarios.")
st.info(
    "This workspace is management decision support. NPV, IRR, payback and priority scores depend on submitted assumptions; "
    "they are not forecasts, investment guarantees or automatic capital approvals. Compare and allocate only within the same currency."
)

all_rows = list_opportunities()
currencies = sorted({r["currency"] for r in all_rows})
currency = st.selectbox("Currency lens (currencies are never combined)", ["ALL"] + currencies)
rows = [r for r in all_rows if currency == "ALL" or r["currency"] == currency]
units = sorted({r["business_unit"] for r in rows})
unit_filter = st.selectbox("Business unit", ["ALL"] + units)
status_filter = st.selectbox("Opportunity status", ["ALL"] + sorted(STATUSES))
visible = [r for r in rows if (unit_filter == "ALL" or r["business_unit"] == unit_filter)
           and (status_filter == "ALL" or r["status"] == status_filter)]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Opportunities", len(visible))
m2.metric("Financially viable", sum(bool(r["financially_viable"]) for r in visible))
m3.metric("Positive NPV", sum(r["npv"] > 0 for r in visible))
m4.metric("Currencies in portfolio", len({r["currency"] for r in all_rows}))
st.subheader("Portfolio screening matrix")
if visible:
    table = pd.DataFrame([{
        "Code": r["opportunity_code"], "Opportunity": r["title"], "Business unit": r["business_unit"],
        "Currency": r["currency"], "Capex": r["capex"], "NPV": round(r["npv"], 2),
        "IRR (%)": None if r["irr_pct"] is None else round(r["irr_pct"], 2),
        "Payback (years)": None if r["payback_years"] is None else round(r["payback_years"], 2),
        "PI": round(r["profitability_index"], 3), "Strategic fit (1–5)": r["strategic_fit"],
        "Risk (1–5)": r["risk_rating"], "Readiness (1–5)": r["readiness"],
        "Priority score / 100": r["priority_score"], "Status": r["status"],
    } for r in visible]).sort_values(["Currency", "Priority score / 100"], ascending=[True, False])
    st.dataframe(table, use_container_width=True, hide_index=True)
    st.download_button("Export portfolio screening", table.to_csv(index=False).encode("utf-8-sig"),
                       "coo_portfolio_screening.csv", "text/csv")
else:
    st.info("Belum ada peluang modal yang sesuai filter. Tambahkan peluang pertama di bawah.")

with st.expander("Register capital opportunity", expanded=not bool(all_rows)):
    with st.form("capital_opportunity_form"):
        c1, c2 = st.columns(2)
        code = c1.text_input("Opportunity code")
        title = c2.text_input("Opportunity title")
        business_unit = c1.text_input("Business unit")
        owner = c2.text_input("Accountable owner")
        curr = c1.text_input("Currency (e.g. IDR / USD)", value="IDR")
        capex = c2.number_input("Initial capex", min_value=0.01, value=1_000_000_000.0, step=100_000_000.0)
        discount = c1.number_input("Discount rate (%)", min_value=0.0, max_value=100.0, value=12.0, step=0.5)
        cashflows_text = c2.text_input("Annual net cash inflows, comma-separated", value="500000000,600000000,700000000")
        fit = c1.select_slider("Strategic fit (1–5)", options=[1, 2, 3, 4, 5], value=4)
        risk = c2.select_slider("Risk rating (1–5)", options=[1, 2, 3, 4, 5], value=3)
        readiness = c1.select_slider("Execution readiness (1–5)", options=[1, 2, 3, 4, 5], value=3)
        opportunity_status = c2.selectbox("Initial status", sorted(STATUSES))
        description = st.text_area("Business case / assumptions")
        submitted = st.form_submit_button("Save capital opportunity")
        if submitted:
            try:
                flows = [float(v.strip()) for v in cashflows_text.split(",") if v.strip()]
                create_opportunity(
                    opportunity_code=code, business_unit=business_unit, title=title, owner=owner,
                    currency=curr, capex=capex, discount_rate_pct=discount, annual_cashflows=flows,
                    strategic_fit=fit, risk_rating=risk, readiness=readiness,
                    description=description, status=opportunity_status,
                )
                st.success("Capital opportunity saved to the isolated Enterprise Intelligence database.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save opportunity: {exc}")

st.divider()
st.subheader("Capital allocation scenarios")
scenarios = list_scenarios()
with st.expander("Create budget scenario", expanded=not bool(scenarios)):
    with st.form("capital_scenario_form"):
        s1, s2 = st.columns(2)
        scenario_code = s1.text_input("Scenario code")
        scenario_title = s2.text_input("Scenario title")
        scenario_currency = s1.text_input("Scenario currency", value="IDR")
        budget = s2.number_input("Available capital budget", min_value=0.0, value=5_000_000_000.0, step=100_000_000.0)
        scenario_owner = s1.text_input("Scenario owner")
        scenario_notes = st.text_area("Planning assumptions / notes")
        if st.form_submit_button("Create scenario"):
            try:
                create_scenario(scenario_code=scenario_code, title=scenario_title, currency=scenario_currency,
                                budget=budget, owner=scenario_owner, notes=scenario_notes)
                st.success("Capital scenario created.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not create scenario: {exc}")

if scenarios:
    scenario_labels = {f'{s["scenario_code"]} — {s["title"]} ({s["currency"]})': s for s in scenarios}
    selected_label = st.selectbox("Select allocation scenario", list(scenario_labels))
    selected_scenario = scenario_labels[selected_label]
    summary = scenario_summary(selected_scenario["id"])
    a, b, c, d = st.columns(4)
    a.metric("Budget", f'{summary["budget"]:,.2f} {summary["currency"]}')
    b.metric("Approved", f'{summary["approved_allocations"]:,.2f} {summary["currency"]}')
    c.metric("Remaining", f'{summary["remaining_budget"]:,.2f} {summary["currency"]}')
    d.metric("Utilization", f'{summary["budget_utilization_pct"]:.1f}%')
    st.progress(min(max(summary["budget_utilization_pct"] / 100, 0.0), 1.0))
    st.caption("Draft allocations are visible separately and do not consume approved budget until approved.")
    matching = [r for r in all_rows if r["currency"] == selected_scenario["currency"] and r["status"] not in {"CANCELLED", "DEFERRED"}]
    already = {a["opportunity_id"] for a in summary["allocations"]}
    available = [r for r in matching if r["id"] not in already]
    if available:
        with st.form("capital_allocation_form"):
            labels = {f'{r["opportunity_code"]} — {r["title"]}': r for r in available}
            selected_opportunity = st.selectbox("Opportunity (same currency only)", list(labels))
            amount = st.number_input("Proposed allocation amount", min_value=0.01, value=float(labels[selected_opportunity]["capex"]), step=100_000_000.0)
            allocation_status = st.selectbox("Allocation state", ["DRAFT", "APPROVED", "DEFERRED"])
            rationale = st.text_area("Allocation rationale / conditions")
            if st.form_submit_button("Add allocation to scenario"):
                try:
                    allocate_opportunity(scenario_id=selected_scenario["id"], opportunity_id=labels[selected_opportunity]["id"],
                                         proposed_amount=amount, status=allocation_status, rationale=rationale)
                    st.success("Allocation added.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not add allocation: {exc}")
    else:
        st.caption("No unallocated opportunities with a matching currency. Register another opportunity or select a different scenario.")
    if summary["allocations"]:
        st.markdown("**Scenario allocation register**")
        st.dataframe(pd.DataFrame(summary["allocations"]), use_container_width=True, hide_index=True)
        changeable = [a for a in summary["allocations"]]
        allocation_labels = {f'#{a["id"]} — {a["opportunity_code"]} ({a["status"]})': a for a in changeable}
        with st.form("allocation_status_form"):
            chosen = st.selectbox("Allocation to update", list(allocation_labels))
            new_status = st.selectbox("New allocation state", sorted(ALLOCATION_STATUSES))
            new_rationale = st.text_area("Updated rationale")
            if st.form_submit_button("Update allocation state"):
                try:
                    update_allocation_status(allocation_labels[chosen]["id"], status=new_status, rationale=new_rationale)
                    st.success("Allocation state updated.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not update allocation: {exc}")

st.markdown("""
**Priority score / 100:** strategic fit 35%, execution readiness 25%, risk control 20%, positive NPV and PI 20%.
The score is a transparent screening aid, not a substitute for technical due diligence, legal/HSE review,
funding constraints, delegated authority or formal investment committee approval.
""")
st.caption(f"Isolated data store: {get_database_path()} · No writes to the legacy Project Control database.")
