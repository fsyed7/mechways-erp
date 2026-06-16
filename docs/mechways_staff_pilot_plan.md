# Mechways ERP Staff Pilot Plan

Use this plan for the first week of company testing before replacing the Excel tracker.

## Before Day 1

- Confirm demo data has been removed from the production/test database unless this is a training copy.
- Run `python manage.py mechways_diagnostics`.
- Back up the database and media folder.
- Create staff accounts and assign roles.
- Prepare a copy of the real Excel tracker for migration testing.

## Day 1: Login, Clients, and Projects

- Each staff member logs in.
- Admin/Manager confirms staff land on the correct portal page.
- Create one real test client manually.
- Create one real test project manually.
- Confirm client/project search works.
- Record confusing labels or missing fields.

## Day 2: Assignments, Tasks, and Documents

- Admin/Manager assigns one project to an architect/engineer/designer.
- Create project tasks by discipline.
- Assigned staff opens My Work and confirms only their work is shown.
- Upload a drawing, permit, invoice, or site photo.
- Add an internal comment/note.

## Day 3: Invoices and Payments

- Create a test invoice from a project.
- Download the invoice PDF.
- Add a payment linked to the invoice.
- Confirm project balance and invoice balance update correctly.
- Accounting reviews payment history and reports.

## Day 4: Reports and Data Quality

- Review the dashboard and reports.
- Export Excel/PDF reports.
- Open the data quality page.
- Review missing phone/email, missing deadlines, unassigned projects, balance warnings, and demo-data warnings.

## Day 5: Feedback and Fixes

- Collect feedback from each role.
- Review the feedback template responses.
- Confirm whether Excel import, manual intake, invoices, payments, and reports match the real Mechways workflow.
- Decide what must be fixed before production sign-off.

## Pilot Success Criteria

- Staff can log in without admin help.
- Admin/Manager can create clients/projects and assign staff.
- Engineers/design staff can see My Work and update assigned work.
- Accounting can create invoices/payments and verify balances.
- Reports match expected Excel totals.
- Data quality issues are understood and either fixed or accepted.
