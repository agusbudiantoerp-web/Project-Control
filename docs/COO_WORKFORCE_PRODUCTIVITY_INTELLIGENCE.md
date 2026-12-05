# COO Workforce Deployment & Productivity Intelligence

## Scope
- Daily workforce logs using pseudonymous employee codes, project, shift, contractor, trade, supervisor and work package.
- Work hours, productive hours, output quantity/unit, labor cost and evidence reference.
- Submitted/approved/rejected workflow; only approved records enter executive KPIs.
- Productivity per work package and output unit; labor cost totals remain separated by currency.

## Governance
- Additive tables in the isolated Enterprise Intelligence database.
- No changes to legacy Project Control database, operational records or existing pages.
- Avoid personal identity numbers and sensitive personal data; use internal pseudonymous codes.
- Enforces productive hours <= work hours, positive work hours, unique employee/shift/package log and valid dates.
- Output rates are only compared for matching work package and unit; no cross-unit aggregation.
- Management information only; it does not make staffing, payroll or disciplinary decisions.

## Validation
Dedicated pytest tests and CI compilation are added for this module.
