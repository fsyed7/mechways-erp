from django.contrib import admin

from architecture.models import Activity
from architecture.models import ImportedRecord
from architecture.models import ImportBatch
from architecture.models import Invoice
from architecture.models import PortalNotification
from architecture.models import ProjectComment
from architecture.models import ProjectAssignment
from architecture.models import StaffTask


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_number', 'client', 'project', 'issue_date', 'due_date', 'status', 'total', 'amount_paid', 'balance')
    list_filter = ('status', 'issue_date', 'due_date')
    search_fields = ('invoice_number', 'client__full_name', 'project__name', 'notes')
    autocomplete_fields = ('client', 'project', 'created_by', 'updated_by')
    readonly_fields = ('created_at', 'updated_at')


class ImportedRecordInline(admin.TabularInline):
    model = ImportedRecord
    extra = 0
    readonly_fields = ('content_type', 'object_id', 'label', 'created_at')
    can_delete = False


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    list_display = (
        'uploaded_at', 'mode', 'file_name', 'uploaded_by', 'records_created',
        'duplicates_skipped', 'invalid_rows', 'undone_at',
    )
    list_filter = ('mode', 'uploaded_at', 'undone_at')
    search_fields = ('file_name', 'uploaded_by__username')
    readonly_fields = (
        'uploaded_at', 'records_created', 'summary',
        'undone_at', 'undone_by', 'finalized_at', 'finalized_by',
    )
    inlines = (ImportedRecordInline,)


@admin.register(ProjectAssignment)
class ProjectAssignmentAdmin(admin.ModelAdmin):
    list_display = ('project', 'discipline', 'employee', 'active', 'assigned_by', 'assigned_at')
    list_filter = ('discipline', 'active', 'assigned_at')
    search_fields = ('project__name', 'employee__username', 'employee__first_name', 'employee__last_name')
    autocomplete_fields = ('project', 'employee', 'assigned_by')


@admin.register(StaffTask)
class StaffTaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'project', 'assigned_employee', 'discipline', 'priority', 'due_date', 'status')
    list_filter = ('discipline', 'priority', 'status', 'due_date')
    search_fields = ('title', 'project__name', 'assigned_employee__username', 'assigned_employee__first_name')
    autocomplete_fields = ('project', 'assigned_employee', 'created_by')


@admin.register(PortalNotification)
class PortalNotificationAdmin(admin.ModelAdmin):
    list_display = ('message', 'user', 'project', 'task', 'comment', 'created_at', 'read_at')
    list_filter = ('created_at', 'read_at')
    search_fields = ('message', 'user__username', 'project__name', 'task__title', 'comment__message')
    autocomplete_fields = ('user', 'project', 'task', 'comment')


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'action', 'title', 'user', 'client', 'project')
    list_filter = ('action', 'created_at')
    search_fields = (
        'title', 'description', 'user__username',
        'client__full_name', 'project__name', 'task__title',
    )
    autocomplete_fields = ('user', 'client', 'project', 'task', 'invoice', 'document', 'comment')
    readonly_fields = ('created_at',)


@admin.register(ProjectComment)
class ProjectCommentAdmin(admin.ModelAdmin):
    list_display = ('project', 'author', 'important', 'created_at', 'updated_at')
    list_filter = ('important', 'created_at')
    search_fields = ('project__name', 'author__username', 'message')
    autocomplete_fields = ('project', 'author')
