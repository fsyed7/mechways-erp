from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.db.models.deletion import ProtectedError

from architecture.models import Invoice
from common.models import TheFile
from crm.models import Company, Deal, Payment


class Command(BaseCommand):
    help = 'Remove only Mechways demo records. Runs only with --confirm.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        if not options['confirm']:
            raise CommandError('Demo data was not removed. Re-run with --confirm when intentional.')

        demo_projects = Deal.objects.filter(name__startswith='Demo ')
        demo_clients = Company.objects.filter(full_name__startswith='Demo ')
        demo_project_ids = list(demo_projects.values_list('pk', flat=True))
        demo_client_ids = list(demo_clients.values_list('pk', flat=True))
        project_type = ContentType.objects.get_for_model(Deal)
        client_type = ContentType.objects.get_for_model(Company)

        deleted = {
            'documents': 0,
            'payments': 0,
            'invoices': 0,
            'projects': 0,
            'clients': 0,
        }

        deleted['documents'] += TheFile.objects.filter(
            content_type=project_type,
            object_id__in=demo_project_ids,
        ).count()
        TheFile.objects.filter(content_type=project_type, object_id__in=demo_project_ids).delete()

        deleted['documents'] += TheFile.objects.filter(
            content_type=client_type,
            object_id__in=demo_client_ids,
        ).count()
        TheFile.objects.filter(content_type=client_type, object_id__in=demo_client_ids).delete()

        deleted['payments'] = Payment.objects.filter(deal_id__in=demo_project_ids).count()
        Payment.objects.filter(deal_id__in=demo_project_ids).delete()

        deleted['invoices'] = Invoice.objects.filter(project_id__in=demo_project_ids).count()
        Invoice.objects.filter(project_id__in=demo_project_ids).delete()

        for project in demo_projects:
            try:
                project.delete()
            except ProtectedError as exc:
                self.stdout.write(self.style.WARNING(f'Could not remove project {project}: {exc}'))
            else:
                deleted['projects'] += 1

        for client in demo_clients:
            try:
                client.delete()
            except ProtectedError as exc:
                self.stdout.write(self.style.WARNING(f'Could not remove client {client}: {exc}'))
            else:
                deleted['clients'] += 1

        self.stdout.write(self.style.SUCCESS(
            'Mechways demo cleanup complete: '
            f"{deleted['clients']} clients, {deleted['projects']} projects, "
            f"{deleted['invoices']} invoices, {deleted['payments']} payments, "
            f"and {deleted['documents']} documents removed."
        ))
