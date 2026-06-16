# Mechways Staff Portal Guide

The Mechways ERP replaces the daily Excel tracker for clients, permits, design projects, payments, documents, deadlines, and notes. Daily staff should use `/portal/`. Django admin is now a separate **Mechways System Administration** area for superusers or users in the **Mechways System Admin** role.

## Roles

| Role | Daily access |
| --- | --- |
| Mechways Admin | Full portal management, invoices, payments, reports, imports, archive, restore, and safe delete |
| Mechways Manager | Manage clients, projects, invoices, payments, documents, reports, imports, assignments, archive, restore, and safe project delete |
| Mechways Accounting | Add/edit invoices and payments, reconcile payment CSV previews, and view reports |
| Mechways Architect / Engineer / Designer / Staff | View assigned work, update their own task progress, add notes, and upload related documents when allowed |
| Mechways System Admin | System maintenance access to Django admin; not needed for normal daily portal work |

In normal daily use, Admin and Manager users create and maintain company records. Design and engineering staff mainly work from **My Work**, where their assigned projects and tasks appear automatically.

The portal navigation changes by role:

- Admin/Manager users see the full portal, including clients, projects, invoices, payments, documents, reports, import, intake, staff workload, assignments, activity, and archive/restore tools.
- Accounting users land in payments and see invoice/payment/reporting tools plus read-only client/project context.
- Architect, Engineer, Designer, and Staff users land in **My Work** and see assigned projects, assigned tasks, related documents, notes, notifications, and their own task progress tools.

## Login

Sign in with a staff account and open `/portal/`. Logged-in staff are redirected there from the home page. Use **Log out** in the left navigation when finished.

## Dashboard

The dashboard summarizes:

- Active Projects
- Pending Payments
- Upcoming Deadlines
- Total Outstanding Balance
- Completed This Month
- Recent clients, projects, payments, and uploaded documents

Use the dashboard buttons for common work: **New Intake**, **Add Client**, **Add Project**, **Create Invoice**, **Add Payment**, **Upload Document**, **Open Reports**, **Import**, and **Open My Work**.

Use **New Intake**, **Add Client**, and **Add Project** for new Mechways customers and new projects. Use **Import** only for old historical Excel tracker records.

## My Work

Open **My Work** to see your assigned projects, assigned staff tasks, upcoming deadlines, overdue items, important work, notifications, recent project changes, uploaded documents, and completed tasks. Managers and Admins can review another staff member's workload using the staff selector.

Notifications appear when a new project or task is assigned, and when a project deadline is approaching.

## Activity Timeline

Project and client pages include an **Activity timeline** showing what happened, who did it, and when. The timeline records key portal work such as client/project saves, assignments, staff task updates, payments, document uploads, archive/restore actions, imports, report exports, and blocked delete attempts.

Managers can use the timeline to review staff progress without asking everyone to reconstruct updates from memory.

## Clients

Use **Clients** to search, add, or edit client records. Client details show contact information, notes, related projects, related payments, documents, and important dates. Use **Create Project for this Client** when starting a new permit or design job.

## New Intake

Use **New Intake** when a new customer and their first project arrive together. Enter the client details, then the first project details. The portal links them automatically and sends you to the project page where you can add a payment, upload documents, or add a follow-up task.

## Projects

Use **Projects** to track building permits, architectural design, structural design, mechanical HVAC and plumbing, electrical design, basement permits, custom houses, deck permits, side entrances, commercial permits, and project compliance work.

Project records include service category, project type, address, city, design stage, permit status, start date, deadline, total fee, paid amount, remaining balance, current status, assigned staff, and notes. Status and deadline badges highlight active, approved, completed, on-hold, due soon, overdue, and archived work. Project detail pages also show related invoices, payment history, uploaded documents, internal notes, assigned employees, and staff tasks.

Use **Create Invoice** from the project page when billing should be tied directly to that project.

## Invoices

Use **Invoices** to create and track client invoices before full payment automation is enabled. Each invoice is linked to one client and one project and includes invoice number, issue date, due date, subtotal, HST/tax, total, paid amount, balance, status, notes, and staff audit fields.

Invoice statuses are updated from payment records:

- **Draft** for invoices being prepared
- **Sent** when no payment has been recorded and the invoice is not overdue
- **Partially Paid** when some payment has been matched but a balance remains
- **Paid** when the balance reaches zero
- **Overdue** when an unpaid invoice is past its due date
- **Cancelled** remains cancelled until staff change it

Use **Download PDF** on an invoice to create a branded Mechways invoice PDF with client/project details, totals, balance, and placeholder payment instructions.

## Assign Staff

Admin and Manager users can assign staff when adding or editing a project. Assignments can be grouped by discipline:

- Architectural
- Structural
- Mechanical HVAC
- Plumbing
- Electrical
- Other

Use the requirements/notes box to explain what each person is responsible for. Assigned work appears on that employee's **My Work** page.

Managers can also create staff tasks from a project page. Task statuses are **Not Started**, **In Progress**, **Waiting**, and **Completed**. Staff can update tasks assigned to them; reassignment and financial/client administration remain manager-level work.

## Internal Project Comments

Use **Internal notes** on a project detail page for staff-only collaboration. These notes are not customer-facing. Assigned staff can add notes to their assigned projects, and Admin/Manager users can add notes to any project.

Mark a note as **Important** when it contains something staff should not miss, such as a permit condition, design concern, missing drawing, or client decision.

## Mentions

Type `@username` in an internal project note to notify that staff member. Example:

`Please review HVAC layout @ahmed`

The mentioned user will see a notification in **My Work**.

## Notifications

Notifications appear in **My Work** and the left navigation shows an unread count. Notifications are created for project assignments, staff task assignments, mentions, upcoming deadlines, and overdue tasks.

Use **Mark as read** after handling one notification, or **Mark all as read** after clearing the list.

## Payments

Use **Payments** to record transaction history. Select the project, review the remaining balance, enter payment date, amount, method, and notes, then save. Negative payments are blocked. Overpayments show a validation warning before saving.

When an invoice exists, select it while adding the payment. The ERP updates invoice paid amount, invoice balance, invoice status, and project balance together. Manual payments can include a payment reference such as cheque number, e-transfer reference, or bank memo.

The optional provider fields are for future Stripe/Square/bank integration planning only. Do not enter real gateway credentials in the portal.

Invoice PDF payment instructions come from the `MECHWAYS_INVOICE_PAYMENT_INSTRUCTIONS` environment setting. Update it before sending real invoices so e-transfer email, cheque wording, bank transfer wording, and payment terms are correct.

## Payment Reconciliation

Accounting can use **Reconcile CSV** to preview bank or e-transfer records. Required CSV columns are:

- date
- amount
- payer/reference
- notes
- method

The preview may suggest possible invoice matches, but it does not apply unmatched payments automatically. Staff must confirm and enter/match payments manually.

Payment history is protected. Do not delete financial records unless a trusted Admin has confirmed the business reason.

## Documents

Use **Documents** to upload drawings, permits, contracts, invoices, site photos, and other project files. Each upload stores its category, upload date, uploader, and related project or client where possible. Project detail pages show linked documents with view/download links.

## Reports

Use **Reports** for Excel/PDF exports. Filters include date range, client, city, service category, project status, permit status, unpaid balance only, and include archived. Reports now include invoice status, unpaid invoices, overdue invoices, outstanding balances, and invoice fields in exports. Reports help with review meetings, but they are not full backups.

## Excel Import

Managers can open **Import**, download the template, upload the existing tracker, and choose **Preview Import**. Preview checks the workbook and shows errors/warnings before anything is saved. Do not use Import for daily new work; use **New Intake**, **Add Client**, or **Add Project** instead.

Use **First Time Migration Import** for the one-time Excel to ERP migration test. The preview shows total rows, detected clients/projects/payments/invoices, duplicate warnings, invalid rows, and missing-data warnings. Each saved import creates an import batch so a Mechways System Admin can undo the latest test import without touching unrelated records.

The importer also auto-detects the real **Mechways Legacy Tracker** format. Staff do not need to edit the old Excel file. The expected legacy columns are Row number, Date, Project Name, City, Client, Phone, Ref, A, S, M, E, Type, Help, Team, Status, P, second Date, PV, P1, P2, CF, P3, P4, BAL, Due Now, and final Status.

Legacy tracker mapping:

| Legacy column | ERP use |
| --- | --- |
| Client, Phone | Client name and phone |
| Project Name | Project name and project address |
| City | Project city |
| Ref | Referral/source note |
| A, S, M, E | Architectural, structural, mechanical, and electrical staff assignments when initials match users |
| Type | Project type/service category |
| Help, Team | Imported into project notes |
| Status | Old workflow/payment status code |
| PV | Project value / total fee |
| P1, P2, P3, P4 | Imported payments. Negative values are allowed for old city-fee adjustments. |
| CF | City fees note, separate from project value |
| BAL | Old tracker balance used for comparison |

Legacy status codes:

| Code | Meaning |
| --- | --- |
| `$P` | Initial payment pending |
| `N` | New payment received / project started |
| blank | Submitted to city |
| `R` | Revision |
| `$` | Final payment due |
| `C` | Completed / payment completed |

If staff initials do not match an existing ERP user, the import continues and shows an “Unknown staff initials” warning. Admin can assign those projects later. If ERP calculated balance does not match old `BAL`, the import continues and shows a balance mismatch warning for review.

Supported tracker columns include Client Name, Phone, Email, Address, City, Project Name, Project Type, Service Category, Start Date, Deadline, Total Fee, Paid Amount, Balance, Payment Date, Payment Method, Payment Reference, Notes, Status, Permit Status, Invoice Number, Invoice Date, Invoice Due Date, Subtotal, Tax, Total, and Invoice Status.

Common import issues:

- Missing Client Name or Project Name
- Invalid date formats
- Negative or invalid payment amounts
- Duplicate clients or projects in the workbook
- Duplicate invoice numbers or payment references
- Status, permit status, service category, or payment method values that do not match the portal choices

A sample workbook is available at `docs/mechways_import_template.xlsx`.

## Data Quality

Open **Data Quality** from the portal navigation or Reports page before importing real records or presenting a demo. It highlights clients missing phone/email, duplicate names, projects missing clients, city, deadline, assigned staff, service type, status, or total fee; payments not matched to invoices; overdue invoices; invoice/payment mismatches; negative balances/overpayments; archived projects with unpaid balances; demo records; and documents not linked to a client/project.

## Demo Data

Demo records are opt-in only and are marked with the `Demo ` prefix. Do not mix demo records with production data unless Mechways explicitly wants review examples in that environment. Back up the database and media folder before removing demo records. A System Admin can remove only demo-created records with `python manage.py remove_mechways_demo_data --confirm`.

## Archive And Delete Rules

Archive records that should leave daily lists but remain preserved for history and reports.

- Projects with payments, documents, workflow history, or important status cannot be permanently deleted. Archive them instead.
- Empty projects can be permanently deleted by Admin/Manager users.
- Clients with projects cannot be permanently deleted. Archive them instead.
- Only Mechways Admin can permanently delete an empty client.
- Archived records are hidden from normal lists unless **include archived** is selected.
- Admin/Manager users can restore archived clients and projects.

## Common Mistakes

- Do not use report exports as backups.
- Do not store real production data in a demo environment.
- Do not create duplicate clients when one already exists. Search first.
- Do not add a payment to the wrong project. Check client, address, and remaining balance in the selector.
- Do not use Django admin for daily tracking unless you are an Admin/developer handling backend maintenance.

## Django Admin

Django admin remains available for developers/Admin users to manage backend records, users, groups, permissions, and troubleshooting. Regular staff should use `/portal/` for daily Mechways work.
