# Mechways ERP Windows Setup

## Local SQLite setup

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/portal/`.

## Production PostgreSQL

Copy `.env.example` values into the production environment and set
`DB_ENGINE=postgresql`. Configure a strong password, run migrations, collect
static files, and use a production WSGI server. SQLite remains the default when
`DB_ENGINE` is omitted.

## Roles

Assign staff one of these groups in Django admin: `Mechways Admin`,
`Mechways Manager`, `Mechways Accounting`, or `Mechways Staff`.

## Optional demo data

Demo records are never loaded automatically:

```powershell
python manage.py create_mechways_demo_data --owner USERNAME --confirm
```
