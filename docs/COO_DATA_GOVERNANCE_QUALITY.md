# COO Data Governance & Quality Intelligence

## Purpose
A read-only diagnostic layer that assesses completeness, date/numeric validity, and possible duplicate records across Enterprise Intelligence operational, finance, strategy KPI, initiative and management-action registers.

## Indicators
- Register-level record counts, completeness and a transparent screening score.
- Missing required fields, invalid dates, reversed KPI periods and non-finite numeric values.
- Possible duplicate candidates for operational and financial records.
- Severity-filtered findings and CSV exports.

## Data protection
The engine reads existing Enterprise Intelligence APIs and never edits or deletes source rows. It does not access or modify the legacy `project_control.sqlite3`, existing project pages, operational schedules, cost baselines or financial source systems. It introduces no database tables and requires no migration.

## Interpretation and limitations
Possible duplicates are review candidates, not proven duplicates. Required-field rules are screening rules and may need adjustment to approved business definitions. Scores are not audit opinions, compliance certifications or measures of business performance. Empty registers are labeled NO DATA, never a passing score. Finance data is not FX-converted. The actor/source lineage and ERP/bank evidence are not inferred where the current schemas do not store them.
