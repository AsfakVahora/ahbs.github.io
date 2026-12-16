from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from apps.core.models import TimeStampedModel


class Payment(TimeStampedModel):
    class Kind(models.TextChoices):
        PAYMENT = "payment", _("Payment")
        REFUND = "refund", _("Refund")

    class Mode(models.TextChoices):
        CASH = "cash", _("Cash")
        UPI = "upi", _("UPI")
        BANK = "bank", _("Bank")
        CHEQUE = "cheque", _("Cheque")

    booking = models.ForeignKey("bookings.Booking", on_delete=models.PROTECT, related_name="payments")
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.PAYMENT)
    amount = models.DecimalField(_("Amount"), max_digits=10, decimal_places=2)
    date = models.DateField(_("Date"), default=timezone.localdate, db_index=True)
    mode = models.CharField(max_length=8, choices=Mode.choices, default=Mode.CASH)
    reference_no = models.CharField(max_length=60, blank=True)
    note = models.CharField(max_length=255, blank=True)
    receipt_no = models.CharField(max_length=20, unique=True, editable=False, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["booking", "date"])]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="payment_amount_positive")]

    def __str__(self):
        return f"{self.receipt_no} ₹{self.amount}"

    def clean(self):
        if self.amount is None or self.booking_id is None:
            return
        if self.amount <= 0:
            raise ValidationError({"amount": _("Amount must be more than zero.")})
        current = self.booking.paid_total
        if self.pk:  # editing: remove this row's own effect first
            old = Payment.objects.get(pk=self.pk)
            current -= old.amount if old.kind == self.Kind.PAYMENT else -old.amount
        if self.kind == self.Kind.PAYMENT:
            due = self.booking.payable - current
            if self.amount > due:
                raise ValidationError({"amount": _("Overpayment: only ₹%(due)s is pending.") % {"due": due}})
        elif self.amount > current:
            raise ValidationError({"amount": _("Refund cannot be more than the amount received (₹%(paid)s).") % {"paid": current}})

    @staticmethod
    def next_receipt_no(year: int, offset: int = 0) -> str:
        """HB-2026-0001 style, sequence restarts every year."""
        prefix = f"HB-{year}-"
        last = Payment.objects.filter(receipt_no__startswith=prefix).order_by("-receipt_no").first()
        seq = (int(last.receipt_no.rsplit("-", 1)[1]) + 1 if last else 1) + offset
        return f"{prefix}{seq:04d}"

    def save(self, *args, **kwargs):
        from apps.bookings.models import Booking

        with transaction.atomic():
            if self.booking_id:
                Booking.objects.select_for_update().filter(pk=self.booking_id).exists()
            self.full_clean(exclude=["receipt_no"])
            if self.receipt_no:
                super().save(*args, **kwargs)
                return
            for attempt in range(10):
                self.receipt_no = self.next_receipt_no(self.date.year, offset=attempt)
                try:
                    with transaction.atomic():
                        super().save(*args, **kwargs)
                    return
                except IntegrityError as exc:
                    if "receipt_no" in str(exc).lower() and attempt < 9:
                        self.receipt_no = ""
                        continue
                    raise
