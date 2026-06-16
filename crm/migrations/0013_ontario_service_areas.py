from django.db import migrations


ONTARIO_SERVICE_AREAS = (
    'Waterloo',
    'Kitchener',
    'Cambridge',
    'Guelph',
    'Brampton',
    'Mississauga',
    'Toronto',
    'Milton',
    'Hamilton',
    'London',
    'Windsor',
    'Other',
)


def add_service_areas(apps, schema_editor):
    Country = apps.get_model('crm', 'Country')
    City = apps.get_model('crm', 'City')
    canada, _ = Country.objects.get_or_create(
        url_name='canada',
        defaults={'name': 'Canada'},
    )
    for name in ONTARIO_SERVICE_AREAS:
        City.objects.get_or_create(country=canada, name=name)


def remove_service_areas(apps, schema_editor):
    Country = apps.get_model('crm', 'Country')
    City = apps.get_model('crm', 'City')
    canada = Country.objects.filter(url_name='canada').first()
    if canada:
        City.objects.filter(country=canada, name__in=ONTARIO_SERVICE_AREAS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0012_architecture_workflow'),
    ]

    operations = [
        migrations.RunPython(add_service_areas, remove_service_areas),
    ]
