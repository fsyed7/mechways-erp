import crm.utils.ticketproc
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('crm', '0011_contact_avatar_lead_avatar'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='company',
            options={
                'verbose_name': 'Client / Customer',
                'verbose_name_plural': 'Clients / Customers',
            },
        ),
        migrations.AlterModelOptions(
            name='contact',
            options={
                'verbose_name': 'Client contact',
                'verbose_name_plural': 'Client contacts',
            },
        ),
        migrations.AlterModelOptions(
            name='deal',
            options={
                'verbose_name': 'Architecture project',
                'verbose_name_plural': 'Architecture projects',
            },
        ),
        migrations.AlterModelOptions(
            name='payment',
            options={
                'verbose_name': 'Transaction',
                'verbose_name_plural': 'Transaction history',
            },
        ),
        migrations.AddField(
            model_name='company',
            name='notes',
            field=models.TextField(blank=True, default='', verbose_name='Client notes'),
        ),
        migrations.AddField(
            model_name='deal',
            name='current_status',
            field=models.CharField(
                choices=[
                    ('planned', 'Planned'),
                    ('active', 'Active'),
                    ('on-hold', 'On hold'),
                    ('completed', 'Completed'),
                    ('cancelled', 'Cancelled'),
                ],
                default='planned',
                max_length=16,
                verbose_name='Current project status',
            ),
        ),
        migrations.AddField(
            model_name='deal',
            name='deadline',
            field=models.DateField(blank=True, null=True, verbose_name='Project deadline'),
        ),
        migrations.AddField(
            model_name='deal',
            name='design_stage',
            field=models.CharField(
                blank=True,
                choices=[
                    ('concept', 'Concept'),
                    ('schematic', 'Schematic design'),
                    ('design-development', 'Design development'),
                    ('construction-documents', 'Construction documents'),
                    ('construction-administration', 'Construction administration'),
                    ('complete', 'Complete'),
                ],
                max_length=32,
                verbose_name='Design stage',
            ),
        ),
        migrations.AddField(
            model_name='deal',
            name='permit_status',
            field=models.CharField(
                blank=True,
                choices=[
                    ('not-required', 'Not required'),
                    ('not-started', 'Not started'),
                    ('in-preparation', 'In preparation'),
                    ('submitted', 'Submitted'),
                    ('approved', 'Approved'),
                    ('rejected', 'Rejected'),
                ],
                max_length=32,
                verbose_name='Permit status',
            ),
        ),
        migrations.AddField(
            model_name='deal',
            name='project_address',
            field=models.TextField(blank=True, default='', verbose_name='Project address'),
        ),
        migrations.AddField(
            model_name='deal',
            name='project_type',
            field=models.CharField(
                blank=True,
                choices=[
                    ('basement-permit', 'Basement permit'),
                    ('custom-house', 'Custom house'),
                    ('deck-permit', 'Deck permit'),
                    ('side-entrance-permit', 'Side entrance permit'),
                    ('residential', 'Residential'),
                    ('commercial', 'Commercial permit'),
                    ('industrial', 'Industrial'),
                    ('institutional', 'Institutional'),
                    ('renovation', 'Renovation'),
                    ('other', 'Other'),
                ],
                max_length=32,
                verbose_name='Project type',
            ),
        ),
        migrations.AddField(
            model_name='deal',
            name='service_category',
            field=models.CharField(
                blank=True,
                choices=[
                    ('permits', 'Permits'),
                    ('architectural', 'Architectural design'),
                    ('structural', 'Structural design'),
                    ('mechanical', 'Mechanical (HVAC & plumbing)'),
                    ('electrical', 'Electrical design'),
                    ('compliance', 'Project compliance'),
                    ('multi-discipline', 'Multi-discipline'),
                ],
                max_length=24,
                verbose_name='Service discipline',
            ),
        ),
        migrations.AddField(
            model_name='deal',
            name='start_date',
            field=models.DateField(blank=True, null=True, verbose_name='Project start date'),
        ),
        migrations.AlterField(
            model_name='contact',
            name='company',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='contacts',
                to='crm.company',
                verbose_name='Client / Customer',
            ),
        ),
        migrations.AlterField(
            model_name='deal',
            name='amount',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                default=0,
                help_text='Total project fee without VAT',
                max_digits=10,
                null=True,
                verbose_name='Total project fee',
            ),
        ),
        migrations.AlterField(
            model_name='deal',
            name='company',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='deals',
                to='crm.company',
                verbose_name='Client / Customer',
            ),
        ),
        migrations.AlterField(
            model_name='deal',
            name='ticket',
            field=models.CharField(default=crm.utils.ticketproc.new_ticket, max_length=16, unique=True),
        ),
        migrations.AddField(
            model_name='payment',
            name='notes',
            field=models.TextField(blank=True, default='', verbose_name='Payment notes'),
        ),
        migrations.AddField(
            model_name='payment',
            name='payment_method',
            field=models.CharField(
                blank=True,
                choices=[
                    ('bank-transfer', 'Bank transfer'),
                    ('cheque', 'Cheque'),
                    ('cash', 'Cash'),
                    ('credit-card', 'Credit card'),
                    ('other', 'Other'),
                ],
                max_length=24,
                verbose_name='Payment method',
            ),
        ),
    ]
