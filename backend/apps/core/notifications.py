"""In-app notifications: pending customer booking requests, events in the next 3 days, and unpaid balances."""
import datetime as dt
from django.utils import timezone
from apps.bookings.models import Booking
from apps.bookings.services import with_money
from apps.core.models import Notification


def get_unread_booking_request_notifications():
    return list(
        Notification.objects.filter(
            recipient_type=Notification.RecipientType.ADMIN,
            kind=Notification.Kind.BOOKING_REQUESTED,
            is_read=False,
            booking__isnull=False,
            booking__is_deleted=False,
            booking__status=Booking.Status.PENDING,
        )
        .select_related("booking__customer", "booking__hall")
        .order_by("-created_at", "-id")
    )


def get_notifications(user, today=None):
    today = today or timezone.localdate()
    out = []
    if getattr(user, "is_hall_staff", False) and user.can_access("bookings_view"):
        for notif in get_unread_booking_request_notifications():
            b = notif.booking
            out.append({
                "type": "booking_request",
                "notification": notif,
                "booking": b,
                "days": (b.start_date - today).days,
                "date": b.start_date,
                "created_at": notif.created_at,
            })

    base = Booking.objects.exclude(
        status__in=(Booking.Status.CANCELLED, Booking.Status.REJECTED, Booking.Status.PENDING)
    ).select_related("customer", "hall")
    for b in base.filter(start_date__gte=today, start_date__lte=today + dt.timedelta(days=3)).order_by("start_date"):
        out.append({"type": "event_soon", "booking": b, "days": (b.start_date - today).days, "date": b.start_date})
    if user.is_manager_or_above:
        due = with_money(base.filter(start_date__lte=today + dt.timedelta(days=7))).filter(balance_amt__gt=0).order_by("start_date")
        for b in due:
            out.append({"type": "balance_due", "booking": b, "days": (b.start_date - today).days, "date": b.start_date,
                        "balance": b.balance_amt, "overdue": b.start_date < today})
    return out
