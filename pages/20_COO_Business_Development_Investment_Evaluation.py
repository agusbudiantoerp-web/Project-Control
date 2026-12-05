"""COO Business Development & Investment Evaluation workspace."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.business_development import (
    DD_CATEGORIES, DD_STATUSES, OPPORTUNITY_TYPES, STAGES,
    add_due_diligence_item, create_opportunity, due_diligence_summary,
    list_opportunities, list_stage_history, pipeline_summary,
    update_due_diligence_item, update_opportunity,
)
from enterprise_intelligence.store import get_database_path

st.set_page_config(page_title="COO Business Development & Investment Evaluation", page_icon="🤝", layout="wide")
require_access()
st.title("COO Business Development & Investment Evaluation")
st.caption("Business opportunity pipeline, commercial screening, investment indicators and due-diligence readiness.")
st.info(
    "Decision-support workspace. Probability-weighted values are pipeline estimates, not booked revenue or guaranteed outcomes. "
    "Financial figures remain separated by currency. All assumptions and evidence references require management validation."
)

all_rows = list_opportunities()
summary = pipeline_summary(all_rows)
k1, k2, k3, k4 = st.columns(4)
k1.metric("Business opportunities", summary["opportunities"])
k2.metric("Active pipeline", summary["active_pipeline"])
k3.metric("Mandatory DD gaps", summary["due_diligence_gaps"])
k4.metric("Currencies tracked", len(summary["by_currency"]))

st.subheader("Probability-weighted pipeline by currency")
if summary["by_currency"]:
    st.dataframe(pd.DataFrame(summary["by_currency"]), use_container_width=True, hide_index=True)
else:
    st.caption("No pipeline records yet.")
st.caption("Amounts are never added across currencies; use the currency field when comparing pipeline value.")

with st.expander("Register a new business opportunity", expanded=not bool(all_rows)):
    with st.form("coo_bd_create_opportunity"):
        c1, c2, c3 = st.columns(3)
        code = c1.text_input("Opportunity code", placeholder="BD-2027-001")
        title = c2.text_input("Opportunity title")
        kind = c3.selectbox("Opportunity type", sorted(OPPORTUNITY_TYPES))
        c4, c5, c6 = st.columns(3)
        unit = c4.text_input("Business unit", placeholder="Mining / Construction / EPC")
        market = c5.text_input("Market / geography", placeholder="East Kalimantan / Indonesia")
        counterparty = c6.text_input("Counterparty / client")
        c7, c8, c9 = st.columns(3)
        owner = c7.text_input("Accountable owner")
        source = c8.text_input("Lead source")
        currency = c9.selectbox("Currency", ["IDR", "USD", "AUD", "SGD", "EUR", "SAR", "AED"])
        c10, c11, c12 = st.columns(3)
        contract_value = c10.number_input("Estimated contract / deal value", min_value=0.0, value=0.0, step=100_000_000.0)
        annual_revenue = c11.number_input("Expected annual revenue", min_value=0.0, value=0.0, step=100_000_000.0)
        capex = c12.number_input("Estimated capex / investment", min_value=0.0, value=0.0, step=100_000_000.0)
        c13, c14, c15 = st.columns(3)
        annual_ebitda = c13.number_input("Expected annual EBITDA (may be negative)", value=0.0, step=50_000_000.0)
        probability = c14.slider("Win / close probability (%)", 0, 100, 10)
        decision_date = c15.date_input("Target decision date", value=date.today())
        c16, c17, c18 = st.columns(3)
        strategic_fit = c16.select_slider("Strategic fit (1–5)", options=[1, 2, 3, 4, 5], value=3)
        risk = c17.select_slider("Risk rating (1–5)", options=[1, 2, 3, 4, 5], value=3)
        initial_stage = c18.selectbox("Initial pipeline stage", sorted(STAGES), index=sorted(STAGES).index("LEAD"))
        notes = st.text_area("Business case, assumptions and initial qualification notes")
        if st.form_submit_button("Save business opportunity"):
            try:
                create_opportunity(
                    opportunity_code=code, title=title, opportunity_type=kind,
                    business_unit=unit, market=market, counterparty=counterparty,
                    owner=owner, source=source, currency=currency,
                    estimated_contract_value=contract_value,
                    expected_revenue_annual=annual_revenue, estimated_capex=capex,
                    expected_ebitda_annual=annual_ebitda, probability_pct=probability,
                    target_decision_date=decision_date.isoformat(),
                    strategic_fit=strategic_fit, risk_rating=risk, stage=initial_stage,
                    notes=notes,
                )
                st.success("Opportunity registered in the isolated Enterprise Intelligence database.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not register opportunity: {exc}")

st.divider()
st.subheader("Business development pipeline")
currencies = sorted({r["currency"] for r in all_rows})
units = sorted({r["business_unit"] for r in all_rows})
f1, f2, f3 = st.columns(3)
currency_filter = f1.selectbox("Currency filter", ["ALL"] + currencies)
unit_filter = f2.selectbox("Business unit filter", ["ALL"] + units)
stage_filter = f3.selectbox("Stage filter", ["ALL"] + sorted(STAGES))
visible = [r for r in all_rows
           if (currency_filter == "ALL" or r["currency"] == currency_filter)
           and (unit_filter == "ALL" or r["business_unit"] == unit_filter)
           and (stage_filter == "ALL" or r["stage"] == stage_filter)]
if visible:
    display = pd.DataFrame([{
        "Code": r["opportunity_code"], "Opportunity": r["title"], "Type": r["opportunity_type"],
        "Business unit": r["business_unit"], "Market": r["market"], "Counterparty": r["counterparty"],
        "Currency": r["currency"], "Contract / deal value": r["estimated_contract_value"],
        "Probability (%)": r["probability_pct"],
        "Weighted contract value": round(r["probability_weighted_contract_value"], 2),
        "Annual revenue": r["expected_revenue_annual"], "Annual EBITDA": r["expected_ebitda_annual"],
        "EBITDA margin (%)": None if r["indicative_ebitda_margin_pct"] is None else round(r["indicative_ebitda_margin_pct"], 2),
        "Capex": r["estimated_capex"], "Strategic fit": r["strategic_fit"], "Risk": r["risk_rating"],
        "Screening score": r["screening_score"], "DD readiness (%)": r["dd_readiness_pct"],
        "Outstanding mandatory DD": r["dd_outstanding_mandatory"], "Decision date": r["target_decision_date"],
        "Owner": r["owner"], "Stage": r["stage"],
    } for r in visible])
    st.dataframe(display, use_container_width=True, hide_index=True)
    st.download_button("Export filtered business pipeline", display.to_csv(index=False).encode("utf-8-sig"),
                       "coo_business_development_pipeline.csv", "text/csv")
else:
    st.info("No opportunities match the selected filters.")

if all_rows:
    st.divider()
    st.subheader("Opportunity management, due diligence and stage history")
    options = {f'{r["opportunity_code"]} — {r["title"]} [{r["stage"]}]': r for r in all_rows}
    selected_label = st.selectbox("Select opportunity", list(options))
    selected = options[selected_label]
    st.markdown(f'**{selected["title"]}** · {selected["business_unit"]} · {selected["market"]} · {selected["currency"]}')
    st.caption(
        f'Probability-weighted contract value: {selected["probability_weighted_contract_value"]:,.2f} {selected["currency"]} · '
        f'Screening score: {selected["screening_score"]}/100'
    )
    tabs = st.tabs(["Update pipeline", "Due diligence register", "Stage history"])
    with tabs[0]:
        with st.form("coo_bd_update_opportunity"):
            c1, c2, c3 = st.columns(3)
            new_stage = c1.selectbox("Pipeline stage", sorted(STAGES), index=sorted(STAGES).index(selected["stage"]))
            new_owner = c2.text_input("Accountable owner", value=selected["owner"])
            new_probability = c3.slider("Probability (%)", 0, 100, int(selected["probability_pct"]))
            c4, c5, c6 = st.columns(3)
            new_fit = c4.select_slider("Strategic fit", options=[1, 2, 3, 4, 5], value=int(selected["strategic_fit"]))
            new_risk = c5.select_slider("Risk rating", options=[1, 2, 3, 4, 5], value=int(selected["risk_rating"]))
            new_decision_date = c6.date_input("Target decision date", value=date.fromisoformat(selected["target_decision_date"]))
            c7, c8, c9 = st.columns(3)
            new_contract = c7.number_input("Estimated deal value", min_value=0.0, value=float(selected["estimated_contract_value"]))
            new_revenue = c8.number_input("Expected annual revenue", min_value=0.0, value=float(selected["expected_revenue_annual"]))
            new_capex = c9.number_input("Estimated capex", min_value=0.0, value=float(selected["estimated_capex"]))
            new_ebitda = st.number_input("Expected annual EBITDA", value=float(selected["expected_ebitda_annual"]))
            new_notes = st.text_area("Updated notes", value=selected["notes"])
            actor = st.text_input("Updated by / accountable person", value=selected["owner"])
            rationale = st.text_area("Reason for stage change / update")
            if st.form_submit_button("Save opportunity update"):
                try:
                    update_opportunity(
                        selected["id"], changed_by=actor, rationale=rationale,
                        stage=new_stage, owner=new_owner, probability_pct=new_probability,
                        strategic_fit=new_fit, risk_rating=new_risk,
                        target_decision_date=new_decision_date.isoformat(),
                        estimated_contract_value=new_contract,
                        expected_revenue_annual=new_revenue, estimated_capex=new_capex,
                        expected_ebitda_annual=new_ebitda, notes=new_notes,
                    )
                    st.success("Opportunity update saved; stage changes are recorded in history.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not update opportunity: {exc}")
    with tabs[1]:
        dd = due_diligence_summary(selected["id"])
        d1, d2, d3 = st.columns(3)
        d1.metric("Mandatory checks", dd["dd_mandatory"])
        d2.metric("Satisfied / waived", dd["dd_satisfied_or_waived"])
        d3.metric("Readiness", "—" if dd["dd_readiness_pct"] is None else f'{dd["dd_readiness_pct"]:.1f}%')
        if dd["dd_items"]:
            st.dataframe(pd.DataFrame([{
                "ID": item["id"], "Category": item["category"], "Requirement": item["requirement"],
                "Mandatory": bool(item["mandatory"]), "Status": item["status"], "Owner": item["owner"],
                "Evidence": item["evidence_reference"], "Notes": item["notes"],
            } for item in dd["dd_items"]]), use_container_width=True, hide_index=True)
            item_map = {f'#{item["id"]} — {item["category"]}: {item["requirement"]} [{item["status"]}]': item for item in dd["dd_items"]}
            with st.form("coo_bd_update_dd"):
                chosen_item = st.selectbox("Due diligence item", list(item_map))
                chosen = item_map[chosen_item]
                dd_status = st.selectbox("Review status", sorted(DD_STATUSES), index=sorted(DD_STATUSES).index(chosen["status"]))
                dd_owner = st.text_input("Review owner", value=chosen["owner"])
                evidence = st.text_input("Evidence reference", value=chosen["evidence_reference"])
                dd_notes = st.text_area("Review notes", value=chosen["notes"])
                if st.form_submit_button("Update due diligence item"):
                    try:
                        update_due_diligence_item(chosen["id"], status=dd_status, owner=dd_owner,
                                                  evidence_reference=evidence, notes=dd_notes)
                        st.success("Due diligence item updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not update due diligence item: {exc}")
        else:
            st.caption("No due-diligence checks registered for this opportunity.")
        with st.form("coo_bd_add_dd"):
            c1, c2 = st.columns(2)
            category = c1.selectbox("Due diligence category", sorted(DD_CATEGORIES))
            requirement = c2.text_input("Required check / deliverable")
            c3, c4 = st.columns(2)
            dd_owner = c3.text_input("Responsible reviewer")
            mandatory = c4.checkbox("Mandatory for investment review", value=True)
            evidence = st.text_input("Initial evidence reference")
            dd_notes = st.text_area("Scope / review notes")
            if st.form_submit_button("Add due diligence requirement"):
                try:
                    add_due_diligence_item(opportunity_id=selected["id"], category=category,
                                           requirement=requirement, owner=dd_owner, mandatory=mandatory,
                                           evidence_reference=evidence, notes=dd_notes)
                    st.success("Due diligence requirement added.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not add due diligence requirement: {exc}")
    with tabs[2]:
        history = list_stage_history(selected["id"])
        if history:
            st.dataframe(pd.DataFrame(history), use_container_width=True, hide_index=True)
        else:
            st.caption("No stage history available.")

st.markdown("""
**Screening score / 100:** strategic fit 35%, probability 25%, inverse risk rating 20%, indicative EBITDA margin 20%.
This is a transparent pipeline prioritization aid only. It does not replace market validation, technical feasibility,
legal and tax review, HSE/ESG assessment, financing review, independent valuation or delegated investment approval.
""")
st.caption(f"Isolated data store: {get_database_path()} · No writes to the legacy Project Control database.")
