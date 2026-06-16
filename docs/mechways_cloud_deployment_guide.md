# Mechways ERP Cloud Deployment Guide

This guide prepares the Mechways ERP for a cloud/server deployment such as `https://erp.mechways.com`.

## Runtime

- Python: 3.12
- App entry point: `webcrm.wsgi:application`
- Start command: `gunicorn webcrm.wsgi:application`
- Static files: WhiteNoise serves collected static files from `STATIC_ROOT`
- Media/documents: store under `MEDIA_ROOT` and back up separately

## Required Environment

Set these values in the cloud provider environment panel or server `.env`:

- `ENVIRONMENT=production`
- `SECRET_KEY`
- `DEBUG=False`
- `ALLOWED_HOSTS=erp.mechways.com`
- `CSRF_TRUSTED_ORIGINS=https://erp.mechways.com`
- `DATABASE_URL` or the individual `POSTGRES_*` values
- `STATIC_ROOT`
- `MEDIA_ROOT`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`
- `DEFAULT_FROM_EMAIL`
- `MECHWAYS_INVOICE_PAYMENT_INSTRUCTIONS`
- `MECHWAYS_PAYMENT_WEBHOOK_TOKEN`

Enable these for HTTPS production:

- `SECURE_SSL_REDIRECT=True`
- `SESSION_COOKIE_SECURE=True`
- `CSRF_COOKIE_SECURE=True`
- `SECURE_HSTS_SECONDS=31536000`
- `SECURE_PROXY_SSL_HEADER=True`

## Render

1. Create a new Web Service from the repository.
2. Set Python version from `runtime.txt`.
3. Add a PostgreSQL database.
4. Set `DATABASE_URL` from the Render database connection string.
5. Set all production environment variables.
6. Build command:
   `pip install -r requirements.txt && python manage.py collectstatic --noinput`
7. Start command:
   `gunicorn webcrm.wsgi:application`
8. After deploy, run:
   `python manage.py migrate`
9. Create a superuser:
   `python manage.py createsuperuser`
10. Confirm the Mechways System Admin group exists. Migrations create it, but diagnostics can verify:
    `python manage.py mechways_diagnostics`
11. Add `erp.mechways.com` as a custom domain and enable HTTPS.

## Railway

1. Create a project and attach a PostgreSQL service.
2. Add the app service from the repository.
3. Set `DATABASE_URL` and production environment variables.
4. Use the Procfile start command or set:
   `gunicorn webcrm.wsgi:application`
5. Run migrations from a one-off command:
   `python manage.py migrate`
6. Run:
   `python manage.py collectstatic --noinput`
7. Configure `erp.mechways.com` and HTTPS.

## DigitalOcean App Platform

1. Create an App from the repository.
2. Add a managed PostgreSQL database.
3. Set environment variables.
4. Build command:
   `pip install -r requirements.txt && python manage.py collectstatic --noinput`
5. Run command:
   `gunicorn webcrm.wsgi:application`
6. Run migrations from the console:
   `python manage.py migrate`
7. Configure domain `erp.mechways.com` and HTTPS.

## Generic VPS

1. Install Python 3.12, PostgreSQL, nginx, and a process manager such as systemd.
2. Clone the project.
3. Create and activate a virtual environment:
   `python -m venv .venv`
   `.venv\Scripts\activate` on Windows or `source .venv/bin/activate` on Linux.
4. Install dependencies:
   `pip install -r requirements.txt`
5. Create PostgreSQL database and user.
6. Configure `.env` or systemd environment variables.
7. Run:
   `python manage.py check`
   `python manage.py migrate`
   `python manage.py collectstatic --noinput`
   `python manage.py createsuperuser`
8. Start Gunicorn:
   `gunicorn webcrm.wsgi:application --bind 127.0.0.1:8000`
9. Configure nginx to proxy `erp.mechways.com` to Gunicorn and serve HTTPS.
10. Back up PostgreSQL and `MEDIA_ROOT`.

## Media/Documents

Uploaded drawings, permits, invoices, and site photos live in `MEDIA_ROOT`. Cloud platforms with ephemeral disks need persistent storage or external object storage. Do not rely on report exports as backups.

## Verify

- `/health/` returns JSON with `status: ok`
- `/portal/` loads after login
- `/portal/my-work/` loads for staff
- `/portal/invoices/` loads for accounting/admin
- `/portal/reports/data-quality/` loads
- Django admin at `/en/456-admin/` is clean and restricted
- Static CSS loads
- Media upload/download works
- Invoice PDF download works

## Recommended Launch Flow

1. Configure production environment variables.
2. Connect PostgreSQL.
3. Deploy code.
4. Run `python manage.py migrate`.
5. Run `python manage.py collectstatic --noinput`.
6. Create superuser.
7. Run `python manage.py mechways_diagnostics`.
8. Create staff accounts and roles.
9. Test `/portal/`, `/health/`, and `/en/456-admin/`.
10. Run the full Excel preview/import in a planned migration window.
11. Back up immediately after accepted import.

## Restart And Logs

- Render/Railway/DigitalOcean: restart from the provider dashboard or redeploy the service.
- VPS/systemd: use `sudo systemctl restart mechways-erp`.
- Check logs from the provider dashboard or with `journalctl -u mechways-erp -f` on VPS.

If the app fails after deploy, check logs first, then verify environment variables, database connectivity, migrations, and static files.

## Common Errors

- `DisallowedHost`: update `ALLOWED_HOSTS`.
- CSRF failure after domain setup: update `CSRF_TRUSTED_ORIGINS`.
- Static files missing: run `collectstatic` and confirm WhiteNoise is installed.
- Database connection error: confirm `DATABASE_URL` or `POSTGRES_*` values.
- Redirect loop behind HTTPS proxy: set `SECURE_PROXY_SSL_HEADER=True`.
- Uploaded files disappear: configure persistent media storage and backups.
