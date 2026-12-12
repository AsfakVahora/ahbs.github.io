from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsOwner(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_owner)


class IsManagerOrAbove(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_manager_or_above)


class ReadAnyWriteManager(BasePermission):
    """Any logged-in user can read; only Owner/Manager can create/update/delete."""
    def has_permission(self, request, view):
        u = request.user
        if not u.is_authenticated:
            return False
        return request.method in SAFE_METHODS or u.is_manager_or_above


class StaffNoDelete(BasePermission):
    """Any logged-in user can read/create/edit; only Owner/Manager can DELETE."""
    def has_permission(self, request, view):
        u = request.user
        if not u.is_authenticated:
            return False
        return request.method != "DELETE" or u.is_manager_or_above


class CapabilityPermission(BasePermission):
    def has_permission(self, request, view):
        from .access import request_allowed
        return bool(request.user.is_authenticated and request.user.is_active and request_allowed(request.user,request))
