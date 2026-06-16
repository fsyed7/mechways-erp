# Mechways ERP Backup And Restore Guide

Backups must include both the database and uploaded media/documents.

## SQLite Local Backup

For local testing/demo:

1. Stop the server.
2. Copy `db.sqlite3` to a dated backup folder.
3. Copy the full `media` folder.

Optional command:

`python manage.py mechways_local_backup --output backups/`

This creates a timestamped folder with the SQLite database, media copy when present, and a manifest file.

Do not include `.env` files in shared/public backups. They contain secrets.

## PostgreSQL Production Backup

Create a database dump:

`pg_dump -h HOST -U USER -d mechways_erp -F c -f mechways_erp_YYYYMMDD.dump`

Restore to a clean database:

`pg_restore -h HOST -U USER -d mechways_erp --clean --if-exists mechways_erp_YYYYMMDD.dump`

Schedule backups daily at minimum during production use. Test restores on a non-production machine.

Recommended production schedule:

- daily PostgreSQL backup
- daily media/documents backup
- weekly offsite backup
- monthly restore test on a non-production machine

## Media/Documents Backup

Back up `MEDIA_ROOT` separately:

- copy the folder to secure storage, or
- zip it and store it with the database backup

Documents, uploaded drawings, permits, contracts, site photos, and invoice-related files are not stored inside PostgreSQL.

Uploaded Excel import files are not treated as the system of record after import. Keep the original Excel file in secure company storage, but rely on database/media backups for ERP recovery.

## Backup Verification Checklist

- Database dump file exists and is larger than zero bytes.
- Media backup contains uploaded drawings/documents.
- Backup is stored somewhere other than the app server.
- Restore command has been tested on a non-production database.
- `.env` and real credentials are not in public backup folders.

## Important Warning

Excel/PDF report exports are business reports, not full system backups. They do not replace database dumps and media backups.
