from rest_framework.permissions import BasePermission


class IsStaff(BasePermission):
    """Employee-only endpoints. Mirrors the is_staff distinction used throughout the old views."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)
