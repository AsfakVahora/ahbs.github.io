import datetime as dt
from decimal import Decimal
from django.db.models import Min, Q, Sum
from django.utils import timezone
from apps.bookings.models import Booking
from apps.bookings.services import pay_status, pending_total, with_money
from apps.core.dates import financial_year_range
from apps.core.models import BusinessProfile, Notification
from apps.expenses.models import Expense
from apps.payments.models import Payment


def year_summary(fy_year, start_month):
    """Income / expenses / profit of one financial year (fy_year = the calendar year in which it starts)."""
    start = dt.date(fy_year, start_month, 1)
    end = dt.date(fy_year + 1, start_month, 1) - dt.timedelta(days=1)
    agg = Payment.objects.filter(date__gte=start, date__lte=end).aggregate(
        p=Sum("amount", filter=Q(kind="payment")), r=Sum("amount", filter=Q(kind="refund")))
    income = (agg["p"] or Decimal("0")) - (agg["r"] or Decimal("0"))
    expenses = Expense.objects.filter(date__gte=start, date__lte=end).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    label = str(fy_year) if start_month == 1 else f"{fy_year}-{str(fy_year + 1)[2:]}"
    return {"label": label, "start": start, "end": end, "income": income, "expenses": expenses, "profit": income - expenses}


def dashboard_stats(show_money=True, today=None, fy_year=None):
    today = today or timezone.localdate()
    active = Booking.objects.exclude(
        status__in=(Booking.Status.CANCELLED, Booking.Status.REJECTED, Booking.Status.PENDING)
    ).select_related("customer", "hall")
    pending_requests = list(
        Booking.objects.filter(status=Booking.Status.PENDING)
        .select_related("customer", "hall")
        .order_by("start_date", "-created_at", "-id")
    )
    unread_request_notifications = Notification.objects.filter(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        is_read=False,
        booking__isnull=False,
        booking__is_deleted=False,
        booking__status=Booking.Status.PENDING,
    ).count()
    data = {
        "today": today,
        "todays": list(active.filter(start_date__lte=today, end_date__gte=today)),
        "upcoming": list(active.filter(start_date__gt=today, start_date__lte=today + dt.timedelta(days=7))),
        "pending_requests": pending_requests,
        "pending_request_count": len(pending_requests),
        "unread_request_notifications": unread_request_notifications,
    }
    if show_money:
        agg = Payment.objects.filter(date__year=today.year, date__month=today.month).aggregate(
            p=Sum("amount", filter=Q(kind="payment")), r=Sum("amount", filter=Q(kind="refund")))
        data["month_income"] = (agg["p"] or Decimal("0")) - (agg["r"] or Decimal("0"))
        data["month_expenses"] = Expense.objects.filter(date__year=today.year, date__month=today.month).aggregate(
            t=Sum("amount"))["t"] or Decimal("0")
        data["net_profit"] = data["month_income"] - data["month_expenses"]
        start_month = BusinessProfile.get().fy_start_month
        current_fy = financial_year_range(today, start_month)[0].year
        try:
            fy_year = int(fy_year) if fy_year else current_fy
        except (TypeError, ValueError):
            fy_year = current_fy
        firsts = [d for d in (Payment.objects.aggregate(m=Min("date"))["m"], Expense.objects.aggregate(m=Min("date"))["m"]) if d]
        first_fy = financial_year_range(min(firsts), start_month)[0].year if firsts else current_fy
        fy_year = min(max(fy_year, first_fy), current_fy)
        data["year"] = year_summary(fy_year, start_month)
        data["fy_options"] = [{"year": y, "label": year_summary(y, start_month)["label"]} for y in range(current_fy, first_fy - 1, -1)]
        data["fy_selected"] = fy_year
        data["pending_total"] = pending_total()
        data["recent_payments"] = list(Payment.objects.select_related("booking__customer", "booking__hall")[:6])
    return data
