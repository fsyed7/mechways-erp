import os

from django import template
from django.db.models import Sum

from crm.models import Payment


register = template.Library()


@register.filter
def money(value):
    try:
        return f'${value:,.2f}'
    except (TypeError, ValueError):
        return '$0.00'


@register.filter
def payment_status_label(project):
    total = project.amount or 0
    paid = project.payment_set.filter(
        status=Payment.RECEIVED,
    ).aggregate(total=Sum('amount'))['total'] or 0
    if total and project.remaining_balance <= 0:
        return 'Paid'
    if paid > 0:
        return 'Partial'
    return 'Unpaid'


@register.filter
def payment_status_badge(project):
    label = payment_status_label(project)
    return {
        'Paid': 'text-bg-success',
        'Partial': 'text-bg-warning',
        'Unpaid': 'text-bg-light',
    }[label]


@register.filter
def document_filename(document):
    if not document or not document.file:
        return 'Document'
    return os.path.basename(document.file.name)
