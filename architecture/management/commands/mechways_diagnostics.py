from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from architecture.permissions import PORTAL_ROLE_NAMES
from architecture.permissions import ROLE_SYSTEM_ADMIN
from architecture.models import ImportBatch
from crm.models import Company
from crm.models import Deal


class Command(BaseCommand):
    help = 'Run production-readiness diagnostics for the Mechways ERP.'

    def _line(self, level, message):
        self.stdout.write(f'{level}: {message}')

    def ok(self, message):
        self._line('OK', message)

    def warning(self, message):
        self._line('WARNING', message)

    def error(self, message):
        self._line('ERROR', message)

    def handle(self, *args, **options):
        engine = settings.DATABASES['default'].get('ENGINE', '')
        if 'postgresql' in engine:
            self.ok('Database engine: PostgreSQL.')
        elif 'sqlite3' in engine:
            self.warning('Database engine: SQLite. Use PostgreSQL for production.')
        else:
            self.warning(f'Database engine: {engine or "unknown"}.')

        try:
            call_command('check', verbosity=0)
            self.ok('Django system check passed.')
        except Exception as exc:
            self.error(f'Django system check failed: {exc}')

        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
                cursor.fetchone()
            self.ok('Database connection works.')
        except Exception as exc:
            self.error(f'Database connection failed: {exc}')

        try:
            executor = MigrationExecutor(connection)
            unapplied = executor.migration_plan(executor.loader.graph.leaf_nodes())
            if unapplied:
                self.error(f'Unapplied migrations: {len(unapplied)}')
            else:
                self.ok('Migrations are applied.')
        except Exception as exc:
            self.error(f'Could not inspect migrations: {exc}')

        media_root = Path(settings.MEDIA_ROOT)
        if media_root.exists():
            if media_root.is_dir():
                test_file = media_root / '.mechways-write-test'
                try:
                    test_file.write_text('ok', encoding='utf-8')
                    test_file.unlink()
                    self.ok('Media folder exists and is writable.')
                except Exception:
                    self.error('Media folder exists but is not writable.')
            else:
                self.error('MEDIA_ROOT exists but is not a directory.')
        else:
            self.warning('MEDIA_ROOT does not exist yet.')

        if getattr(settings, 'STATIC_ROOT', None):
            self.ok(f'STATIC_ROOT configured: {settings.STATIC_ROOT}')
        else:
            self.warning('STATIC_ROOT is not configured.')

        backup_root = Path('backups')
        if backup_root.exists() and backup_root.is_dir():
            self.ok(f'Backup folder exists: {backup_root.resolve()}')
        else:
            self.warning('Backup folder does not exist yet. Create one or configure production pg_dump/media backups.')

        required_groups = [ROLE_SYSTEM_ADMIN, *PORTAL_ROLE_NAMES]
        missing = [name for name in required_groups if not Group.objects.filter(name=name).exists()]
        if missing:
            self.warning(f'Missing role groups: {", ".join(missing)}')
        else:
            self.ok('Required Mechways role groups exist.')

        instructions = getattr(settings, 'MECHWAYS_INVOICE_PAYMENT_INSTRUCTIONS', '')
        if instructions and 'placeholder' not in instructions.lower():
            self.ok('Invoice payment instructions are configured.')
        else:
            self.warning('Invoice payment instructions still look like a placeholder.')

        if getattr(settings, 'MECHWAYS_PAYMENT_WEBHOOK_TOKEN', ''):
            self.ok('Payment webhook token is configured.')
        else:
            self.warning('Payment webhook token is not configured. This is fine unless testing future webhooks.')

        if settings.DEBUG:
            self.warning('DEBUG is True. Use DEBUG=False for production.')
        else:
            self.ok('DEBUG is False.')

        hosts = getattr(settings, 'ALLOWED_HOSTS', [])
        if hosts and '*' not in hosts:
            self.ok(f'ALLOWED_HOSTS configured: {", ".join(hosts)}')
        else:
            self.warning('ALLOWED_HOSTS is broad or empty.')

        demo_clients = Company.objects.filter(full_name__startswith='Demo ').count()
        demo_projects = Deal.objects.filter(name__startswith='Demo ').count()
        if demo_clients or demo_projects:
            self.warning(f'Demo records found: {demo_clients} clients, {demo_projects} projects.')
        else:
            self.ok('No demo records detected.')

        unfinalized = ImportBatch.objects.filter(undone_at__isnull=True, finalized_at__isnull=True).count()
        if unfinalized:
            self.warning(f'Unfinalized import batches found: {unfinalized}. Finalize reviewed production imports.')
        else:
            self.ok('No unfinalized import batches.')

        unresolved = Deal.objects.filter(description__icontains='Legacy unresolved staff initials', is_archived=False).count()
        if unresolved:
            self.warning(f'Projects with unresolved legacy staff initials: {unresolved}.')
        else:
            self.ok('No unresolved legacy staff initials detected.')

        issue_count = (
            Company.objects.filter(phone='').count() +
            Company.objects.filter(email='').count() +
            Deal.objects.filter(city__isnull=True, is_archived=False).count() +
            Deal.objects.filter(deadline__isnull=True, is_archived=False).count() +
            Deal.objects.filter(amount=0, is_archived=False).count() +
            Deal.objects.filter(description__icontains='Legacy balance mismatch', is_archived=False).count()
        )
        if issue_count:
            self.warning(f'Data quality issues detected: {issue_count}. Review /portal/reports/data-quality/.')
        else:
            self.ok('No data quality issues detected.')
