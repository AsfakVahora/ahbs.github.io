"""Business logic shared by website views and the REST API."""
import datetime as dt
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Case, DecimalField, F, OuterRef, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext as _
from apps.core.models import Notification
from apps.halls.models import Hall
from apps.payments.models import Payment
from apps.workspace.security import audit
from .models import BlockedDate, Booking, BookingLog, Customer

ZERO = Value(Decimal("0"), output_field=DecimalField())


def _lock_halls(*hall_ids):
    """Acquire row locks in deterministic primary-key order inside an atomic block."""
    ids = sorted({hid for hid in hall_ids if hid})
    if ids:
        list(Hall.objects.select_for_update().filter(pk__in=ids).order_by("pk"))


def _save_booking_checked(booking: Booking, *, update_fields=None) -> Booking:
    """Save booking and translate DB exclusion constraint failures into ValidationError."""
    try:
        booking.save(update_fields=update_fields)
    except IntegrityError as exc:
        if "booking_no_overlapping_active_slot" in str(exc).lower():
            raise ValidationError(
                _("%(hall)s is already booked for this date and slot. Please choose another date, slot or hall.")
                % {"hall": booking.hall.name}
            ) from exc
        raise
    return booking


def with_money(qs):
    """Annotate bookings with net_paid / payable_amt / balance_amt (no N+1 queries in lists)."""
    net = Coalesce(Sum(Case(
        When(payments__kind="payment", then=F("payments__amount")),
        When(payments__kind="refund", then=-F("payments__amount")),
        default=ZERO, output_field=DecimalField())), ZERO, output_field=DecimalField())
    return qs.annotate(net_paid=net, payable_amt=F("total_rent") - F("discount")).annotate(
        balance_amt=F("payable_amt") - F("net_paid"))


def pay_status(net_paid, balance) -> str:
    if net_paid <= 0:
        return "pending"
    return "paid" if balance <= 0 else "partial"


def log(booking, user, action, details=""):
    BookingLog.objects.create(booking=booking, user=user if getattr(user, "pk", None) else None,
                              action=action, details=details[:500])


@transaction.atomic
def save_booking(booking: Booking, *, customer_name: str, customer_mobile: str, user,
                 advance=None, advance_mode="cash", changed=None, language=None, customer_email: str = "") -> Booking:
    """Create/update a booking (+customer, + optional advance payment). Raises django ValidationError."""
    old_hall_id = None
    if booking.pk:
        old_hall_id = Booking.all_objects.filter(pk=booking.pk).values_list("hall_id", flat=True).first()
    _lock_halls(old_hall_id, booking.hall_id)

    defaults = {"name": customer_name, "language": language or "gu"}
    if customer_email:
        defaults["email"] = customer_email
    customer, created = Customer.objects.get_or_create(mobile=customer_mobile, defaults=defaults)
    if not created:
        updates = []
        if customer.name != customer_name:
            customer.name = customer_name
            updates.append("name")
        if language and customer.language != language:
            customer.language = language
            updates.append("language")
        if customer_email and customer.email != customer_email:
            customer.email = customer_email
            updates.append("email")
        if updates:
            updates.append("updated_at")
            customer.save(update_fields=updates)

    is_new = booking.pk is None
    booking.customer = customer
    _save_booking_checked(booking)  # runs full_clean(): dates, blocked dates, discount, double-booking
    if is_new:
        if advance and Decimal(advance) > 0:
            Payment.objects.create(booking=booking, amount=Decimal(advance), mode=advance_mode,
                                   note=_("Advance"), created_by=user)
        log(booking, user, BookingLog.Action.CREATED)
    else:
        log(booking, user, BookingLog.Action.UPDATED, ", ".join(changed or []))
    return booking


def resolve_slot_for_times(start_time: dt.time, end_time: dt.time) -> str:
    """Map customer start/end times onto the existing Booking.Slot boundaries (12:00 noon split)."""
    if start_time is None or end_time is None:
        raise ValidationError({"end_time": _("Please choose both start time and end time.")})
    if end_time <= start_time:
        raise ValidationError({"end_time": _("End time must be later than start time.")})
    noon = dt.time(12, 0)
    if end_time <= noon:
        return Booking.Slot.MORNING
    if start_time >= noon:
        return Booking.Slot.EVENING
    return Booking.Slot.FULL


def format_time_window(start_time: dt.time | None, end_time: dt.time | None) -> str:
    if start_time is not None and end_time is not None:
        return f"{start_time.strftime('%H:%M')} – {end_time.strftime('%H:%M')}"
    return ""


def check_hall_availability(
    *,
    hall: Hall | None,
    event_date: dt.date,
    end_date: dt.date | None = None,
    slot: str | None = None,
    start_time: dt.time | None = None,
    end_time: dt.time | None = None,
    today: dt.date | None = None,
) -> dict:
    """
    Validate requested hall/date/time and evaluate availability via Booking conflict logic.
    Returns a PII-free dictionary suitable for both SSR views and JSON APIs.
    """
    if hall is None or not hall.is_active:
        raise ValidationError({"hall": _("Selected hall is currently unavailable.")})
    if event_date is None:
        raise ValidationError({"event_date": _("Please choose an event date.")})
    ref_today = today or timezone.localdate()
    if event_date < ref_today:
        raise ValidationError({"event_date": _("Past dates cannot be booked. Please select today or a future date.")})
    resolved_end = end_date or event_date
    if resolved_end < event_date:
        raise ValidationError({"end_date": _("End date cannot be before start date.")})

    if start_time is not None or end_time is not None:
        resolved_slot = resolve_slot_for_times(start_time, end_time)
    elif slot:
        if slot not in Booking.Slot.values:
            raise ValidationError({"slot": _("Please select a valid time slot.")})
        resolved_slot = slot
    else:
        resolved_slot = Booking.Slot.FULL

    probe = Booking(
        hall=hall,
        start_date=event_date,
        end_date=resolved_end,
        slot=resolved_slot,
        status=Booking.Status.PENDING,
    )
    blocked_conflicts = probe.find_blocked_conflicts()
    booking_conflicts = probe.find_conflicts()

    all_blocked = BlockedDate.objects.filter(
        hall=hall, start_date__lte=resolved_end, end_date__gte=event_date
    ).order_by("start_date", "slot", "id")
    all_bookings = (
        Booking.objects.filter(hall=hall, start_date__lte=resolved_end, end_date__gte=event_date)
        .exclude(status__in=Booking.INACTIVE_STATUSES)
        .order_by("start_date", "slot", "id")
    )

    restrictions = [
        {
            "kind": "blocked",
            "slot": blk.slot,
            "slot_label": blk.get_slot_display(),
            "status": "blocked",
            "status_label": str(_("Blocked Date")),
            "reason": blk.reason or str(_("Administrative hold")),
        }
        for blk in all_blocked
    ] + [
        {
            "kind": "booked",
            "slot": b.slot,
            "slot_label": b.get_slot_display(),
            "status": "pending" if b.status == Booking.Status.PENDING else "reserved",
            "status_label": str(_("Pending approval")) if b.status == Booking.Status.PENDING else str(_("Reserved")),
            "reason": "",
        }
        for b in all_bookings
    ]

    available_slots = []
    for slot_code, slot_name in Booking.Slot.choices:
        slot_probe = Booking(
            hall=hall,
            start_date=event_date,
            end_date=resolved_end,
            slot=slot_code,
            status=Booking.Status.PENDING,
        )
        if not slot_probe.find_blocked_conflicts() and not slot_probe.find_conflicts():
            available_slots.append({"slot": slot_code, "label": str(slot_name)})

    slot_label = dict(Booking.Slot.choices).get(resolved_slot, resolved_slot)
    date_label = event_date.strftime("%d/%m/%Y")
    time_window = format_time_window(start_time, end_time)
    window_desc = f"{slot_label} ({time_window})" if time_window else str(slot_label)

    if blocked_conflicts:
        status = "blocked"
        status_label = str(_("Blocked Date"))
        available = False
        reason_text = blocked_conflicts[0].reason
        if reason_text:
            message = _(
                "%(hall)s has a Blocked Date on %(date)s for %(slot)s (%(reason)s). Please choose another time, date, or hall."
            ) % {"hall": hall.name, "date": date_label, "slot": window_desc, "reason": reason_text}
        else:
            message = _(
                "%(hall)s has a Blocked Date on %(date)s for %(slot)s. Please choose another time, date, or hall."
            ) % {"hall": hall.name, "date": date_label, "slot": window_desc}
    elif booking_conflicts:
        status = "not_available"
        status_label = str(_("Not Available"))
        available = False
        alt_hint = ""
        if available_slots:
            alt_hint = " " + _("Available options on this date: %(slots)s.") % {
                "slots": ", ".join(item["label"] for item in available_slots)
            }
        message = _(
            "%(hall)s is not available on %(date)s for %(slot)s because another reservation or request already covers this time.%(hint)s"
        ) % {"hall": hall.name, "date": date_label, "slot": window_desc, "hint": alt_hint}
    else:
        status = "available"
        status_label = str(_("Available"))
        available = True
        message = _(
            "%(hall)s is available on %(date)s for %(slot)s. Click Book This Hall to send your booking request."
        ) % {"hall": hall.name, "date": date_label, "slot": window_desc}

    return {
        "status": status,
        "status_label": status_label,
        "available": available,
        "hall": hall,
        "event_date": event_date,
        "end_date": resolved_end,
        "start_time": start_time,
        "end_time": end_time,
        "slot": resolved_slot,
        "slot_label": str(slot_label),
        "message": str(message),
        "restrictions": restrictions,
        "available_slots": available_slots,
    }


def ensure_booking_request_notification(booking: Booking) -> Notification:
    """Create at most one admin pending-request notification for a booking (prevents duplicates)."""
    existing = Notification.objects.filter(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
    ).first()
    if existing is not None:
        return existing
    return Notification.objects.create(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
        title=_("New booking request %(code)s") % {"code": booking.booking_code},
        message=_("%(name)s requested %(hall)s on %(date)s (%(slot)s).") % {
            "name": booking.customer.name,
            "hall": booking.hall.name,
            "date": booking.start_date.strftime("%d/%m/%Y"),
            "slot": booking.get_slot_display(),
        },
    )


def _resolve_admin_request_notifications(booking: Booking) -> int:
    """Mark any open admin booking-request notifications for this booking as read/resolved."""
    return Notification.objects.filter(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
        is_read=False,
    ).update(is_read=True, read_at=timezone.now())


def _notify_customer_decision(booking: Booking, *, kind: str, title: str, message: str) -> Notification | None:
    """Create a customer decision notification without duplicating identical unread entries."""
    if not booking.customer.user_id:
        return None
    existing = Notification.objects.filter(
        recipient_user=booking.customer.user,
        recipient_type=Notification.RecipientType.CUSTOMER,
        kind=kind,
        booking=booking,
    ).first()
    if existing is not None:
        return existing
    return Notification.objects.create(
        recipient_user=booking.customer.user,
        recipient_type=Notification.RecipientType.CUSTOMER,
        kind=kind,
        booking=booking,
        title=title,
        message=message,
    )


@transaction.atomic
def submit_customer_booking(*, user, hall: Hall, event_type: str, start_date, end_date, slot: str,
                            guests: int, customer_name: str, customer_mobile: str, customer_email: str,
                            additional_requirements: str = "", language: str | None = None,
                            start_time: dt.time | None = None, end_time: dt.time | None = None) -> Booking:
    """Create a pending booking request from the customer portal. Never auto-confirms."""
    if not user or not user.is_authenticated or not user.is_active:
        raise ValidationError(_("Authentication is required to submit a booking request."))
    if not hall or not hall.is_active:
        raise ValidationError(_("Selected hall is currently unavailable for booking."))

    _lock_halls(hall.pk)

    end_date = end_date or start_date
    availability = check_hall_availability(
        hall=hall,
        event_date=start_date,
        end_date=end_date,
        slot=slot,
        start_time=start_time,
        end_time=end_time,
    )
    if not availability["available"]:
        raise ValidationError(availability["message"])
    resolved_slot = availability["slot"]

    days = max(1, (end_date - start_date).days + 1)
    lang = language or getattr(user, "language", "gu") or "gu"
    req_notes = (additional_requirements or "").strip()
    time_window = format_time_window(start_time, end_time)
    if time_window:
        prefix = f"Time: {time_window}"
        req_notes = f"{prefix}\n{req_notes}".strip() if req_notes else prefix

    customer = Customer.objects.filter(user=user).first()
    if customer is None:
        existing = Customer.objects.filter(mobile=customer_mobile).first()
        if existing is not None:
            if existing.user_id and existing.user_id != user.pk:
                raise ValidationError({"customer_mobile": _("This mobile number is already linked to another customer account.")})
            existing.user = user
            existing.name = customer_name
            existing.email = customer_email
            existing.language = lang
            existing.save(update_fields=["user", "name", "email", "language", "updated_at"])
            customer = existing
        else:
            customer = Customer.objects.create(
                user=user, name=customer_name, mobile=customer_mobile, email=customer_email, language=lang
            )
    else:
        updates = []
        if customer.name != customer_name:
            customer.name = customer_name
            updates.append("name")
        if customer.mobile != customer_mobile:
            clash = Customer.objects.filter(mobile=customer_mobile).exclude(pk=customer.pk).exists()
            if clash:
                raise ValidationError({"customer_mobile": _("This mobile number is already used by another customer.")})
            customer.mobile = customer_mobile
            updates.append("mobile")
        if customer_email and customer.email != customer_email:
            customer.email = customer_email
            updates.append("email")
        if updates:
            updates.append("updated_at")
            customer.save(update_fields=updates)

    booking = Booking(
        customer=customer,
        hall=hall,
        source=Booking.Source.CUSTOMER,
        submitted_email=customer_email,
        event_type=event_type,
        start_date=start_date,
        end_date=end_date,
        slot=resolved_slot,
        guests=guests or 0,
        total_rent=hall.rate * days,
        discount=Decimal("0"),
        status=Booking.Status.PENDING,
        additional_requirements=req_notes,
    )
    try:
        _save_booking_checked(booking)
    except ValidationError:
        # Ensure race-condition conflict messages never leak another customer's name to customer portal users.
        raise ValidationError(
            _("%(hall)s is no longer available for the selected date and time. Please choose another date, time slot, or hall.")
            % {"hall": hall.name}
        )
    log(booking, user, BookingLog.Action.REQUESTED, f"{hall.name} · {start_date} ({resolved_slot})")
    ensure_booking_request_notification(booking)
    return booking


@transaction.atomic
def approve_booking(booking: Booking, *, admin_user, total_rent=None, discount=None, notes=None) -> Booking:
    """Admin/Manager-only approval of a pending/tentative booking after rechecking availability under lock."""
    if not admin_user or not admin_user.is_authenticated or not admin_user.is_active or not admin_user.is_manager_or_above:
        raise ValidationError(_("Admin or Manager authorization is required to approve bookings."))
    _lock_halls(booking.hall_id)
    locked = Booking.objects.select_for_update().select_related("customer", "hall").get(pk=booking.pk)
    if locked.status not in (Booking.Status.PENDING, Booking.Status.TENTATIVE):
        raise ValidationError(_("Only pending or tentative bookings can be approved."))

    if total_rent is not None:
        locked.total_rent = Decimal(total_rent)
    if discount is not None:
        locked.discount = Decimal(discount)
    if notes is not None:
        locked.notes = notes

    locked.status = Booking.Status.CONFIRMED
    locked.reviewed_by = admin_user
    locked.reviewed_at = timezone.now()
    locked.rejection_reason = ""
    _save_booking_checked(locked)

    log(locked, admin_user, BookingLog.Action.APPROVED, f"Confirmed by {admin_user.username}")
    audit(admin_user, "Booking approved", locked.booking_code or locked.pk, f"{locked.hall.name} · {locked.start_date}")
    _resolve_admin_request_notifications(locked)
    _notify_customer_decision(
        locked,
        kind=Notification.Kind.BOOKING_APPROVED,
        title=_("Booking %(code)s confirmed") % {"code": locked.booking_code},
        message=_("Your booking for %(hall)s on %(date)s has been approved.") % {
            "hall": locked.hall.name,
            "date": locked.start_date.strftime("%d/%m/%Y"),
        },
    )
    return locked


@transaction.atomic
def reject_booking(booking: Booking, *, admin_user, reason: str = "") -> Booking:
    """Admin/Manager-only rejection of a pending/tentative booking, freeing the slot."""
    if not admin_user or not admin_user.is_authenticated or not admin_user.is_active or not admin_user.is_manager_or_above:
        raise ValidationError(_("Admin or Manager authorization is required to reject bookings."))
    _lock_halls(booking.hall_id)
    locked = Booking.objects.select_for_update().select_related("customer", "hall").get(pk=booking.pk)
    if locked.status not in (Booking.Status.PENDING, Booking.Status.TENTATIVE):
        raise ValidationError(_("Only pending or tentative bookings can be rejected."))

    locked.status = Booking.Status.REJECTED
    locked.reviewed_by = admin_user
    locked.reviewed_at = timezone.now()
    locked.rejection_reason = (reason or "")[:500]
    locked.save(update_fields=["status", "reviewed_by", "reviewed_at", "rejection_reason", "updated_at"])

    log(locked, admin_user, BookingLog.Action.REJECTED, locked.rejection_reason)
    audit(admin_user, "Booking rejected", locked.booking_code or locked.pk, locked.rejection_reason)
    _resolve_admin_request_notifications(locked)
    _notify_customer_decision(
        locked,
        kind=Notification.Kind.BOOKING_REJECTED,
        title=_("Booking %(code)s rejected") % {"code": locked.booking_code},
        message=locked.rejection_reason or _("Your booking request was declined by administration."),
    )
    return locked


@transaction.atomic
def create_blocked_date(*, hall: Hall, start_date, end_date=None, slot: str = Booking.Slot.FULL,
                        reason: str = "", user=None) -> BlockedDate:
    """Lock the Hall row and create a BlockedDate only if no active booking conflicts."""
    if user is not None and (not user.is_authenticated or not user.is_hall_staff):
        raise ValidationError(_("Staff authorization is required to block hall dates."))
    _lock_halls(hall.pk)
    blocked = BlockedDate(
        hall=hall,
        start_date=start_date,
        end_date=end_date or start_date,
        slot=slot,
        reason=(reason or "")[:200],
        created_by=user if getattr(user, "pk", None) else None,
    )
    blocked.save()
    if getattr(user, "pk", None):
        audit(
            user,
            "Hall date blocked",
            hall.name,
            f"{blocked.start_date} – {blocked.end_date} ({blocked.slot}) {blocked.reason}".strip(),
        )
    return blocked


@transaction.atomic
def unblock_date(blocked: BlockedDate, *, user) -> None:
    """Remove an admin-blocked date after verifying staff authorization."""
    if not user or not user.is_authenticated or not user.is_hall_staff:
        raise ValidationError(_("Staff authorization is required to unblock hall dates."))
    _lock_halls(blocked.hall_id)
    hall_name = blocked.hall.name
    details = f"{blocked.start_date} – {blocked.end_date} ({blocked.slot})"
    blocked.delete()
    audit(user, "Hall date unblocked", hall_name, details)


def cancel_booking(booking, user):
    booking.status = Booking.Status.CANCELLED
    booking.save(update_fields=["status", "updated_at"])
    _resolve_admin_request_notifications(booking)
    log(booking, user, BookingLog.Action.CANCELLED)


def delete_booking(booking, user):
    log(booking, user, BookingLog.Action.DELETED)
    _resolve_admin_request_notifications(booking)
    booking.delete()  # soft delete


def add_payment(booking, user, **data) -> Payment:
    p = Payment.objects.create(booking=booking, created_by=user, **data)
    action = BookingLog.Action.REFUND if p.kind == "refund" else BookingLog.Action.PAYMENT
    log(booking, user, action, f"{p.receipt_no} {'-' if p.kind == 'refund' else ''}₹{p.amount:f}")
    return p


def remove_payment(payment, user):
    log(payment.booking, user, BookingLog.Action.PAYMENT_DELETED,
        f"{payment.receipt_no} {'-' if payment.kind == 'refund' else ''}₹{payment.amount:f}")
    payment.delete()


def pending_total() -> Decimal:
    """Sum of unpaid balances of all confirmed/tentative/completed bookings - calculated inside the database."""
    net_sq = (Payment.objects.filter(booking=OuterRef("pk")).values("booking")
              .annotate(t=Sum(Case(When(kind="payment", then=F("amount")), When(kind="refund", then=-F("amount")),
                                   default=ZERO, output_field=DecimalField())))
              .values("t"))
    qs = (Booking.objects.exclude(status__in=(Booking.Status.CANCELLED, Booking.Status.REJECTED, Booking.Status.PENDING))
          .annotate(net=Coalesce(Subquery(net_sq, output_field=DecimalField()), ZERO, output_field=DecimalField()))
          .annotate(bal=F("total_rent") - F("discount") - F("net")).filter(bal__gt=0))
    return qs.aggregate(t=Sum("bal"))["t"] or Decimal("0")
