# Generated for Mechways Phase 14 legacy tracker import mode.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('architecture', '0006_importbatch_importedrecord'),
    ]

    operations = [
        migrations.AlterField(
            model_name='importbatch',
            name='mode',
            field=models.CharField(
                choices=[
                    ('normal', 'Normal import'),
                    ('first-time-migration', 'First Time Migration Import'),
                    ('mechways-legacy', 'Mechways Legacy Tracker'),
                ],
                default='normal',
                max_length=32,
            ),
        ),
    ]
