from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied


class RoleRequiredMixin(LoginRequiredMixin):
    """Login + school context + role check. Set `roles = (...)` on the view."""
    roles = None

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            if getattr(request, "school", None) is None:
                raise PermissionDenied("No school context.")
            if self.roles and request.user.role not in self.roles:
                raise PermissionDenied("Your role cannot access this page.")
        return super().dispatch(request, *args, **kwargs)
