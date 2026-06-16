# Mechways Project Management Customization

This customization extends DjangoCRM instead of replacing it. The existing
authentication, staff permissions, admin pages, tasks, CRM records, and generic
file attachments remain in use.

## Data mapping

| Existing DjangoCRM model | Mechways use |
| --- | --- |
| `crm.Company` | Client / Customer |
| `crm.Contact` | Client contact |
| `crm.Deal` | Permit, architectural, structural, mechanical, or electrical project |
| `crm.Payment` | Transaction history |
| `tasks.Task` | Project task / follow-up |
| `common.TheFile` | Documents, drawings, and permits attached to a project |

## PostgreSQL setup

Set these environment variables before migrating or starting Django:

```text
POSTGRES_DB=mechways_crm
POSTGRES_USER=mechways_crm
POSTGRES_PASSWORD=<your-password>
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

Then run:

```text
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Tests use a local SQLite database automatically.

## Legacy workbook import

Create an Excel workbook with three sheets:

- `Clients`: `Name`, `Phone`, `Email`, `Address`, `Notes`
- `Projects`: `Client`, `Project name`, `Service discipline`, `Project type`,
  `Project address`, `Design stage`, `Permit status`, `Start date`, `Deadline`,
  `Total project fee`, `Current status`, `Next step`, `Next step date`, `Notes`
- `Transactions`: `Project`, `Payment date`, `Amount paid`, `Payment method`,
  `Payment notes`

Choice values should use the stored values shown in the Django admin, such as
`permits`, `architectural`, `structural`, `mechanical`, `electrical`,
`multi-discipline`, `planned`, `active`, `on-hold`, `completed`, or `cancelled`.

Run a dry import first:

```text
python manage.py import_legacy_tracker old-tracker.xlsx --owner admin --dry-run
```

Remove `--dry-run` to save the imported records.

## Reports and dashboard

Staff use `/portal/` for daily work. The portal provides:

- Dashboard cards for active projects, deadlines, pending payments, and balances
- Searchable client and project lists
- Simple client, project, and payment forms
- Drawing, permit, contract, invoice, site-photo, and document uploads
- Filtered Excel and PDF project reports

Logged-in staff visiting `/` are redirected to `/portal/`. Django admin remains
available for superusers and backend maintenance.
