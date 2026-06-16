from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from architecture.constants import ONTARIO_SERVICE_AREAS
from architecture.models import Invoice
from architecture.models import ProjectComment
from architecture.models import ProjectAssignment
from architecture.models import StaffTask
from architecture.permissions import PORTAL_ROLE_NAMES
from common.models import TheFile
from common.utils.helpers import get_active_users
from crm.models import City
from crm.models import Company
from crm.models import Deal
from crm.models import Payment
from tasks.models import Task


def service_area_cities():
    return City.objects.filter(
        country__url_name='canada',
        name__in=ONTARIO_SERVICE_AREAS,
    ).order_by('name')


class ProjectChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, project):
        client = project.company.full_name if project.company else 'No client'
        address = project.project_address or 'No address'
        return (
            f'{project.name} | {client} | {address} | '
            f'Balance: ${project.remaining_balance:,.2f}'
        )


class PortalFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, (forms.Select, forms.SelectMultiple)):
                field.widget.attrs.setdefault('class', 'form-select')
            elif isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'form-check-input')
            else:
                field.widget.attrs.setdefault('class', 'form-control')


class ClientForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = Company
        fields = ('full_name', 'phone', 'email', 'address', 'city_name', 'notes')
        labels = {
            'full_name': 'Client name',
            'city_name': 'City',
        }
        help_texts = {
            'full_name': 'Required. Use the client or company name staff recognize.',
            'phone': 'Best phone number for project follow-up.',
            'email': 'Best email for drawings, permit notes, and invoices.',
            'city_name': 'Ontario city or service area.',
            'notes': 'Add anything staff should know before opening a project.',
        }
        widgets = {
            'address': forms.Textarea(attrs={'rows': 3}),
            'notes': forms.Textarea(attrs={'rows': 4}),
        }


class ProjectForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = Deal
        fields = (
            'company', 'name', 'service_category', 'project_type',
            'project_address', 'city', 'design_stage', 'permit_status',
            'start_date', 'deadline', 'amount', 'current_status',
            'description',
        )
        labels = {
            'company': 'Client',
            'name': 'Project name',
            'amount': 'Total fee',
            'description': 'Notes',
        }
        help_texts = {
            'company': 'Choose the client this project belongs to.',
            'service_category': 'Main Mechways service for this job.',
            'project_type': 'Type of permit, design, or engineering work.',
            'amount': 'Total project fee before payments.',
            'description': 'Internal project notes for daily staff.',
        }
        widgets = {
            'project_address': forms.Textarea(attrs={'rows': 3}),
            'description': forms.Textarea(attrs={'rows': 4}),
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'deadline': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, clients=None, staff=None, **kwargs):
        super().__init__(*args, **kwargs)
        if clients is not None:
            self.fields['company'].queryset = clients
        self.fields['city'].queryset = service_area_cities()
        self.fields['city'].help_text = 'Select Other when the city is outside the usual service area.'
        self.staff = staff if staff is not None else get_active_users()


class ProjectAssignmentForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = ProjectAssignment
        fields = ('employee', 'discipline', 'requirements')
        labels = {
            'employee': 'Assigned employee',
            'requirements': 'Discipline requirements / notes',
        }
        widgets = {
            'requirements': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, staff=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['employee'].queryset = (
            staff if staff is not None else get_active_users()
        ).order_by('username')
        self.fields['employee'].required = False
        self.fields['discipline'].required = False

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('DELETE'):
            return cleaned_data
        has_assignment_data = bool(cleaned_data.get('employee') or cleaned_data.get('requirements'))
        if has_assignment_data and not cleaned_data.get('employee'):
            self.add_error('employee', 'Choose the employee for this assignment.')
        if has_assignment_data and not cleaned_data.get('discipline'):
            self.add_error('discipline', 'Choose the discipline for this assignment.')
        return cleaned_data


ProjectAssignmentFormSet = forms.inlineformset_factory(
    Deal,
    ProjectAssignment,
    form=ProjectAssignmentForm,
    fields=('employee', 'discipline', 'requirements'),
    extra=4,
    can_delete=True,
)


class PaymentForm(PortalFormMixin, forms.ModelForm):
    deal = ProjectChoiceField(
        queryset=Deal.objects.none(),
        label='Project',
        help_text='Search by project, client, address, or remaining balance.',
    )

    class Meta:
        model = Payment
        fields = (
            'deal', 'invoice', 'payment_date', 'amount', 'payment_method',
            'payment_reference', 'notes', 'payment_provider', 'provider_payment_id',
            'provider_status', 'currency',
        )
        labels = {
            'deal': 'Project',
            'invoice': 'Invoice',
            'amount': 'Amount paid',
            'payment_reference': 'Payment reference',
            'payment_provider': 'Payment provider',
            'provider_payment_id': 'Provider payment ID',
            'provider_status': 'Provider status',
        }
        help_texts = {
            'invoice': 'Optional. Select an invoice to update invoice paid amount, balance, and status.',
            'payment_provider': 'Optional foundation field for future Stripe/Square/bank integrations.',
            'provider_payment_id': 'Leave blank for manual payments.',
            'provider_status': 'Leave blank for manual payments.',
            'payment_reference': 'Cheque number, e-transfer reference, card reference, or bank memo.',
        }
        widgets = {
            'payment_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 4}),
            'currency': forms.HiddenInput(),
        }

    def __init__(self, *args, projects=None, invoices=None, currency=None, **kwargs):
        super().__init__(*args, **kwargs)
        if projects is not None:
            self.fields['deal'].queryset = projects
        self.fields['invoice'].queryset = invoices if invoices is not None else Invoice.objects.none()
        self.fields['invoice'].required = False
        if currency is not None:
            self.instance.currency = currency
            self.fields['currency'].initial = currency
            self.fields['currency'].disabled = True

    def clean_amount(self):
        amount = self.cleaned_data['amount']
        if amount <= 0:
            raise ValidationError('Payment amount must be greater than zero.')
        return amount

    def clean(self):
        cleaned_data = super().clean()
        project = cleaned_data.get('deal')
        invoice = cleaned_data.get('invoice')
        amount = cleaned_data.get('amount')
        if invoice and project and invoice.project_id != project.pk:
            self.add_error('invoice', 'Choose an invoice that belongs to the selected project.')
        if invoice and amount and amount > invoice.balance:
            self.add_error(
                'amount',
                f'Payment exceeds the selected invoice balance of ${invoice.balance:,.2f}.',
            )
        if project and amount and amount > project.remaining_balance:
            self.add_error(
                'amount',
                f'Payment exceeds the remaining balance of ${project.remaining_balance:,.2f}.',
            )
        return cleaned_data


class InvoiceFilterForm(PortalFormMixin, forms.Form):
    q = forms.CharField(required=False, label='Search invoices')
    client = forms.ModelChoiceField(queryset=Company.objects.none(), required=False, empty_label='All clients')
    project = forms.ModelChoiceField(queryset=Deal.objects.none(), required=False, empty_label='All projects')
    status = forms.ChoiceField(choices=[('', 'All statuses'), *Invoice.STATUS_CHOICES], required=False)
    due_from = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}), label='Due from')
    due_to = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}), label='Due to')
    unpaid_only = forms.BooleanField(required=False, label='Unpaid only')

    def __init__(self, *args, clients=None, projects=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['client'].queryset = clients or Company.objects.none()
        self.fields['project'].queryset = projects or Deal.objects.none()


class InvoiceForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = Invoice
        fields = (
            'invoice_number', 'client', 'project', 'issue_date', 'due_date',
            'subtotal', 'tax_amount', 'total', 'status', 'notes',
        )
        labels = {
            'invoice_number': 'Invoice number',
            'tax_amount': 'HST / tax',
        }
        help_texts = {
            'invoice_number': 'Leave as generated unless Mechways needs a specific number.',
            'total': 'Leave blank/0 to calculate subtotal plus HST.',
            'status': 'Draft can be used before the invoice is sent to the client.',
            'notes': 'Description, line items, or payment instructions placeholder.',
        }
        widgets = {
            'issue_date': forms.DateInput(attrs={'type': 'date'}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={'rows': 5}),
        }

    def __init__(self, *args, clients=None, projects=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['client'].queryset = clients or Company.objects.none()
        self.fields['project'].queryset = projects or Deal.objects.none()
        if not self.instance.pk:
            self.fields['invoice_number'].initial = Invoice.next_invoice_number()

    def clean(self):
        cleaned_data = super().clean()
        client = cleaned_data.get('client')
        project = cleaned_data.get('project')
        subtotal = cleaned_data.get('subtotal') or 0
        tax_amount = cleaned_data.get('tax_amount') or 0
        total = cleaned_data.get('total') or 0
        if project and client and project.company_id != client.pk:
            self.add_error('project', 'Choose a project that belongs to the selected client.')
        if subtotal < 0 or tax_amount < 0 or total < 0:
            raise ValidationError('Invoice amounts cannot be negative.')
        if not total:
            cleaned_data['total'] = subtotal + tax_amount
        return cleaned_data


class PaymentReconciliationImportForm(PortalFormMixin, forms.Form):
    csv_file = forms.FileField(
        label='Bank or e-transfer CSV',
        help_text='Preview only. Columns: date, amount, payer/reference, notes, method.',
    )


class DocumentForm(PortalFormMixin, forms.ModelForm):
    client = forms.ModelChoiceField(
        queryset=Company.objects.none(),
        required=False,
        label='Client',
    )
    project = forms.ModelChoiceField(
        queryset=Deal.objects.none(),
        required=False,
        label='Project',
    )

    class Meta:
        model = TheFile
        fields = ('file', 'document_type')
        labels = {
            'file': 'Project file',
            'document_type': 'Document category',
        }
        help_texts = {
            'file': 'Upload drawings, permits, contracts, invoices, site photos, or other project documents.',
            'document_type': 'Pick the category staff will search for later.',
        }

    def __init__(self, *args, clients=None, projects=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['client'].queryset = clients or Company.objects.none()
        self.fields['project'].queryset = projects or Deal.objects.none()

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get('client') and not cleaned_data.get('project'):
            raise forms.ValidationError('Select a client or a project.')
        return cleaned_data


class TrackerImportForm(PortalFormMixin, forms.Form):
    workbook = forms.FileField(
        label='Mechways Excel tracker',
        help_text='Upload an .xlsx workbook. Preview checks the file before anything is saved.',
    )
    first_time_migration = forms.BooleanField(
        required=False,
        label='First Time Migration Import',
        help_text='Use this only for the one-time move from the old Excel tracker into the ERP.',
    )


class TaskFollowUpForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = Task
        fields = ('name', 'responsible', 'due_date', 'next_step', 'next_step_date', 'note')
        labels = {
            'name': 'Task / follow-up',
            'responsible': 'Assigned staff',
            'note': 'Notes',
        }
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'next_step_date': forms.DateInput(attrs={'type': 'date'}),
            'note': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, staff=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['responsible'].queryset = (
            staff if staff is not None else get_active_users()
        ).order_by('username')


class StaffTaskForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = StaffTask
        fields = (
            'project', 'title', 'description', 'assigned_employee',
            'discipline', 'priority', 'due_date', 'status', 'notes',
        )
        labels = {
            'assigned_employee': 'Assigned employee',
            'notes': 'Progress notes',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'notes': forms.Textarea(attrs={'rows': 3}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, projects=None, staff=None, readonly_assignment=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].queryset = projects or Deal.objects.none()
        self.fields['assigned_employee'].queryset = (
            staff if staff is not None else get_active_users()
        ).order_by('username')
        if readonly_assignment:
            for field_name in ('project', 'title', 'description', 'assigned_employee', 'discipline', 'priority', 'due_date'):
                self.fields[field_name].disabled = True


class ProjectCommentForm(PortalFormMixin, forms.ModelForm):
    class Meta:
        model = ProjectComment
        fields = ('message', 'important')
        labels = {
            'message': 'Add internal note',
            'important': 'Mark as important',
        }
        help_texts = {
            'message': 'Internal only. Use @username to notify a staff member.',
        }
        widgets = {
            'message': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Add a project note or mention @username...'}),
        }


class StaffUserForm(PortalFormMixin, forms.ModelForm):
    role = forms.ChoiceField(
        choices=[(role, role.replace('Mechways ', '')) for role in PORTAL_ROLE_NAMES],
        label='Portal role',
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(render_value=False),
        help_text='Leave blank when editing unless the password should change.',
    )

    class Meta:
        model = get_user_model()
        fields = ('username', 'first_name', 'last_name', 'email', 'is_active')
        labels = {
            'is_active': 'Active staff account',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            current = self.instance.groups.filter(name__in=PORTAL_ROLE_NAMES).values_list('name', flat=True).first()
            if current:
                self.fields['role'].initial = current
        else:
            self.fields['password'].required = True

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = True
        password = self.cleaned_data.get('password')
        if password:
            user.set_password(password)
        elif not user.pk:
            user.set_unusable_password()
        if commit:
            user.save()
            role = self.cleaned_data['role']
            user.groups.remove(*Group.objects.filter(name__in=PORTAL_ROLE_NAMES))
            group, _ = Group.objects.get_or_create(name=role)
            user.groups.add(group)
        return user


class ReportFilterForm(PortalFormMixin, forms.Form):
    start_date = forms.DateField(
        required=False,
        label='Start date from',
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    end_date = forms.DateField(
        required=False,
        label='Deadline to',
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    client = forms.ModelChoiceField(
        queryset=Company.objects.none(), required=False, empty_label='All clients',
    )
    city = forms.ModelChoiceField(
        queryset=City.objects.none(), required=False, empty_label='All cities',
    )
    service_category = forms.ChoiceField(
        choices=[('', 'All service categories'), *Deal.SERVICE_CATEGORY_CHOICES],
        required=False,
    )
    project_status = forms.ChoiceField(
        choices=[('', 'All statuses'), *Deal.PROJECT_STATUS_CHOICES],
        required=False,
    )
    permit_status = forms.ChoiceField(
        choices=[('', 'All permit statuses'), *Deal.PERMIT_STATUS_CHOICES],
        required=False,
    )
    unpaid_balance = forms.BooleanField(required=False, label='Only projects with unpaid balance')
    include_archived = forms.BooleanField(required=False, label='Include archived projects')

    def __init__(self, *args, clients=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['client'].queryset = clients or Company.objects.none()
        self.fields['city'].queryset = service_area_cities()
