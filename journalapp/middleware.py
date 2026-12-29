"""Site-wide request handling driven by Site settings."""
from django.shortcuts import render

from .models import JournalRole, SiteSettings

#: Paths that stay reachable during maintenance, so staff can sign in.
OPEN_PREFIXES = ('/login', '/logout', '/auth/', '/payments/', '/password-reset', '/admin', '/console', '/api/', '/static/', '/media/')


def is_staff_member(user):
    return user.is_authenticated and (
        user.is_staff or JournalRole.objects.filter(user=user, role__in=JournalRole.EDITORIAL_ROLES).exists()
    )


class MaintenanceModeMiddleware:
    """While maintenance mode is on, visitors see a notice; staff carry on."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith(OPEN_PREFIXES):
            try:
                on = SiteSettings.objects.values_list('maintenance_mode', flat=True).first()
            except Exception:  # table missing during first migrate
                on = False
            if on and not is_staff_member(request.user):
                response = render(request, 'maintenance.html', status=503)
                response['Retry-After'] = '3600'
                return response
        return self.get_response(request)
