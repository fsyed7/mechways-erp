# Mechways Company Review Checklist

Use this checklist when Mechways reviews the ERP with real or realistic test data.

## Admin / Manager

- Log in and confirm you land on the Dashboard.
- Create a new intake with one client and one project.
- Assign staff by discipline from the project edit page.
- Create a staff task and confirm the employee sees it in My Work.
- Add an internal comment and mention another staff user with `@username`.
- Upload a project document and confirm it appears on project/client detail.
- Archive and restore a test project.
- Open Data Quality and review missing/invalid data warnings.

## Accounting

- Confirm Accounting lands on Payments.
- Create an invoice from a project.
- Download the invoice PDF and review payment instructions.
- Add a payment linked to the invoice.
- Confirm invoice paid amount, invoice balance, invoice status, and project balance update.
- Preview a payment reconciliation CSV.
- Export reports to Excel and PDF.

## Architect / Engineer / Designer

- Confirm technical staff land on My Work.
- Confirm they see only assigned projects and assigned tasks.
- Update their own task progress.
- Add an internal note to an assigned project.
- Upload an allowed project document.
- Confirm they cannot open invoices, payments, import, or delete/archive actions.

## Excel Import

- Download the sample template from Import.
- Upload a copy of the old tracker.
- Confirm Preview shows clients, projects, invoices, payments, invalid rows, and duplicate warnings.
- Confirm invalid rows have row numbers and are not imported silently.
- Confirm duplicate client/project/invoice/payment-reference warnings make sense.
- Import only after errors are fixed.

## Invoice And Payment

- Verify invoice number format.
- Confirm subtotal, HST/tax, total, amount paid, and balance.
- Confirm statuses: Draft, Sent, Partially Paid, Paid, Overdue, Cancelled.
- Confirm payment instructions are correct for e-transfer, cheque, and bank transfer.
- Confirm overpayments show a validation warning.

## Reports And Balances

- Compare project total fee, paid amount, and remaining balance against a known Excel record.
- Compare invoice total, amount paid, and balance against accounting records.
- Confirm unpaid/overdue invoices appear in reports.
- Confirm archived projects are excluded unless Include archived is selected.

## Questions Before Production

- What exact payment instructions should appear on invoices?
- What HST/tax rules should be applied by default?
- Should invoice numbering follow an accounting standard?
- Which staff roles are allowed to upload documents?
- Which staff roles can see financial summaries?
- What historical Excel columns differ from the sample template?
- What backup schedule is required for database and media files?
- Who should be in the Mechways System Admin role?

## Demo Data Safety

Demo data is opt-in only:

`python manage.py create_mechways_demo_data --owner USERNAME --confirm`

Demo clients and projects are marked with the `Demo ` prefix and notes saying they are review records. Do not run the command in production unless Mechways intentionally wants demo records there.

To remove demo data safely, use Django admin or a controlled database script after confirming no real records are linked to demo clients/projects. Back up the database and media folder first.
