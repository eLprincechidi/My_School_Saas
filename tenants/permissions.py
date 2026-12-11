from rest_framework.permissions import SAFE_METHODS, BasePermission



class RolePermission(BasePermission):
    """Authenticated member of an active school + role check.

    Views declare `read_roles` / `write_roles` (tuples of role names; None = any staff role).
    Kept in its own module so settings can import it without loading DRF viewsets.
    """
    message = "You do not have permission to do that."

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and u.school_id and u.school.is_active):
            return False
        roles = getattr(view, "read_roles" if request.method in SAFE_METHODS else "write_roles", None)
        if roles is None:  # no explicit roles declared -> staff only; students/parents never fall through
            return u.role not in ("student", "parent")
        return u.role in roles
