from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from architecture.importer import ImportValidationError, import_preview, preview_workbook


class Command(BaseCommand):
    help = 'Preview or import the legacy Mechways Excel tracker.'

    def add_arguments(self, parser):
        parser.add_argument('workbook')
        parser.add_argument('--owner', required=True, help='Username that will own imported records.')
        parser.add_argument('--dry-run', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            owner = get_user_model().objects.get(username=options['owner'])
        except get_user_model().DoesNotExist as exc:
            raise CommandError(f"Unknown owner: {options['owner']}") from exc
        preview = preview_workbook(options['workbook'])
        for warning in preview.warnings:
            self.stdout.write(self.style.WARNING(warning))
        if preview.errors:
            raise CommandError('\n'.join(preview.errors))
        imported = import_preview(preview, owner)
        if options['dry_run']:
            transaction.set_rollback(True)
            self.stdout.write(self.style.WARNING('Dry run complete. No data was saved.'))
        self.stdout.write(self.style.SUCCESS(
            f"Processed {preview.clients} clients, {preview.projects} projects, "
            f"and {preview.payments} transactions. "
            f"Created {imported['clients']} clients, {imported['projects']} projects, "
            f"and {imported['payments']} transactions."
        ))
