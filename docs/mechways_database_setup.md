# Mechways ERP Database Setup

## Local SQLite Testing

SQLite is for local development and demos only.

1. Copy `.env.example` to `.env`.
2. Use `DB_ENGINE=sqlite`.
3. Run:
   `python manage.py migrate`
4. Start locally:
   `python manage.py runserver`

Do not use SQLite for multi-user production work.

## PostgreSQL Production Setup

Production should use PostgreSQL through either `DATABASE_URL` or the `POSTGRES_*` environment variables.

Recommended environment:

- `ENVIRONMENT=production`
- `DEBUG=False`
- `DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/mechways_erp`

Alternative:

- `DB_ENGINE=postgresql`
- `POSTGRES_DB=mechways_erp`
- `POSTGRES_USER=mechways_user`
- `POSTGRES_PASSWORD=change-this`
- `POSTGRES_HOST=localhost`
- `POSTGRES_PORT=5432`

## Create Database And User

Example PostgreSQL commands:

```sql
CREATE DATABASE mechways_erp;
CREATE USER mechways_user WITH PASSWORD 'replace-with-strong-password';
GRANT ALL PRIVILEGES ON DATABASE mechways_erp TO mechways_user;
```

On managed cloud PostgreSQL, create the database/user in the provider dashboard and copy the connection string into `DATABASE_URL`.

## Run Migrations

```bash
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py mechways_diagnostics
```

## Verify Connection

- `/health/` should return `database: ok`.
- `python manage.py mechways_diagnostics` should show PostgreSQL, database reachable, and migrations applied.
- Log in to `/portal/`.
- Confirm Django admin is restricted at `/en/456-admin/`.

If the database connection fails, check `DATABASE_URL`, host, port, username, password, firewall rules, and SSL requirements from the hosting provider.
