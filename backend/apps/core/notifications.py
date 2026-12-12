"""In-app reminders: events in the next 3 days, and unpaid balances for events that are near or already past."""
import datetime as dt
from django.utils import timezone
from apps.bookings.models import Booking
from apps.bookings.services import with_money


def get_notifications(user, today=None):
    today = today or timezone.localdate()
    base = Booking.objects.exclude(status=Booking.Status.CANCELLED).select_related("customer", "hall")
    out = []
    for b in base.filter(start_date__gte=today, start_date__lte=today + dt.timedelta(days=3)).order_by("start_date"):
        out.append({"type": "event_soon", "booking": b, "days": (b.start_date - today).days, "date": b.start_date})
    if user.is_manager_or_above:
        due = with_money(base.filter(start_date__lte=today + dt.timedelta(days=7))).filter(balance_amt__gt=0).order_by("start_date")
        for b in due:
            out.append({"type": "balance_due", "booking": b, "days": (b.start_date - today).days, "date": b.start_date,
                        "balance": b.balance_amt, "overdue": b.start_date < today})
    return out
