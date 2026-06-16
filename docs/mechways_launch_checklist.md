# Mechways ERP Launch Checklist

## Security

- `DEBUG=False`
- `SECRET_KEY` is set from environment
- `ALLOWED_HOSTS=erp.mechways.com`
- `CSRF_TRUSTED_ORIGINS=https://erp.mechways.com`
- HTTPS enabled
- `SESSION_COOKIE_SECURE=True`
- `CSRF_COOKIE_SECURE=True`
- Django admin restricted to superusers / Mechways System Admin
- Inactive staff users disabled

## Database

- PostgreSQL connected
- Migrations applied
- Superuser created
- Mechways role groups exist
- `/health/` returns `status: ok`
- `python manage.py mechways_diagnostics` reviewed

## Backups

- PostgreSQL backup tested with `pg_dump`
- Restore tested on a non-production database
- Media/documents backup tested
- Backup schedule confirmed
- Offsite weekly backup confirmed

## Staff Access

- Admin/Manager role tested
- Accounting role tested
- Engineer/Architect/Designer role tested
- Staff blocked from finance/import/admin pages
- My Work shows only assigned work for technical staff

## Excel Migration

- Real Excel preview tested
- Full import batch tracked
- Data quality page reviewed
- Unknown initials assigned or documented
- Balance mismatches reviewed
- Accepted batch finalized

## Business Review

- Invoice PDF checked
- Payment wording confirmed
- Reports exported and reviewed
- Documents upload/download tested
- Mechways approval/sign-off received
