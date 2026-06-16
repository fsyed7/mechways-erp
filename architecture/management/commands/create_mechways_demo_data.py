from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from common.models import TheFile
from crm.models import City, Company, Currency, Deal, Payment


class Command(BaseCommand):
    help = 'Create optional Mechways demonstration records. Runs only with --confirm.'

    def add_arguments(self, parser):
        parser.add_argument('--owner', required=True)
        parser.add_argument('--confirm', action='store_true')

    def handle(self, *args, **options):
        if not options['confirm']:
            raise CommandError('Demo data was not created. Re-run with --confirm when intentional.')
        try:
            owner = get_user_model().objects.get(username=options['owner'])
        except get_user_model().DoesNotExist as exc:
            raise CommandError(f"Unknown owner: {options['owner']}") from exc
        currency = Currency.objects.filter(name='CAD').first()
        if not currency:
            raise CommandError('CAD currency is not configured.')
        real_clients = Company.objects.exclude(full_name__startswith='Demo ').count()
        real_projects = Deal.objects.exclude(name__startswith='Demo ').count()
        if real_clients or real_projects:
            self.stdout.write(self.style.WARNING(
                'Demo records will be clearly marked with the "Demo " prefix. '
                f'Existing non-demo records found: {real_clients} clients and {real_projects} projects.'
            ))

        clients = self._create_clients(owner)
        projects = self._create_projects(owner, clients, currency)
        payments = self._create_payments(projects, currency)
        documents = self._create_documents(projects, owner)

        self.stdout.write(self.style.SUCCESS(
            'Mechways demo data is ready: '
            f'{len(clients)} clients, {len(projects)} projects, '
            f'{payments} payments, {documents} documents.'
        ))

    def _create_clients(self, owner):
        client_rows = [
            {
                'full_name': 'Demo Ahmed Family',
                'phone': '519-555-0101',
                'email': 'ahmed.family.demo@example.com',
                'address': '48 King Street North',
                'city_name': 'Waterloo',
                'notes': 'Residential client for basement and side entrance permits.',
            },
            {
                'full_name': 'Demo Maple Custom Homes',
                'phone': '519-555-0102',
                'email': 'projects@maplehomes.demo',
                'address': '210 Victoria Street',
                'city_name': 'Kitchener',
                'notes': 'Builder client reviewing custom home design packages.',
            },
            {
                'full_name': 'Demo Grand River Retail Inc.',
                'phone': '226-555-0103',
                'email': 'permits@grandriverretail.demo',
                'address': '15 Hespeler Road',
                'city_name': 'Cambridge',
                'notes': 'Commercial tenant permit and compliance work.',
            },
            {
                'full_name': 'Demo Priya Patel',
                'phone': '905-555-0104',
                'email': 'priya.patel.demo@example.com',
                'address': '75 Queen Street',
                'city_name': 'Mississauga',
                'notes': 'Mechanical, HVAC, and plumbing coordination.',
            },
            {
                'full_name': 'Demo Archived Client',
                'phone': '905-555-0105',
                'email': 'archived.client.demo@example.com',
                'address': '99 Main Street West',
                'city_name': 'Hamilton',
                'notes': 'Historical sample client kept archived for reports.',
                'is_archived': True,
            },
        ]
        clients = {}
        for row in client_rows:
            name = row.pop('full_name')
            defaults = {
                **row,
                'owner': owner,
                'is_archived': row.get('is_archived', False),
            }
            client, _ = Company.objects.update_or_create(full_name=name, defaults=defaults)
            clients[name] = client
        return clients

    def _create_projects(self, owner, clients, currency):
        today = timezone.localdate()
        project_rows = [
            {
                'name': 'Demo Waterloo Basement Permit',
                'client': 'Demo Ahmed Family',
                'city': 'Waterloo',
                'service_category': 'permits',
                'project_type': 'basement-permit',
                'project_address': '48 King Street North, Waterloo',
                'design_stage': Deal.CONSTRUCTION_DOCUMENTS,
                'permit_status': Deal.SUBMITTED,
                'current_status': Deal.ACTIVE,
                'amount': Decimal('3200.00'),
                'deadline': today + timedelta(days=14),
                'next_step': 'Follow up with city permit reviewer',
            },
            {
                'name': 'Demo Kitchener Custom House Design',
                'client': 'Demo Maple Custom Homes',
                'city': 'Kitchener',
                'service_category': 'architectural',
                'project_type': 'custom-house',
                'project_address': '210 Victoria Street, Kitchener',
                'design_stage': Deal.DESIGN_DEVELOPMENT,
                'permit_status': Deal.IN_PREPARATION,
                'current_status': Deal.ACTIVE,
                'amount': Decimal('18500.00'),
                'deadline': today + timedelta(days=45),
                'next_step': 'Send revised floor plans to client',
            },
            {
                'name': 'Demo Cambridge Structural Beam Review',
                'client': 'Demo Grand River Retail Inc.',
                'city': 'Cambridge',
                'service_category': 'structural',
                'project_type': Deal.RENOVATION,
                'project_address': '15 Hespeler Road, Cambridge',
                'design_stage': Deal.COMPLETE,
                'permit_status': Deal.APPROVED,
                'current_status': Deal.COMPLETED,
                'amount': Decimal('2400.00'),
                'deadline': today - timedelta(days=10),
                'closing_date': today - timedelta(days=3),
                'next_step': 'File completed structural package',
            },
            {
                'name': 'Demo Toronto Commercial Permit',
                'client': 'Demo Grand River Retail Inc.',
                'city': 'Toronto',
                'service_category': 'permits',
                'project_type': Deal.COMMERCIAL,
                'project_address': '500 King Street West, Toronto',
                'design_stage': Deal.SCHEMATIC,
                'permit_status': Deal.SUBMITTED,
                'current_status': Deal.ACTIVE,
                'amount': Decimal('7500.00'),
                'deadline': today + timedelta(days=21),
                'next_step': 'Coordinate zoning response',
            },
            {
                'name': 'Demo Mississauga HVAC Plumbing Design',
                'client': 'Demo Priya Patel',
                'city': 'Mississauga',
                'service_category': 'mechanical',
                'project_type': Deal.RENOVATION,
                'project_address': '75 Queen Street, Mississauga',
                'design_stage': Deal.CONSTRUCTION_DOCUMENTS,
                'permit_status': Deal.NOT_STARTED,
                'current_status': Deal.PLANNED,
                'amount': Decimal('4200.00'),
                'deadline': today + timedelta(days=30),
                'next_step': 'Collect equipment specifications',
            },
            {
                'name': 'Demo Brampton Electrical Design',
                'client': 'Demo Priya Patel',
                'city': 'Brampton',
                'service_category': 'electrical',
                'project_type': Deal.RENOVATION,
                'project_address': '18 Main Street North, Brampton',
                'design_stage': Deal.DESIGN_DEVELOPMENT,
                'permit_status': Deal.IN_PREPARATION,
                'current_status': Deal.ACTIVE,
                'amount': Decimal('1800.00'),
                'deadline': today + timedelta(days=9),
                'next_step': 'Confirm panel schedule',
            },
            {
                'name': 'Demo Guelph Deck Permit',
                'client': 'Demo Ahmed Family',
                'city': 'Guelph',
                'service_category': 'permits',
                'project_type': 'deck-permit',
                'project_address': '32 Gordon Street, Guelph',
                'design_stage': Deal.COMPLETE,
                'permit_status': Deal.APPROVED,
                'current_status': Deal.COMPLETED,
                'amount': Decimal('950.00'),
                'deadline': today - timedelta(days=5),
                'closing_date': today - timedelta(days=1),
                'next_step': 'Archive approved deck package',
            },
            {
                'name': 'Demo Archived Hamilton Side Entrance',
                'client': 'Demo Archived Client',
                'city': 'Hamilton',
                'service_category': 'permits',
                'project_type': 'side-entrance-permit',
                'project_address': '99 Main Street West, Hamilton',
                'design_stage': Deal.SCHEMATIC,
                'permit_status': Deal.SUBMITTED,
                'current_status': Deal.ON_HOLD,
                'amount': Decimal('1900.00'),
                'deadline': today + timedelta(days=60),
                'next_step': 'Waiting for client confirmation',
                'is_archived': True,
            },
        ]
        projects = {}
        for row in project_rows:
            name = row.pop('name')
            city = City.objects.filter(name=row.pop('city'), country__url_name='canada').first()
            client = clients[row.pop('client')]
            defaults = {
                **row,
                'company': client,
                'city': city,
                'currency': currency,
                'owner': owner,
                'co_owner': owner,
                'active': row.get('current_status') not in (Deal.COMPLETED, Deal.CANCELLED),
                'start_date': today - timedelta(days=7),
                'next_step_date': today + timedelta(days=3),
                'description': 'Demo record for Mechways review. Replace or remove before real production use.',
                'is_archived': row.get('is_archived', False),
            }
            project, _ = Deal.objects.update_or_create(name=name, defaults=defaults)
            projects[name] = project
        return projects

    def _create_payments(self, projects, currency):
        today = timezone.localdate()
        payment_rows = [
            ('Demo Waterloo Basement Permit', Decimal('1200.00'), 'bank-transfer', 'Deposit received'),
            ('Demo Kitchener Custom House Design', Decimal('5000.00'), 'cheque', 'Design retainer'),
            ('Demo Cambridge Structural Beam Review', Decimal('2400.00'), 'credit-card', 'Paid in full'),
            ('Demo Toronto Commercial Permit', Decimal('2500.00'), 'bank-transfer', 'Permit submission payment'),
            ('Demo Brampton Electrical Design', Decimal('600.00'), 'cash', 'Initial review payment'),
            ('Demo Guelph Deck Permit', Decimal('950.00'), 'bank-transfer', 'Paid in full'),
            ('Demo Archived Hamilton Side Entrance', Decimal('400.00'), 'other', 'Historical partial payment'),
        ]
        created = 0
        for project_name, amount, method, notes in payment_rows:
            _, was_created = Payment.objects.get_or_create(
                deal=projects[project_name],
                payment_date=today,
                amount=amount,
                currency=currency,
                defaults={'payment_method': method, 'notes': notes, 'status': Payment.RECEIVED},
            )
            created += int(was_created)
        return created

    def _create_documents(self, projects, owner):
        document_rows = [
            ('Demo Waterloo Basement Permit', 'drawing', 'basement-permit-drawing.pdf'),
            ('Demo Kitchener Custom House Design', 'contract', 'custom-house-design-contract.pdf'),
            ('Demo Cambridge Structural Beam Review', 'permit', 'structural-review.pdf'),
            ('Demo Toronto Commercial Permit', 'invoice', 'invoice-1001.pdf'),
            ('Demo Mississauga HVAC Plumbing Design', 'site-photo', 'site-photo.jpg'),
            ('Demo Archived Hamilton Side Entrance', 'other', 'side-entrance-permit-notes.pdf'),
        ]
        created = 0
        for project_name, document_type, filename in document_rows:
            project = projects[project_name]
            if project.files.filter(document_type=document_type, file__icontains=filename).exists():
                continue
            document = TheFile(content_object=project, document_type=document_type, uploaded_by=owner)
            document.file.save(filename, ContentFile(f'{project_name} {document_type} placeholder'.encode()), save=True)
            created += 1
        return created
