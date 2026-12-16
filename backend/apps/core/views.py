from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from apps.accounts.decorators import staff_required
from apps.halls.models import Hall
from .services import dashboard_stats


@login_required
@staff_required
def dashboard(request):
    ctx = dashboard_stats(show_money=request.user.is_manager_or_above, fy_year=request.GET.get("fy"))
    ctx["hall_count"] = Hall.objects.filter(is_active=True).count()
    ctx["halls"] = Hall.objects.filter(is_active=True)
    return render(request, "dashboard.html", ctx)


from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.views.static import serve


@login_required
def protected_media(request, path):
    """Uploaded files (logo, hall photos, bill photos) are never public: login needed, bills = Owner/Manager only."""
    if request.user.is_customer and not path.startswith(("halls/", "logo/")):
        raise PermissionDenied
    if path.startswith("bills/") and not request.user.is_manager_or_above:
        raise PermissionDenied
    if path.startswith("social/") and not request.user.can_access("social"):
        raise PermissionDenied
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    response["Cache-Control"] = "private, max-age=3600"
    return response
