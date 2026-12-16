from django.conf import settings
from django.contrib import admin
from django.views.generic import RedirectView
from django.urls import include, path, re_path
from apps.core.views import protected_media
from django.views.i18n import set_language
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("customer/", RedirectView.as_view(pattern_name="public_availability", query_string=True), name="public_customer_home"),
    path("staff/", RedirectView.as_view(pattern_name="dashboard"), name="staff_home"),
    path("admin/", admin.site.urls),
    path("i18n/set-language/", set_language, name="set_language"),
    path("accounts/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.core.api_urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger"),
    path("", include("apps.bookings.urls")),
    path("", include("apps.expenses.urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.reports.urls")),
    path("", include("apps.workspace.urls")),
    path("", include("apps.core.urls")),
    re_path(r"^media/(?P<path>.*)$", protected_media, name="media"),
]
