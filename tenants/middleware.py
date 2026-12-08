from django.conf import settings
from django.contrib.auth import logout
from django.http import Http404

from .models import School

RESERVED = {"www", "admin", "app", "api", "static"}


class TenantMiddleware:
    """Sets request.school from the subdomain (or, on the bare domain, from the logged-in user)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.school = self._resolve(request)
        user = request.user
        if (request.school and user.is_authenticated and not user.is_superuser
                and user.school_id != request.school.id):
            logout(request)  # logged in to a different school's subdomain
        return self.get_response(request)

    def _resolve(self, request):
        host = request.get_host().split(":")[0].lower()
        base = settings.BASE_DOMAIN.lower()
        if host.endswith("." + base):
            slug = host[: -(len(base) + 1)]
            if slug in RESERVED:
                return None
            school = School.objects.filter(slug=slug, is_active=True).first()
            if school is None:
                raise Http404("Unknown school")
            return school
        user = request.user
        if user.is_authenticated and user.school_id and user.school.is_active:
            return user.school
        return None
