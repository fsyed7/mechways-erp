# Mechways Full Excel Migration Checklist

Use this for the full 6000-row legacy tracker import.

## Before Import

- Back up the database.
- Back up the media/documents folder.
- Keep the original Excel tracker unchanged.
- Use a copy of the Excel file for upload.
- Confirm `python manage.py mechways_diagnostics` has no launch-blocking errors.
- Confirm demo data has been removed from the production database.

## Preview First

Open `/portal/import/`, upload the copied Excel tracker, and preview before importing.

Review:

- rows detected
- clients detected
- projects detected
- payments detected
- missing client rows
- missing phone rows
- missing project rows
- unknown staff initials
- balance mismatch warnings
- duplicate project warnings
- invalid rows

Do not import if required rows are invalid. Data quality warnings are expected, but they should be understood.

## Import As Tracked Batch

If preview looks acceptable:

1. Click import.
2. Record the import batch number.
3. Open `/portal/reports/data-quality/`.
4. Review unresolved initials, missing values, and balance mismatch warnings.
5. Export reports for migration review.

## Rollback If Wrong

If the import is clearly wrong:

1. Return to `/portal/import/`.
2. Use **Undo This Import Batch**.
3. Type `UNDO`.
4. Confirm only that batch was removed.

Rollback removes only records created by the tracked batch. It does not remove unrelated manual records.

## Finalize If Correct

If the import is accepted:

1. Return to `/portal/import/`.
2. Type `FINALIZE`.
3. Click **Finalize Import Batch**.

Finalized batches are protected from accidental rollback. A finalized rollback requires a superuser and the typed confirmation `FINAL-UNDO`.

## After Import

- Fix staff assignments for unknown initials.
- Review balance mismatches with accounting.
- Fill missing client phone/email where possible.
- Confirm invoices/payments/report totals with Mechways.
- Run a fresh backup after the accepted import.
