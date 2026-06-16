from django.conf import settings
from django.http import HttpResponseRedirect

from architecture.permissions import is_accounting
from architecture.permissions import is_system_admin
from architecture.permissions import is_technical_staff


class AdminRedirectMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.SECRET_ADMIN_PREFIX in request.path and request.user.is_authenticated:
            if not is_system_admin(request.user):
                if is_technical_staff(request.user):
                    return HttpResponseRedirect('/portal/my-work/')
                if is_accounting(request.user):
                    return HttpResponseRedirect('/portal/payments/')
                return HttpResponseRedirect('/portal/')
        return self.get_response(request)
