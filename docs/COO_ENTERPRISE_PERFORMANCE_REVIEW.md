# COO Enterprise Performance Review & Board Pack

## Purpose
A read-only management review layer combining the existing operations, procurement, HSE, commercial, finance, strategy, management-action and escalation registers.

## Scope and calculations
- Operational records and financial records are filtered to the selected inclusive reporting period.
- Strategy KPI measurements are included when their measurement period overlaps the selected period.
- Objectives and initiatives remain portfolio-wide because their register does not assign a project ID.
- Active, overdue and blocked management actions are summarized; the decision queue reuses the existing deterministic escalation engine.
- Financial results retain each source currency. There is no implicit FX conversion or cross-currency consolidation.
- Management attention count is a transparent count of high/critical escalations, off-track KPIs, overdue initiatives and blocked actions. It is a review workload indicator, not a probability or risk score.

## Data safety
This engine reads the existing Enterprise Intelligence APIs and does not create or modify records. It does not write to the legacy Project Control database, alter operational data, approve budgets, close actions or execute decisions. It does not create another data store.

## Interpretation and limitations
Missing records are shown as missing evidence, not as zero performance, compliance or achievement. Manual financial records must be reconciled to approved finance, ERP, bank and contract sources. Strategic objectives and initiatives are portfolio-wide until a project-level relationship is explicitly modeled. This is a management review pack, not statutory financial reporting or an assurance opinion.
