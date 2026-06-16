import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0014_mechways_cad_currency'),
    ]

    operations = [
        migrations.AlterField(
            model_name='payment',
            name='deal',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='crm.deal'),
        ),
    ]
