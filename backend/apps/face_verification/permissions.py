"""Ownership-only permissions for sensitive biometric face verification endpoints."""

from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Single-role ownership check: only the authenticated owner may access a screening/verification."""

    def has_object_permission(self, request, view, obj):
        return bool(request.user and request.user.is_authenticated and obj.user_id == request.user.id)
