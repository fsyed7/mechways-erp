from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.safestring import mark_safe

from common.models import Base1
from crm.utils.ticketproc import new_ticket


class Deal(Base1):
    class Meta:
        verbose_name = _("Architecture project")
        verbose_name_plural = _("Architecture projects")

    RESIDENTIAL = 'residential'
    COMMERCIAL = 'commercial'
    INDUSTRIAL = 'industrial'
    INSTITUTIONAL = 'institutional'
    RENOVATION = 'renovation'
    OTHER = 'other'
    PROJECT_TYPE_CHOICES = [
        ('basement-permit', _("Basement permit")),
        ('custom-house', _("Custom house")),
        ('deck-permit', _("Deck permit")),
        ('side-entrance-permit', _("Side entrance permit")),
        (RESIDENTIAL, _("Residential")),
        (COMMERCIAL, _("Commercial permit")),
        (INDUSTRIAL, _("Industrial")),
        (INSTITUTIONAL, _("Institutional")),
        (RENOVATION, _("Renovation")),
        (OTHER, _("Other")),
    ]

    SERVICE_CATEGORY_CHOICES = [
        ('permits', _("Permits")),
        ('architectural', _("Architectural design")),
        ('structural', _("Structural design")),
        ('mechanical', _("Mechanical (HVAC & plumbing)")),
        ('electrical', _("Electrical design")),
        ('compliance', _("Project compliance")),
        ('multi-discipline', _("Multi-discipline")),
    ]

    CONCEPT = 'concept'
    SCHEMATIC = 'schematic'
    DESIGN_DEVELOPMENT = 'design-development'
    CONSTRUCTION_DOCUMENTS = 'construction-documents'
    CONSTRUCTION_ADMIN = 'construction-administration'
    COMPLETE = 'complete'
    DESIGN_STAGE_CHOICES = [
        (CONCEPT, _("Concept")),
        (SCHEMATIC, _("Schematic design")),
        (DESIGN_DEVELOPMENT, _("Design development")),
        (CONSTRUCTION_DOCUMENTS, _("Construction documents")),
        (CONSTRUCTION_ADMIN, _("Construction administration")),
        (COMPLETE, _("Complete")),
    ]

    NOT_REQUIRED = 'not-required'
    NOT_STARTED = 'not-started'
    IN_PREPARATION = 'in-preparation'
    SUBMITTED = 'submitted'
    APPROVED = 'approved'
    REJECTED = 'rejected'
    PERMIT_STATUS_CHOICES = [
        (NOT_REQUIRED, _("Not required")),
        (NOT_STARTED, _("Not started")),
        (IN_PREPARATION, _("In preparation")),
        (SUBMITTED, _("Submitted")),
        (APPROVED, _("Approved")),
        (REJECTED, _("Rejected")),
    ]

    PLANNED = 'planned'
    ACTIVE = 'active'
    ON_HOLD = 'on-hold'
    COMPLETED = 'completed'
    CANCELLED = 'cancelled'
    PROJECT_STATUS_CHOICES = [
        (PLANNED, _("Planned")),
        (ACTIVE, _("Active")),
        (ON_HOLD, _("On hold")),
        (COMPLETED, _("Completed")),
        (CANCELLED, _("Cancelled")),
    ]

    name = models.CharField(
        max_length=250, null=False, blank=False,
        verbose_name=_("Name"),
        help_text=_("Deal name")
    )
    next_step = models.CharField(
        max_length=250,
        verbose_name=_("Next step"),
        help_text=_(
            "Describe briefly what needs to be done in the next step."
        )
    )
    next_step_date = models.DateField(
        verbose_name=_("Step date"),
        help_text=_("Date to which the next step should be taken.")
    )
    description = models.TextField(
        blank=True,
        default='',
        verbose_name=_("Description"),
    )
    project_type = models.CharField(
        max_length=32,
        blank=True,
        choices=PROJECT_TYPE_CHOICES,
        verbose_name=_("Project type"),
    )
    service_category = models.CharField(
        max_length=24,
        blank=True,
        choices=SERVICE_CATEGORY_CHOICES,
        verbose_name=_("Service discipline"),
    )
    project_address = models.TextField(
        blank=True,
        default='',
        verbose_name=_("Project address"),
    )
    design_stage = models.CharField(
        max_length=32,
        blank=True,
        choices=DESIGN_STAGE_CHOICES,
        verbose_name=_("Design stage"),
    )
    permit_status = models.CharField(
        max_length=32,
        blank=True,
        choices=PERMIT_STATUS_CHOICES,
        verbose_name=_("Permit status"),
    )
    start_date = models.DateField(
        blank=True,
        null=True,
        verbose_name=_("Project start date"),
    )
    deadline = models.DateField(
        blank=True,
        null=True,
        verbose_name=_("Project deadline"),
    )
    current_status = models.CharField(
        max_length=16,
        choices=PROJECT_STATUS_CHOICES,
        default=PLANNED,
        verbose_name=_("Current project status"),
    )
    workflow = models.TextField(
        blank=True,
        default='',
        verbose_name=_("Workflow"),
    )
    stage = models.ForeignKey(
        'Stage',
        null=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Stage")
    )
    stages_dates = models.TextField(
        blank=True,
        default='',
        verbose_name=_("Dates of the stages"),
        help_text=_("Dates of passing the stages")
    )
    closing_date = models.DateField(
        blank=True,
        null=True,
        verbose_name=_("Date of deal closing")
    )
    win_closing_date = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name=_("Date of won deal closing")
    )
    amount = models.DecimalField(
        blank=True,
        null=True,
        default=0,
        max_digits=10,
        decimal_places=2,
        verbose_name=_("Total project fee"),
        help_text=_("Total project fee without VAT")
    )
    currency = models.ForeignKey(
        'Currency',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Currency")
    )
    closing_reason = models.ForeignKey(
        'ClosingReason',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Closing reason")
    )
    probability = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        verbose_name=_("Probability (%)")
    )
    ticket = models.CharField(
        max_length=16,
        default=new_ticket,
        unique=True
    )
    city = models.ForeignKey(
        'City', 
        blank=True, 
        null=True,
        verbose_name=_("City"),
        on_delete=models.SET_NULL
    )     
    country = models.ForeignKey(
        'Country',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        verbose_name=_("country"),
        help_text=_("Country")
    )
    lead = models.ForeignKey(
        'Lead',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Lead")
    )
    contact = models.ForeignKey(
        'Contact',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Contact")
    )
    # Redundant key is required by business logic
    request = models.ForeignKey(
        'Request',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Request"),
        related_name="deals",
    )
    company = models.ForeignKey(
        'Company',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        related_name="deals",
        verbose_name=_("Client / Customer")
    )
    partner_contact = models.ForeignKey(
        'Contact',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Partner contact"),
        related_name="partner_contacts",
        help_text=_(
            "Contact person of dealer or distribution company"
        )
    )
    relevant = models.BooleanField(
        default=True,
        verbose_name=_("Relevant"),
    )
    active = models.BooleanField(
        default=True,
        verbose_name=_("Active"),
    )
    is_archived = models.BooleanField(
        default=False,
        verbose_name=_("Archived"),
    )
    important = models.BooleanField(
        default=False,
        verbose_name=_("Important"),
    )
    tags = models.ManyToManyField(
        'Tag',
        blank=True,
        verbose_name=_("Tags")
    )
    is_new = models.BooleanField(
        default=True,
    )
    remind_me = models.BooleanField(
        default=False,
        verbose_name=_("Remind me.")
    )
    co_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        verbose_name=_("Co-owner"),
        related_name="%(app_label)s_%(class)s_co_owner_related",
    )
    files = GenericRelation('common.TheFile')

    def change_stage_data(self, date):
        data = f'{date} - {self.stage}\n'
        self.stages_dates = self.stages_dates + data

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('site:crm_deal_change', args=(self.id,))

    def next_step_name(self):
        if self.is_new:
            return mark_safe(f'<b>{self.next_step}<b>')
        return self.next_step

    @property
    def remaining_balance(self):
        received = self.payment_set.filter(
            status='r'
        ).aggregate(total=models.Sum('amount'))['total'] or 0
        return (self.amount or 0) - received

    @property
    def portal_workflow_status(self):
        if self.current_status == self.ON_HOLD:
            return _('On Hold')
        if self.current_status == self.COMPLETED:
            return _('Completed')
        if self.permit_status == self.APPROVED:
            return _('Approved')
        if self.permit_status == self.SUBMITTED:
            return _('In Review')
        if self.current_status == self.ACTIVE:
            return _('Drafting')
        return self.get_current_status_display()

    @property
    def portal_workflow_badge(self):
        return {
            self.ON_HOLD: 'text-bg-warning',
            self.COMPLETED: 'text-bg-success',
            self.CANCELLED: 'text-bg-secondary',
        }.get(self.current_status, {
            self.APPROVED: 'text-bg-success',
            self.SUBMITTED: 'text-bg-info',
        }.get(self.permit_status, 'text-bg-primary'))

    @property
    def portal_deadline_status(self):
        if not self.deadline:
            return _('No deadline')
        days = (self.deadline - timezone.localdate()).days
        if days < 0:
            return _('Overdue')
        if days <= 7:
            return _('Due soon')
        return ''

    @property
    def portal_deadline_badge(self):
        return {
            _('Overdue'): 'text-bg-danger',
            _('Due soon'): 'text-bg-warning',
            _('No deadline'): 'text-bg-secondary',
        }.get(self.portal_deadline_status, '')

    next_step_name.short_description = _('Next step')
