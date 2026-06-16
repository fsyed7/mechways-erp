from collections import Counter
import base64
import csv
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from io import StringIO
import re

import pandas as pd
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import user_passes_test
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q, Sum
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse, HttpResponseForbidden
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from architecture.forms import ClientForm
from architecture.forms import DocumentForm
from architecture.forms import InvoiceFilterForm
from architecture.forms import InvoiceForm
from architecture.forms import PaymentForm
from architecture.forms import PaymentReconciliationImportForm
from architecture.forms import ProjectCommentForm
from architecture.forms import ProjectForm
from architecture.forms import ProjectAssignmentFormSet
from architecture.forms import ReportFilterForm
from architecture.forms import StaffTaskForm
from architecture.forms import StaffUserForm
from architecture.forms import TrackerImportForm
from architecture.forms import TaskFollowUpForm
from architecture.forms import service_area_cities
from architecture.importer import TRACKER_COLUMNS
from architecture.importer import ImportValidationError
from architecture.importer import import_preview
from architecture.importer import preview_workbook
from architecture.importer import undo_import_batch
from architecture.permissions import portal_capability_required
from architecture.permissions import can
from architecture.permissions import is_accounting
from architecture.permissions import is_system_admin
from architecture.permissions import is_technical_staff
from architecture.models import Activity
from architecture.models import ImportBatch
from architecture.models import Invoice
from architecture.models import PortalNotification
from architecture.models import ProjectComment
from architecture.models import ProjectAssignment
from architecture.models import StaffTask
from common.models import TheFile
from common.utils.helpers import get_delta_date
from common.utils.helpers import get_active_users
from common.utils.helpers import get_department_id
from crm.models import Company
from crm.models import Currency
from crm.models import Deal
from crm.models import Payment
from crm.models import Stage
from tasks.models import Task
from tasks.models import TaskStage


portal_staff_required = user_passes_test(
    lambda user: user.is_authenticated and user.is_active and user.is_staff,
    login_url='site:login',
)


def has_global_access(user):
    return any((
        user.is_superuser,
        getattr(user, 'is_chief', False),
        getattr(user, 'is_superoperator', False),
        getattr(user, 'is_accountant', False),
        can(user, 'manage_records'),
        can(user, 'manage_payments'),
    ))


def user_department_id(user):
    return getattr(user, 'department_id', None) or get_department_id(user)


def visible_clients(user):
    clients = Company.objects.all()
    if has_global_access(user):
        return clients
    assigned_project_client_ids = ProjectAssignment.objects.filter(
        employee=user,
        active=True,
        project__company__isnull=False,
    ).values_list('project__company_id', flat=True)
    department_id = user_department_id(user)
    if department_id:
        return clients.filter(
            Q(department_id=department_id) | Q(pk__in=assigned_project_client_ids)
        ).distinct()
    return clients.filter(Q(owner=user) | Q(pk__in=assigned_project_client_ids)).distinct()


def visible_projects(user):
    projects = Deal.objects.select_related('company', 'currency', 'city', 'owner')
    if has_global_access(user):
        return projects
    assigned_project_ids = ProjectAssignment.objects.filter(
        employee=user,
        active=True,
    ).values_list('project_id', flat=True)
    department_id = user_department_id(user)
    if department_id:
        return projects.filter(
            Q(department_id=department_id, owner=user) |
            Q(owner=user) |
            Q(co_owner=user) |
            Q(pk__in=assigned_project_ids)
        ).distinct()
    return projects.filter(
        Q(owner=user) | Q(co_owner=user) | Q(pk__in=assigned_project_ids)
    ).distinct()


def visible_payments(user):
    return Payment.objects.select_related('deal', 'deal__company', 'currency', 'invoice').filter(
        deal__in=visible_projects(user)
    )


def visible_invoices(user):
    return Invoice.objects.select_related(
        'client', 'project', 'created_by', 'updated_by'
    ).filter(project__in=visible_projects(user))


def visible_documents(user):
    client_type = ContentType.objects.get_for_model(Company)
    project_type = ContentType.objects.get_for_model(Deal)
    return TheFile.objects.filter(
        Q(content_type=client_type, object_id__in=visible_clients(user)) |
        Q(content_type=project_type, object_id__in=visible_projects(user))
    ).select_related('content_type', 'uploaded_by').order_by('-uploaded_at', '-id')


def paid_amount(project):
    return project.payment_set.filter(
        status=Payment.RECEIVED,
    ).aggregate(total=Sum('amount'))['total'] or 0


def user_label(user):
    return user.get_full_name() or user.get_username()


def object_url(project=None, client=None):
    if project:
        return reverse('portal_project_detail', args=(project.pk,))
    if client:
        return reverse('portal_client_detail', args=(client.pk,))
    return reverse('portal_my_work')


def log_activity(action, title, user=None, client=None, project=None, task=None,
                 payment=None, invoice=None, document=None, comment=None, description='', metadata=None):
    return Activity.objects.create(
        action=action,
        title=title,
        user=user if getattr(user, 'is_authenticated', False) else None,
        client=client or (project.company if project and project.company_id else None),
        project=project,
        task=task,
        payment=payment,
        invoice=invoice,
        document=document,
        comment=comment,
        description=description,
        metadata=metadata or {},
    )


def save_project_form(project, user):
    project.owner = project.owner or user
    project.modified_by = user
    project.department_id = project.department_id or get_department_id(project.owner)
    project.next_step = project.next_step or 'Review project status'
    project.next_step_date = project.next_step_date or get_delta_date(1)
    project.currency = project.currency or default_currency(user)
    if not project.stage and project.department_id:
        project.stage = Stage.objects.filter(
            default=True,
            department_id=project.department_id,
        ).first()
    project.active = project.current_status not in (Deal.COMPLETED, Deal.CANCELLED)
    if project.current_status == Deal.COMPLETED and not project.closing_date:
        project.closing_date = timezone.localdate()
    project.save()
    return project


def notify(user, message, project=None, task=None, comment=None, action_url=''):
    if user:
        PortalNotification.objects.get_or_create(
            user=user,
            project=project,
            task=task,
            comment=comment,
            message=message,
            read_at=None,
            defaults={'action_url': action_url or object_url(project=project)},
        )


def ensure_deadline_notifications(user, projects, today):
    upcoming = projects.filter(
        deadline__isnull=False,
        deadline__gte=today,
        deadline__lte=today + timedelta(days=7),
    )
    for project in upcoming:
        notify(user, f'Project due soon: {project.name}', project)


def ensure_task_notifications(user, tasks, today):
    soon_tasks = tasks.filter(
        due_date__isnull=False,
        due_date__gte=today,
        due_date__lte=today + timedelta(days=7),
    )
    overdue_tasks = tasks.filter(due_date__isnull=False, due_date__lt=today)
    for task in soon_tasks:
        notify(user, f'Task due soon: {task.title}', task.project, task=task)
    for task in overdue_tasks:
        notify(user, f'Task overdue: {task.title}', task.project, task=task)


def sync_assignment_notifications(project, previous_ids):
    assignments = project.staff_assignments.select_related('employee').filter(active=True)
    current_ids = set(assignments.values_list('employee_id', flat=True))
    for assignment in assignments:
        if assignment.employee_id not in previous_ids:
            notify(assignment.employee, f'New project assigned: {project.name}', project)
    return current_ids


def visible_activity(user):
    activity = Activity.objects.select_related(
        'user', 'client', 'project', 'task', 'payment', 'invoice', 'document', 'comment'
    )
    if has_global_access(user):
        return activity
    return activity.filter(
        Q(project__in=visible_projects(user)) |
        Q(client__in=visible_clients(user)) |
        Q(task__assigned_employee=user)
    ).distinct()


def mentioned_users(message):
    usernames = set(re.findall(r'@([\w.@+-]+)', message or ''))
    if not usernames:
        return get_user_model().objects.none()
    return get_user_model().objects.filter(username__in=usernames, is_active=True, is_staff=True)


def can_comment_project(user, project):
    return (
        can(user, 'assign_staff') or
        ProjectAssignment.objects.filter(project=project, employee=user, active=True).exists() or
        project.owner_id == user.id or
        project.co_owner_id == user.id
    )


def default_currency(user):
    department_id = user_department_id(user)
    if department_id:
        from common.models import Department
        currency = Department.objects.filter(
            id=department_id,
        ).values_list('default_currency_id', flat=True).first()
        if currency:
            return Currency.objects.get(id=currency)
    return (
        Currency.objects.filter(is_state_currency=True).first()
        or Currency.objects.filter(name='CAD').first()
        or Currency.objects.first()
    )


def assignable_staff(user):
    staff = get_active_users()
    if has_global_access(user):
        return staff
    department_id = user_department_id(user)
    if department_id:
        return staff.filter(groups=department_id)
    return staff.filter(id=user.id)


def staff_workload_rows():
    today = timezone.localdate()
    rows = []
    for employee in get_active_users().prefetch_related('groups').order_by('username'):
        employee_tasks = StaffTask.objects.filter(assigned_employee=employee)
        rows.append({
            'employee': employee,
            'role': employee.groups.filter(name__startswith='Mechways ').values_list('name', flat=True).first() or 'Staff',
            'active_projects': ProjectAssignment.objects.filter(
                employee=employee,
                active=True,
                project__is_archived=False,
                project__active=True,
            ).values('project_id').distinct().count(),
            'assigned_tasks': employee_tasks.exclude(status=StaffTask.COMPLETED).count(),
            'overdue': employee_tasks.exclude(status=StaffTask.COMPLETED).filter(due_date__lt=today).count(),
        })
    return rows


def apply_project_filters(projects, params):
    if params.get('q'):
        query = params['q'].strip()
        projects = projects.filter(
            Q(name__icontains=query) |
            Q(company__full_name__icontains=query) |
            Q(project_address__icontains=query) |
            Q(city__name__icontains=query)
        )
    for field in ('company', 'service_category', 'current_status', 'permit_status'):
        if params.get(field):
            lookup = 'company_id' if field == 'company' else field
            projects = projects.filter(**{lookup: params[field]})
    if params.get('deadline_from'):
        projects = projects.filter(deadline__gte=params['deadline_from'])
    if params.get('deadline_to'):
        projects = projects.filter(deadline__lte=params['deadline_to'])
    if params.get('city'):
        projects = projects.filter(city_id=params['city'])
    return projects


def apply_report_filters(projects, form):
    if not form.is_valid():
        return projects.filter(is_archived=False)
    data = form.cleaned_data
    if not data.get('include_archived'):
        projects = projects.filter(is_archived=False)
    if data.get('start_date'):
        projects = projects.filter(start_date__gte=data['start_date'])
    if data.get('end_date'):
        projects = projects.filter(deadline__lte=data['end_date'])
    if data.get('client'):
        projects = projects.filter(company=data['client'])
    if data.get('city'):
        projects = projects.filter(city=data['city'])
    if data.get('service_category'):
        projects = projects.filter(service_category=data['service_category'])
    if data.get('project_status'):
        projects = projects.filter(current_status=data['project_status'])
    if data.get('permit_status'):
        projects = projects.filter(permit_status=data['permit_status'])
    if data.get('unpaid_balance'):
        projects = [project for project in projects if project.remaining_balance > 0]
    return projects


def apply_invoice_filters(invoices, form):
    if not form.is_valid():
        return invoices
    data = form.cleaned_data
    if data.get('q'):
        query = data['q'].strip()
        invoices = invoices.filter(
            Q(invoice_number__icontains=query) |
            Q(client__full_name__icontains=query) |
            Q(project__name__icontains=query) |
            Q(notes__icontains=query)
        )
    if data.get('client'):
        invoices = invoices.filter(client=data['client'])
    if data.get('project'):
        invoices = invoices.filter(project=data['project'])
    if data.get('status'):
        invoices = invoices.filter(status=data['status'])
    if data.get('due_from'):
        invoices = invoices.filter(due_date__gte=data['due_from'])
    if data.get('due_to'):
        invoices = invoices.filter(due_date__lte=data['due_to'])
    if data.get('unpaid_only'):
        invoices = invoices.filter(balance__gt=0).exclude(status=Invoice.CANCELLED)
    return invoices


def project_rows(projects):
    return [
        {
            'Project': project.name,
            'Client': project.company.full_name if project.company else '',
            'Service': project.get_service_category_display(),
            'Project type': project.get_project_type_display(),
            'Address': project.project_address,
            'City': project.city.name if project.city else '',
            'Design stage': project.get_design_stage_display(),
            'Permit status': project.get_permit_status_display(),
            'Start date': project.start_date or '',
            'Deadline': project.deadline or '',
            'Total fee': project.amount or 0,
            'Paid amount': paid_amount(project),
            'Remaining balance': project.remaining_balance,
            'Status': project.get_current_status_display(),
            'Invoice status': ', '.join(
                f'{invoice.invoice_number}: {invoice.get_status_display()}'
                for invoice in project.portal_invoices.all()
            ),
            'Unpaid invoices': sum(1 for invoice in project.portal_invoices.all() if invoice.balance > 0),
            'Overdue invoices': sum(1 for invoice in project.portal_invoices.all() if invoice.status == Invoice.OVERDUE),
            'Archived': 'Yes' if project.is_archived else 'No',
            'Assigned staff': ', '.join(
                f'{assignment.get_discipline_display()}: {assignment.employee}'
                for assignment in project.staff_assignments.select_related('employee').filter(active=True)
            ) or (project.owner.username if project.owner else ''),
            'Notes': project.description,
        }
        for project in projects
    ]


def invoice_rows(invoices):
    return [
        {
            'Invoice number': invoice.invoice_number,
            'Client': invoice.client.full_name if invoice.client else '',
            'Project': invoice.project.name if invoice.project else '',
            'Issue date': invoice.issue_date or '',
            'Due date': invoice.due_date or '',
            'Status': invoice.get_status_display(),
            'Subtotal': invoice.subtotal,
            'HST / tax': invoice.tax_amount,
            'Total': invoice.total,
            'Amount paid': invoice.amount_paid,
            'Balance': invoice.balance,
            'Notes': invoice.notes,
        }
        for invoice in invoices
    ]


def data_quality_sections(user):
    projects = visible_projects(user)
    payments = visible_payments(user)
    invoices = visible_invoices(user)
    clients = visible_clients(user)
    client_type = ContentType.objects.get_for_model(Company)
    project_type = ContentType.objects.get_for_model(Deal)
    documents = TheFile.objects.exclude(content_type__in=[client_type, project_type])
    duplicate_client_names = [
        name for name in clients.values_list('full_name', flat=True)
        if name and clients.filter(full_name__iexact=name).count() > 1
    ][:25]
    sections = [
        {
            'title': 'Clients missing phone',
            'description': 'Phone numbers are important for permit follow-up and quick client contact.',
            'items': clients.filter(Q(phone='') | Q(phone__isnull=True), is_archived=False)[:25],
        },
        {
            'title': 'Clients missing email',
            'description': 'Email is needed for drawings, permit updates, invoices, and project communication.',
            'items': clients.filter(Q(email='') | Q(email__isnull=True), is_archived=False)[:25],
        },
        {
            'title': 'Duplicate client names',
            'description': 'Review duplicate names before production so staff do not split project history.',
            'items': duplicate_client_names,
        },
        {
            'title': 'Projects missing client',
            'description': 'Projects should be linked to a client before real work starts.',
            'items': projects.filter(company__isnull=True)[:25],
        },
        {
            'title': 'Projects missing city',
            'description': 'City is used for service-area filtering and reporting.',
            'items': projects.filter(city__isnull=True, is_archived=False)[:25],
        },
        {
            'title': 'Projects missing referral source',
            'description': 'Legacy Mechways tracker Ref values help explain contractor/realtor sources.',
            'items': projects.filter(description__icontains='Referral/source: Not provided', is_archived=False)[:25],
        },
        {
            'title': 'Projects missing deadline',
            'description': 'Deadlines drive dashboard alerts and My Work follow-up.',
            'items': projects.filter(deadline__isnull=True, is_archived=False)[:25],
        },
        {
            'title': 'Projects with blank total fee',
            'description': 'Total fee is needed for balance and payment reporting.',
            'items': projects.filter(Q(amount__isnull=True) | Q(amount=0), is_archived=False)[:25],
        },
        {
            'title': 'Projects missing assigned staff',
            'description': 'Assigned staff drives My Work and pilot-week accountability.',
            'items': projects.filter(staff_assignments__isnull=True, is_archived=False).distinct()[:25],
        },
        {
            'title': 'Projects missing status',
            'description': 'Status is needed for dashboard, reporting, and migration readiness.',
            'items': projects.filter(Q(current_status='') | Q(current_status__isnull=True), is_archived=False)[:25],
        },
        {
            'title': 'Projects missing service type',
            'description': 'Service category identifies architectural, structural, permit, mechanical, plumbing, or electrical work.',
            'items': projects.filter(Q(service_category='') | Q(service_category__isnull=True), is_archived=False)[:25],
        },
        {
            'title': 'Legacy unresolved staff initials',
            'description': 'Admin should map these old tracker initials to real staff users when possible.',
            'items': projects.filter(description__icontains='Legacy unresolved staff initials', is_archived=False)[:25],
        },
        {
            'title': 'Legacy balance mismatch',
            'description': 'ERP calculated balance did not match the old tracker BAL value during import.',
            'items': projects.filter(description__icontains='Legacy balance mismatch', is_archived=False)[:25],
        },
        {
            'title': 'Legacy project type unknown',
            'description': 'Original Type code was not mapped to a specific Mechways project type.',
            'items': projects.filter(description__icontains='Original Type: Not provided', is_archived=False)[:25],
        },
        {
            'title': 'Payments without invoice',
            'description': 'Manual legacy payments can remain unmatched, but accounting should review them.',
            'items': payments.filter(invoice__isnull=True)[:25],
        },
        {
            'title': 'Payments without project',
            'description': 'Every payment should be linked to a project or invoice before production.',
            'items': Payment.objects.filter(deal__isnull=True)[:25],
        },
        {
            'title': 'Overdue invoices',
            'description': 'Invoices past due with an unpaid balance should be reviewed.',
            'items': invoices.filter(Q(status=Invoice.OVERDUE) | Q(due_date__lt=timezone.localdate(), balance__gt=0)).exclude(status=Invoice.CANCELLED)[:25],
        },
        {
            'title': 'Invoice/payment mismatches',
            'description': 'Invoice balance should equal total minus matched received payments.',
            'items': [invoice for invoice in invoices if invoice.balance != (invoice.total - invoice.amount_paid)][:25],
        },
        {
            'title': 'Projects with negative balance or overpayment',
            'description': 'These projects may have duplicate payments or incorrect total fees.',
            'items': [project for project in projects if project.remaining_balance < 0][:25],
        },
        {
            'title': 'Archived records with unpaid balances',
            'description': 'Archived projects with unpaid balances may still need accounting follow-up.',
            'items': [project for project in projects.filter(is_archived=True) if project.remaining_balance > 0][:25],
        },
        {
            'title': 'Documents not linked to client/project',
            'description': 'Daily staff should link documents to a client or project whenever possible.',
            'items': documents[:25],
        },
        {
            'title': 'Demo data exists',
            'description': 'Remove demo records before real production unless they are intentionally kept in a training copy.',
            'items': list(clients.filter(full_name__startswith='Demo ')[:10]) + list(projects.filter(name__startswith='Demo ')[:10]),
        },
    ]
    return sections


def home_redirect(request):
    if request.user.is_authenticated and request.user.is_staff:
        if is_technical_staff(request.user):
            return redirect('portal_my_work')
        if is_accounting(request.user):
            return redirect('portal_payment_list')
        return redirect('portal_dashboard')
    return redirect('site:login')


def portal_logout(request):
    if request.method == 'POST':
        logout(request)
    return redirect('site:login')


@portal_staff_required
def dashboard(request):
    if is_technical_staff(request.user):
        return redirect('portal_my_work')
    if is_accounting(request.user):
        return redirect('portal_payment_list')
    today = timezone.localdate()
    projects = visible_projects(request.user).filter(is_archived=False)
    active_projects = projects.filter(current_status=Deal.ACTIVE, active=True)
    pending_projects = [project for project in projects if project.remaining_balance > 0]
    upcoming_deadlines = projects.filter(
        active=True,
        deadline__isnull=False,
        deadline__gte=today,
        deadline__lte=today + timedelta(days=30),
    ).order_by('deadline')[:8]
    recent_projects = projects.order_by('-creation_date')[:8]
    recent_payments = visible_payments(request.user).order_by('-payment_date', '-id')[:8]
    recent_clients = visible_clients(request.user).order_by('-creation_date')[:5]
    recent_documents = visible_documents(request.user)[:5]
    recent_activity = visible_activity(request.user)[:8]
    completed_this_month = projects.filter(
        current_status=Deal.COMPLETED,
        closing_date__year=today.year,
        closing_date__month=today.month,
    ).count()
    status_counts = Counter(project.current_status for project in projects)
    status_cards = [
        (label, status_counts.get(value, 0))
        for value, label in Deal.PROJECT_STATUS_CHOICES
    ]
    return render(request, 'architecture/portal/dashboard.html', {
        'active_project_count': active_projects.count(),
        'upcoming_deadlines': upcoming_deadlines,
        'pending_payment_count': len(pending_projects),
        'outstanding_balance': sum(project.remaining_balance for project in pending_projects),
        'completed_this_month': completed_this_month,
        'status_cards': status_cards,
        'recent_projects': recent_projects,
        'recent_payments': recent_payments,
        'recent_clients': recent_clients,
        'recent_documents': recent_documents,
        'recent_activity': recent_activity,
    })


@portal_staff_required
def intake(request):
    if not (can(request.user, 'manage_clients') and can(request.user, 'manage_projects')):
        return HttpResponseForbidden(
            'You do not have permission to create a new client intake. Ask a Mechways manager if you need access.'
        )
    clients = visible_clients(request.user).order_by('full_name')
    client_form = ClientForm(request.POST or None, prefix='client')
    project_form = ProjectForm(
        request.POST or None,
        clients=clients,
        staff=assignable_staff(request.user),
        prefix='project',
    )
    if request.method == 'POST' and client_form.is_valid() and project_form.is_valid():
        client = client_form.save(commit=False)
        client.owner = client.owner or request.user
        client.modified_by = request.user
        client.department_id = client.department_id or user_department_id(request.user)
        client.save()

        project = project_form.save(commit=False)
        project.company = client
        save_project_form(project, request.user)
        messages.success(
            request,
            'New intake saved. Next steps: add a payment, upload documents, or add a follow-up task.',
        )
        return redirect('portal_project_detail', pk=project.pk)
    return render(request, 'architecture/portal/intake.html', {
        'client_form': client_form,
        'project_form': project_form,
    })


@portal_staff_required
def client_list(request):
    clients = visible_clients(request.user)
    query = request.GET.get('q', '').strip()
    city = request.GET.get('city', '').strip()
    include_archived = request.GET.get('include_archived') == 'on'
    if not include_archived:
        clients = clients.filter(is_archived=False)
    if query:
        clients = clients.filter(
            Q(full_name__icontains=query) |
            Q(email__icontains=query) |
            Q(phone__icontains=query) |
            Q(address__icontains=query)
        )
    if city:
        clients = clients.filter(city_name__icontains=city)
    return render(request, 'architecture/portal/client_list.html', {
        'clients': clients.order_by('full_name'),
        'query': query,
        'city': city,
    })


@portal_staff_required
def client_detail(request, pk):
    client = get_object_or_404(visible_clients(request.user), pk=pk)
    projects = visible_projects(request.user).filter(company=client).order_by('-creation_date')
    payments = visible_payments(request.user).filter(deal__company=client).order_by('-payment_date')
    invoices = visible_invoices(request.user).filter(client=client).order_by('-issue_date', '-id')
    documents = client.files.all().order_by('-id')
    return render(request, 'architecture/portal/client_detail.html', {
        'client_record': client,
        'projects': projects,
        'payments': payments,
        'invoices': invoices,
        'documents': documents,
        'important_dates': projects.exclude(deadline=None).order_by('deadline'),
        'activity': visible_activity(request.user).filter(
            Q(client=client) | Q(project__company=client)
        )[:20],
    })


@portal_staff_required
@portal_capability_required('manage_clients')
def client_form(request, pk=None):
    client = get_object_or_404(visible_clients(request.user), pk=pk) if pk else None
    form = ClientForm(request.POST or None, instance=client)
    if form.is_valid():
        client = form.save(commit=False)
        client.owner = client.owner or request.user
        client.modified_by = request.user
        client.department_id = client.department_id or user_department_id(request.user)
        client.save()
        log_activity(
            Activity.CLIENT_CREATED if pk is None else Activity.CLIENT_UPDATED,
            'Client created' if pk is None else 'Client updated',
            user=request.user,
            client=client,
            description=f'{user_label(request.user)} saved client {client.full_name}.',
        )
        messages.success(request, 'Client saved. Use "Create Project for this Client" to start new work.')
        return redirect('portal_client_detail', pk=client.pk)
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'title': 'Edit Client' if client else 'Add Client',
        'subtitle': 'Client name is required. Add phone, email, address, city, and notes when available.',
        'cancel_url': reverse('portal_client_list'),
        'submit_label': 'Save Client',
    })


@portal_staff_required
def project_list(request):
    projects = visible_projects(request.user)
    if request.GET.get('include_archived') != 'on':
        projects = projects.filter(is_archived=False)
    projects = apply_project_filters(projects, request.GET)
    return render(request, 'architecture/portal/project_list.html', {
        'projects': projects.order_by('deadline', 'name'),
        'clients': visible_clients(request.user).order_by('full_name'),
        'service_categories': Deal.SERVICE_CATEGORY_CHOICES,
        'project_statuses': Deal.PROJECT_STATUS_CHOICES,
        'permit_statuses': Deal.PERMIT_STATUS_CHOICES,
        'cities': service_area_cities(),
    })


@portal_staff_required
def project_detail(request, pk):
    project = get_object_or_404(visible_projects(request.user), pk=pk)
    comment_form = ProjectCommentForm(request.POST or None)
    if request.method == 'POST' and request.POST.get('action') == 'add-comment':
        if not can_comment_project(request.user, project):
            return HttpResponseForbidden('You can add notes only to projects assigned to you.')
        if comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.project = project
            comment.author = request.user
            comment.save()
            log_activity(
                Activity.COMMENT_ADDED,
                'Internal note added',
                user=request.user,
                project=project,
                comment=comment,
                description=comment.message,
            )
            for mentioned in mentioned_users(comment.message).exclude(pk=request.user.pk):
                notify(
                    mentioned,
                    f'{user_label(request.user)} mentioned you on {project.name}',
                    project,
                    comment=comment,
                    action_url=object_url(project=project),
                )
            messages.success(request, 'Internal note added.')
            return redirect('portal_project_detail', pk=project.pk)
    return render(request, 'architecture/portal/project_detail.html', {
        'project': project,
        'paid_amount': paid_amount(project),
        'payments': project.payment_set.select_related('currency').order_by('-payment_date'),
        'invoices': project.portal_invoices.select_related('client').order_by('-issue_date', '-id'),
        'documents': project.files.all().order_by('-id'),
        'assignments': project.staff_assignments.select_related('employee').filter(active=True),
        'staff_tasks': project.staff_tasks.select_related('assigned_employee').order_by('status', 'due_date'),
        'comment_form': comment_form,
        'can_add_comment': can_comment_project(request.user, project),
        'comments': project.internal_comments.select_related('author')[:10],
        'activity': visible_activity(request.user).filter(project=project)[:20],
    })


@portal_staff_required
@portal_capability_required('manage_projects')
def project_form(request, pk=None):
    project = get_object_or_404(visible_projects(request.user), pk=pk) if pk else None
    clients = visible_clients(request.user).order_by('full_name')
    initial = {'company': request.GET.get('client')} if not project else None
    form = ProjectForm(
        request.POST or None,
        instance=project,
        clients=clients,
        staff=assignable_staff(request.user),
        initial=initial,
    )
    can_assign = can(request.user, 'assign_staff')
    assignment_formset = None
    assignment_prefix = 'assignments'
    assignment_submitted = any(
        key.startswith(f'{assignment_prefix}-')
        for key in request.POST
    )
    if can_assign and (request.method != 'POST' or assignment_submitted):
        assignment_formset = ProjectAssignmentFormSet(
            request.POST or None,
            instance=project,
            form_kwargs={'staff': assignable_staff(request.user)},
            prefix=assignment_prefix,
        )
    if form.is_valid() and (assignment_formset is None or assignment_formset.is_valid()):
        is_new_project = project is None
        previous_ids = set(
            project.staff_assignments.filter(active=True).values_list('employee_id', flat=True)
        ) if project else set()
        project = save_project_form(form.save(commit=False), request.user)
        if assignment_formset is not None:
            assignment_formset.instance = project
            assignments = assignment_formset.save(commit=False)
            for assignment in assignments:
                if not assignment.employee_id:
                    continue
                assignment.assigned_by = request.user
                assignment.save()
                if assignment.employee_id not in previous_ids:
                    log_activity(
                        Activity.STAFF_ASSIGNED,
                        'Staff assigned to project',
                        user=request.user,
                        project=project,
                        description=f'{user_label(assignment.employee)} assigned for {assignment.get_discipline_display()}.',
                        metadata={'employee': assignment.employee_id, 'discipline': assignment.discipline},
                    )
            for deleted in assignment_formset.deleted_objects:
                log_activity(
                    Activity.ASSIGNMENT_CHANGED,
                    'Staff assignment removed',
                    user=request.user,
                    project=project,
                    description=f'{deleted.employee} removed from {deleted.get_discipline_display()}.',
                )
                deleted.delete()
            if not project.staff_assignments.filter(active=True).exists() and project.owner_id:
                ProjectAssignment.objects.get_or_create(
                    project=project,
                    employee=project.owner,
                    discipline='other',
                    defaults={'assigned_by': request.user, 'active': True},
                )
            sync_assignment_notifications(project, previous_ids)
        elif not project.staff_assignments.filter(active=True).exists() and project.owner_id:
            ProjectAssignment.objects.get_or_create(
                project=project,
                employee=project.owner,
                discipline='other',
                defaults={'assigned_by': request.user, 'active': True},
            )
        log_activity(
            Activity.PROJECT_CREATED if is_new_project else Activity.PROJECT_UPDATED,
            'Project created' if is_new_project else 'Project updated',
            user=request.user,
            project=project,
            description=f'{user_label(request.user)} saved project {project.name}.',
        )
        messages.success(request, 'Project saved. Next steps: add a payment, upload documents, or add a follow-up task.')
        return redirect('portal_project_detail', pk=project.pk)
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'assignment_formset': assignment_formset,
        'title': 'Edit Project' if project else 'Add Project',
        'subtitle': 'Create the project record staff will use for deadlines, payments, documents, and follow-ups.',
        'cancel_url': reverse('portal_project_list'),
        'paid_amount': paid_amount(project) if project else None,
        'remaining_balance': project.remaining_balance if project else None,
        'submit_label': 'Save Project',
    })


@portal_staff_required
@portal_capability_required('manage_invoices')
def invoice_list(request):
    form = InvoiceFilterForm(
        request.GET or None,
        clients=visible_clients(request.user).order_by('full_name'),
        projects=visible_projects(request.user).order_by('name'),
    )
    invoices = apply_invoice_filters(visible_invoices(request.user).order_by('-issue_date', '-id'), form)
    return render(request, 'architecture/portal/invoice_list.html', {
        'form': form,
        'invoices': invoices,
    })


@portal_staff_required
@portal_capability_required('manage_invoices')
def invoice_detail(request, pk):
    invoice = get_object_or_404(visible_invoices(request.user), pk=pk)
    invoice.recalculate(commit=True)
    return render(request, 'architecture/portal/invoice_detail.html', {
        'invoice': invoice,
        'payments': invoice.payments.select_related('currency').order_by('-payment_date', '-id'),
        'activity': visible_activity(request.user).filter(invoice=invoice)[:20],
    })


@portal_staff_required
@portal_capability_required('manage_invoices')
def invoice_form(request, pk=None):
    invoice = get_object_or_404(visible_invoices(request.user), pk=pk) if pk else None
    projects = visible_projects(request.user).filter(is_archived=False).order_by('name')
    clients = visible_clients(request.user).filter(is_archived=False).order_by('full_name')
    project = None
    initial = {}
    if not invoice and request.GET.get('project'):
        project = get_object_or_404(projects, pk=request.GET['project'])
        initial = {
            'project': project,
            'client': project.company,
            'subtotal': project.remaining_balance if project.remaining_balance > 0 else project.amount,
            'tax_amount': Decimal('0.00'),
            'issue_date': timezone.localdate(),
            'due_date': timezone.localdate() + timedelta(days=14),
            'status': Invoice.DRAFT,
            'notes': f'Project invoice for {project.name}. Payment instructions placeholder.',
        }
    form = InvoiceForm(
        request.POST or None,
        instance=invoice,
        clients=clients,
        projects=projects,
        initial=initial,
    )
    if form.is_valid():
        is_new = invoice is None
        invoice = form.save(commit=False)
        invoice.created_by = invoice.created_by or request.user
        invoice.updated_by = request.user
        invoice.recalculate(commit=False)
        invoice.save()
        log_activity(
            Activity.INVOICE_CREATED if is_new else Activity.INVOICE_UPDATED,
            'Invoice created' if is_new else 'Invoice updated',
            user=request.user,
            client=invoice.client,
            project=invoice.project,
            invoice=invoice,
            description=f'{invoice.invoice_number} saved for {invoice.project.name}.',
        )
        messages.success(request, 'Invoice saved.')
        return redirect('portal_invoice_detail', pk=invoice.pk)
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'title': 'Edit Invoice' if invoice else 'Create Invoice',
        'subtitle': 'Create a Mechways invoice linked to one client and one project.',
        'cancel_url': reverse('portal_invoice_detail', args=(invoice.pk,)) if invoice else reverse('portal_invoice_list'),
        'submit_label': 'Save Invoice',
    })


@portal_staff_required
@portal_capability_required('manage_invoices')
def invoice_pdf(request, pk):
    invoice = get_object_or_404(visible_invoices(request.user), pk=pk)
    invoice.recalculate(commit=True)
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    rows = [
        ['Invoice number', invoice.invoice_number],
        ['Client', invoice.client.full_name],
        ['Project', invoice.project.name],
        ['Project address', invoice.project.project_address or '-'],
        ['Issue date', invoice.issue_date],
        ['Due date', invoice.due_date or '-'],
        ['Description / line items', invoice.notes or f'Mechways services for {invoice.project.name}'],
        ['Subtotal', f'${invoice.subtotal:,.2f}'],
        ['HST / tax', f'${invoice.tax_amount:,.2f}'],
        ['Total', f'${invoice.total:,.2f}'],
        ['Amount paid', f'${invoice.amount_paid:,.2f}'],
        ['Balance', f'${invoice.balance:,.2f}'],
        ['Payment instructions', settings.MECHWAYS_INVOICE_PAYMENT_INSTRUCTIONS],
    ]
    table = Table([[Paragraph(str(a), styles['BodyText']), Paragraph(str(b), styles['BodyText'])] for a, b in rows], colWidths=[1.7 * inch, 4.7 * inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#e3eaed')),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    document.build([
        Paragraph('MECHWAYS', styles['Title']),
        Paragraph('Invoice', styles['Heading1']),
        table,
    ])
    response = HttpResponse(output.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{invoice.invoice_number}.pdf"'
    log_activity(
        Activity.INVOICE_PDF_DOWNLOADED,
        'Invoice PDF downloaded',
        user=request.user,
        client=invoice.client,
        project=invoice.project,
        invoice=invoice,
        description=f'{invoice.invoice_number} PDF downloaded.',
    )
    return response


@portal_staff_required
@portal_capability_required('manage_payments')
def payment_reconciliation(request):
    form = PaymentReconciliationImportForm(request.POST or None, request.FILES or None)
    preview_rows = []
    errors = []
    if request.method == 'POST' and form.is_valid():
        content = request.FILES['csv_file'].read().decode('utf-8-sig')
        reader = csv.DictReader(StringIO(content))
        required = {'date', 'amount', 'payer/reference', 'notes', 'method'}
        missing = required - set(reader.fieldnames or [])
        if missing:
            errors.append(f"Missing columns: {', '.join(sorted(missing))}.")
        else:
            for index, row in enumerate(reader, start=2):
                amount_text = (row.get('amount') or '').strip()
                try:
                    amount = Decimal(amount_text)
                    if amount <= 0:
                        raise ValueError
                except Exception:
                    errors.append(f'Row {index}: amount must be a positive number.')
                    amount = None
                reference = (row.get('payer/reference') or '').strip()
                candidate_invoices = visible_invoices(request.user).filter(
                    Q(invoice_number__icontains=reference) |
                    Q(client__full_name__icontains=reference) |
                    Q(project__name__icontains=reference)
                )[:5]
                preview_rows.append({
                    'row_number': index,
                    'date': row.get('date'),
                    'amount': amount,
                    'reference': reference,
                    'notes': row.get('notes'),
                    'method': row.get('method'),
                    'candidate_invoices': candidate_invoices,
                })
    return render(request, 'architecture/portal/payment_reconciliation.html', {
        'form': form,
        'preview_rows': preview_rows,
        'errors': errors,
    })


@portal_staff_required
@portal_capability_required('view_reports')
def data_quality(request):
    sections = data_quality_sections(request.user)
    blocking_titles = {
        'Projects missing client', 'Projects with blank total fee',
        'Projects with negative balance or overpayment', 'Invoice/payment mismatches',
        'Demo data exists',
    }
    blocking_issues = sum(len(section['items']) for section in sections if section['title'] in blocking_titles)
    return render(request, 'architecture/portal/data_quality.html', {
        'sections': sections,
        'issue_count': sum(len(section['items']) for section in sections),
        'blocking_issues': blocking_issues,
        'ready_for_production': blocking_issues == 0,
    })


@csrf_exempt
def payment_webhook_placeholder(request):
    # Future gateway integration note:
    # Verify provider signatures here, parse provider payloads, map provider payment IDs
    # to invoices/projects, then create Payment records only after idempotency checks.
    # Phase 10 intentionally does not enable real Stripe/Square/bank money movement.
    if request.method != 'POST':
        return HttpResponseBadRequest('Webhook placeholder accepts POST only.')
    expected = getattr(settings, 'MECHWAYS_PAYMENT_WEBHOOK_TOKEN', '')
    supplied = request.headers.get('X-Mechways-Webhook-Token', '')
    if not expected or supplied != expected:
        return HttpResponseForbidden('Payment webhook placeholder is locked.')
    return HttpResponse('Payment webhook placeholder received. No payment was applied.')


@portal_staff_required
@portal_capability_required('manage_payments')
def payment_list(request):
    payments = visible_payments(request.user).order_by('-payment_date', '-id')
    projects = visible_projects(request.user).order_by('name')
    query = request.GET.get('q', '').strip()
    selected_project = request.GET.get('project', '').strip()
    if query:
        payments = payments.filter(
            Q(deal__name__icontains=query) |
            Q(deal__company__full_name__icontains=query) |
            Q(notes__icontains=query)
        )
    if selected_project:
        payments = payments.filter(deal_id=selected_project)
    return render(request, 'architecture/portal/payment_list.html', {
        'payments': payments,
        'query': query,
        'projects': projects,
        'selected_project': selected_project,
    })


@portal_staff_required
@portal_capability_required('manage_payments')
def payment_form(request):
    projects = visible_projects(request.user).filter(is_archived=False).order_by('name')
    client_id = request.GET.get('client')
    if client_id:
        projects = projects.filter(company_id=client_id)
    invoice_id = request.GET.get('invoice')
    selected_invoice = None
    if invoice_id:
        selected_invoice = get_object_or_404(visible_invoices(request.user), pk=invoice_id)
        projects = projects.filter(pk=selected_invoice.project_id)
    currency = default_currency(request.user)
    initial = {
        'deal': selected_invoice.project_id if selected_invoice else request.GET.get('project'),
        'invoice': selected_invoice,
        'payment_date': timezone.localdate(),
    }
    invoices = visible_invoices(request.user).filter(
        project__in=projects,
        status__in=[Invoice.DRAFT, Invoice.SENT, Invoice.PARTIALLY_PAID, Invoice.OVERDUE],
    ).order_by('-issue_date', '-id')
    form = PaymentForm(
        request.POST or None,
        projects=projects,
        invoices=invoices,
        currency=currency,
        initial=initial,
    )
    if form.is_valid():
        payment = form.save(commit=False)
        payment.currency = currency
        if not payment.currency:
            form.add_error(None, 'Configure a default currency before adding payments.')
        else:
            payment.status = Payment.RECEIVED
            payment.save()
            if payment.invoice_id:
                payment.invoice.recalculate(commit=True)
                log_activity(
                    Activity.PAYMENT_MATCHED_TO_INVOICE,
                    'Payment matched to invoice',
                    user=request.user,
                    project=payment.deal,
                    client=payment.deal.company,
                    payment=payment,
                    invoice=payment.invoice,
                    description=f'Payment of ${payment.amount:,.2f} matched to {payment.invoice.invoice_number}.',
                    metadata={'amount': str(payment.amount), 'invoice': payment.invoice.invoice_number},
                )
            log_activity(
                Activity.PAYMENT_ADDED,
                'Payment added',
                user=request.user,
                project=payment.deal,
                payment=payment,
                invoice=payment.invoice,
                description=f'Payment of ${payment.amount:,.2f} recorded for {payment.deal.name}.',
                metadata={
                    'amount': str(payment.amount),
                    'method': payment.payment_method,
                    'invoice': payment.invoice.invoice_number if payment.invoice_id else '',
                },
            )
            messages.success(request, 'Payment saved.')
            return redirect('portal_project_detail', pk=payment.deal_id)
    project_lookup = {
        str(project.pk): {
            'client': project.company.full_name if project.company else 'No client',
            'address': project.project_address or 'No address',
            'total': f'{project.amount or 0:,.2f}',
            'paid': f'{paid_amount(project):,.2f}',
            'balance': f'{project.remaining_balance:,.2f}',
        }
        for project in projects
    }
    return render(request, 'architecture/portal/payment_form.html', {
        'form': form,
        'title': 'Add payment',
        'cancel_url': reverse('portal_payment_list'),
        'project_lookup': project_lookup,
        'invoice_lookup': {
            str(invoice.pk): {
                'number': invoice.invoice_number,
                'status': invoice.get_status_display(),
                'total': f'{invoice.total:,.2f}',
                'paid': f'{invoice.amount_paid:,.2f}',
                'balance': f'{invoice.balance:,.2f}',
            }
            for invoice in invoices
        },
    })


@portal_staff_required
def document_list(request):
    documents = visible_documents(request.user)
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    uploaded_by = request.GET.get('uploaded_by', '').strip()
    date_from = request.GET.get('date_from', '').strip()
    date_to = request.GET.get('date_to', '').strip()
    if category:
        documents = documents.filter(document_type=category)
    if uploaded_by:
        documents = documents.filter(uploaded_by_id=uploaded_by)
    if date_from:
        documents = documents.filter(uploaded_at__date__gte=date_from)
    if date_to:
        documents = documents.filter(uploaded_at__date__lte=date_to)
    if query:
        client_type = ContentType.objects.get_for_model(Company)
        project_type = ContentType.objects.get_for_model(Deal)
        client_ids = visible_clients(request.user).filter(
            Q(full_name__icontains=query) | Q(email__icontains=query) | Q(address__icontains=query)
        ).values_list('pk', flat=True)
        project_ids = visible_projects(request.user).filter(
            Q(name__icontains=query) | Q(project_address__icontains=query) | Q(company__full_name__icontains=query)
        ).values_list('pk', flat=True)
        documents = documents.filter(
            Q(file__icontains=query) |
            Q(content_type=client_type, object_id__in=client_ids) |
            Q(content_type=project_type, object_id__in=project_ids)
        )
    return render(request, 'architecture/portal/document_list.html', {
        'documents': documents,
        'document_types': TheFile.DOCUMENT_TYPE_CHOICES,
        'uploaders': get_active_users().order_by('username'),
        'query': query,
        'category': category,
        'uploaded_by': uploaded_by,
        'date_from': date_from,
        'date_to': date_to,
    })


@portal_staff_required
@portal_capability_required('manage_documents')
def document_form(request):
    clients = visible_clients(request.user).order_by('full_name')
    projects = visible_projects(request.user).order_by('name')
    initial = {
        'client': request.GET.get('client'),
        'project': request.GET.get('project'),
    }
    form = DocumentForm(
        request.POST or None,
        request.FILES or None,
        clients=clients,
        projects=projects,
        initial=initial,
    )
    if form.is_valid():
        document = form.save(commit=False)
        document.content_object = form.cleaned_data.get('project') or form.cleaned_data['client']
        document.uploaded_by = request.user
        document.save()
        related_project = form.cleaned_data.get('project')
        related_client = form.cleaned_data.get('client') if not related_project else related_project.company
        log_activity(
            Activity.DOCUMENT_UPLOADED,
            'Document uploaded',
            user=request.user,
            client=related_client,
            project=related_project,
            document=document,
            description=f'{document} uploaded.',
            metadata={'document_type': document.document_type},
        )
        messages.success(request, 'Document uploaded.')
        return redirect('portal_document_list')
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'title': 'Upload Document',
        'subtitle': 'Attach the file to the correct project or client so staff can find it later.',
        'cancel_url': reverse('portal_document_list'),
        'multipart': True,
        'submit_label': 'Upload Document',
    })


@portal_staff_required
@portal_capability_required('assign_staff')
def staff_list(request):
    return render(request, 'architecture/portal/staff_list.html', {
        'staff_rows': staff_workload_rows(),
    })


@portal_staff_required
@portal_capability_required('assign_staff')
def staff_form(request, pk=None):
    staff_user = get_object_or_404(get_user_model().objects.filter(is_staff=True), pk=pk) if pk else None
    form = StaffUserForm(request.POST or None, instance=staff_user)
    if form.is_valid():
        staff_user = form.save()
        messages.success(request, 'Staff account saved.')
        return redirect('portal_staff_list')
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'title': 'Edit Staff' if staff_user else 'Add Staff',
        'subtitle': 'Manage portal staff details and Mechways ERP role.',
        'cancel_url': reverse('portal_staff_list'),
        'submit_label': 'Save Staff',
    })


def project_delete_blocked(project):
    project_type = ContentType.objects.get_for_model(Deal)
    return any((
        project.payment_set.exists(),
        project.files.exists(),
        bool(project.workflow.strip()),
        bool(project.stages_dates.strip()),
        project.important,
        LogEntry.objects.filter(content_type=project_type, object_id=str(project.pk)).exists(),
    ))


@portal_staff_required
@portal_capability_required('manage_records')
def project_manage(request, pk, action):
    project = get_object_or_404(visible_projects(request.user), pk=pk)
    if action not in ('archive', 'restore', 'delete'):
        return redirect('portal_project_detail', pk=project.pk)
    blocked = action == 'delete' and project_delete_blocked(project)
    if request.method == 'POST':
        if action == 'archive':
            project.is_archived = True
            project.save(update_fields=['is_archived'])
            log_activity(
                Activity.PROJECT_ARCHIVED,
                'Project archived',
                user=request.user,
                project=project,
                description=f'{project.name} was archived.',
            )
            messages.success(request, 'Project archived successfully.')
            return redirect('portal_project_detail', pk=project.pk)
        if action == 'restore':
            project.is_archived = False
            project.save(update_fields=['is_archived'])
            log_activity(
                Activity.PROJECT_RESTORED,
                'Project restored',
                user=request.user,
                project=project,
                description=f'{project.name} was restored.',
            )
            messages.success(request, 'Project restored successfully.')
            return redirect('portal_project_detail', pk=project.pk)
        if blocked:
            log_activity(
                Activity.DELETE_BLOCKED,
                'Project delete blocked',
                user=request.user,
                project=project,
                description='Project contains financial records, documents, workflow history, or important history.',
            )
            messages.error(
                request,
                'This project contains financial records or documents and cannot be deleted. Archive instead.',
            )
            return redirect('portal_project_detail', pk=project.pk)
        try:
            project.delete()
        except ProtectedError:
            log_activity(
                Activity.DELETE_BLOCKED,
                'Project delete blocked',
                user=request.user,
                project=project,
                description='Project contains protected financial records.',
            )
            messages.error(request, 'This project contains financial records and cannot be deleted. Archive instead.')
            return redirect('portal_project_detail', pk=project.pk)
        messages.success(request, 'Project deleted successfully.')
        return redirect('portal_project_list')
    return render(request, 'architecture/portal/confirm_record_action.html', {
        'record': project,
        'record_type': 'project',
        'action': action,
        'blocked': blocked,
        'cancel_url': reverse('portal_project_detail', args=(project.pk,)),
    })


@portal_staff_required
@portal_capability_required('manage_records')
def client_manage(request, pk, action):
    client = get_object_or_404(visible_clients(request.user), pk=pk)
    if action not in ('archive', 'restore', 'delete'):
        return redirect('portal_client_detail', pk=client.pk)
    blocked = action == 'delete' and client.deals.exists()
    if action == 'delete' and not can(request.user, 'delete_clients'):
        messages.error(request, 'Only Mechways Admin can permanently delete clients. Archive instead.')
        return redirect('portal_client_detail', pk=client.pk)
    if request.method == 'POST':
        if action == 'archive':
            client.is_archived = True
            client.save(update_fields=['is_archived'])
            log_activity(
                Activity.CLIENT_ARCHIVED,
                'Client archived',
                user=request.user,
                client=client,
                description=f'{client.full_name} was archived.',
            )
            messages.success(request, 'Client archived successfully.')
            return redirect('portal_client_detail', pk=client.pk)
        if action == 'restore':
            client.is_archived = False
            client.save(update_fields=['is_archived'])
            log_activity(
                Activity.CLIENT_RESTORED,
                'Client restored',
                user=request.user,
                client=client,
                description=f'{client.full_name} was restored.',
            )
            messages.success(request, 'Client restored successfully.')
            return redirect('portal_client_detail', pk=client.pk)
        if blocked:
            log_activity(
                Activity.DELETE_BLOCKED,
                'Client delete blocked',
                user=request.user,
                client=client,
                description='Client has existing projects.',
            )
            messages.error(request, 'Cannot delete client because projects exist. Archive instead.')
            return redirect('portal_client_detail', pk=client.pk)
        client.delete()
        messages.success(request, 'Client deleted successfully.')
        return redirect('portal_client_list')
    return render(request, 'architecture/portal/confirm_record_action.html', {
        'record': client,
        'record_type': 'client',
        'action': action,
        'blocked': blocked,
        'cancel_url': reverse('portal_client_detail', args=(client.pk,)),
    })


@portal_staff_required
def my_work(request):
    target = request.user
    if can(request.user, 'assign_staff') and request.GET.get('staff'):
        target = get_object_or_404(get_user_model().objects.filter(is_staff=True), pk=request.GET['staff'])
    today = timezone.localdate()
    assignments = ProjectAssignment.objects.select_related(
        'project', 'project__company', 'project__city', 'employee'
    ).filter(
        employee=target,
        active=True,
        project__is_archived=False,
        project__active=True,
    )
    assignment_project_ids = assignments.values_list('project_id', flat=True)
    projects = Deal.objects.select_related('company', 'owner', 'city').filter(
        Q(owner=target) | Q(co_owner=target) | Q(pk__in=assignment_project_ids),
        is_archived=False,
        active=True,
    ).distinct().order_by('deadline', 'name')
    legacy_tasks = Task.objects.select_related('stage', 'owner').filter(
        responsible=target,
        active=True,
    ).distinct().order_by('next_step_date', 'due_date')
    staff_tasks = StaffTask.objects.select_related('project', 'project__company').filter(
        assigned_employee=target,
    ).order_by('status', 'due_date', 'title')
    open_staff_tasks = staff_tasks.exclude(status=StaffTask.COMPLETED)
    deadlines = projects.filter(deadline__isnull=False).order_by('deadline')
    overdue_projects = deadlines.filter(deadline__lt=today)
    overdue_tasks = legacy_tasks.filter(
        Q(due_date__lt=today) | Q(next_step_date__lt=today)
    ).distinct()
    overdue_staff_tasks = open_staff_tasks.filter(due_date__lt=today)
    due_this_week = open_staff_tasks.filter(
        due_date__gte=today,
        due_date__lte=today + timedelta(days=7),
    )
    recent_projects = Deal.objects.filter(
        Q(owner=target) | Q(modified_by=target) | Q(pk__in=assignment_project_ids),
    ).order_by('-update_date')[:8]
    recent_documents = TheFile.objects.filter(uploaded_by=target).select_related('content_type').order_by('-uploaded_at')[:8]
    payments = visible_payments(request.user).filter(deal__in=projects).order_by('-payment_date', '-id')[:8]
    ensure_deadline_notifications(target, projects, today)
    ensure_task_notifications(target, open_staff_tasks, today)
    notifications = PortalNotification.objects.filter(user=target).select_related('project', 'task', 'comment')[:10]
    recent_activity = visible_activity(request.user).filter(
        Q(project__in=projects) | Q(task__assigned_employee=target) | Q(user=target)
    )[:10]
    recent_comments = ProjectComment.objects.select_related('project', 'author').filter(project__in=projects)[:8]
    workload = []
    if can(request.user, 'assign_staff'):
        for employee in get_active_users().order_by('username'):
            employee_projects = ProjectAssignment.objects.filter(
                employee=employee,
                active=True,
                project__is_archived=False,
                project__active=True,
            ).values('project_id').distinct().count()
            employee_tasks = StaffTask.objects.filter(assigned_employee=employee)
            workload.append({
                'employee': employee,
                'active_projects': employee_projects,
                'overdue': employee_tasks.exclude(status=StaffTask.COMPLETED).filter(due_date__lt=today).count(),
                'completed': employee_tasks.filter(status=StaffTask.COMPLETED).count(),
            })
    return render(request, 'architecture/portal/my_work.html', {
        'staff_record': target,
        'staff_roles': target.groups.values_list('name', flat=True),
        'staff_choices': get_active_users().order_by('username') if can(request.user, 'assign_staff') else None,
        'assignments': assignments.order_by('discipline', 'project__deadline'),
        'projects': projects,
        'tasks': legacy_tasks,
        'staff_tasks': open_staff_tasks,
        'due_this_week': due_this_week,
        'completed_tasks': staff_tasks.filter(status=StaffTask.COMPLETED)[:8],
        'upcoming_deadlines': deadlines.filter(deadline__gte=today)[:8],
        'overdue_projects': overdue_projects,
        'overdue_tasks': overdue_tasks,
        'overdue_staff_tasks': overdue_staff_tasks,
        'overdue_count': overdue_projects.count() + overdue_tasks.count() + overdue_staff_tasks.count(),
        'important_projects': projects.filter(important=True),
        'recent_projects': recent_projects,
        'recent_documents': recent_documents,
        'recent_payments': payments,
        'notifications': notifications,
        'recent_activity': recent_activity,
        'recent_comments': recent_comments,
        'workload': workload,
    })


@portal_staff_required
def notification_read(request, pk=None):
    notifications = PortalNotification.objects.filter(user=request.user)
    if pk is not None:
        notifications = notifications.filter(pk=pk)
    if request.method == 'POST':
        notifications.update(read_at=timezone.now())
        messages.success(request, 'Notification marked as read.')
    return redirect(request.POST.get('next') or reverse('portal_my_work'))


@portal_staff_required
@portal_capability_required('assign_staff')
def task_follow_up_edit(request, pk):
    task = get_object_or_404(Task, pk=pk) if pk else None
    initial = {}
    project = None
    if not task and request.GET.get('project'):
        project = get_object_or_404(visible_projects(request.user), pk=request.GET['project'])
        initial = {
            'name': f'Follow up: {project.name}',
            'responsible': [project.owner_id or request.user.pk],
            'next_step': project.next_step or 'Review project status',
            'next_step_date': project.next_step_date or get_delta_date(1),
            'note': f'Related project: {project.name}',
        }
    form = TaskFollowUpForm(request.POST or None, instance=task, staff=get_active_users(), initial=initial)
    if form.is_valid():
        task = form.save(commit=False)
        if not task.stage:
            task.stage = TaskStage.objects.filter(default=True).first() or TaskStage.objects.first()
        if not task.stage:
            form.add_error(None, 'Create a task stage before adding follow-ups.')
            return render(request, 'architecture/portal/form.html', {
                'form': form,
                'title': 'Edit task / follow-up' if task.pk else 'Add follow-up / task',
                'subtitle': 'Create a simple next-step reminder for assigned staff.',
                'cancel_url': reverse('portal_project_detail', args=(project.pk,)) if project else reverse('portal_my_work'),
                'submit_label': 'Save Follow-up',
            })
        task.owner = task.owner or request.user
        task.modified_by = request.user
        task.save()
        form.save_m2m()
        messages.success(request, 'Task / follow-up saved.')
        if project:
            return redirect('portal_project_detail', pk=project.pk)
        return redirect('portal_my_work')
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'title': 'Edit task / follow-up' if task else 'Add follow-up / task',
        'subtitle': 'Create a simple next-step reminder for assigned staff.',
        'cancel_url': reverse('portal_project_detail', args=(project.pk,)) if project else reverse('portal_my_work'),
        'submit_label': 'Save Follow-up',
    })


@portal_staff_required
def staff_task_form(request, pk=None):
    task = get_object_or_404(StaffTask, pk=pk) if pk else None
    project = None
    if task:
        project = get_object_or_404(visible_projects(request.user), pk=task.project_id)
    elif request.GET.get('project'):
        project = get_object_or_404(visible_projects(request.user), pk=request.GET['project'])
    can_manage = can(request.user, 'assign_staff')
    if not can_manage and (not task or task.assigned_employee_id != request.user.id):
        return HttpResponseForbidden(
            'You can update only tasks assigned to you. Ask a Mechways manager if this task needs reassignment.'
        )
    projects = visible_projects(request.user).filter(is_archived=False)
    staff = assignable_staff(request.user) if can_manage else get_user_model().objects.filter(pk=request.user.pk)
    initial = {}
    if project and not task:
        assignment = project.staff_assignments.filter(active=True).first()
        initial = {
            'project': project,
            'assigned_employee': assignment.employee if assignment else request.user,
            'discipline': assignment.discipline if assignment else 'other',
        }
    previous_employee_id = task.assigned_employee_id if task else None
    previous_status = task.status if task else None
    is_new_task = task is None
    form = StaffTaskForm(
        request.POST or None,
        instance=task,
        projects=projects,
        staff=staff,
        readonly_assignment=not can_manage,
        initial=initial,
    )
    if form.is_valid():
        staff_task = form.save(commit=False)
        if not can_manage and staff_task.assigned_employee_id != request.user.id:
            return HttpResponseForbidden('You can update only tasks assigned to you.')
        staff_task.created_by = staff_task.created_by or request.user
        staff_task.save()
        if staff_task.assigned_employee_id != previous_employee_id:
            notify(
                staff_task.assigned_employee,
                f'New task assigned: {staff_task.title}',
                staff_task.project,
                task=staff_task,
            )
        if previous_status and previous_status != staff_task.status:
            log_activity(
                Activity.STAFF_TASK_STATUS_CHANGED,
                'Staff task status changed',
                user=request.user,
                project=staff_task.project,
                task=staff_task,
                description=f'{staff_task.title} changed from {previous_status} to {staff_task.status}.',
                metadata={'from': previous_status, 'to': staff_task.status},
            )
        else:
            log_activity(
                Activity.STAFF_TASK_CREATED if is_new_task else Activity.STAFF_TASK_UPDATED,
                'Staff task created' if is_new_task else 'Staff task updated',
                user=request.user,
                project=staff_task.project,
                task=staff_task,
                description=f'{staff_task.title} saved for {user_label(staff_task.assigned_employee)}.',
            )
        messages.success(request, 'Staff task saved.')
        return redirect('portal_my_work')
    return render(request, 'architecture/portal/form.html', {
        'form': form,
        'title': 'Edit Staff Task' if task else 'Add Staff Task',
        'subtitle': 'Create or update assigned project work by discipline.',
        'cancel_url': reverse('portal_project_detail', args=(project.pk,)) if project else reverse('portal_my_work'),
        'submit_label': 'Save Staff Task',
    })


@portal_staff_required
@portal_capability_required('view_reports')
def reports(request):
    form = ReportFilterForm(request.GET or None, clients=visible_clients(request.user))
    projects = apply_report_filters(visible_projects(request.user).order_by('deadline', 'name'), form)
    project_list = list(projects)
    invoices = visible_invoices(request.user).filter(project__in=project_list).order_by('due_date', 'invoice_number')
    query = request.GET.urlencode()
    return render(request, 'architecture/portal/reports.html', {
        'form': form,
        'projects': project_list,
        'invoices': invoices,
        'active_count': sum(project.current_status == Deal.ACTIVE for project in project_list),
        'completed_count': sum(project.current_status == Deal.COMPLETED for project in project_list),
        'pending_count': sum(project.remaining_balance > 0 for project in project_list),
        'unpaid_invoice_count': invoices.filter(balance__gt=0).exclude(status=Invoice.CANCELLED).count(),
        'overdue_invoice_count': invoices.filter(status=Invoice.OVERDUE).count(),
        'outstanding_balance': sum(
            max(project.remaining_balance, 0) for project in project_list
        ),
        'excel_url': f"{reverse('portal_report_excel')}?{query}",
        'pdf_url': f"{reverse('portal_report_pdf')}?{query}",
    })


def report_projects(request):
    form = ReportFilterForm(request.GET or None, clients=visible_clients(request.user))
    return apply_report_filters(visible_projects(request.user).order_by('name'), form)


@portal_staff_required
@portal_capability_required('view_reports')
def export_projects_excel(request):
    output = BytesIO()
    projects = list(report_projects(request))
    invoices = visible_invoices(request.user).filter(project__in=projects)
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        pd.DataFrame(project_rows(projects)).to_excel(writer, index=False, sheet_name='Projects')
        pd.DataFrame(invoice_rows(invoices)).to_excel(writer, index=False, sheet_name='Invoices')
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="mechways-project-report.xlsx"'
    log_activity(
        Activity.REPORT_EXPORTED,
        'Excel report exported',
        user=request.user,
        description='Project report exported to Excel.',
        metadata={'format': 'xlsx'},
    )
    return response


@portal_staff_required
@portal_capability_required('view_reports')
def export_projects_pdf(request):
    projects = list(report_projects(request))
    rows = project_rows(projects)
    invoices = invoice_rows(visible_invoices(request.user).filter(project__in=projects))
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(letter),
        leftMargin=0.35 * inch,
        rightMargin=0.35 * inch,
        topMargin=0.4 * inch,
        bottomMargin=0.4 * inch,
    )
    styles = getSampleStyleSheet()
    headings = ['Project', 'Client', 'Service', 'Deadline', 'Total fee', 'Paid amount', 'Remaining balance', 'Status']
    table_rows = [headings]
    for row in rows:
        table_rows.append([Paragraph(str(row[heading]), styles['BodyText']) for heading in headings])
    table = Table(
        table_rows,
        repeatRows=1,
        colWidths=[1.45 * inch, 1.2 * inch, 1.15 * inch, 0.8 * inch, 0.7 * inch, 0.75 * inch, 0.9 * inch, 0.8 * inch],
    )
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#163b4a')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f7f8')]),
    ]))
    story = [Paragraph('Mechways Project and Invoice Report', styles['Title']), table]
    invoice_headings = ['Invoice number', 'Client', 'Project', 'Due date', 'Status', 'Total', 'Amount paid', 'Balance']
    invoice_table_rows = [invoice_headings]
    for row in invoices:
        invoice_table_rows.append([Paragraph(str(row[heading]), styles['BodyText']) for heading in invoice_headings])
    invoice_table = Table(
        invoice_table_rows,
        repeatRows=1,
        colWidths=[0.95 * inch, 1.1 * inch, 1.2 * inch, 0.75 * inch, 0.85 * inch, 0.7 * inch, 0.75 * inch, 0.7 * inch],
    )
    invoice_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#287487')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f5f7f8')]),
    ]))
    story.extend([Paragraph('Invoice Summary', styles['Heading2']), invoice_table])
    document.build(story)
    response = HttpResponse(output.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="mechways-project-report.pdf"'
    log_activity(
        Activity.REPORT_EXPORTED,
        'PDF report exported',
        user=request.user,
        description='Project report exported to PDF.',
        metadata={'format': 'pdf'},
    )
    return response


@portal_staff_required
@portal_capability_required('import_tracker')
def tracker_import(request):
    preview = None
    form = TrackerImportForm(request.POST or None, request.FILES or None)
    latest_batch = ImportBatch.objects.filter(undone_at__isnull=True).first() if is_system_admin(request.user) else None
    if request.method == 'POST' and request.POST.get('action') == 'preview' and form.is_valid():
        workbook = request.FILES['workbook']
        content = workbook.read()
        if len(content) > 5 * 1024 * 1024:
            form.add_error('workbook', 'Workbook is too large. Use a file smaller than 5 MB.')
        else:
            mode = ImportBatch.FIRST_TIME_MIGRATION if form.cleaned_data.get('first_time_migration') else ImportBatch.NORMAL
            preview = preview_workbook(BytesIO(content), mode=mode)
            request.session['tracker_import'] = base64.b64encode(content).decode('ascii')
            request.session['tracker_import_file_name'] = workbook.name
            request.session['tracker_import_mode'] = preview.mode
    if request.method == 'POST' and request.POST.get('action') == 'import':
        encoded = request.session.get('tracker_import')
        if not encoded:
            messages.error(request, 'Upload and preview the workbook before importing.')
        else:
            mode = request.session.get('tracker_import_mode', ImportBatch.NORMAL)
            preview = preview_workbook(BytesIO(base64.b64decode(encoded)), mode=mode)
            try:
                imported = import_preview(
                    preview,
                    request.user,
                    file_name=request.session.get('tracker_import_file_name', ''),
                    mode=mode,
                )
            except ImportValidationError as exc:
                messages.error(request, str(exc))
            else:
                request.session.pop('tracker_import', None)
                request.session.pop('tracker_import_file_name', None)
                request.session.pop('tracker_import_mode', None)
                messages.success(
                    request,
                    f"Import complete. Batch #{imported['batch_id']}: {imported['clients']} clients, "
                    f"{imported['projects']} projects, {imported['invoices']} invoices, "
                    f"and {imported['payments']} payments created. "
                    f"{imported['duplicates_skipped']} duplicates skipped/reused. "
                    f"{imported['warnings']} warnings reviewed."
                )
                log_activity(
                    Activity.IMPORT_COMPLETED,
                    'Excel import completed',
                    user=request.user,
                    description=(
                        f"{imported['clients']} clients, {imported['projects']} projects, "
                        f"{imported['invoices']} invoices, and {imported['payments']} payments imported."
                    ),
                    metadata=imported,
                )
                return redirect('portal_dashboard')
    return render(request, 'architecture/portal/tracker_import.html', {
        'form': form,
        'preview': preview,
        'latest_batch': latest_batch,
    })


@portal_staff_required
def tracker_import_undo(request, pk):
    if not is_system_admin(request.user):
        return HttpResponseForbidden('Only a Mechways System Admin can undo an import batch.')
    batch = get_object_or_404(ImportBatch, pk=pk, undone_at__isnull=True)
    expected_confirmation = 'FINAL-UNDO' if batch.is_finalized else 'UNDO'
    if batch.is_finalized and not request.user.is_superuser:
        messages.error(
            request,
            'This import batch is finalized. A superuser must type FINAL-UNDO to roll it back.'
        )
        return redirect('portal_tracker_import')
    if request.method != 'POST' or request.POST.get('confirm') != expected_confirmation:
        messages.error(request, f'Type {expected_confirmation} to confirm the import rollback.')
        return redirect('portal_tracker_import')
    result = undo_import_batch(batch, request.user)
    if result['errors']:
        messages.error(request, 'Some imported records could not be removed: ' + ' '.join(result['errors']))
    else:
        messages.success(
            request,
            f"Import batch #{batch.pk} undone: {result['clients']} clients, "
            f"{result['projects']} projects, {result['invoices']} invoices, "
            f"and {result['payments']} payments removed."
        )
    return redirect('portal_tracker_import')


@portal_staff_required
def tracker_import_finalize(request, pk):
    if not is_system_admin(request.user):
        return HttpResponseForbidden('Only a Mechways System Admin can finalize an import batch.')
    batch = get_object_or_404(ImportBatch, pk=pk, undone_at__isnull=True)
    if request.method != 'POST' or request.POST.get('confirm') != 'FINALIZE':
        messages.error(request, 'Type FINALIZE to lock this import batch after review.')
        return redirect('portal_tracker_import')
    batch.finalized_at = timezone.now()
    batch.finalized_by = request.user
    batch.save(update_fields=('finalized_at', 'finalized_by'))
    messages.success(request, f'Import batch #{batch.pk} finalized. Rollback now requires superuser confirmation.')
    return redirect('portal_tracker_import')


@portal_staff_required
@portal_capability_required('import_tracker')
def tracker_template(request):
    output = BytesIO()
    sample = pd.DataFrame([{
        'Client Name': 'Sample Client',
        'Phone': '519-555-0100',
        'Email': 'sample@example.com',
        'Address': '100 King Street',
        'City': 'Waterloo',
        'Project Name': 'Sample Basement Permit',
        'Project Type': 'basement-permit',
        'Service Category': 'permits',
        'Start Date': timezone.localdate(),
        'Deadline': timezone.localdate() + timedelta(days=30),
        'Total Fee': 2500,
        'Paid Amount': 500,
        'Balance': 2000,
        'Payment Date': timezone.localdate(),
        'Payment Method': 'bank-transfer',
        'Payment Reference': 'ETR-SAMPLE-1001',
        'Notes': 'Replace this row with company tracker data.',
        'Status': 'active',
        'Permit Status': 'in-preparation',
        'Invoice Number': 'MW-SAMPLE-1001',
        'Invoice Date': timezone.localdate(),
        'Invoice Due Date': timezone.localdate() + timedelta(days=14),
        'Subtotal': 2500,
        'Tax': 325,
        'Total': 2825,
        'Invoice Status': 'sent',
    }], columns=TRACKER_COLUMNS)
    sample.to_excel(output, index=False, sheet_name='Tracker', engine='xlsxwriter')
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="mechways-import-template.xlsx"'
    return response
