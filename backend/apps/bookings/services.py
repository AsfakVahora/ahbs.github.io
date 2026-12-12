"""Business logic shared by website views and the REST API."""
from decimal import Decimal
from django.db import transaction
from django.db.models import Case, DecimalField, F, OuterRef, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils.translation import gettext as _
from apps.payments.models import Payment
from .models import Booking, BookingLog, Customer

ZERO = Value(Decimal("0"), output_field=DecimalField())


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
                 advance=None, advance_mode="cash", changed=None, language=None) -> Booking:
    """Create/update a booking (+customer, + optional advance payment). Raises django ValidationError."""
    customer, created = Customer.objects.get_or_create(mobile=customer_mobile, defaults={"name": customer_name, "language": language or "gu"})
    if not created and (customer.name != customer_name or (language and customer.language != language)):
        customer.name = customer_name
        customer.language = language or customer.language
        customer.save(update_fields=["name", "language", "updated_at"])
    is_new = booking.pk is None
    booking.customer = customer
    booking.save()  # runs full_clean(): dates, discount, double-booking
    if is_new:
        if advance and Decimal(advance) > 0:
            Payment.objects.create(booking=booking, amount=Decimal(advance), mode=advance_mode,
                                   note=_("Advance"), created_by=user)
        log(booking, user, BookingLog.Action.CREATED)
    else:
        log(booking, user, BookingLog.Action.UPDATED, ", ".join(changed or []))
    return booking


def cancel_booking(booking, user):
    booking.status = Booking.Status.CANCELLED
    booking.save(update_fields=["status", "updated_at"])
    log(booking, user, BookingLog.Action.CANCELLED)


def delete_booking(booking, user):
    log(booking, user, BookingLog.Action.DELETED)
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
    """Sum of unpaid balances of all non-cancelled bookings - calculated inside the database (fast for thousands of rows)."""
    net_sq = (Payment.objects.filter(booking=OuterRef("pk")).values("booking")
              .annotate(t=Sum(Case(When(kind="payment", then=F("amount")), When(kind="refund", then=-F("amount")),
                                   default=ZERO, output_field=DecimalField())))
              .values("t"))
    qs = (Booking.objects.exclude(status=Booking.Status.CANCELLED)
          .annotate(net=Coalesce(Subquery(net_sq, output_field=DecimalField()), ZERO, output_field=DecimalField()))
          .annotate(bal=F("total_rent") - F("discount") - F("net")).filter(bal__gt=0))
    return qs.aggregate(t=Sum("bal"))["t"] or Decimal("0")
