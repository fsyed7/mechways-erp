from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('architecture', '0002_staff_workflow'),
        ('common', '0007_thefile_upload_metadata'),
        ('crm', '0016_archive_clients_and_projects'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ProjectComment',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('message', models.TextField()),
                ('important', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('author', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='mechways_project_comments', to=settings.AUTH_USER_MODEL)),
                ('project', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='internal_comments', to='crm.deal')),
            ],
            options={
                'verbose_name': 'Project internal comment',
                'verbose_name_plural': 'Project internal comments',
                'ordering': ('-created_at',),
            },
        ),
        migrations.CreateModel(
            name='Activity',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(choices=[('client-created', 'Client created'), ('client-updated', 'Client updated'), ('client-archived', 'Client archived'), ('client-restored', 'Client restored'), ('project-created', 'Project created'), ('project-updated', 'Project updated'), ('project-archived', 'Project archived'), ('project-restored', 'Project restored'), ('staff-assigned', 'Staff assigned to project'), ('assignment-changed', 'Staff assignment changed'), ('staff-task-created', 'Staff task created'), ('staff-task-updated', 'Staff task updated'), ('staff-task-status-changed', 'Staff task status changed'), ('comment-added', 'Project comment added'), ('document-uploaded', 'Document uploaded'), ('payment-added', 'Payment added'), ('import-completed', 'Import completed'), ('report-exported', 'Report exported'), ('delete-blocked', 'Delete blocked')], max_length=40)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('title', models.CharField(max_length=160)),
                ('description', models.TextField(blank=True, default='')),
                ('metadata', models.JSONField(blank=True, default=dict)),
                ('client', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='portal_activity', to='crm.company')),
                ('comment', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='activity', to='architecture.projectcomment')),
                ('document', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='portal_activity', to='common.thefile')),
                ('payment', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='portal_activity', to='crm.payment')),
                ('project', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='portal_activity', to='crm.deal')),
                ('task', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='activity', to='architecture.stafftask')),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='mechways_activity', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Portal activity',
                'verbose_name_plural': 'Portal activity',
                'ordering': ('-created_at', '-id'),
            },
        ),
        migrations.AddField(
            model_name='portalnotification',
            name='action_url',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='portalnotification',
            name='comment',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='portal_notifications', to='architecture.projectcomment'),
        ),
        migrations.AddField(
            model_name='portalnotification',
            name='task',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='portal_notifications', to='architecture.stafftask'),
        ),
    ]
