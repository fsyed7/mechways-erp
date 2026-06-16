import json
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone


class Command(BaseCommand):
    help = 'Create a local SQLite/media backup for Mechways demos and local testing.'

    def add_arguments(self, parser):
        parser.add_argument('--output', default='backups/')

    def handle(self, *args, **options):
        database = settings.DATABASES['default']
        if database['ENGINE'] != 'django.db.backends.sqlite3':
            raise CommandError('This command only backs up local SQLite databases. Use pg_dump for PostgreSQL.')

        source_db = Path(database['NAME'])
        if not source_db.exists():
            raise CommandError(f'SQLite database not found: {source_db}')

        timestamp = timezone.localtime().strftime('%Y%m%d-%H%M%S')
        backup_root = Path(options['output'])
        backup_dir = backup_root / f'mechways-local-backup-{timestamp}'
        backup_dir.mkdir(parents=True, exist_ok=False)

        db_target = backup_dir / source_db.name
        shutil.copy2(source_db, db_target)

        media_source = Path(settings.MEDIA_ROOT)
        media_target = backup_dir / 'media'
        media_copied = False
        if media_source.exists():
            shutil.copytree(media_source, media_target)
            media_copied = True

        manifest = {
            'created_at': timezone.now().isoformat(),
            'app': 'Mechways ERP',
            'database': str(db_target),
            'media_copied': media_copied,
            'media': str(media_target) if media_copied else '',
            'warning': 'Local backup only. Use pg_dump and media backups for PostgreSQL production.',
        }
        (backup_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')

        self.stdout.write(self.style.SUCCESS(f'Local backup created: {backup_dir}'))
