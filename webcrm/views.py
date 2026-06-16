from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone


def health_check(request):
    database_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception:
        database_ok = False
    return JsonResponse({
        'status': 'ok' if database_ok else 'fail',
        'database': 'ok' if database_ok else 'fail',
        'app': 'Mechways ERP',
        'environment': getattr(settings, 'ENVIRONMENT', 'local'),
        'debug': bool(settings.DEBUG),
        'timestamp': timezone.now().isoformat(),
    }, status=200 if database_ok else 503)
