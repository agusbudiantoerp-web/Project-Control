# COO Business Development & Investment Evaluation

## Purpose
This module manages a structured business-development pipeline for new markets, business expansion, contract bids, acquisitions, joint ventures and strategic partnerships. It records opportunity ownership, counterparties, commercial assumptions, stage changes and due-diligence evidence.

## Pipeline and screening indicators
Pipeline stages are LEAD, QUALIFICATION, FEASIBILITY, DUE_DILIGENCE, INVESTMENT_COMMITTEE, WON, LOST and ON_HOLD. Every stage transition is recorded with the actor, timestamp and rationale. The register calculates probability-weighted contract value, annual revenue and annual EBITDA, indicative EBITDA margin, capex-to-revenue ratio and a transparent screening score.

The screening score weights strategic fit 35%, probability 25%, inverse risk rating 20% and indicative EBITDA margin 20%. The margin contribution is capped at 40% for score normalization. These indicators support prioritization only; they are not an independent valuation, credit rating, forecast or automatic approval.

## Due diligence
Requirements can be recorded under market, technical, financial, legal, tax, HSE, ESG, operational, commercial and partner categories. Each item has an accountable owner, mandatory flag, status, evidence reference and review notes. Readiness is calculated from mandatory items marked SATISFIED or WAIVED. A WAIVED item remains explicitly visible and should carry an approved rationale; readiness does not certify the quality of the evidence.

## Currency and financial assumptions
Every opportunity has one currency. Pipeline totals are summarized separately by currency; the module does not apply foreign-exchange conversions or add unlike currencies. Values are user-entered estimates and must be reconciled against source documents and reviewed assumptions.

## Data safety
Tables are additive and created only in the isolated Enterprise Intelligence SQLite database (.project_control/enterprise_intelligence.sqlite3 or ENTERPRISE_INTELLIGENCE_DB). This module does not read or modify the legacy project_control.sqlite3 database, does not migrate existing tables and does not update operational source records.

## Governance limits
The module does not perform live market research, legal review, tax structuring, technical engineering, independent financial modeling or sanctions screening. Before investment committee consideration, validate market demand, contract terms, partner integrity, funding, tax, HSE/ESG, permitting, technical feasibility, downside scenarios and delegated authority. Stage labels and due-diligence readiness are management records, not formal authorization.
