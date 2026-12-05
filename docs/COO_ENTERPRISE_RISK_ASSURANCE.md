# COO Enterprise Risk & Assurance

## Scope
An additive enterprise risk register for strategic, operational, financial, HSE, environmental, commercial, supply-chain, compliance and cyber risks. Captures owner, project/business unit, cause, consequence, likelihood, impact, response, treatment plan and due date.

## Scoring
Likelihood and impact use a 1–5 scale; product score bands are 1–4 LOW, 5–11 MEDIUM, 12–19 HIGH and 20–25 CRITICAL. This is a configurable management screening convention, not a calibrated risk model or legal classification.

## Review and assurance
Periodic reviews record reviewer, date, revised likelihood/impact, control-effectiveness assessment, evidence reference and notes. Risk history is append-only at the review level. Current treatment/status can be updated by authorized app users. Review records do not independently validate evidence.

## Data protection and limitations
Tables are additive in the isolated Enterprise Intelligence SQLite database. The module does not read or modify legacy `project_control.sqlite3`, existing project schedules, baselines, HSE source records or financial registers. Risk scores are not automatically mapped from other modules; manual ownership and review remain necessary. It is not a statutory risk register, audit opinion or assurance certification.
