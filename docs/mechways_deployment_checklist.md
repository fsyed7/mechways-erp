# Mechways ERP Deployment Checklist

Use this checklist when preparing the Mechways ERP for review, demo, or a production pilot.

## Runtime

- Use Python 3.11 or newer unless the deployment host already standardizes on a compatible Python 3 release.
- Create a virtual environment:
  `python -m venv .venv`
- Activate it on Windows:
  `.venv\Scripts\activate`
- Install dependencies:
  `pip install -r requirements.txt`

## Environment

- Copy `.env.example` to `.env`.
- Set `SECRET_KEY` to a long private value.
- Set `DEBUG=False` for production.
- Set `ALLOWED_HOSTS` to the real host names or IP addresses.
- Keep `MEDIA_ROOT` and `STATIC_ROOT` in known folders that are included in backup plans.
- Set `MECHWAYS_INVOICE_PAYMENT_INSTRUCTIONS` before sending real invoice PDFs.
- Keep `MECHWAYS_PAYMENT_WEBHOOK_TOKEN` private if the placeholder webhook is tested.

## Database

SQLite is fine for local testing and quick demos:

- Leave `DB_ENGINE` unset, or set `DB_ENGINE=sqlite`.
- The local database file is `db.sqlite3`.

Use PostgreSQL for production:

- Set `DB_ENGINE=postgresql`.
- Set `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`.
- Create the PostgreSQL database and user before running migrations.
- Confirm the database user can create, read, update, and delete tables in the Mechways database.

## Setup Commands

Run these after installing dependencies and configuring `.env`:

- `python manage.py check`
- `python manage.py migrate`
- `python manage.py createsuperuser`
- `python manage.py collectstatic`

Optional demo data must be loaded manually:

`python manage.py create_mechways_demo_data --owner USERNAME --confirm`

Do not run the demo command against real production data unless Mechways intentionally wants sample records in that environment.

Demo records use the `Demo ` prefix. Back up the database and media folder before removing demo records, and confirm no real records are linked to demo clients/projects.

## Media And Documents

- Uploaded drawings, permits, contracts, invoices, site photos, and other project documents live under `MEDIA_ROOT`.
- The web server must serve `MEDIA_URL` securely to authenticated users.
- Make sure the application process can write to `MEDIA_ROOT`.
- Include `MEDIA_ROOT` in backups. Report exports are not a replacement for document backups.

## Static Files

- Run `python manage.py collectstatic` after every deployment.
- Configure the web server to serve `STATIC_ROOT`.

## Security

- Use `DEBUG=False`.
- Use a private `SECRET_KEY`.
- Set accurate `ALLOWED_HOSTS`.
- Use HTTPS for production.
- Review Django security settings such as `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, and `CSRF_COOKIE_SECURE` before going live.
- Keep Django admin available only to superusers or users in the Mechways System Admin role.
- Give daily staff access through `/portal/`.

## Backups

SQLite local/demo backup:

- Stop the server.
- Copy `db.sqlite3` to a dated backup folder.
- Copy the full `media` folder with it.

PostgreSQL production backup:

- Use `pg_dump` for the database:
  `pg_dump -h HOST -U USER -d mechways_erp -F c -f mechways_erp_YYYYMMDD.dump`
- Back up `MEDIA_ROOT` separately because uploaded files are not stored inside PostgreSQL.
- Test restores on a non-production machine before relying on a backup plan.

Important: Excel/PDF report exports are useful business reports, but they are not full system backups.

## Start And Verify

- Start the server with the chosen production process manager or, for a local demo, `python manage.py runserver`.
- Verify `/portal/` loads after login.
- Verify `/portal/my-work/`, Clients, Projects, Invoices, Payments, Documents, Reports, Data Quality, and Import.
- Verify Django admin still loads for superusers at the configured admin URL.
- Add a test client, project, invoice, document, and payment.
- Confirm the invoice and project balances update correctly.
- Export an Excel report and a PDF report.
- Archive and restore a sample project and client.
