from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db.models import Sum
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class DisciplineChoices(models.TextChoices):
    ARCHITECTURAL = 'architectural', _('Architectural')
    STRUCTURAL = 'structural', _('Structural')
    MECHANICAL = 'mechanical', _('Mechanical HVAC')
    PLUMBING = 'plumbing', _('Plumbing')
    ELECTRICAL = 'electrical', _('Electrical')
    OTHER = 'other', _('Other')


class ProjectAssignment(models.Model):
    class Meta:
        verbose_name = _('Project staff assignment')
        verbose_name_plural = _('Project staff assignments')
        unique_together = (('project', 'employee', 'discipline'),)
        ordering = ('project__name', 'discipline', 'employee__username')

    project = models.ForeignKey(
        'crm.Deal',
        on_delete=models.CASCADE,
        related_name='staff_assignments',
    )
    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='mechways_project_assignments',
    )
    discipline = models.CharField(
        max_length=24,
        choices=DisciplineChoices.choices,
        default=DisciplineChoices.OTHER,
    )
    requirements = models.TextField(
        blank=True,
        default='',
        verbose_name=_('Requirements / notes'),
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_assignments_created',
    )
    assigned_at = models.DateTimeField(default=timezone.now)
    active = models.BooleanField(default=True)

    def __str__(self):
        return f'{self.project} - {self.get_discipline_display()} - {self.employee}'


class StaffTask(models.Model):
    class Meta:
        verbose_name = _('Staff project task')
        verbose_name_plural = _('Staff project tasks')
        ordering = ('status', 'due_date', 'title')

    NOT_STARTED = 'not-started'
    IN_PROGRESS = 'in-progress'
    WAITING = 'waiting'
    COMPLETED = 'completed'
    STATUS_CHOICES = [
        (NOT_STARTED, _('Not Started')),
        (IN_PROGRESS, _('In Progress')),
        (WAITING, _('Waiting')),
        (COMPLETED, _('Completed')),
    ]

    LOW = 1
    MEDIUM = 2
    HIGH = 3
    PRIORITY_CHOICES = [
        (LOW, _('Low')),
        (MEDIUM, _('Medium')),
        (HIGH, _('High')),
    ]

    project = models.ForeignKey(
        'crm.Deal',
        on_delete=models.CASCADE,
        related_name='staff_tasks',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    assigned_employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='mechways_staff_tasks',
    )
    discipline = models.CharField(
        max_length=24,
        choices=DisciplineChoices.choices,
        default=DisciplineChoices.OTHER,
    )
    priority = models.SmallIntegerField(
        choices=PRIORITY_CHOICES,
        default=MEDIUM,
    )
    due_date = models.DateField(blank=True, null=True)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=NOT_STARTED,
    )
    notes = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_tasks_created',
    )
    completed_at = models.DateTimeField(blank=True, null=True)
    creation_date = models.DateTimeField(default=timezone.now)
    update_date = models.DateTimeField(auto_now=True)

    @property
    def active(self):
        return self.status != self.COMPLETED

    def save(self, *args, **kwargs):
        if self.status == self.COMPLETED and not self.completed_at:
            self.completed_at = timezone.now()
        if self.status != self.COMPLETED:
            self.completed_at = None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class Invoice(models.Model):
    class Meta:
        verbose_name = _('Invoice')
        verbose_name_plural = _('Invoices')
        ordering = ('-issue_date', '-id')

    DRAFT = 'draft'
    SENT = 'sent'
    PARTIALLY_PAID = 'partially-paid'
    PAID = 'paid'
    OVERDUE = 'overdue'
    CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (DRAFT, _('Draft')),
        (SENT, _('Sent')),
        (PARTIALLY_PAID, _('Partially Paid')),
        (PAID, _('Paid')),
        (OVERDUE, _('Overdue')),
        (CANCELLED, _('Cancelled')),
    ]

    invoice_number = models.CharField(max_length=40, unique=True)
    client = models.ForeignKey(
        'crm.Company',
        on_delete=models.PROTECT,
        related_name='portal_invoices',
    )
    project = models.ForeignKey(
        'crm.Deal',
        on_delete=models.PROTECT,
        related_name='portal_invoices',
    )
    issue_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(blank=True, null=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name=_('HST / tax amount'))
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    balance = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=DRAFT)
    notes = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_invoices_created',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_invoices_updated',
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def next_invoice_number(cls):
        year = timezone.localdate().year
        prefix = f'MW-{year}-'
        latest = cls.objects.filter(invoice_number__startswith=prefix).order_by('-invoice_number').first()
        if not latest:
            return f'{prefix}0001'
        try:
            number = int(latest.invoice_number.rsplit('-', 1)[-1]) + 1
        except (TypeError, ValueError):
            number = cls.objects.filter(invoice_number__startswith=prefix).count() + 1
        return f'{prefix}{number:04d}'

    def recalculate(self, commit=False):
        if not self.total:
            self.total = (self.subtotal or 0) + (self.tax_amount or 0)
        paid = self.payments.filter(status='r').aggregate(total=Sum('amount'))['total'] if self.pk else 0
        self.amount_paid = paid or 0
        self.balance = (self.total or 0) - self.amount_paid
        if self.status != self.CANCELLED:
            today = timezone.localdate()
            if self.balance <= 0 and self.total > 0:
                self.status = self.PAID
            elif self.amount_paid > 0 and self.balance > 0:
                self.status = self.PARTIALLY_PAID
            elif self.due_date and self.due_date < today:
                self.status = self.OVERDUE
            elif self.status != self.DRAFT:
                self.status = self.SENT
        if commit:
            self.save(update_fields=('total', 'amount_paid', 'balance', 'status', 'updated_at'))

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            self.invoice_number = self.next_invoice_number()
        if not self.total:
            self.total = (self.subtotal or 0) + (self.tax_amount or 0)
        if not self.pk:
            self.balance = self.total
        super().save(*args, **kwargs)

    def __str__(self):
        return self.invoice_number


class ImportBatch(models.Model):
    class Meta:
        verbose_name = _('Import batch')
        verbose_name_plural = _('Import batches')
        ordering = ('-uploaded_at', '-id')

    NORMAL = 'normal'
    FIRST_TIME_MIGRATION = 'first-time-migration'
    MECHWAYS_LEGACY = 'mechways-legacy'
    MODE_CHOICES = [
        (NORMAL, _('Normal import')),
        (FIRST_TIME_MIGRATION, _('First Time Migration Import')),
        (MECHWAYS_LEGACY, _('Mechways Legacy Tracker')),
    ]

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_import_batches',
    )
    uploaded_at = models.DateTimeField(default=timezone.now)
    file_name = models.CharField(max_length=255, blank=True, default='')
    mode = models.CharField(max_length=32, choices=MODE_CHOICES, default=NORMAL)
    clients_created = models.PositiveIntegerField(default=0)
    projects_created = models.PositiveIntegerField(default=0)
    payments_created = models.PositiveIntegerField(default=0)
    invoices_created = models.PositiveIntegerField(default=0)
    duplicates_skipped = models.PositiveIntegerField(default=0)
    invalid_rows = models.PositiveIntegerField(default=0)
    warnings_count = models.PositiveIntegerField(default=0)
    summary = models.JSONField(blank=True, default=dict)
    undone_at = models.DateTimeField(blank=True, null=True)
    undone_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_import_batches_undone',
    )
    finalized_at = models.DateTimeField(blank=True, null=True)
    finalized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_import_batches_finalized',
    )

    @property
    def records_created(self):
        return self.clients_created + self.projects_created + self.payments_created + self.invoices_created

    @property
    def can_undo(self):
        return self.undone_at is None and self.imported_records.exists()

    @property
    def is_finalized(self):
        return self.finalized_at is not None

    def __str__(self):
        return f'{self.get_mode_display()} - {self.file_name or self.pk}'


class ImportedRecord(models.Model):
    class Meta:
        verbose_name = _('Imported record')
        verbose_name_plural = _('Imported records')
        ordering = ('-created_at', '-id')
        unique_together = (('batch', 'content_type', 'object_id'),)

    batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.CASCADE,
        related_name='imported_records',
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')
    label = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.label or str(self.content_object)


class ProjectComment(models.Model):
    class Meta:
        verbose_name = _('Project internal comment')
        verbose_name_plural = _('Project internal comments')
        ordering = ('-created_at',)

    project = models.ForeignKey(
        'crm.Deal',
        on_delete=models.CASCADE,
        related_name='internal_comments',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='mechways_project_comments',
    )
    message = models.TextField()
    important = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.project} - {self.author} - {self.created_at:%Y-%m-%d}'


class Activity(models.Model):
    class Meta:
        verbose_name = _('Portal activity')
        verbose_name_plural = _('Portal activity')
        ordering = ('-created_at', '-id')

    CLIENT_CREATED = 'client-created'
    CLIENT_UPDATED = 'client-updated'
    CLIENT_ARCHIVED = 'client-archived'
    CLIENT_RESTORED = 'client-restored'
    PROJECT_CREATED = 'project-created'
    PROJECT_UPDATED = 'project-updated'
    PROJECT_ARCHIVED = 'project-archived'
    PROJECT_RESTORED = 'project-restored'
    STAFF_ASSIGNED = 'staff-assigned'
    ASSIGNMENT_CHANGED = 'assignment-changed'
    STAFF_TASK_CREATED = 'staff-task-created'
    STAFF_TASK_UPDATED = 'staff-task-updated'
    STAFF_TASK_STATUS_CHANGED = 'staff-task-status-changed'
    COMMENT_ADDED = 'comment-added'
    DOCUMENT_UPLOADED = 'document-uploaded'
    INVOICE_CREATED = 'invoice-created'
    INVOICE_UPDATED = 'invoice-updated'
    INVOICE_PDF_DOWNLOADED = 'invoice-pdf-downloaded'
    PAYMENT_MATCHED_TO_INVOICE = 'payment-matched-to-invoice'
    PAYMENT_ADDED = 'payment-added'
    IMPORT_COMPLETED = 'import-completed'
    REPORT_EXPORTED = 'report-exported'
    DELETE_BLOCKED = 'delete-blocked'
    ACTION_CHOICES = [
        (CLIENT_CREATED, _('Client created')),
        (CLIENT_UPDATED, _('Client updated')),
        (CLIENT_ARCHIVED, _('Client archived')),
        (CLIENT_RESTORED, _('Client restored')),
        (PROJECT_CREATED, _('Project created')),
        (PROJECT_UPDATED, _('Project updated')),
        (PROJECT_ARCHIVED, _('Project archived')),
        (PROJECT_RESTORED, _('Project restored')),
        (STAFF_ASSIGNED, _('Staff assigned to project')),
        (ASSIGNMENT_CHANGED, _('Staff assignment changed')),
        (STAFF_TASK_CREATED, _('Staff task created')),
        (STAFF_TASK_UPDATED, _('Staff task updated')),
        (STAFF_TASK_STATUS_CHANGED, _('Staff task status changed')),
        (COMMENT_ADDED, _('Project comment added')),
        (DOCUMENT_UPLOADED, _('Document uploaded')),
        (INVOICE_CREATED, _('Invoice created')),
        (INVOICE_UPDATED, _('Invoice updated')),
        (INVOICE_PDF_DOWNLOADED, _('Invoice PDF downloaded')),
        (PAYMENT_MATCHED_TO_INVOICE, _('Payment matched to invoice')),
        (PAYMENT_ADDED, _('Payment added')),
        (IMPORT_COMPLETED, _('Import completed')),
        (REPORT_EXPORTED, _('Report exported')),
        (DELETE_BLOCKED, _('Delete blocked')),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='mechways_activity',
    )
    action = models.CharField(max_length=40, choices=ACTION_CHOICES)
    created_at = models.DateTimeField(default=timezone.now)
    client = models.ForeignKey(
        'crm.Company',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='portal_activity',
    )
    project = models.ForeignKey(
        'crm.Deal',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='portal_activity',
    )
    task = models.ForeignKey(
        'architecture.StaffTask',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='activity',
    )
    payment = models.ForeignKey(
        'crm.Payment',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='portal_activity',
    )
    invoice = models.ForeignKey(
        'architecture.Invoice',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='activity',
    )
    document = models.ForeignKey(
        'common.TheFile',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='portal_activity',
    )
    comment = models.ForeignKey(
        'architecture.ProjectComment',
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='activity',
    )
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default='')
    metadata = models.JSONField(blank=True, default=dict)

    def __str__(self):
        return self.title


class PortalNotification(models.Model):
    class Meta:
        verbose_name = _('Portal notification')
        verbose_name_plural = _('Portal notifications')
        ordering = ('-created_at',)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='mechways_notifications',
    )
    project = models.ForeignKey(
        'crm.Deal',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        related_name='portal_notifications',
    )
    task = models.ForeignKey(
        'architecture.StaffTask',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        related_name='portal_notifications',
    )
    comment = models.ForeignKey(
        'architecture.ProjectComment',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        related_name='portal_notifications',
    )
    message = models.CharField(max_length=255)
    action_url = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(blank=True, null=True)

    @property
    def is_read(self):
        return self.read_at is not None

    def __str__(self):
        return self.message
