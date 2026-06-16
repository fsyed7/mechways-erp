from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('common', '0005_userprofile_avatar'),
    ]

    operations = [
        migrations.AddField(
            model_name='thefile',
            name='document_type',
            field=models.CharField(
                blank=True,
                choices=[
                    ('drawing', 'Drawing'),
                    ('permit', 'Permit'),
                    ('contract', 'Contract'),
                    ('invoice', 'Invoice'),
                    ('site-photo', 'Site photo'),
                    ('other', 'Other'),
                ],
                max_length=16,
                verbose_name='Document type',
            ),
        ),
    ]
