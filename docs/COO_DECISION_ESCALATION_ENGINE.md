# COO Decision & Escalation Engine

## Purpose
Provide a deterministic, transparent management queue that ranks source exceptions and active corrective actions for executive review.

## Inputs
- Source exceptions from the selected Enterprise Intelligence project/portfolio and reporting period.
- Active management actions from the isolated COO action register.
- Reporting-period end date as the as-of date for overdue logic.

## Escalation rules
- **Critical:** critical HSE findings, environmental non-compliance, or an active Critical-priority action.
- **High:** at-risk/past-due source exception, blocked action, or overdue action.
- **Medium:** inventory below reorder point, action due within three days, or another exception requiring owner/impact review.
- Linked active actions are surfaced with their owner, due date and status. Closed actions are not treated as active links.
- Source exceptions without an active linked action are flagged for assignment.

## Outputs
Prioritized queue, recommended management decision, accountable owner, due date, linked action ID/status, severity summary, and CSV export.

## Safety and governance
This is deterministic decision support, not autonomous decision-making. It does not alter source records, action statuses, schedules, baselines, costs, procurement approvals, HSE submissions or project controls. Managers retain authority for approvals and execution. Rules are explicit and test-covered; thresholds should be calibrated to company policy and contract obligations before production use.
