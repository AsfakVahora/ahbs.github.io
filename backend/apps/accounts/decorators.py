from functools import wraps
from django.core.exceptions import PermissionDenied


def staff_required(view):
    """Owner / Manager / Staff only (Customers and anonymous get HTTP 403)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_hall_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def customer_required(view):
    """Customer accounts only (Staff/Admin and anonymous get HTTP 403)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_customer:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def manager_required(view):
    """Owner / Manager only (Staff and Customers get HTTP 403)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_manager_or_above:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def owner_required(view):
    """Owner only (Manager, Staff and Customers get HTTP 403)."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active or not request.user.is_owner:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper
