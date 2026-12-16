from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsHallStaff(BasePermission):
    """Any active Owner, Manager, or Staff user (blocks Customer accounts)."""
    def has_permission(self, request, view):
        u = request.user
        return bool(u.is_authenticated and u.is_active and u.is_hall_staff)


class IsCustomer(BasePermission):
    """Active Customer portal accounts only."""
    def has_permission(self, request, view):
        u = request.user
        return bool(u.is_authenticated and u.is_active and u.is_customer)


class IsOwner(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and request.user.is_owner)


class IsManagerOrAbove(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.is_active and request.user.is_manager_or_above)


class ReadAnyWriteManager(BasePermission):
    """Any logged-in hall staff can read; only Owner/Manager can create/update/delete."""
    def has_permission(self, request, view):
        u = request.user
        if not u.is_authenticated or not u.is_active or not u.is_hall_staff:
            return False
        return request.method in SAFE_METHODS or u.is_manager_or_above


class StaffNoDelete(BasePermission):
    """Any logged-in hall staff can read/create/edit; only Owner/Manager can DELETE."""
    def has_permission(self, request, view):
        u = request.user
        if not u.is_authenticated or not u.is_active or not u.is_hall_staff:
            return False
        return request.method != "DELETE" or u.is_manager_or_above


class CapabilityPermission(BasePermission):
    def has_permission(self, request, view):
        from .access import request_allowed
        return bool(request.user.is_authenticated and request.user.is_active and request_allowed(request.user, request))
