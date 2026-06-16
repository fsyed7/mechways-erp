from django.db import migrations


def add_cad_currency(apps, schema_editor):
    Currency = apps.get_model('crm', 'Currency')
    Currency.objects.get_or_create(
        name='CAD',
        defaults={
            'is_state_currency': True,
            'is_marketing_currency': True,
            'auto_update': False,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0013_ontario_service_areas'),
    ]

    operations = [
        migrations.RunPython(add_cad_currency, migrations.RunPython.noop),
    ]
