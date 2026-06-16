from django.db import migrations


def add_system_admin_role(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Group.objects.get_or_create(name='Mechways System Admin')


class Migration(migrations.Migration):

    dependencies = [
        ('architecture', '0003_activity_comments_notifications'),
    ]

    operations = [
        migrations.RunPython(add_system_admin_role, migrations.RunPython.noop),
    ]
