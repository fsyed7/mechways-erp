from functools import wraps

from django.http import HttpResponseForbidden


ROLE_ADMIN = 'Mechways Admin'
ROLE_MANAGER = 'Mechways Manager'
ROLE_ACCOUNTING = 'Mechways Accounting'
ROLE_STAFF = 'Mechways Staff'
ROLE_ARCHITECT = 'Mechways Architect'
ROLE_ENGINEER = 'Mechways Engineer'
ROLE_DESIGNER = 'Mechways Designer'
ROLE_SYSTEM_ADMIN = 'Mechways System Admin'

TECHNICAL_STAFF_ROLES = {ROLE_STAFF, ROLE_ARCHITECT, ROLE_ENGINEER, ROLE_DESIGNER}
ADMIN_MANAGER_ROLES = {ROLE_ADMIN, ROLE_MANAGER}
PORTAL_ROLE_NAMES = (
    ROLE_ADMIN, ROLE_MANAGER, ROLE_ACCOUNTING, ROLE_ARCHITECT,
    ROLE_ENGINEER, ROLE_DESIGNER, ROLE_STAFF,
)

CAPABILITIES = {
    'manage_clients': {ROLE_ADMIN, ROLE_MANAGER},
    'manage_projects': {ROLE_ADMIN, ROLE_MANAGER},
    'manage_payments': {ROLE_ADMIN, ROLE_MANAGER, ROLE_ACCOUNTING},
    'manage_invoices': {ROLE_ADMIN, ROLE_MANAGER, ROLE_ACCOUNTING},
    'manage_documents': {ROLE_ADMIN, ROLE_MANAGER, *TECHNICAL_STAFF_ROLES},
    'view_reports': {ROLE_ADMIN, ROLE_MANAGER, ROLE_ACCOUNTING},
    'import_tracker': {ROLE_ADMIN, ROLE_MANAGER},
    'manage_records': {ROLE_ADMIN, ROLE_MANAGER},
    'delete_clients': {ROLE_ADMIN},
    'assign_staff': {ROLE_ADMIN, ROLE_MANAGER},
    'update_assigned_work': TECHNICAL_STAFF_ROLES | {ROLE_ADMIN, ROLE_MANAGER},
}


def user_roles(user):
    if not user or not user.is_authenticated:
        return set()
    return set(user.groups.values_list('name', flat=True))


def can(user, capability):
    return bool(user and (user.is_superuser or user_roles(user) & CAPABILITIES[capability]))


def is_admin_manager(user):
    return bool(user and (user.is_superuser or user_roles(user) & ADMIN_MANAGER_ROLES))


def is_accounting(user):
    roles = user_roles(user)
    return bool(user and not is_admin_manager(user) and ROLE_ACCOUNTING in roles)


def is_technical_staff(user):
    roles = user_roles(user)
    return bool(user and not is_admin_manager(user) and not is_accounting(user) and roles & TECHNICAL_STAFF_ROLES)


def is_system_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_staff and (
        user.is_superuser or ROLE_SYSTEM_ADMIN in user_roles(user)
    ))


def portal_capability_required(capability):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if can(request.user, capability):
                return view(request, *args, **kwargs)
            return HttpResponseForbidden(
                'You do not have permission to perform this action. '
                'Ask a Mechways manager if you need access.'
            )
        return wrapped
    return decorator


def portal_permissions(request):
    user = getattr(request, 'user', None)
    unread_notifications = 0
    if user and user.is_authenticated:
        try:
            from architecture.models import PortalNotification
            unread_notifications = PortalNotification.objects.filter(
                user=user,
                read_at__isnull=True,
            ).count()
        except Exception:
            unread_notifications = 0
    return {
        'portal_permissions': {
            capability: can(user, capability)
            for capability in CAPABILITIES
        },
        'portal_is_admin_manager': is_admin_manager(user),
        'portal_is_accounting': is_accounting(user),
        'portal_is_technical_staff': is_technical_staff(user),
        'portal_is_system_admin': is_system_admin(user),
        'portal_unread_notifications': unread_notifications,
    }
