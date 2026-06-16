from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0015_protect_payment_history'),
    ]

    operations = [
        migrations.AddField(
            model_name='company',
            name='is_archived',
            field=models.BooleanField(default=False, verbose_name='Archived'),
        ),
        migrations.AddField(
            model_name='deal',
            name='is_archived',
            field=models.BooleanField(default=False, verbose_name='Archived'),
        ),
    ]
