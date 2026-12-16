"""Role-based access control permissions for PS13 platform."""

from rest_framework.permissions import BasePermission

from apps.accounts.models import UserRole


class RoleBasedPermission(BasePermission):
    """
    Base permission checking whether the authenticated user holds an allowed role.

    Subclasses can set ``allowed_roles`` directly, or views can declare
    ``allowed_roles = (UserRole.ADMIN, ...)`` when using this class directly.
    """

    allowed_roles: tuple[str, ...] = ()
    message = "You do not have permission to perform this action with your role."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False

        roles = self.allowed_roles or tuple(getattr(view, "allowed_roles", ()))
        if not roles:
            return False

        return bool(user.is_superuser or user.has_role(*roles))


def require_roles(*roles: str) -> type[RoleBasedPermission]:
    """Create a permission class allowing access to any of the specified roles."""
    role_tuple = tuple(roles)
    return type(
        f"HasRole_{'_'.join(role_tuple)}",
        (RoleBasedPermission,),
        {"allowed_roles": role_tuple},
    )


IsAdmin = require_roles(UserRole.ADMIN)
IsGovernment = require_roles(UserRole.GOVERNMENT)
IsInstitute = require_roles(UserRole.INSTITUTE)
IsEmployer = require_roles(UserRole.EMPLOYER)
IsTrainer = require_roles(UserRole.TRAINER)
IsStudent = require_roles(UserRole.STUDENT)
IsAdminOrGovernment = require_roles(UserRole.ADMIN, UserRole.GOVERNMENT)


class IsOwnerOrAdmin(BasePermission):
    """Allow access to object owner or platform administrators."""

    message = "You do not have permission to access this resource."

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        if user.is_superuser or user.has_role(UserRole.ADMIN):
            return True
        if obj == user:
            return True
        return getattr(obj, "user", None) == user
