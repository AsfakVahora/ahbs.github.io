from functools import wraps
from django.core.exceptions import PermissionDenied


def manager_required(view):
    """Owner / Manager only (Staff get HTTP 403)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_manager_or_above:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def owner_required(view):
    """Owner only (Manager and Staff get HTTP 403)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_owner:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper
