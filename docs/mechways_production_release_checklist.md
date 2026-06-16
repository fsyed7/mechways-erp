# Mechways ERP Production Release Checklist

Use this before approving a production launch.

- Real Excel import tested with Mechways tracker data.
- Import preview reviewed for invalid rows and duplicates.
- Data Quality page reviewed and critical issues resolved.
- Project balances verified against known accounting records.
- Invoice balances verified.
- Invoice PDF checked.
- Payment wording confirmed.
- Payment webhook token set if testing webhooks.
- Staff accounts created.
- Roles tested for Admin, Manager, Accounting, Architect, Engineer, Designer, and Staff.
- Inactive users cannot access the portal.
- Django admin restricted to superusers/System Admin only.
- PostgreSQL migration tested.
- `/health/` returns `status: ok`.
- Media upload and download tested.
- Backup created.
- Restore tested on non-production data.
- Domain `erp.mechways.com` configured.
- HTTPS tested.
- Secure cookie and CSRF settings enabled.
- Mechways sign-off received.
