from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from apps.accounts.api import MeView, UserViewSet
from apps.core.api import NotificationsView
from apps.bookings.api import (
    BookingViewSet,
    CalendarView,
    CustomerViewSet,
    DashboardView,
    PaymentViewSet,
    PublicAvailabilityView,
)
from apps.expenses.api import ExpenseCategoryViewSet, ExpenseViewSet
from apps.halls.api import HallViewSet
from apps.reports.views import ReportAPI

router = DefaultRouter()
router.register("halls", HallViewSet, basename="hall")
router.register("bookings", BookingViewSet, basename="booking")
router.register("customers", CustomerViewSet, basename="customer")
router.register("payments", PaymentViewSet, basename="payment")
router.register("expenses", ExpenseViewSet, basename="expense")
router.register("expense-categories", ExpenseCategoryViewSet, basename="expense-category")
router.register("users", UserViewSet, basename="user")

urlpatterns = [
    path("auth/token/", TokenObtainPairView.as_view(), name="token"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("dashboard/", DashboardView.as_view(), name="api_dashboard"),
    path("reports/summary/", ReportAPI.as_view(), name="api_report"),
    path("notifications/", NotificationsView.as_view(), name="api_notifications"),
    path("calendar/", CalendarView.as_view(), name="api_calendar"),
    path("public/availability/", PublicAvailabilityView.as_view(), name="public_availability_api"),
    path("", include(router.urls)),
]
