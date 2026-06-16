from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


TECHNICAL_ROLES = (
    'Mechways Architect',
    'Mechways Engineer',
    'Mechways Designer',
)


def add_technical_roles(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    for name in TECHNICAL_ROLES:
        Group.objects.get_or_create(name=name)


def backfill_project_assignments(apps, schema_editor):
    Deal = apps.get_model('crm', 'Deal')
    ProjectAssignment = apps.get_model('architecture', 'ProjectAssignment')
    for project in Deal.objects.exclude(owner=None):
        ProjectAssignment.objects.get_or_create(
            project_id=project.pk,
            employee_id=project.owner_id,
            discipline='other',
            defaults={'active': True},
        )
        if project.co_owner_id and project.co_owner_id != project.owner_id:
            ProjectAssignment.objects.get_or_create(
                project_id=project.pk,
                employee_id=project.co_owner_id,
                discipline='other',
                defaults={'active': True},
            )


class Migration(migrations.Migration):

    dependencies = [
        ('architecture', '0001_mechways_roles'),
        ('crm', '0016_archive_clients_and_projects'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='PortalNotification',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('message', models.CharField(max_length=255)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('read_at', models.DateTimeField(blank=True, null=True)),
                ('project', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='portal_notifications', to='crm.deal')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='mechways_notifications', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Portal notification',
                'verbose_name_plural': 'Portal notifications',
                'ordering': ('-created_at',),
            },
        ),
        migrations.CreateModel(
            name='ProjectAssignment',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('discipline', models.CharField(choices=[('architectural', 'Architectural'), ('structural', 'Structural'), ('mechanical', 'Mechanical HVAC'), ('plumbing', 'Plumbing'), ('electrical', 'Electrical'), ('other', 'Other')], default='other', max_length=24)),
                ('requirements', models.TextField(blank=True, default='', verbose_name='Requirements / notes')),
                ('assigned_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('active', models.BooleanField(default=True)),
                ('assigned_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='mechways_assignments_created', to=settings.AUTH_USER_MODEL)),
                ('employee', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='mechways_project_assignments', to=settings.AUTH_USER_MODEL)),
                ('project', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='staff_assignments', to='crm.deal')),
            ],
            options={
                'verbose_name': 'Project staff assignment',
                'verbose_name_plural': 'Project staff assignments',
                'ordering': ('project__name', 'discipline', 'employee__username'),
                'unique_together': {('project', 'employee', 'discipline')},
            },
        ),
        migrations.CreateModel(
            name='StaffTask',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=200)),
                ('description', models.TextField(blank=True, default='')),
                ('discipline', models.CharField(choices=[('architectural', 'Architectural'), ('structural', 'Structural'), ('mechanical', 'Mechanical HVAC'), ('plumbing', 'Plumbing'), ('electrical', 'Electrical'), ('other', 'Other')], default='other', max_length=24)),
                ('priority', models.SmallIntegerField(choices=[(1, 'Low'), (2, 'Medium'), (3, 'High')], default=2)),
                ('due_date', models.DateField(blank=True, null=True)),
                ('status', models.CharField(choices=[('not-started', 'Not Started'), ('in-progress', 'In Progress'), ('waiting', 'Waiting'), ('completed', 'Completed')], default='not-started', max_length=16)),
                ('notes', models.TextField(blank=True, default='')),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('creation_date', models.DateTimeField(default=django.utils.timezone.now)),
                ('update_date', models.DateTimeField(auto_now=True)),
                ('assigned_employee', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='mechways_staff_tasks', to=settings.AUTH_USER_MODEL)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='mechways_tasks_created', to=settings.AUTH_USER_MODEL)),
                ('project', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='staff_tasks', to='crm.deal')),
            ],
            options={
                'verbose_name': 'Staff project task',
                'verbose_name_plural': 'Staff project tasks',
                'ordering': ('status', 'due_date', 'title'),
            },
        ),
        migrations.RunPython(add_technical_roles, migrations.RunPython.noop),
        migrations.RunPython(backfill_project_assignments, migrations.RunPython.noop),
    ]
