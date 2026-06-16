from dataclasses import dataclass, field
from datetime import date
from datetime import datetime
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import pandas as pd
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from architecture.forms import service_area_cities
from architecture.models import DisciplineChoices
from architecture.models import ImportedRecord
from architecture.models import ImportBatch
from architecture.models import Invoice
from architecture.models import ProjectAssignment
from common.utils.helpers import get_delta_date
from crm.models import Company, Currency, Deal, Payment


TRACKER_COLUMNS = (
    'Client Name', 'Phone', 'Email', 'Address', 'City', 'Project Name',
    'Project Type', 'Service Category', 'Start Date', 'Deadline', 'Total Fee',
    'Paid Amount', 'Balance', 'Payment Date', 'Payment Method', 'Notes',
    'Status', 'Permit Status', 'Invoice Number', 'Invoice Date',
    'Invoice Due Date', 'Subtotal', 'Tax', 'Total', 'Invoice Status',
    'Payment Reference',
)

MECHWAYS_LEGACY_COLUMNS = (
    'Row number', 'Date', 'Project Name', 'City', 'Client', 'Phone', 'Ref',
    'A', 'S', 'M', 'E', 'Type', 'Help', 'Team', 'Status', 'Date.1',
    'PV', 'P1', 'P2', 'CF', 'P3', 'P4', 'BAL', 'Due Now', 'Status.1',
)

MECHWAYS_LEGACY_REQUIRED = {
    'Project Name', 'City', 'Client', 'Phone', 'Ref', 'A', 'S', 'M', 'E',
    'Type', 'Team', 'PV', 'P1', 'P2', 'CF', 'P3', 'P4', 'BAL',
}

OPTIONAL_INVOICE_COLUMNS = {
    'Invoice Number', 'Invoice Date', 'Invoice Due Date', 'Subtotal',
    'Tax', 'Total', 'Invoice Status',
}

COLUMN_ALIASES = {
    'client': 'Client Name',
    'client name': 'Client Name',
    'customer': 'Client Name',
    'customer name': 'Client Name',
    'name': 'Client Name',
    'phone': 'Phone',
    'telephone': 'Phone',
    'email': 'Email',
    'e mail': 'Email',
    'address': 'Address',
    'client address': 'Address',
    'city': 'City',
    'project': 'Project Name',
    'project name': 'Project Name',
    'project type': 'Project Type',
    'service category': 'Service Category',
    'service discipline': 'Service Category',
    'service type': 'Service Category',
    'start date': 'Start Date',
    'deadline': 'Deadline',
    'due date': 'Deadline',
    'total fee': 'Total Fee',
    'total project fee': 'Total Fee',
    'fee': 'Total Fee',
    'paid amount': 'Paid Amount',
    'amount paid': 'Paid Amount',
    'balance': 'Balance',
    'payment date': 'Payment Date',
    'payment method': 'Payment Method',
    'method': 'Payment Method',
    'payment notes': 'Payment Notes',
    'notes': 'Notes',
    'status': 'Status',
    'current status': 'Status',
    'permit status': 'Permit Status',
    'invoice number': 'Invoice Number',
    'invoice no': 'Invoice Number',
    'invoice date': 'Invoice Date',
    'invoice due date': 'Invoice Due Date',
    'invoice subtotal': 'Subtotal',
    'subtotal': 'Subtotal',
    'hst': 'Tax',
    'tax': 'Tax',
    'invoice total': 'Total',
    'total': 'Total',
    'invoice status': 'Invoice Status',
    'payment reference': 'Payment Reference',
    'reference': 'Payment Reference',
    'unnamed: 0': 'Row number',
}

LEGACY_TYPE_MAP = {
    'BSMT': ('basement-permit', 'permits'),
    'HVAC': (Deal.RENOVATION, 'mechanical'),
    'SME': (Deal.RENOVATION, 'structural'),
    'AM': (Deal.RENOVATION, 'architectural'),
}

LEGACY_STATUS_MAP = {
    '$P': {
        'current_status': Deal.ON_HOLD,
        'permit_status': Deal.IN_PREPARATION,
        'label': 'Initial payment pending',
    },
    'N': {
        'current_status': Deal.ACTIVE,
        'permit_status': Deal.IN_PREPARATION,
        'label': 'New payment received / project started',
    },
    '': {
        'current_status': Deal.ACTIVE,
        'permit_status': Deal.SUBMITTED,
        'label': 'Submitted to city',
    },
    'R': {
        'current_status': Deal.ACTIVE,
        'permit_status': Deal.SUBMITTED,
        'label': 'Revision',
    },
    '$': {
        'current_status': Deal.ON_HOLD,
        'permit_status': Deal.SUBMITTED,
        'label': 'Final payment due',
    },
    'C': {
        'current_status': Deal.COMPLETED,
        'permit_status': Deal.APPROVED,
        'label': 'Completed / payment completed',
    },
}

LEGACY_DISCIPLINE_COLUMNS = {
    'A': DisciplineChoices.ARCHITECTURAL,
    'S': DisciplineChoices.STRUCTURAL,
    'M': DisciplineChoices.MECHANICAL,
    'E': DisciplineChoices.ELECTRICAL,
}

KNOWN_INITIALS = {
    'MANIKAM': 'Manikam sir',
    'AFE': 'Afeef',
}


class ImportValidationError(Exception):
    pass


@dataclass
class ImportPreview:
    rows: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    clients: int = 0
    projects: int = 0
    payments: int = 0
    invoices: int = 0
    duplicate_warnings: int = 0
    invalid_rows: int = 0
    total_rows: int = 0
    blank_rows: int = 0
    mode: str = ImportBatch.NORMAL
    detected_columns: list = field(default_factory=list)
    source_format: str = 'standard'
    legacy_unknown_initial_rows: int = 0
    legacy_balance_mismatch_rows: int = 0
    missing_client_rows: int = 0
    missing_phone_rows: int = 0
    missing_project_rows: int = 0

    @property
    def ready(self):
        return not self.errors


def _text(value):
    return '' if pd.isna(value) else str(value).strip()


def _normalize_column_name(value):
    key = ' '.join(str(value).replace('_', ' ').replace('-', ' ').split()).strip().lower()
    return COLUMN_ALIASES.get(key, str(value).strip())


def _normalize_sheet(sheet):
    sheet = sheet.rename(columns={column: _normalize_column_name(column) for column in sheet.columns})
    return sheet.dropna(how='all')


def _normalize_legacy_sheet(sheet):
    legacy_names = {
        'Project Name', 'City', 'Client', 'Phone', 'Ref', 'A', 'S', 'M', 'E',
        'Type', 'Help', 'Team', 'PV', 'P1', 'P2', 'CF', 'P3', 'P4',
        'BAL', 'Due Now', 'Row number',
    }
    rename = {}
    for index, column in enumerate(sheet.columns):
        column_name = str(column).strip()
        if index == 0 or column_name.lower().startswith('unnamed: 0'):
            rename[column] = 'Row number'
        elif column_name == 'Date':
            rename[column] = 'Date'
        elif column_name == 'Date.1':
            rename[column] = 'Date.1'
        elif column_name == 'Status':
            rename[column] = 'Status'
        elif column_name == 'Status.1':
            rename[column] = 'Status.1'
        elif column_name in legacy_names:
            rename[column] = column_name
        else:
            rename[column] = _normalize_column_name(column)
    return sheet.rename(columns=rename).dropna(how='all')


def _is_mechways_legacy_sheet(sheet):
    normalized = _normalize_legacy_sheet(sheet)
    return MECHWAYS_LEGACY_REQUIRED <= set(normalized.columns)


def _amount(value, label, errors, row_number, allow_zero=True):
    if pd.isna(value) or value == '':
        return Decimal('0')
    try:
        amount = Decimal(str(value).replace(',', '').replace('$', '').strip())
    except InvalidOperation:
        errors.append(f'Row {row_number}: {label} "{value}" is not a valid amount.')
        return Decimal('0')
    if amount < 0 or (not allow_zero and amount == 0):
        errors.append(f'Row {row_number}: {label} must be greater than zero.')
    return amount


def _legacy_amount(value, label, errors, row_number):
    if pd.isna(value) or value == '':
        return Decimal('0')
    try:
        return Decimal(str(value).replace(',', '').replace('$', '').strip())
    except InvalidOperation:
        errors.append(f'Row {row_number}: {label} "{value}" is not a valid amount.')
        return Decimal('0')


def _date(value, label, errors, row_number):
    if pd.isna(value) or value == '':
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and value > 1000:
        return date(1899, 12, 30) + timedelta(days=int(value))
    text = _text(value)
    for date_format in ('%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%m-%d-%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            pass
    try:
        return pd.to_datetime(value).date()
    except (TypeError, ValueError):
        try:
            return pd.to_datetime(value, dayfirst=True).date()
        except (TypeError, ValueError):
            errors.append(f'Row {row_number}: {label} "{value}" is not a valid date.')
            return None


def _tracker_rows(sheets, preview):
    sheet_name = 'Tracker' if 'Tracker' in sheets else next(iter(sheets), None)
    if not sheet_name:
        preview.errors.append('The workbook does not contain any sheets.')
        return []
    raw_sheet = sheets[sheet_name]
    preview.total_rows = len(raw_sheet.index)
    sheet = _normalize_sheet(raw_sheet)
    preview.blank_rows = preview.total_rows - len(sheet.index)
    preview.detected_columns = list(sheet.columns)
    required = {'Client Name', 'Project Name'}
    missing = required - set(sheet.columns)
    if missing:
        preview.errors.append(f'Missing required columns: {", ".join(sorted(missing))}.')
        return []
    return sheet.to_dict('records')


def _status(value, row_number, errors):
    status = _text(value)
    if not status:
        return Invoice.DRAFT
    valid = dict(Invoice.STATUS_CHOICES)
    display_to_value = {str(label).lower(): key for key, label in Invoice.STATUS_CHOICES}
    if status in valid:
        return status
    if status.lower() in display_to_value:
        return display_to_value[status.lower()]
    errors.append(f'Row {row_number}: Invoice Status "{status}" is not recognized.')
    return Invoice.DRAFT


def _choice_value(value, choices):
    raw = _text(value)
    if not raw:
        return ''
    valid = dict(choices)
    if raw in valid:
        return raw
    lowered = raw.lower()
    for key, label in choices:
        if lowered == str(label).lower():
            return key
    return raw


def _find_user_by_initials(initials):
    initials = _text(initials).upper()
    if not initials:
        return None
    user_model = get_user_model()
    users = user_model.objects.filter(is_active=True, is_staff=True)
    user = users.filter(username__iexact=initials).first()
    if user:
        return user
    for candidate in users:
        first = (candidate.first_name or '').strip()
        last = (candidate.last_name or '').strip()
        candidate_initials = f'{first[:1]}{last[:1]}'.upper()
        first_two = first[:2].upper()
        if initials in {candidate_initials, first_two}:
            return candidate
    mapped_name = KNOWN_INITIALS.get(initials)
    if mapped_name:
        name_parts = mapped_name.split()
        query = users
        if name_parts:
            query = query.filter(first_name__iexact=name_parts[0])
        user = query.first()
        if user:
            return user
    return None


def _legacy_type(raw_type):
    code = _text(raw_type).upper()
    return (*LEGACY_TYPE_MAP.get(code, (Deal.OTHER, 'permits')), code)


def _legacy_status(raw_status):
    code = _text(raw_status).upper()
    mapped = LEGACY_STATUS_MAP.get(code, {
        'current_status': Deal.ACTIVE,
        'permit_status': Deal.IN_PREPARATION,
        'label': f'Unknown status code {code}',
    })
    return code, mapped


def _mechways_legacy_rows(sheets, preview):
    sheet_name = next(iter(sheets), None)
    if not sheet_name:
        preview.errors.append('The workbook does not contain any sheets.')
        return []
    sheet = _normalize_legacy_sheet(sheets[sheet_name])
    preview.source_format = 'mechways_legacy'
    preview.mode = ImportBatch.MECHWAYS_LEGACY
    preview.detected_columns = list(sheet.columns)
    preview.total_rows = len(sheets[sheet_name].index)
    preview.blank_rows = preview.total_rows - len(sheet.index)
    missing = MECHWAYS_LEGACY_REQUIRED - set(sheet.columns)
    if missing:
        preview.errors.append(f'Mechways legacy tracker is missing columns: {", ".join(sorted(missing))}.')
        return []

    rows = []
    seen_projects = set()
    for row_number, source_row in enumerate(sheet.to_dict('records'), start=2):
        if not any(_text(value) for value in source_row.values()):
            preview.blank_rows += 1
            continue
        row_error_count = len(preview.errors)
        project_name = _text(source_row.get('Project Name'))
        client_name = _text(source_row.get('Client'))
        phone = _text(source_row.get('Phone'))
        if not project_name:
            preview.errors.append(f'Row {row_number}: Project Name is required.')
            preview.missing_project_rows += 1
        if not client_name:
            preview.warnings.append(f'Row {row_number}: Client is missing; importer will use "Unknown Client".')
            preview.missing_client_rows += 1
            client_name = 'Unknown Client'
        if not phone:
            preview.warnings.append(f'Row {row_number}: Phone is missing for {client_name}.')
            preview.missing_phone_rows += 1
        project_date = _date(source_row.get('Date'), 'Date', preview.errors, row_number)
        status_date = _date(source_row.get('Date.1'), 'Second Date', preview.errors, row_number)
        project_type, service_category, type_code = _legacy_type(source_row.get('Type'))
        raw_status, status = _legacy_status(source_row.get('Status'))
        total_fee = _legacy_amount(source_row.get('PV'), 'PV', preview.errors, row_number)
        city_fees = _legacy_amount(source_row.get('CF'), 'CF', preview.errors, row_number)
        old_balance = _legacy_amount(source_row.get('BAL'), 'BAL', preview.errors, row_number)
        payments = []
        paid_total = Decimal('0')
        for column in ('P1', 'P2', 'P3', 'P4'):
            if _text(source_row.get(column)):
                amount = _legacy_amount(source_row.get(column), column, preview.errors, row_number)
                paid_total += amount
                payments.append({
                    'column': column,
                    'amount': amount,
                    'payment_date': status_date or project_date or date.today(),
                    'notes': f'Imported from {column}' + (' initial deposit' if column == 'P1' else ''),
                })
        calculated_balance = total_fee - paid_total
        balance_mismatch = bool(old_balance and calculated_balance != old_balance)
        if balance_mismatch:
            preview.legacy_balance_mismatch_rows += 1
            preview.warnings.append(
                f'Row {row_number}: Calculated balance {calculated_balance} does not match old tracker BAL {old_balance}.'
            )
        assignments = []
        unresolved_initials = []
        for column, discipline in LEGACY_DISCIPLINE_COLUMNS.items():
            initials = _text(source_row.get(column)).upper()
            if not initials:
                continue
            employee = _find_user_by_initials(initials)
            assignments.append({
                'discipline': discipline,
                'initials': initials,
                'employee': employee,
            })
            if not employee:
                unresolved_initials.append(initials)
        if unresolved_initials:
            preview.legacy_unknown_initial_rows += 1
            preview.warnings.append(
                f'Row {row_number}: Unknown staff initials: {", ".join(sorted(set(unresolved_initials)))}.'
            )
        if project_name in seen_projects or Deal.objects.filter(name=project_name).exists():
            preview.duplicate_warnings += 1
            preview.warnings.append(f'Row {row_number}: duplicate project "{project_name}" will be skipped/reused.')
        seen_projects.add(project_name)
        if len(preview.errors) > row_error_count:
            preview.invalid_rows += 1
        notes = [
            'Imported from Mechways legacy tracker.',
            f'Old tracker row: {_text(source_row.get("Row number")) or row_number}',
            f'Referral/source: {_text(source_row.get("Ref")) or "Not provided"}',
            f'Original Type: {type_code or "Not provided"}',
            f'Help/support: {_text(source_row.get("Help")) or "Not provided"}',
            f'Team/main designer: {_text(source_row.get("Team")) or "Not provided"}',
            f'Raw status code: {raw_status or "blank"} ({status["label"]})',
            f'City fees (CF): {city_fees}',
            f'Old tracker BAL: {old_balance}',
            f'Due Now: {_text(source_row.get("Due Now")) or "Not provided"}',
            f'Final Status: {_text(source_row.get("Status.1")) or "Not provided"}',
        ]
        if unresolved_initials:
            notes.append(f'Legacy unresolved staff initials: {", ".join(sorted(set(unresolved_initials)))}')
        if balance_mismatch:
            notes.append('Legacy balance mismatch: calculated balance does not match old tracker BAL.')
        rows.append({
            'source_format': 'mechways_legacy',
            'client_name': client_name,
            'phone': phone,
            'email': '',
            'address': project_name,
            'city': _text(source_row.get('City')),
            'project_name': project_name,
            'project_type': project_type,
            'service_category': service_category,
            'start_date': project_date,
            'deadline': None,
            'total_fee': total_fee,
            'paid_amount': paid_total,
            'payment_date': status_date or project_date,
            'payment_method': 'other',
            'payment_reference': '',
            'notes': '\n'.join(notes),
            'payment_notes': '',
            'status': status['current_status'],
            'permit_status': status['permit_status'],
            'invoice_number': '',
            'invoice_date': None,
            'invoice_due_date': None,
            'invoice_subtotal': Decimal('0'),
            'invoice_tax': Decimal('0'),
            'invoice_total': Decimal('0'),
            'invoice_status': Invoice.DRAFT,
            'legacy_row_number': _text(source_row.get('Row number')) or str(row_number - 1),
            'legacy_referral': _text(source_row.get('Ref')),
            'legacy_type': type_code,
            'legacy_help': _text(source_row.get('Help')),
            'legacy_team': _text(source_row.get('Team')),
            'legacy_status_code': raw_status,
            'legacy_status_label': status['label'],
            'legacy_status_date': status_date,
            'legacy_city_fees': city_fees,
            'legacy_balance': old_balance,
            'legacy_balance_mismatch': balance_mismatch,
            'legacy_due_now': _text(source_row.get('Due Now')),
            'legacy_final_status': _text(source_row.get('Status.1')),
            'legacy_assignments': assignments,
            'legacy_unresolved_initials': unresolved_initials,
            'legacy_payments': payments,
        })
    preview.rows = rows
    preview.clients = len({row['client_name'] for row in rows if row['client_name']})
    preview.projects = len({row['project_name'] for row in rows if row['project_name']})
    preview.payments = sum(len(row['legacy_payments']) for row in rows)
    preview.invoices = 0
    return rows


def _has_invoice_data(source_row):
    return any(_text(source_row.get(column)) for column in OPTIONAL_INVOICE_COLUMNS)


def _legacy_rows(sheets, preview):
    sheets = {name: _normalize_sheet(sheet) for name, sheet in sheets.items()}
    required_sheets = {'Clients', 'Projects', 'Transactions'}
    missing_sheets = required_sheets - set(sheets)
    if missing_sheets:
        preview.errors.append(f'Missing workbook sheets: {", ".join(sorted(missing_sheets))}.')
        return []
    requirements = {
        'Clients': {'Client Name'},
        'Projects': {'Client Name', 'Project Name'},
        'Transactions': {'Project Name', 'Paid Amount'},
    }
    for sheet_name, columns in requirements.items():
        missing = columns - set(sheets[sheet_name].columns)
        if missing:
            preview.errors.append(
                f'{sheet_name} sheet is missing required columns: {", ".join(sorted(missing))}.'
            )
    if preview.errors:
        return []
    clients = {
        _text(row.get('Client Name')): row
        for row in sheets['Clients'].to_dict('records')
        if _text(row.get('Client Name'))
    }
    payments = {}
    for row in sheets['Transactions'].to_dict('records'):
        payments.setdefault(_text(row.get('Project Name')), []).append(row)
    rows = []
    for project in sheets['Projects'].to_dict('records'):
        client = clients.get(_text(project.get('Client Name')), {})
        project_name = _text(project.get('Project Name'))
        transaction_rows = payments.get(project_name) or [{}]
        for index, payment in enumerate(transaction_rows):
            rows.append({
                'Client Name': _text(project.get('Client Name')),
                'Phone': client.get('Phone'),
                'Email': client.get('Email'),
                'Address': client.get('Address'),
                'City': client.get('City'),
                'Project Name': project_name,
                'Project Type': project.get('Project Type'),
                'Service Category': project.get('Service Category'),
                'Start Date': project.get('Start Date'),
                'Deadline': project.get('Deadline'),
                'Total Fee': project.get('Total Fee'),
                'Paid Amount': payment.get('Paid Amount'),
                'Balance': '',
                'Payment Date': payment.get('Payment date'),
                'Payment Method': payment.get('Payment Method'),
                'Notes': project.get('Notes'),
                'Payment Notes': payment.get('Payment Notes'),
                'Status': project.get('Status'),
                'Permit Status': project.get('Permit Status'),
            })
    return rows


def preview_workbook(source, mode=ImportBatch.NORMAL):
    preview = ImportPreview()
    preview.mode = mode
    try:
        sheets = pd.read_excel(source, sheet_name=None)
    except Exception as exc:
        preview.errors.append(f'Could not read the Excel workbook: {exc}')
        return preview
    first_sheet = sheets[next(iter(sheets))] if sheets else None
    if first_sheet is not None and _is_mechways_legacy_sheet(first_sheet):
        _mechways_legacy_rows(sheets, preview)
        return preview
    elif {'Clients', 'Projects', 'Transactions'} & set(sheets):
        rows = _legacy_rows(sheets, preview)
    else:
        rows = _tracker_rows(sheets, preview)
    if not preview.total_rows:
        preview.total_rows = len(rows)
    seen_clients, seen_projects = set(), set()
    seen_client_contacts, seen_project_addresses = set(), set()
    seen_invoice_numbers, seen_payment_references = set(), set()
    for row_number, source_row in enumerate(rows, start=2):
        if not any(_text(value) for value in source_row.values()):
            preview.blank_rows += 1
            continue
        row_error_count = len(preview.errors)
        client_name = _text(source_row.get('Client Name'))
        project_name = _text(source_row.get('Project Name'))
        if not client_name:
            preview.errors.append(f'Row {row_number}: Client Name is required.')
        if not project_name:
            preview.errors.append(f'Row {row_number}: Project Name is required.')
        total_fee = _amount(source_row.get('Total Fee'), 'Total Fee', preview.errors, row_number)
        paid_amount = _amount(source_row.get('Paid Amount'), 'Paid Amount', preview.errors, row_number)
        balance = _amount(source_row.get('Balance'), 'Balance', preview.errors, row_number)
        invoice_subtotal = _amount(source_row.get('Subtotal'), 'Subtotal', preview.errors, row_number)
        invoice_tax = _amount(source_row.get('Tax'), 'Tax', preview.errors, row_number)
        invoice_total = _amount(source_row.get('Total'), 'Total', preview.errors, row_number)
        start_date = _date(source_row.get('Start Date'), 'Start Date', preview.errors, row_number)
        deadline = _date(source_row.get('Deadline'), 'Deadline', preview.errors, row_number)
        payment_date = _date(source_row.get('Payment Date'), 'Payment Date', preview.errors, row_number)
        invoice_date = _date(source_row.get('Invoice Date'), 'Invoice Date', preview.errors, row_number)
        invoice_due_date = _date(source_row.get('Invoice Due Date'), 'Invoice Due Date', preview.errors, row_number)
        invoice_number = _text(source_row.get('Invoice Number'))
        payment_reference = _text(source_row.get('Payment Reference'))
        invoice_status = _status(source_row.get('Invoice Status'), row_number, preview.errors)
        if _has_invoice_data(source_row) and not invoice_number:
            preview.errors.append(f'Row {row_number}: Invoice Number is required when invoice columns are used.')
        if invoice_total and invoice_subtotal + invoice_tax != invoice_total:
            preview.warnings.append(f'Row {row_number}: Invoice Total does not match Subtotal plus Tax.')
        project_type = _choice_value(source_row.get('Project Type'), Deal.PROJECT_TYPE_CHOICES)
        service_category = _choice_value(source_row.get('Service Category'), Deal.SERVICE_CATEGORY_CHOICES)
        project_status = _choice_value(source_row.get('Status'), Deal.PROJECT_STATUS_CHOICES)
        permit_status = _choice_value(source_row.get('Permit Status'), Deal.PERMIT_STATUS_CHOICES)
        payment_method = _choice_value(source_row.get('Payment Method'), Payment.PAYMENT_METHOD_CHOICES)
        choices = (
            ('Project Type', project_type, dict(Deal.PROJECT_TYPE_CHOICES)),
            ('Service Category', service_category, dict(Deal.SERVICE_CATEGORY_CHOICES)),
            ('Status', project_status, dict(Deal.PROJECT_STATUS_CHOICES)),
            ('Permit Status', permit_status, dict(Deal.PERMIT_STATUS_CHOICES)),
            ('Payment Method', payment_method, dict(Payment.PAYMENT_METHOD_CHOICES)),
        )
        for label, value, valid_choices in choices:
            if value and value not in valid_choices:
                preview.errors.append(f'Row {row_number}: {label} "{value}" is not recognized.')
        if deadline and start_date and deadline < start_date:
            preview.errors.append(f'Row {row_number}: Deadline cannot be before Start Date.')
        if balance and total_fee - paid_amount != balance:
            preview.warnings.append(f'Row {row_number}: Balance does not match Total Fee minus Paid Amount.')
        if client_name in seen_clients:
            preview.warnings.append(f'Row {row_number}: duplicate client "{client_name}" will be reused.')
            preview.duplicate_warnings += 1
        if project_name in seen_projects:
            preview.warnings.append(f'Row {row_number}: duplicate project "{project_name}" will be reused.')
            preview.duplicate_warnings += 1
        contact_key = (
            client_name.lower(),
            _text(source_row.get('Phone')).lower(),
            _text(source_row.get('Email')).lower(),
        )
        if client_name and contact_key in seen_client_contacts:
            preview.warnings.append(f'Row {row_number}: duplicate client contact "{client_name}" with same phone/email will be reused.')
            preview.duplicate_warnings += 1
        address_key = (client_name.lower(), _text(source_row.get('Address')).lower())
        if client_name and address_key[1] and address_key in seen_project_addresses:
            preview.warnings.append(f'Row {row_number}: duplicate project address for client "{client_name}" will be reviewed/skipped if already imported.')
            preview.duplicate_warnings += 1
        if invoice_number and invoice_number in seen_invoice_numbers:
            preview.warnings.append(f'Row {row_number}: duplicate invoice "{invoice_number}" will be reused.')
            preview.duplicate_warnings += 1
        if payment_reference and payment_reference in seen_payment_references:
            preview.warnings.append(f'Row {row_number}: duplicate payment reference "{payment_reference}" will be skipped if already imported.')
            preview.duplicate_warnings += 1
        if Company.objects.filter(full_name=client_name).exists():
            preview.warnings.append(f'Row {row_number}: existing client "{client_name}" will be reused.')
            preview.duplicate_warnings += 1
        if Deal.objects.filter(name=project_name).exists():
            preview.warnings.append(f'Row {row_number}: existing project "{project_name}" will be skipped.')
            preview.duplicate_warnings += 1
        if invoice_number and Invoice.objects.filter(invoice_number=invoice_number).exists():
            preview.warnings.append(f'Row {row_number}: existing invoice "{invoice_number}" will be reused.')
            preview.duplicate_warnings += 1
        if payment_reference and Payment.objects.filter(payment_reference=payment_reference).exists():
            preview.warnings.append(f'Row {row_number}: existing payment reference "{payment_reference}" will be skipped.')
            preview.duplicate_warnings += 1
        city_name = _text(source_row.get('City'))
        if city_name and not service_area_cities().filter(name__iexact=city_name).exists():
            preview.warnings.append(f'Row {row_number}: city "{city_name}" will be stored on the client; select Other on the project if needed.')
        seen_clients.add(client_name)
        seen_projects.add(project_name)
        seen_client_contacts.add(contact_key)
        seen_project_addresses.add(address_key)
        if invoice_number:
            seen_invoice_numbers.add(invoice_number)
        if payment_reference:
            seen_payment_references.add(payment_reference)
        if len(preview.errors) > row_error_count:
            preview.invalid_rows += 1
        preview.rows.append({
            'client_name': client_name,
            'phone': _text(source_row.get('Phone')),
            'email': _text(source_row.get('Email')),
            'address': _text(source_row.get('Address')),
            'city': city_name,
            'project_name': project_name,
            'project_type': project_type,
            'service_category': service_category,
            'start_date': start_date,
            'deadline': deadline,
            'total_fee': total_fee,
            'paid_amount': paid_amount,
            'payment_date': payment_date,
            'payment_method': payment_method,
            'payment_reference': payment_reference,
            'notes': _text(source_row.get('Notes')),
            'payment_notes': _text(source_row.get('Payment Notes')),
            'status': project_status or Deal.PLANNED,
            'permit_status': permit_status,
            'invoice_number': invoice_number,
            'invoice_date': invoice_date,
            'invoice_due_date': invoice_due_date,
            'invoice_subtotal': invoice_subtotal,
            'invoice_tax': invoice_tax,
            'invoice_total': invoice_total,
            'invoice_status': invoice_status,
        })
    preview.clients = len({row['client_name'] for row in preview.rows if row['client_name']})
    preview.projects = len({row['project_name'] for row in preview.rows if row['project_name']})
    preview.payments = sum(row['paid_amount'] > 0 for row in preview.rows)
    preview.invoices = len({row['invoice_number'] for row in preview.rows if row['invoice_number']})
    return preview


def _track_record(batch, instance):
    ImportedRecord.objects.get_or_create(
        batch=batch,
        content_type=ContentType.objects.get_for_model(instance),
        object_id=instance.pk,
        defaults={'label': str(instance)},
    )


@transaction.atomic
def import_preview(preview, owner, *, file_name='', mode=None):
    if not preview.ready:
        raise ImportValidationError('Fix the workbook errors before importing.')
    department = owner.groups.filter(department__isnull=False).first()
    currency = Currency.objects.filter(is_state_currency=True).first() or Currency.objects.filter(name='CAD').first()
    if not currency:
        raise ImportValidationError('CAD currency is not configured.')
    cities = {city.name.lower(): city for city in service_area_cities()}
    imported = {
        'clients': 0, 'projects': 0, 'payments': 0, 'invoices': 0,
        'duplicates_skipped': 0, 'invalid_rows': preview.invalid_rows,
        'warnings': len(preview.warnings),
    }
    batch = ImportBatch.objects.create(
        uploaded_by=owner,
        file_name=file_name,
        mode=mode or preview.mode,
        invalid_rows=preview.invalid_rows,
        warnings_count=len(preview.warnings),
    )
    clients, projects, invoices = {}, {}, {}
    for row in preview.rows:
        client = clients.get(row['client_name']) or Company.objects.filter(full_name=row['client_name']).first()
        if not client:
            client = Company.objects.create(
                full_name=row['client_name'], phone=row['phone'], email=row['email'],
                address=row['address'], city_name=row['city'], notes=row['notes'],
                owner=owner, modified_by=owner, department=department,
            )
            imported['clients'] += 1
            _track_record(batch, client)
        clients[row['client_name']] = client
        project = projects.get(row['project_name']) or Deal.objects.filter(name=row['project_name']).first()
        if not project:
            project = Deal.objects.create(
                name=row['project_name'], company=client, project_type=row['project_type'],
                service_category=row['service_category'], project_address=row['address'],
                city=cities.get(row['city'].lower()), permit_status=row['permit_status'],
                start_date=row['start_date'], deadline=row['deadline'], amount=row['total_fee'],
                current_status=row['status'], description=row['notes'],
                next_step='Review project status', next_step_date=get_delta_date(1),
                currency=currency, owner=owner, modified_by=owner, department=department,
            )
            imported['projects'] += 1
            _track_record(batch, project)
        projects[row['project_name']] = project
        if row.get('source_format') == 'mechways_legacy':
            for assignment in row.get('legacy_assignments', []):
                employee = assignment.get('employee')
                if not employee:
                    continue
                ProjectAssignment.objects.get_or_create(
                    project=project,
                    employee=employee,
                    discipline=assignment['discipline'],
                    defaults={
                        'requirements': (
                            f"Imported from legacy initials {assignment['initials']}. "
                            f"Original Team: {row.get('legacy_team') or 'Not provided'}."
                        ),
                        'assigned_by': owner,
                    },
                )
            for payment_row in row.get('legacy_payments', []):
                reference = f"LEGACY-{row.get('legacy_row_number')}-{payment_row['column']}"
                if Payment.objects.filter(payment_reference=reference).exists():
                    imported['duplicates_skipped'] += 1
                    continue
                payment = Payment.objects.create(
                    deal=project,
                    payment_date=payment_row['payment_date'] or date.today(),
                    amount=payment_row['amount'],
                    currency=currency,
                    payment_method='other',
                    payment_reference=reference,
                    notes=(
                        f"{payment_row['notes']}. Old tracker row {row.get('legacy_row_number')}. "
                        f"Legacy status: {row.get('legacy_status_code') or 'blank'}."
                    ),
                    status=Payment.RECEIVED,
                )
                imported['payments'] += 1
                _track_record(batch, payment)
            continue
        invoice = None
        if row.get('invoice_number'):
            invoice = invoices.get(row['invoice_number']) or Invoice.objects.filter(invoice_number=row['invoice_number']).first()
            if invoice:
                imported['duplicates_skipped'] += 1
            else:
                invoice = Invoice.objects.create(
                    invoice_number=row['invoice_number'],
                    client=client,
                    project=project,
                    issue_date=row['invoice_date'] or date.today(),
                    due_date=row['invoice_due_date'],
                    subtotal=row['invoice_subtotal'] or row['total_fee'],
                    tax_amount=row['invoice_tax'],
                    total=row['invoice_total'] or (row['invoice_subtotal'] + row['invoice_tax']) or row['total_fee'],
                    status=row['invoice_status'],
                    notes=row['notes'],
                    created_by=owner,
                    updated_by=owner,
                )
                invoice.recalculate(commit=True)
                imported['invoices'] += 1
                _track_record(batch, invoice)
            invoices[row['invoice_number']] = invoice
        if row['paid_amount'] > 0:
            if row['payment_reference'] and Payment.objects.filter(payment_reference=row['payment_reference']).exists():
                imported['duplicates_skipped'] += 1
                continue
            _, created = Payment.objects.get_or_create(
                deal=project, payment_date=row['payment_date'] or date.today(),
                amount=row['paid_amount'], currency=currency,
                defaults={
                    'payment_method': row['payment_method'],
                    'payment_reference': row['payment_reference'],
                    'notes': row['payment_notes'],
                    'status': Payment.RECEIVED,
                    'invoice': invoice,
                },
            )
            imported['payments'] += int(created)
            if created:
                _track_record(batch, _)
            if invoice and created:
                invoice.recalculate(commit=True)
    batch.clients_created = imported['clients']
    batch.projects_created = imported['projects']
    batch.payments_created = imported['payments']
    batch.invoices_created = imported['invoices']
    batch.duplicates_skipped = imported['duplicates_skipped']
    batch.summary = imported
    batch.save(update_fields=(
        'clients_created', 'projects_created', 'payments_created', 'invoices_created',
        'duplicates_skipped', 'summary',
    ))
    imported['batch_id'] = batch.pk
    return imported


@transaction.atomic
def undo_import_batch(batch, user):
    deleted = {'clients': 0, 'projects': 0, 'payments': 0, 'invoices': 0, 'documents': 0, 'errors': []}
    model_order = (
        Payment,
        Invoice,
        Deal,
        Company,
    )
    for model in model_order:
        content_type = ContentType.objects.get_for_model(model)
        records = list(batch.imported_records.filter(content_type=content_type))
        for record in records:
            instance = record.content_object
            if not instance:
                record.delete()
                continue
            try:
                label = str(instance)
                instance.delete()
            except ProtectedError:
                deleted['errors'].append(f'Could not remove {label}; it is now linked to other records.')
            else:
                if model is Company:
                    deleted['clients'] += 1
                elif model is Deal:
                    deleted['projects'] += 1
                elif model is Invoice:
                    deleted['invoices'] += 1
                elif model is Payment:
                    deleted['payments'] += 1
                record.delete()
    if not deleted['errors']:
        batch.undone_at = timezone.now()
        batch.undone_by = user
        batch.save(update_fields=('undone_at', 'undone_by'))
    return deleted
