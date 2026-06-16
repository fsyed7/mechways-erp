from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('tasks', '0001_initial'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='project',
            options={
                'verbose_name': 'Task group',
                'verbose_name_plural': 'Task groups',
            },
        ),
        migrations.AlterModelOptions(
            name='task',
            options={
                'verbose_name': 'Project task / follow-up',
                'verbose_name_plural': 'Project tasks / follow-ups',
            },
        ),
    ]
