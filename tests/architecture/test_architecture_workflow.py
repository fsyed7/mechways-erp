from datetime import date
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from architecture.constants import ONTARIO_SERVICE_AREAS
from architecture.forms import PaymentForm
from architecture.forms import ProjectForm
from architecture.importer import import_preview
from architecture.importer import preview_workbook
from architecture.importer import undo_import_batch
from architecture.models import Activity
from architecture.models import ImportedRecord
from architecture.models import ImportBatch
from architecture.models import Invoice
from architecture.models import PortalNotification
from architecture.models import ProjectComment
from architecture.models import ProjectAssignment
from architecture.models import StaffTask
from crm.models import Company
from crm.models import Currency
from crm.models import Deal
from crm.models import Payment
from common.models import TheFile
from tasks.models import Task
from tasks.models import TaskStage
from webcrm.settings import database_from_url


class ArchitectureWorkflowTest(TestCase):
    fixtures = ('groups.json',)

    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username='architect',
            email='architect@example.com',
            password='test-password',
        )
        self.currency = Currency.objects.create(
            name='CAD',
            is_state_currency=True,
            is_marketing_currency=True,
        )
        self.client_record = Company.objects.create(
            full_name='Sample Client',
            email='client@example.com',
            owner=self.user,
        )
        self.project = Deal.objects.create(
            name='Basement Permit',
            company=self.client_record,
            service_category='permits',
            project_type='basement-permit',
            project_address='123 Example Street',
            permit_status='submitted',
            start_date=timezone.localdate(),
            deadline=timezone.localdate() + timedelta(days=14),
            amount=Decimal('1200.00'),
            current_status=Deal.ACTIVE,
            active=True,
            next_step='Follow up with municipality',
            next_step_date=timezone.localdate() + timedelta(days=3),
            owner=self.user,
        )
        Payment.objects.create(
            deal=self.project,
            amount=Decimal('450.00'),
            currency=self.currency,
            payment_method='bank-transfer',
            status=Payment.RECEIVED,
        )
        self.client.force_login(self.user)

    def test_remaining_balance_uses_received_transactions(self):
        self.assertEqual(self.project.remaining_balance, Decimal('750.00'))

    def test_payment_history_protects_project_from_accidental_delete(self):
        with self.assertRaises(ProtectedError):
            self.project.delete()

    def test_my_work_shows_assigned_project_and_follow_up(self):
        stage = TaskStage.objects.create(name='Open', default=True, active=True)
        task = Task.objects.create(
            name='Call municipality',
            stage=stage,
            next_step='Confirm permit review',
            next_step_date=timezone.localdate() + timedelta(days=1),
            owner=self.user,
        )
        task.responsible.add(self.user)

        response = self.client.get(reverse('portal_my_work'))

        self.assertContains(response, 'Basement Permit')
        self.assertContains(response, 'Call municipality')
        self.assertContains(response, 'All related active projects')

    def test_manager_can_assign_project_by_discipline_and_staff_sees_my_work(self):
        staff = get_user_model().objects.create_user(
            'ahmed',
            first_name='Ahmed',
            last_name='Khan',
            email='ahmed@example.com',
            password='password',
            is_staff=True,
        )
        staff.groups.add(Group.objects.get_or_create(name='Mechways Engineer')[0])

        response = self.client.post(reverse('portal_project_edit', args=(self.project.pk,)), {
            'company': self.client_record.pk,
            'name': self.project.name,
            'service_category': self.project.service_category,
            'project_type': self.project.project_type,
            'project_address': self.project.project_address,
            'city': self.project.city_id or '',
            'design_stage': 'concept',
            'permit_status': self.project.permit_status,
            'start_date': self.project.start_date,
            'deadline': self.project.deadline,
            'amount': self.project.amount,
            'current_status': self.project.current_status,
            'description': 'Mechanical review required.',
            'assignments-TOTAL_FORMS': '4',
            'assignments-INITIAL_FORMS': '0',
            'assignments-MIN_NUM_FORMS': '0',
            'assignments-MAX_NUM_FORMS': '1000',
            'assignments-0-employee': staff.pk,
            'assignments-0-discipline': 'mechanical',
            'assignments-0-requirements': 'HVAC layout and plumbing coordination.',
            'assignments-0-active': 'on',
        })

        self.assertRedirects(response, reverse('portal_project_detail', args=(self.project.pk,)))
        self.assertTrue(ProjectAssignment.objects.filter(
            project=self.project,
            employee=staff,
            discipline='mechanical',
            requirements__icontains='HVAC layout',
        ).exists())
        self.assertTrue(PortalNotification.objects.filter(
            user=staff,
            message__icontains='New project assigned',
        ).exists())

        self.client.force_login(staff)
        response = self.client.get(reverse('portal_my_work'))
        self.assertContains(response, 'Basement Permit')
        self.assertContains(response, 'Mechanical HVAC')
        self.assertContains(response, 'HVAC layout and plumbing coordination')
        self.assertContains(response, 'New project assigned')

    def test_staff_task_assignment_visibility_update_and_manager_workload(self):
        staff = get_user_model().objects.create_user('john', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Architect')[0])
        other_staff = get_user_model().objects.create_user('sarah', password='password', is_staff=True)
        other_staff.groups.add(Group.objects.get_or_create(name='Mechways Engineer')[0])
        ProjectAssignment.objects.create(
            project=self.project,
            employee=staff,
            discipline='architectural',
            requirements='Prepare architectural drawings.',
            assigned_by=self.user,
        )
        task = StaffTask.objects.create(
            project=self.project,
            title='Complete floor plan',
            description='Prepare permit drawing floor plan.',
            assigned_employee=staff,
            discipline='architectural',
            priority=StaffTask.HIGH,
            due_date=timezone.localdate() + timedelta(days=2),
            created_by=self.user,
        )

        self.client.force_login(staff)
        response = self.client.get(reverse('portal_my_work'))
        self.assertContains(response, 'Complete floor plan')
        self.assertContains(response, 'Due This Week')
        self.assertContains(response, 'Prepare architectural drawings')

        self.client.force_login(other_staff)
        self.assertEqual(
            self.client.get(reverse('portal_staff_task_edit', args=(task.pk,))).status_code,
            404,
        )

        self.client.force_login(staff)
        response = self.client.post(reverse('portal_staff_task_edit', args=(task.pk,)), {
            'status': StaffTask.COMPLETED,
            'notes': 'Floor plan completed and uploaded.',
        })
        self.assertRedirects(response, reverse('portal_my_work'))
        task.refresh_from_db()
        self.assertEqual(task.status, StaffTask.COMPLETED)
        self.assertIsNotNone(task.completed_at)

        self.client.force_login(self.user)
        response = self.client.get(reverse('portal_my_work'))
        self.assertContains(response, 'Manager workload view')
        self.assertContains(response, 'john')

    def test_activity_created_for_client_project_payment_and_document_workflow(self):
        response = self.client.post(reverse('portal_client_add'), {
            'full_name': 'Activity Client',
            'phone': '416-555-0101',
            'email': 'activity@example.com',
            'address': '1 Activity Street',
            'city_name': 'Toronto',
            'notes': 'Activity test.',
        })
        client_record = Company.objects.get(full_name='Activity Client')
        self.assertRedirects(response, reverse('portal_client_detail', args=(client_record.pk,)))
        self.assertTrue(Activity.objects.filter(action=Activity.CLIENT_CREATED, client=client_record).exists())

        response = self.client.post(reverse('portal_project_add'), {
            'company': client_record.pk,
            'name': 'Activity Permit',
            'service_category': 'permits',
            'project_type': 'basement-permit',
            'project_address': '1 Activity Street',
            'city': self.project.city_id or '',
            'design_stage': 'concept',
            'permit_status': 'in-preparation',
            'start_date': timezone.localdate(),
            'deadline': timezone.localdate() + timedelta(days=30),
            'amount': '1800.00',
            'current_status': Deal.ACTIVE,
            'description': 'Activity project.',
        })
        project = Deal.objects.get(name='Activity Permit')
        self.assertRedirects(response, reverse('portal_project_detail', args=(project.pk,)))
        self.assertTrue(Activity.objects.filter(action=Activity.PROJECT_CREATED, project=project).exists())

        response = self.client.post(reverse('portal_payment_add'), {
            'deal': project.pk,
            'payment_date': timezone.localdate(),
            'amount': '400.00',
            'payment_method': 'cash',
            'notes': 'Deposit',
        })
        self.assertRedirects(response, reverse('portal_project_detail', args=(project.pk,)))
        self.assertTrue(Activity.objects.filter(action=Activity.PAYMENT_ADDED, project=project).exists())

        upload = SimpleUploadedFile('permit-drawing.pdf', b'file', content_type='application/pdf')
        response = self.client.post(reverse('portal_document_add'), {
            'project': project.pk,
            'document_type': 'drawing',
            'file': upload,
        })
        self.assertRedirects(response, reverse('portal_document_list'))
        self.assertTrue(Activity.objects.filter(action=Activity.DOCUMENT_UPLOADED, project=project).exists())

        detail = self.client.get(reverse('portal_project_detail', args=(project.pk,)))
        self.assertContains(detail, 'Activity timeline')
        self.assertContains(detail, 'Payment added')
        client_detail = self.client.get(reverse('portal_client_detail', args=(client_record.pk,)))
        self.assertContains(client_detail, 'Activity timeline')
        self.assertContains(client_detail, 'Client created')

    def test_project_comment_mentions_create_notification_and_my_work_activity(self):
        staff = get_user_model().objects.create_user('mentionstaff', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Engineer')[0])
        ProjectAssignment.objects.create(
            project=self.project,
            employee=staff,
            discipline='mechanical',
            requirements='Review HVAC.',
            assigned_by=self.user,
        )

        response = self.client.post(reverse('portal_project_detail', args=(self.project.pk,)), {
            'action': 'add-comment',
            'message': 'Please review this today @mentionstaff',
            'important': 'on',
        })

        self.assertRedirects(response, reverse('portal_project_detail', args=(self.project.pk,)))
        comment = ProjectComment.objects.get(project=self.project)
        self.assertTrue(comment.important)
        self.assertTrue(Activity.objects.filter(action=Activity.COMMENT_ADDED, comment=comment).exists())
        notification = PortalNotification.objects.get(user=staff, comment=comment)
        self.assertIn('mentioned you', notification.message)

        self.client.force_login(staff)
        my_work = self.client.get(reverse('portal_my_work'))
        self.assertContains(my_work, 'mentioned you')
        self.assertContains(my_work, 'Please review this today')

        response = self.client.post(reverse('portal_notification_read', args=(notification.pk,)), {
            'next': reverse('portal_my_work'),
        })
        self.assertRedirects(response, reverse('portal_my_work'))
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_staff_only_sees_activity_for_assigned_projects(self):
        assigned_staff = get_user_model().objects.create_user('assigned-worker', password='password', is_staff=True)
        assigned_staff.groups.add(Group.objects.get_or_create(name='Mechways Designer')[0])
        unassigned_staff = get_user_model().objects.create_user('unassigned-worker', password='password', is_staff=True)
        unassigned_staff.groups.add(Group.objects.get_or_create(name='Mechways Designer')[0])
        ProjectAssignment.objects.create(
            project=self.project,
            employee=assigned_staff,
            discipline='architectural',
            assigned_by=self.user,
        )
        Activity.objects.create(
            action=Activity.PROJECT_UPDATED,
            title='Assigned project updated',
            user=self.user,
            project=self.project,
            client=self.client_record,
        )

        self.client.force_login(assigned_staff)
        self.assertContains(self.client.get(reverse('portal_my_work')), 'Assigned project updated')

        self.client.force_login(unassigned_staff)
        self.assertNotContains(self.client.get(reverse('portal_my_work')), 'Assigned project updated')

    def test_staff_task_status_change_creates_activity(self):
        staff = get_user_model().objects.create_user('status-worker', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Architect')[0])
        ProjectAssignment.objects.create(project=self.project, employee=staff, discipline='architectural')
        task = StaffTask.objects.create(
            project=self.project,
            title='Prepare elevations',
            assigned_employee=staff,
            discipline='architectural',
            due_date=timezone.localdate() + timedelta(days=1),
            created_by=self.user,
        )

        self.client.force_login(staff)
        self.client.post(reverse('portal_staff_task_edit', args=(task.pk,)), {
            'status': StaffTask.IN_PROGRESS,
            'notes': 'Started.',
        })

        self.assertTrue(Activity.objects.filter(
            action=Activity.STAFF_TASK_STATUS_CHANGED,
            task=task,
        ).exists())

    def test_activity_comment_notification_admin_pages_load(self):
        Activity.objects.create(action=Activity.PROJECT_UPDATED, title='Admin activity', user=self.user, project=self.project)
        ProjectComment.objects.create(project=self.project, author=self.user, message='Admin comment')
        PortalNotification.objects.create(user=self.user, project=self.project, message='Admin notification')

        for url in (
            '/en/456-admin/architecture/activity/',
            '/en/456-admin/architecture/projectcomment/',
            '/en/456-admin/architecture/portalnotification/',
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_admin_sees_full_role_navigation(self):
        response = self.client.get(reverse('portal_dashboard'))

        for label in (
            'Dashboard', 'New Intake', 'My Work', 'Clients', 'Projects',
            'Payments', 'Documents', 'Reports', 'Import',
        ):
            self.assertContains(response, f'>{label}<', html=False)

    def test_technical_staff_lands_on_my_work_and_has_restricted_navigation(self):
        staff = get_user_model().objects.create_user('designer-nav', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Designer')[0])
        ProjectAssignment.objects.create(project=self.project, employee=staff, discipline='architectural')
        self.client.force_login(staff)

        self.assertRedirects(self.client.get('/'), reverse('portal_my_work'))
        self.assertRedirects(self.client.get(reverse('portal_dashboard')), reverse('portal_my_work'))

        response = self.client.get(reverse('portal_my_work'))
        self.assertContains(response, 'My Work')
        self.assertContains(response, 'Projects')
        self.assertContains(response, 'Documents')
        for hidden_label in ('Payments', 'Reports', 'Import', 'New Intake', 'Clients'):
            self.assertNotContains(response, f'>{hidden_label}<', html=False)

        detail = self.client.get(reverse('portal_project_detail', args=(self.project.pk,)))
        self.assertNotContains(detail, 'Archive')
        self.assertNotContains(detail, 'Delete')
        self.assertNotContains(detail, 'Add Payment for this Project')
        self.assertNotContains(detail, 'Edit Project / Assign Staff')

    def test_technical_staff_cannot_access_restricted_urls_directly(self):
        staff = get_user_model().objects.create_user('designer-blocked', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Designer')[0])
        ProjectAssignment.objects.create(project=self.project, employee=staff, discipline='architectural')
        self.client.force_login(staff)

        for url in (
            reverse('portal_payment_list'),
            reverse('portal_payment_add'),
            reverse('portal_invoice_list'),
            reverse('portal_invoice_add'),
            reverse('portal_reports'),
            reverse('portal_tracker_import'),
            reverse('portal_project_add'),
            reverse('portal_client_add'),
            reverse('portal_project_manage', args=(self.project.pk, 'archive')),
            reverse('portal_client_manage', args=(self.client_record.pk, 'archive')),
        ):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_technical_staff_sees_only_assigned_projects_and_tasks(self):
        staff = get_user_model().objects.create_user('assigned-only', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Engineer')[0])
        assigned_project = Deal.objects.create(
            name='Assigned Mechanical Review',
            company=self.client_record,
            project_address='50 Assigned Road',
            current_status=Deal.ACTIVE,
            active=True,
            owner=self.user,
            next_step='Review assignment',
            next_step_date=timezone.localdate() + timedelta(days=1),
        )
        unrelated_project = Deal.objects.create(
            name='Unrelated Custom House',
            company=self.client_record,
            project_address='99 Hidden Road',
            current_status=Deal.ACTIVE,
            active=True,
            owner=self.user,
            next_step='Review assignment',
            next_step_date=timezone.localdate() + timedelta(days=1),
        )
        ProjectAssignment.objects.create(project=assigned_project, employee=staff, discipline='mechanical')
        StaffTask.objects.create(
            project=assigned_project,
            title='Complete HVAC notes',
            assigned_employee=staff,
            discipline='mechanical',
        )
        StaffTask.objects.create(
            project=unrelated_project,
            title='Hidden task',
            assigned_employee=self.user,
            discipline='architectural',
        )

        self.client.force_login(staff)
        project_list = self.client.get(reverse('portal_project_list'))
        self.assertContains(project_list, 'Assigned Mechanical Review')
        self.assertNotContains(project_list, 'Unrelated Custom House')

        my_work = self.client.get(reverse('portal_my_work'))
        self.assertContains(my_work, 'Complete HVAC notes')
        self.assertNotContains(my_work, 'Hidden task')

    def test_manager_layout_shows_workload_selector(self):
        manager = get_user_model().objects.create_user('manager-layout', password='password', is_staff=True)
        manager.groups.add(Group.objects.get_or_create(name='Mechways Manager')[0])
        self.client.force_login(manager)

        response = self.client.get(reverse('portal_my_work'))

        self.assertContains(response, 'View staff workload')
        self.assertContains(response, 'Manager workload view')

    def test_accounting_layout_sees_finance_tools_but_not_record_actions(self):
        accountant = get_user_model().objects.create_user('accounting-layout', password='password', is_staff=True)
        accountant.groups.add(Group.objects.get_or_create(name='Mechways Accounting')[0])
        self.client.force_login(accountant)

        self.assertRedirects(self.client.get('/'), reverse('portal_payment_list'))
        self.assertRedirects(self.client.get(reverse('portal_dashboard')), reverse('portal_payment_list'))

        response = self.client.get(reverse('portal_payment_list'))
        self.assertContains(response, 'Payments')
        self.assertContains(response, 'Reports')
        self.assertContains(response, 'Clients')
        self.assertContains(response, 'Projects')
        self.assertNotContains(response, 'Import')
        self.assertNotContains(response, 'New Intake')

        detail = self.client.get(reverse('portal_project_detail', args=(self.project.pk,)))
        self.assertEqual(detail.status_code, 200)
        self.assertNotContains(detail, 'Archive')
        self.assertNotContains(detail, 'Delete')
        self.assertNotContains(detail, 'Edit Project / Assign Staff')

    def test_superuser_can_access_clean_mechways_admin(self):
        response = self.client.get('/en/456-admin/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mechways System Admin')
        self.assertContains(response, 'System maintenance area')
        self.assertContains(response, 'Users')
        self.assertContains(response, 'Groups')
        self.assertContains(response, 'Permissions')
        self.assertContains(response, 'Transaction history')
        self.assertContains(response, 'Project staff assignments')
        self.assertContains(response, 'Portal activity')
        for hidden_label in (
            'Shipments', 'Leads', 'Emails in CRM', 'Massmail', 'Voip',
            'Quality', 'Income stats', 'Request stats',
        ):
            self.assertNotContains(response, hidden_label)

    def test_non_system_staff_cannot_access_django_admin(self):
        staff = get_user_model().objects.create_user('admin-blocked', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Manager')[0])
        self.client.force_login(staff)

        response = self.client.get('/en/456-admin/')

        self.assertRedirects(response, '/portal/', fetch_redirect_response=False)

    def test_system_admin_role_can_access_django_admin(self):
        system_admin = get_user_model().objects.create_user('system-admin', password='password', is_staff=True)
        system_admin.groups.add(Group.objects.get_or_create(name='Mechways System Admin')[0])
        self.client.force_login(system_admin)

        response = self.client.get('/en/456-admin/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mechways System Admin')

    def test_portal_staff_management_page_and_role_edit(self):
        manager = get_user_model().objects.create_user('staff-manager', password='password', is_staff=True)
        manager.groups.add(Group.objects.get_or_create(name='Mechways Manager')[0])
        self.client.force_login(manager)

        response = self.client.get(reverse('portal_staff_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Staff Management')

        response = self.client.post(reverse('portal_staff_add'), {
            'username': 'new-designer',
            'first_name': 'New',
            'last_name': 'Designer',
            'email': 'designer@example.com',
            'is_active': 'on',
            'role': 'Mechways Designer',
            'password': 'strong-test-password',
        })

        self.assertRedirects(response, reverse('portal_staff_list'))
        new_user = get_user_model().objects.get(username='new-designer')
        self.assertTrue(new_user.is_staff)
        self.assertTrue(new_user.groups.filter(name='Mechways Designer').exists())
        self.assertContains(self.client.get(reverse('portal_staff_list')), 'new-designer')

    def test_regular_staff_cannot_access_staff_management_or_admin_link(self):
        staff = get_user_model().objects.create_user('staff-no-admin', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Staff')[0])
        self.client.force_login(staff)

        self.assertEqual(self.client.get(reverse('portal_staff_list')).status_code, 403)
        response = self.client.get(reverse('portal_my_work'))
        self.assertNotContains(response, 'Developer admin')

    def test_portal_logout_does_not_use_django_admin(self):
        response = self.client.post(reverse('portal_logout'))

        self.assertEqual(response.status_code, 302)
        self.assertNotIn('/456-admin/', response.url)

    def test_project_with_payment_delete_is_blocked_then_archive_and_restore_work(self):
        delete_url = reverse('portal_project_manage', args=(self.project.pk, 'delete'))
        response = self.client.get(delete_url)
        self.assertContains(response, 'cannot be deleted. Archive instead')

        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('portal_project_detail', args=(self.project.pk,)))
        self.assertTrue(Deal.objects.filter(pk=self.project.pk).exists())

        self.client.post(reverse('portal_project_manage', args=(self.project.pk, 'archive')))
        self.project.refresh_from_db()
        self.assertTrue(self.project.is_archived)
        self.assertNotContains(self.client.get(reverse('portal_project_list')), 'Basement Permit')
        self.assertContains(
            self.client.get(reverse('portal_project_list') + '?include_archived=on'),
            'Basement Permit',
        )

        self.client.post(reverse('portal_project_manage', args=(self.project.pk, 'restore')))
        self.project.refresh_from_db()
        self.assertFalse(self.project.is_archived)

    def test_safe_project_can_be_deleted_by_manager(self):
        safe_project = Deal.objects.create(
            name='Empty Draft Project',
            company=self.client_record,
            next_step='Review',
            next_step_date=timezone.localdate() + timedelta(days=1),
            owner=self.user,
        )

        response = self.client.post(reverse('portal_project_manage', args=(safe_project.pk, 'delete')))

        self.assertRedirects(response, reverse('portal_project_list'))
        self.assertFalse(Deal.objects.filter(pk=safe_project.pk).exists())

    def test_client_with_project_delete_is_blocked_then_archive_and_restore_work(self):
        delete_url = reverse('portal_client_manage', args=(self.client_record.pk, 'delete'))
        response = self.client.get(delete_url)
        self.assertContains(response, 'Cannot delete client because projects exist')

        self.client.post(reverse('portal_client_manage', args=(self.client_record.pk, 'archive')))
        self.client_record.refresh_from_db()
        self.assertTrue(self.client_record.is_archived)
        self.assertNotContains(self.client.get(reverse('portal_client_list')), 'Sample Client')
        self.assertContains(
            self.client.get(reverse('portal_client_list') + '?include_archived=on'),
            'Sample Client',
        )

        self.client.post(reverse('portal_client_manage', args=(self.client_record.pk, 'restore')))
        self.client_record.refresh_from_db()
        self.assertFalse(self.client_record.is_archived)

    def test_reports_exclude_archived_projects_unless_requested(self):
        self.project.is_archived = True
        self.project.save(update_fields=['is_archived'])

        self.assertNotContains(self.client.get(reverse('portal_reports')), 'Basement Permit')
        self.assertContains(
            self.client.get(reverse('portal_reports') + '?include_archived=on'),
            'Basement Permit',
        )

    def test_staff_cannot_archive_or_delete_records(self):
        staff = get_user_model().objects.create_user('limited-staff', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Staff')[0])
        self.client.force_login(staff)

        self.assertEqual(
            self.client.get(reverse('portal_project_manage', args=(self.project.pk, 'archive'))).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('portal_client_manage', args=(self.client_record.pk, 'archive'))).status_code,
            403,
        )

    def test_project_form_has_ontario_service_area_city_choices(self):
        form = ProjectForm()
        cities = set(form.fields['city'].queryset.values_list('name', flat=True))

        self.assertEqual(cities, set(ONTARIO_SERVICE_AREAS))
        self.assertIn('Other', cities)

    def test_payment_form_project_selector_is_descriptive_and_searchable(self):
        response = self.client.get(reverse('portal_payment_add'))
        form = PaymentForm(projects=Deal.objects.filter(pk=self.project.pk), currency=self.currency)

        self.assertContains(response, 'Search projects')
        self.assertContains(response, 'Sample Client')
        self.assertContains(response, '123 Example Street')
        self.assertIn('Balance: $750.00', form.fields['deal'].label_from_instance(self.project))

    def test_payment_form_rejects_negative_and_overpayment_amounts(self):
        for amount in ('-1.00', '751.00'):
            response = self.client.post(reverse('portal_payment_add'), {
                'deal': self.project.pk,
                'payment_date': timezone.localdate(),
                'amount': amount,
                'payment_method': 'cash',
                'notes': 'Invalid payment',
            })

            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'text-danger')

        self.assertEqual(self.project.payment_set.count(), 1)

    def test_dashboard_shows_project_and_pending_balance(self):
        response = self.client.get(reverse('portal_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Basement Permit')
        self.assertContains(response, '750')
        self.assertContains(response, 'Active Projects')

    def test_project_reports_download(self):
        excel = self.client.get(reverse('portal_report_excel'))
        pdf = self.client.get(reverse('portal_report_pdf'))

        self.assertEqual(excel.status_code, 200)
        self.assertEqual(
            excel['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf['Content-Type'], 'application/pdf')

    def test_home_redirects_logged_in_staff_to_portal(self):
        response = self.client.get('/')

        self.assertRedirects(response, reverse('portal_dashboard'))

    def test_portal_redirects_anonymous_users_to_existing_login(self):
        self.client.logout()

        response = self.client.get(reverse('portal_dashboard'))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('site:login')))

    def test_health_endpoint_reports_safe_status(self):
        response = self.client.get('/health/')

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['database'], 'ok')
        self.assertEqual(data['app'], 'Mechways ERP')
        self.assertIn('timestamp', data)
        self.assertNotIn('SECRET_KEY', response.content.decode())
        self.assertNotIn('PASSWORD', response.content.decode())

    def test_database_url_parsing_for_postgresql(self):
        parsed = database_from_url('postgresql://mechways:secret@db.example.com:5432/mechways_erp')

        self.assertEqual(parsed['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(parsed['NAME'], 'mechways_erp')
        self.assertEqual(parsed['USER'], 'mechways')
        self.assertEqual(parsed['HOST'], 'db.example.com')
        self.assertEqual(parsed['PORT'], '5432')

    def test_inactive_staff_cannot_access_portal(self):
        inactive = get_user_model().objects.create_user('inactive-staff', password='password', is_staff=True, is_active=False)
        inactive.groups.add(Group.objects.get_or_create(name='Mechways Staff')[0])
        self.client.force_login(inactive)

        response = self.client.get(reverse('portal_my_work'))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse('site:login')))

    def test_staff_can_add_client_project_and_payment(self):
        response = self.client.post(reverse('portal_client_add'), {
            'full_name': 'Portal Client',
            'phone': '416-555-0100',
            'email': 'portal-client@example.com',
            'address': '10 Portal Avenue',
            'city_name': 'Toronto',
            'notes': 'Created from the staff portal.',
        })
        client_record = Company.objects.get(full_name='Portal Client')
        self.assertRedirects(response, reverse('portal_client_detail', args=(client_record.pk,)))

        response = self.client.post(reverse('portal_project_add'), {
            'company': client_record.pk,
            'name': 'Commercial Permit Review',
            'service_category': 'compliance',
            'project_type': 'commercial',
            'project_address': '10 Portal Avenue',
            'city': self.project.city_id or '',
            'design_stage': 'concept',
            'permit_status': 'in-preparation',
            'start_date': timezone.localdate(),
            'deadline': timezone.localdate() + timedelta(days=30),
            'amount': '2500.00',
            'current_status': Deal.ACTIVE,
            'owner': self.user.pk,
            'description': 'Compliance review.',
        })
        project = Deal.objects.get(name='Commercial Permit Review')
        self.assertRedirects(response, reverse('portal_project_detail', args=(project.pk,)))

        response = self.client.post(reverse('portal_payment_add'), {
            'deal': project.pk,
            'payment_date': timezone.localdate(),
            'amount': '500.00',
            'payment_method': 'cheque',
            'notes': 'Deposit',
        })
        self.assertRedirects(response, reverse('portal_project_detail', args=(project.pk,)))
        self.assertEqual(project.remaining_balance, Decimal('2000.00'))

        dashboard = self.client.get(reverse('portal_dashboard'))
        self.assertContains(dashboard, 'Commercial Permit Review')
        self.assertContains(dashboard, '2')

    def test_create_client_to_create_project_flow_prefills_client(self):
        response = self.client.post(reverse('portal_client_add'), {
            'full_name': 'Intake Client',
            'phone': '416-555-0199',
            'email': 'intake@example.com',
            'address': '20 Intake Road',
            'city_name': 'Waterloo',
            'notes': 'Ready for first project.',
        })
        client_record = Company.objects.get(full_name='Intake Client')
        self.assertRedirects(response, reverse('portal_client_detail', args=(client_record.pk,)))

        detail = self.client.get(reverse('portal_client_detail', args=(client_record.pk,)))
        self.assertContains(detail, 'Create Project for this Client')

        project_form = self.client.get(reverse('portal_project_add') + f'?client={client_record.pk}')
        self.assertContains(project_form, f'value="{client_record.pk}" selected')

    def test_new_intake_creates_client_and_first_project(self):
        response = self.client.post(reverse('portal_intake'), {
            'client-full_name': 'Guided Intake Client',
            'client-phone': '519-555-0123',
            'client-email': 'guided@example.com',
            'client-address': '30 Guided Street',
            'client-city_name': 'Kitchener',
            'client-notes': 'Created through guided intake.',
            'project-name': 'Guided Basement Permit',
            'project-service_category': 'permits',
            'project-project_type': 'basement-permit',
            'project-project_address': '30 Guided Street',
            'project-city': self.project.city_id or '',
            'project-design_stage': 'concept',
            'project-permit_status': 'in-preparation',
            'project-start_date': timezone.localdate(),
            'project-deadline': timezone.localdate() + timedelta(days=30),
            'project-amount': '3100.00',
            'project-current_status': Deal.ACTIVE,
            'project-owner': self.user.pk,
            'project-description': 'First project from guided intake.',
        })

        project = Deal.objects.get(name='Guided Basement Permit')
        self.assertRedirects(response, reverse('portal_project_detail', args=(project.pk,)))
        self.assertEqual(project.company.full_name, 'Guided Intake Client')

    def test_project_prefilled_payment_flow_shows_balance_context(self):
        response = self.client.get(reverse('portal_payment_add') + f'?project={self.project.pk}')

        self.assertContains(response, f'value="{self.project.pk}" selected')
        self.assertContains(response, '"total": "1,200.00"')
        self.assertContains(response, '"paid": "450.00"')
        self.assertContains(response, '"balance": "750.00"')

    def test_project_prefilled_document_upload_flow(self):
        response = self.client.get(reverse('portal_document_add') + f'?project={self.project.pk}')

        self.assertContains(response, f'value="{self.project.pk}" selected')

        upload = SimpleUploadedFile('hvac-layout.pdf', b'document-content', content_type='application/pdf')
        response = self.client.post(reverse('portal_document_add'), {
            'project': self.project.pk,
            'document_type': 'drawing',
            'file': upload,
        })

        self.assertRedirects(response, reverse('portal_document_list'))
        self.assertTrue(
            TheFile.objects.filter(
                content_type__model='deal',
                object_id=self.project.pk,
                file__icontains='hvac-layout',
            ).exists()
        )

    def test_staff_can_upload_project_document(self):
        upload = SimpleUploadedFile('permit.pdf', b'permit-content', content_type='application/pdf')

        response = self.client.post(reverse('portal_document_add'), {
            'project': self.project.pk,
            'document_type': 'permit',
            'file': upload,
        })

        self.assertRedirects(response, reverse('portal_document_list'))
        document = TheFile.objects.get(content_type__model='deal', object_id=self.project.pk)
        self.assertEqual(document.document_type, 'permit')
        self.assertEqual(document.uploaded_by, self.user)
        self.assertIsNotNone(document.uploaded_at)
        self.assertContains(self.client.get(reverse('portal_document_list')), 'permit.pdf')

    def test_import_preview_reports_missing_columns_and_invalid_values(self):
        with TemporaryDirectory() as directory:
            workbook = Path(directory) / 'invalid-tracker.xlsx'
            pd.DataFrame([{
                'Client Name': 'Preview Client',
                'Project Name': 'Preview Project',
                'Start Date': 'not-a-date',
                'Paid Amount': '-5',
            }]).to_excel(workbook, sheet_name='Tracker', index=False)

            preview = preview_workbook(workbook)

        self.assertFalse(preview.ready)
        self.assertIn('Start Date', ' '.join(preview.errors))
        self.assertIn('Paid Amount must be greater than zero', ' '.join(preview.errors))
        self.assertEqual(preview.invalid_rows, 1)

    def test_import_preview_reports_missing_columns_and_duplicates(self):
        with TemporaryDirectory() as directory:
            missing = Path(directory) / 'missing.xlsx'
            duplicates = Path(directory) / 'duplicates.xlsx'
            pd.DataFrame([{'Client Name': 'Only Client'}]).to_excel(missing, sheet_name='Tracker', index=False)
            pd.DataFrame([
                {'Client Name': 'Duplicate Client', 'Project Name': 'Duplicate Project'},
                {'Client Name': 'Duplicate Client', 'Project Name': 'Duplicate Project'},
            ]).to_excel(duplicates, sheet_name='Tracker', index=False)

            missing_preview = preview_workbook(missing)
            duplicate_preview = preview_workbook(duplicates)

        self.assertIn('Missing required columns: Project Name', ' '.join(missing_preview.errors))
        self.assertIn('duplicate client', ' '.join(duplicate_preview.warnings))
        self.assertIn('duplicate project', ' '.join(duplicate_preview.warnings))
        self.assertGreaterEqual(duplicate_preview.duplicate_warnings, 2)

    def test_import_preview_and_save_support_invoice_columns_and_duplicate_references(self):
        with TemporaryDirectory() as directory:
            workbook = Path(directory) / 'invoice-tracker.xlsx'
            pd.DataFrame([{
                'Client Name': 'Invoice Import Client',
                'Phone': '519-555-2222',
                'Email': 'invoice-import@example.com',
                'Address': '88 Import Street',
                'City': '',
                'Project Name': 'Invoice Import Project',
                'Project Type': 'basement-permit',
                'Service Category': 'permits',
                'Start Date': timezone.localdate(),
                'Deadline': timezone.localdate() + timedelta(days=20),
                'Total Fee': '1000.00',
                'Paid Amount': '250.00',
                'Balance': '750.00',
                'Payment Date': timezone.localdate(),
                'Payment Method': 'bank-transfer',
                'Payment Reference': 'ETR-IMPORT-001',
                'Notes': 'Imported invoice row',
                'Status': 'active',
                'Permit Status': 'submitted',
                'Invoice Number': 'MW-IMPORT-001',
                'Invoice Date': timezone.localdate(),
                'Invoice Due Date': timezone.localdate() + timedelta(days=14),
                'Subtotal': '1000.00',
                'Tax': '130.00',
                'Total': '1130.00',
                'Invoice Status': 'sent',
            }, {
                'Client Name': 'Invoice Import Client',
                'Phone': '519-555-2222',
                'Email': 'invoice-import@example.com',
                'Address': '88 Import Street',
                'Project Name': 'Invoice Import Project',
                'Paid Amount': '250.00',
                'Payment Reference': 'ETR-IMPORT-001',
                'Invoice Number': 'MW-IMPORT-001',
            }]).to_excel(workbook, sheet_name='Tracker', index=False)

            preview = preview_workbook(workbook)
            imported = import_preview(preview, self.user)

        invoice = Invoice.objects.get(invoice_number='MW-IMPORT-001')
        self.assertEqual(preview.invoices, 1)
        self.assertGreaterEqual(preview.duplicate_warnings, 3)
        self.assertEqual(imported['invoices'], 1)
        self.assertEqual(imported['payments'], 1)
        self.assertEqual(invoice.amount_paid, Decimal('250.00'))
        self.assertEqual(invoice.status, Invoice.PARTIALLY_PAID)
        self.assertTrue(Payment.objects.filter(payment_reference='ETR-IMPORT-001', invoice=invoice).exists())

    def test_messy_excel_import_normalizes_columns_money_dates_and_labels(self):
        with TemporaryDirectory() as directory:
            workbook = Path(directory) / 'messy-tracker.xlsx'
            pd.DataFrame([{
                ' client name ': 'Messy Migration Client',
                'PHONE': '(519) 555-3333',
                'E Mail': 'messy@example.com',
                'PROJECT': 'Messy Migration Permit',
                'SERVICE TYPE': 'Permits',
                'Project Type': 'Basement permit',
                'Start Date': '06/01/2026',
                'Deadline': '30/06/2026',
                'Total Project Fee': '$5,000.00',
                'Amount Paid': '$1,200.00',
                'Balance': '$3,800.00',
                'Payment Method': 'Bank transfer',
                'Payment Reference': 'MESSY-ETR-001',
                'Permit Status': 'Submitted',
                'Current Status': 'Active',
            }, {
                ' client name ': '   ',
                'PROJECT': '   ',
            }]).to_excel(workbook, sheet_name='Tracker', index=False)

            preview = preview_workbook(workbook, mode=ImportBatch.FIRST_TIME_MIGRATION)

        self.assertTrue(preview.ready)
        self.assertEqual(preview.mode, ImportBatch.FIRST_TIME_MIGRATION)
        self.assertEqual(preview.total_rows, 2)
        self.assertEqual(preview.clients, 1)
        self.assertEqual(preview.projects, 1)
        self.assertEqual(preview.payments, 1)
        row = preview.rows[0]
        self.assertEqual(row['total_fee'], Decimal('5000.00'))
        self.assertEqual(row['service_category'], 'permits')
        self.assertEqual(row['project_type'], 'basement-permit')
        self.assertEqual(row['payment_method'], 'bank-transfer')
        self.assertEqual(row['permit_status'], Deal.SUBMITTED)
        self.assertEqual(row['status'], Deal.ACTIVE)

    def test_import_batch_tracking_and_rollback_only_remove_imported_records(self):
        with TemporaryDirectory() as directory:
            workbook = Path(directory) / 'batch-tracker.xlsx'
            pd.DataFrame([{
                'Client Name': 'Batch Import Client',
                'Project Name': 'Batch Import Project',
                'Project Type': 'basement-permit',
                'Service Category': 'permits',
                'Total Fee': '900.00',
                'Paid Amount': '100.00',
                'Payment Method': 'bank-transfer',
                'Payment Reference': 'BATCH-ETR-001',
                'Invoice Number': 'MW-BATCH-001',
                'Subtotal': '900.00',
                'Tax': '117.00',
                'Total': '1017.00',
                'Invoice Status': 'sent',
            }]).to_excel(workbook, sheet_name='Tracker', index=False)

            preview = preview_workbook(workbook, mode=ImportBatch.FIRST_TIME_MIGRATION)
            imported = import_preview(
                preview,
                self.user,
                file_name='batch-tracker.xlsx',
                mode=ImportBatch.FIRST_TIME_MIGRATION,
            )

        batch = ImportBatch.objects.get(pk=imported['batch_id'])
        self.assertEqual(batch.mode, ImportBatch.FIRST_TIME_MIGRATION)
        self.assertEqual(batch.records_created, 4)
        self.assertEqual(ImportedRecord.objects.filter(batch=batch).count(), 4)
        self.assertTrue(Company.objects.filter(full_name='Batch Import Client').exists())
        self.assertTrue(Deal.objects.filter(name='Batch Import Project').exists())

        result = undo_import_batch(batch, self.user)

        self.assertEqual(result['errors'], [])
        batch.refresh_from_db()
        self.assertIsNotNone(batch.undone_at)
        self.assertFalse(Company.objects.filter(full_name='Batch Import Client').exists())
        self.assertFalse(Deal.objects.filter(name='Batch Import Project').exists())
        self.assertTrue(Company.objects.filter(pk=self.client_record.pk).exists())

    def test_system_admin_can_undo_last_import_from_portal(self):
        preview = preview_workbook(BytesIO(self._tracker_workbook_bytes()))
        imported = import_preview(preview, self.user, file_name='portal-import.xlsx')
        batch = ImportBatch.objects.get(pk=imported['batch_id'])

        response = self.client.post(reverse('portal_tracker_import_undo', args=(batch.pk,)), {'confirm': 'UNDO'})

        self.assertRedirects(response, reverse('portal_tracker_import'))
        batch.refresh_from_db()
        self.assertIsNotNone(batch.undone_at)
        self.assertFalse(Company.objects.filter(full_name='Preview Client').exists())

    def test_import_batch_finalize_blocks_accidental_rollback(self):
        preview = preview_workbook(BytesIO(self._tracker_workbook_bytes()))
        imported = import_preview(preview, self.user, file_name='final-import.xlsx')
        batch = ImportBatch.objects.get(pk=imported['batch_id'])

        finalize = self.client.post(
            reverse('portal_tracker_import_finalize', args=(batch.pk,)),
            {'confirm': 'FINALIZE'},
        )
        self.assertRedirects(finalize, reverse('portal_tracker_import'))
        batch.refresh_from_db()
        self.assertIsNotNone(batch.finalized_at)

        blocked = self.client.post(
            reverse('portal_tracker_import_undo', args=(batch.pk,)),
            {'confirm': 'UNDO'},
        )
        self.assertRedirects(blocked, reverse('portal_tracker_import'))
        batch.refresh_from_db()
        self.assertIsNone(batch.undone_at)
        self.assertTrue(Company.objects.filter(full_name='Preview Client').exists())

        allowed = self.client.post(
            reverse('portal_tracker_import_undo', args=(batch.pk,)),
            {'confirm': 'FINAL-UNDO'},
        )
        self.assertRedirects(allowed, reverse('portal_tracker_import'))
        batch.refresh_from_db()
        self.assertIsNotNone(batch.undone_at)
        self.assertFalse(Company.objects.filter(full_name='Preview Client').exists())

    def test_mechways_legacy_tracker_preview_auto_detects_real_format(self):
        workbook = self._mechways_legacy_workbook_bytes()

        preview = preview_workbook(BytesIO(workbook))

        self.assertTrue(preview.ready)
        self.assertEqual(preview.mode, ImportBatch.MECHWAYS_LEGACY)
        self.assertEqual(preview.source_format, 'mechways_legacy')
        self.assertEqual(preview.total_rows, 2)
        self.assertEqual(preview.clients, 2)
        self.assertEqual(preview.projects, 2)
        self.assertEqual(preview.payments, 4)
        self.assertEqual(preview.legacy_unknown_initial_rows, 1)
        self.assertEqual(preview.legacy_balance_mismatch_rows, 1)
        self.assertEqual(preview.missing_phone_rows, 1)
        self.assertIn('Unknown staff initials:', ' '.join(preview.warnings))
        self.assertIn('XX', ' '.join(preview.warnings))
        self.assertIn('Calculated balance', ' '.join(preview.warnings))
        serial_date = date(1899, 12, 30) + timedelta(days=46095)
        self.assertEqual(preview.rows[0]['start_date'], serial_date)
        self.assertEqual(preview.rows[0]['legacy_status_code'], 'R')
        self.assertEqual(preview.rows[0]['permit_status'], Deal.SUBMITTED)
        self.assertEqual(preview.rows[1]['current_status'] if 'current_status' in preview.rows[1] else preview.rows[1]['status'], Deal.COMPLETED)

    def test_mechways_legacy_tracker_import_creates_records_payments_assignments_and_rolls_back(self):
        staff = get_user_model().objects.create_user(
            'MA',
            first_name='Mechways',
            last_name='Architect',
            password='password',
            is_staff=True,
        )
        preview = preview_workbook(BytesIO(self._mechways_legacy_workbook_bytes()))

        imported = import_preview(preview, self.user, file_name='mechways-legacy.xlsx')

        batch = ImportBatch.objects.get(pk=imported['batch_id'])
        project = Deal.objects.get(name='123 Legacy Road')
        self.assertEqual(batch.mode, ImportBatch.MECHWAYS_LEGACY)
        self.assertEqual(imported['clients'], 2)
        self.assertEqual(imported['projects'], 2)
        self.assertEqual(imported['payments'], 4)
        self.assertEqual(project.amount, Decimal('1000.00'))
        self.assertEqual(project.project_address, '123 Legacy Road')
        self.assertEqual(project.service_category, 'permits')
        self.assertIn('City fees (CF): 1264', project.description)
        self.assertIn('Legacy balance mismatch', project.description)
        self.assertIn('Legacy unresolved staff initials: XX', project.description)
        self.assertTrue(
            ProjectAssignment.objects.filter(project=project, employee=staff, discipline='architectural').exists()
        )
        self.assertTrue(
            Payment.objects.filter(
                deal=project,
                amount=Decimal('-50.00'),
                payment_reference='LEGACY-7001-P2',
                notes__icontains='Imported from P2',
            ).exists()
        )
        self.assertEqual(ImportedRecord.objects.filter(batch=batch).count(), 8)

        result = undo_import_batch(batch, self.user)

        self.assertEqual(result['errors'], [])
        self.assertFalse(Deal.objects.filter(name='123 Legacy Road').exists())
        self.assertFalse(Company.objects.filter(full_name='Legacy Client').exists())
        self.assertFalse(Payment.objects.filter(payment_reference__startswith='LEGACY-7001').exists())

    def test_data_quality_reports_mechways_legacy_import_issues(self):
        preview = preview_workbook(BytesIO(self._mechways_legacy_workbook_bytes()))
        import_preview(preview, self.user, file_name='legacy-quality.xlsx')

        response = self.client.get(reverse('portal_data_quality'))

        self.assertContains(response, 'Legacy unresolved staff initials')
        self.assertContains(response, 'Legacy balance mismatch')
        self.assertContains(response, 'Projects missing referral source')

    def test_manager_can_preview_import_and_staff_cannot(self):
        workbook = SimpleUploadedFile(
            'tracker.xlsx',
            self._tracker_workbook_bytes(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response = self.client.post(reverse('portal_tracker_import'), {
            'action': 'preview',
            'workbook': workbook,
        })
        self.assertContains(response, 'Import Previewed Records')
        staff = get_user_model().objects.create_user('portal-staff', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Staff')[0])
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('portal_tracker_import')).status_code, 403)
        self.assertEqual(self.client.get(reverse('portal_project_add')).status_code, 403)
        self.assertEqual(self.client.get(reverse('portal_payment_add')).status_code, 403)

    def test_accounting_can_add_payments_and_view_reports(self):
        accountant = get_user_model().objects.create_user('accounting', password='password', is_staff=True)
        accountant.groups.add(Group.objects.get_or_create(name='Mechways Accounting')[0])
        self.client.force_login(accountant)

        self.assertEqual(self.client.get(reverse('portal_payment_add')).status_code, 200)
        self.assertEqual(self.client.get(reverse('portal_invoice_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('portal_reports')).status_code, 200)
        self.assertEqual(self.client.get(reverse('portal_project_add')).status_code, 403)

    def test_invoice_creation_status_pdf_and_filters(self):
        response = self.client.post(reverse('portal_invoice_add') + f'?project={self.project.pk}', {
            'invoice_number': 'MW-TEST-1001',
            'client': self.client_record.pk,
            'project': self.project.pk,
            'issue_date': timezone.localdate(),
            'due_date': timezone.localdate() + timedelta(days=14),
            'subtotal': '1000.00',
            'tax_amount': '130.00',
            'total': '1130.00',
            'status': Invoice.SENT,
            'notes': 'Basement permit drawings and permit package.',
        })

        invoice = Invoice.objects.get(invoice_number='MW-TEST-1001')
        self.assertRedirects(response, reverse('portal_invoice_detail', args=(invoice.pk,)))
        self.assertEqual(invoice.balance, Decimal('1130.00'))
        self.assertEqual(invoice.status, Invoice.SENT)
        self.assertTrue(Activity.objects.filter(action=Activity.INVOICE_CREATED, invoice=invoice).exists())

        list_response = self.client.get(reverse('portal_invoice_list') + '?q=1001&unpaid_only=on')
        self.assertContains(list_response, 'MW-TEST-1001')
        self.assertContains(self.client.get(reverse('portal_project_detail', args=(self.project.pk,))), 'Create Invoice')
        self.assertContains(self.client.get(reverse('portal_client_detail', args=(self.client_record.pk,))), 'MW-TEST-1001')

        pdf = self.client.get(reverse('portal_invoice_pdf', args=(invoice.pk,)))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf['Content-Type'], 'application/pdf')
        self.assertTrue(Activity.objects.filter(action=Activity.INVOICE_PDF_DOWNLOADED, invoice=invoice).exists())

    def test_invoice_status_calculation_rules(self):
        overdue = Invoice.objects.create(
            invoice_number='MW-OVERDUE',
            client=self.client_record,
            project=self.project,
            issue_date=timezone.localdate() - timedelta(days=30),
            due_date=timezone.localdate() - timedelta(days=1),
            subtotal=Decimal('500.00'),
            total=Decimal('500.00'),
            status=Invoice.SENT,
            created_by=self.user,
        )
        overdue.recalculate(commit=True)
        overdue.refresh_from_db()
        self.assertEqual(overdue.status, Invoice.OVERDUE)

        cancelled = Invoice.objects.create(
            invoice_number='MW-CANCELLED',
            client=self.client_record,
            project=self.project,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00'),
            status=Invoice.CANCELLED,
        )
        cancelled.recalculate(commit=True)
        cancelled.refresh_from_db()
        self.assertEqual(cancelled.status, Invoice.CANCELLED)

    def test_payment_linked_to_invoice_updates_invoice_and_project_balance(self):
        invoice = Invoice.objects.create(
            invoice_number='MW-PAY-1001',
            client=self.client_record,
            project=self.project,
            issue_date=timezone.localdate(),
            due_date=timezone.localdate() + timedelta(days=14),
            subtotal=Decimal('750.00'),
            total=Decimal('750.00'),
            status=Invoice.SENT,
            created_by=self.user,
        )

        response = self.client.post(reverse('portal_payment_add') + f'?invoice={invoice.pk}', {
            'deal': self.project.pk,
            'invoice': invoice.pk,
            'payment_date': timezone.localdate(),
            'amount': '750.00',
            'payment_method': 'bank-transfer',
            'payment_reference': 'ETR-1001',
            'notes': 'Invoice payment',
        })

        self.assertRedirects(response, reverse('portal_project_detail', args=(self.project.pk,)))
        invoice.refresh_from_db()
        self.project.refresh_from_db()
        self.assertEqual(invoice.amount_paid, Decimal('750.00'))
        self.assertEqual(invoice.balance, Decimal('0.00'))
        self.assertEqual(invoice.status, Invoice.PAID)
        self.assertEqual(self.project.remaining_balance, Decimal('0.00'))
        self.assertTrue(Activity.objects.filter(action=Activity.PAYMENT_MATCHED_TO_INVOICE, invoice=invoice).exists())

    def test_invoice_overpayment_is_rejected(self):
        invoice = Invoice.objects.create(
            invoice_number='MW-SMALL',
            client=self.client_record,
            project=self.project,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00'),
            status=Invoice.SENT,
        )

        response = self.client.post(reverse('portal_payment_add') + f'?invoice={invoice.pk}', {
            'deal': self.project.pk,
            'invoice': invoice.pk,
            'payment_date': timezone.localdate(),
            'amount': '101.00',
            'payment_method': 'bank-transfer',
            'notes': 'Too much',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'selected invoice balance')

    def test_payment_reconciliation_csv_preview(self):
        csv_file = SimpleUploadedFile(
            'bank.csv',
            b'date,amount,payer/reference,notes,method\n2026-06-03,250.00,Sample Client,Deposit,etransfer\n',
            content_type='text/csv',
        )

        response = self.client.post(reverse('portal_payment_reconciliation'), {'csv_file': csv_file})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '250.00')
        self.assertContains(response, 'Nothing is applied automatically')

    def test_data_quality_page_reports_real_readiness_issues(self):
        Invoice.objects.create(
            invoice_number='MW-DQ-OVERDUE',
            client=self.client_record,
            project=self.project,
            issue_date=timezone.localdate() - timedelta(days=30),
            due_date=timezone.localdate() - timedelta(days=1),
            subtotal=Decimal('100.00'),
            total=Decimal('100.00'),
            status=Invoice.OVERDUE,
        )

        response = self.client.get(reverse('portal_data_quality'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Data Quality')
        self.assertContains(response, 'Projects missing city')
        self.assertContains(response, 'Clients missing phone')
        self.assertContains(response, 'Projects missing assigned staff')
        self.assertContains(response, 'Ready for production checklist')
        self.assertContains(response, 'Payments without invoice')
        self.assertContains(response, 'MW-DQ-OVERDUE')

    def test_staff_role_setup_creates_active_user_with_role(self):
        manager = get_user_model().objects.create_user('role-manager', password='password', is_staff=True)
        manager.groups.add(Group.objects.get_or_create(name='Mechways Manager')[0])
        self.client.force_login(manager)

        response = self.client.post(reverse('portal_staff_add'), {
            'username': 'review-engineer',
            'first_name': 'Review',
            'last_name': 'Engineer',
            'email': 'review.engineer@example.com',
            'is_active': 'on',
            'role': 'Mechways Engineer',
            'password': 'safe-review-password',
        })

        self.assertRedirects(response, reverse('portal_staff_list'))
        review_user = get_user_model().objects.get(username='review-engineer')
        self.assertTrue(review_user.is_staff)
        self.assertTrue(review_user.is_active)
        self.assertTrue(review_user.groups.filter(name='Mechways Engineer').exists())

    @override_settings(MECHWAYS_INVOICE_PAYMENT_INSTRUCTIONS='E-transfer to ar@example.com. Cheques payable to Mechways.')
    def test_invoice_pdf_uses_configurable_payment_instructions(self):
        invoice = Invoice.objects.create(
            invoice_number='MW-INSTRUCTIONS',
            client=self.client_record,
            project=self.project,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00'),
            status=Invoice.SENT,
        )

        response = self.client.get(reverse('portal_invoice_pdf', args=(invoice.pk,)))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(Activity.objects.filter(action=Activity.INVOICE_PDF_DOWNLOADED, invoice=invoice).exists())

    def test_staff_blocked_from_invoice_and_payment_management(self):
        staff = get_user_model().objects.create_user('invoice-staff', password='password', is_staff=True)
        staff.groups.add(Group.objects.get_or_create(name='Mechways Engineer')[0])
        self.client.force_login(staff)

        self.assertEqual(self.client.get(reverse('portal_invoice_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('portal_payment_reconciliation')).status_code, 403)
        self.assertEqual(self.client.get(reverse('portal_payment_add')).status_code, 403)

    @staticmethod
    def _tracker_workbook_bytes():
        from io import BytesIO
        output = BytesIO()
        pd.DataFrame([{
            'Client Name': 'Preview Client',
            'Project Name': 'Preview Project',
            'Total Fee': 1000,
            'Paid Amount': 250,
        }]).to_excel(output, sheet_name='Tracker', index=False)
        return output.getvalue()

    @staticmethod
    def _mechways_legacy_workbook_bytes():
        output = BytesIO()
        columns = [
            'Row number', 'Date', 'Project Name', 'City', 'Client', 'Phone', 'Ref',
            'A', 'S', 'M', 'E', 'Type', 'Help', 'Team', 'Status', 'P',
            'Date', 'PV', 'P1', 'P2', 'CF', 'P3', 'P4', 'BAL', 'Due Now', 'Status',
        ]
        rows = [
            [
                7001, 46095, '123 Legacy Road', 'Waterloo', 'Legacy Client',
                '519 555 7001', 'Realtor Ref', 'MA', 'XX', '', '', 'BSMT',
                'Site visit needed', 'MA', 'R', '', '5/19/2026', 1000, 300, -50,
                1264, 200, '', 600, 'Collect final docs', 'Need revision',
            ],
            [
                7002, '5/20/2026', '456 Legacy Ave', 'Toronto', 'No Phone Client',
                '', '', '', '', '', '', 'HVAC', '', 'AH', 'C', '', '', 1695,
                '', '', '', 1695, '', 0, '', '',
            ],
        ]
        pd.DataFrame(rows, columns=columns).to_excel(output, sheet_name='Sheet1', index=False)
        return output.getvalue()

    def test_portal_lists_and_reports_load(self):
        for url in (
            reverse('portal_client_list'),
            reverse('portal_project_list') + '?service_category=permits&permit_status=submitted',
            reverse('portal_payment_list'),
            reverse('portal_document_list'),
            reverse('portal_reports') + '?unpaid_balance=on',
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertContains(response, 'MECHWAYS')

    def test_legacy_tracker_dry_run_does_not_save_records(self):
        with TemporaryDirectory() as directory:
            workbook = Path(directory) / 'legacy-tracker.xlsx'
            with pd.ExcelWriter(workbook) as writer:
                pd.DataFrame([{
                    'Name': 'Imported Client',
                    'Email': 'imported@example.com',
                }]).to_excel(writer, sheet_name='Clients', index=False)
                pd.DataFrame([{
                    'Client': 'Imported Client',
                    'Project name': 'Imported Permit',
                    'Service discipline': 'permits',
                    'Project type': 'basement-permit',
                    'Total project fee': 900,
                    'Current status': 'active',
                }]).to_excel(writer, sheet_name='Projects', index=False)
                pd.DataFrame([{
                    'Project': 'Imported Permit',
                    'Payment date': timezone.localdate(),
                    'Amount paid': 100,
                    'Payment method': 'bank-transfer',
                }]).to_excel(writer, sheet_name='Transactions', index=False)

            call_command(
                'import_legacy_tracker',
                str(workbook),
                owner=self.user.username,
                dry_run=True,
            )

        self.assertFalse(Company.objects.filter(full_name='Imported Client').exists())
        self.assertFalse(Deal.objects.filter(name='Imported Permit').exists())

    def test_demo_data_command_is_opt_in_and_creates_review_dataset(self):
        with self.assertRaises(CommandError):
            call_command('create_mechways_demo_data', owner=self.user.username)

        call_command('create_mechways_demo_data', owner=self.user.username, confirm=True)

        demo_clients = Company.objects.filter(full_name__startswith='Demo ')
        demo_projects = Deal.objects.filter(name__startswith='Demo ')
        demo_project_ids = list(demo_projects.values_list('pk', flat=True))

        self.assertEqual(demo_clients.count(), 5)
        self.assertEqual(demo_projects.count(), 8)
        self.assertTrue(demo_clients.filter(is_archived=True).exists())
        self.assertTrue(demo_projects.filter(is_archived=True).exists())
        self.assertTrue(demo_projects.filter(city__name='Waterloo').exists())
        self.assertTrue(demo_projects.filter(service_category='mechanical').exists())
        self.assertTrue(demo_projects.filter(permit_status=Deal.APPROVED).exists())
        self.assertGreaterEqual(Payment.objects.filter(deal_id__in=demo_project_ids).count(), 7)
        self.assertGreaterEqual(TheFile.objects.filter(object_id__in=demo_project_ids).count(), 6)
        self.assertEqual(
            Deal.objects.get(name='Demo Waterloo Basement Permit').remaining_balance,
            Decimal('2000.00'),
        )

        payment_count = Payment.objects.filter(deal_id__in=demo_project_ids).count()
        document_count = TheFile.objects.filter(object_id__in=demo_project_ids).count()
        call_command('create_mechways_demo_data', owner=self.user.username, confirm=True)

        self.assertEqual(Payment.objects.filter(deal_id__in=demo_project_ids).count(), payment_count)
        self.assertEqual(TheFile.objects.filter(object_id__in=demo_project_ids).count(), document_count)

    def test_demo_cleanup_command_removes_only_demo_records(self):
        call_command('create_mechways_demo_data', owner=self.user.username, confirm=True)

        call_command('remove_mechways_demo_data', confirm=True)

        self.assertFalse(Company.objects.filter(full_name__startswith='Demo ').exists())
        self.assertFalse(Deal.objects.filter(name__startswith='Demo ').exists())
        self.assertTrue(Company.objects.filter(pk=self.client_record.pk).exists())
        self.assertTrue(Deal.objects.filter(pk=self.project.pk).exists())

    def test_diagnostics_command_outputs_status_lines(self):
        output = StringIO()

        call_command('mechways_diagnostics', stdout=output)

        text = output.getvalue()
        self.assertIn('OK: Django system check passed.', text)
        self.assertIn('OK: Database connection works.', text)
        self.assertIn('Migrations are applied', text)
        self.assertIn('Database engine:', text)
        self.assertIn('import batches', text)
        self.assertIn('quality issues', text)

    def test_local_backup_command_copies_sqlite_and_media(self):
        with TemporaryDirectory() as directory:
            temp_root = Path(directory)
            sqlite_file = temp_root / 'db.sqlite3'
            sqlite_file.write_bytes(b'sqlite backup sample')
            media_root = temp_root / 'media'
            media_root.mkdir()
            (media_root / 'sample.txt').write_text('media sample', encoding='utf-8')
            backup_root = temp_root / 'backups'

            with override_settings(
                DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': str(sqlite_file)}},
                MEDIA_ROOT=str(media_root),
            ):
                output = StringIO()
                call_command('mechways_local_backup', output=str(backup_root), stdout=output)

            backup_dirs = list(backup_root.glob('mechways-local-backup-*'))
            self.assertEqual(len(backup_dirs), 1)
            self.assertTrue((backup_dirs[0] / 'db.sqlite3').exists())
            self.assertTrue((backup_dirs[0] / 'media' / 'sample.txt').exists())
            self.assertTrue((backup_dirs[0] / 'manifest.json').exists())
