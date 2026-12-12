from decimal import ROUND_HALF_UP, Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import mobile_validator
from apps.core.models import SoftDeleteModel, TimeStampedModel


class Customer(TimeStampedModel):
    name = models.CharField(_("Customer name"), max_length=120)
    mobile = models.CharField(_("Mobile"), max_length=10, unique=True, validators=[mobile_validator])
    address = models.CharField(max_length=255, blank=True)
    language = models.CharField(max_length=5, default="gu")  # language used for WhatsApp / receipts

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["name"])]

    def __str__(self):
        return f"{self.name} ({self.mobile})"


class Booking(SoftDeleteModel, TimeStampedModel):
    class Slot(models.TextChoices):
        MORNING = "morning", _("Morning")
        EVENING = "evening", _("Evening")
        FULL = "full", _("Full day")

    class Status(models.TextChoices):
        TENTATIVE = "tentative", _("Tentative")
        CONFIRMED = "confirmed", _("Confirmed")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")

    class EventType(models.TextChoices):
        WEDDING = "wedding", _("Wedding")
        ENGAGEMENT = "engagement", _("Engagement")
        RECEPTION = "reception", _("Reception")
        BIRTHDAY = "birthday", _("Birthday")
        OTHER = "other", _("Other")

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="bookings")
    hall = models.ForeignKey("halls.Hall", on_delete=models.PROTECT, related_name="bookings")
    groom_name = models.CharField(_("Groom"), max_length=100, blank=True)
    bride_name = models.CharField(_("Bride"), max_length=100, blank=True)
    event_type = models.CharField(max_length=12, choices=EventType.choices, default=EventType.WEDDING)
    start_date = models.DateField(_("Start date"), db_index=True)
    end_date = models.DateField(_("End date"), db_index=True)
    slot = models.CharField(max_length=8, choices=Slot.choices, default=Slot.FULL)
    guests = models.PositiveIntegerField(default=0)
    total_rent = models.DecimalField(_("Total rent"), max_digits=10, decimal_places=2)
    discount = models.DecimalField(_("Discount"), max_digits=10, decimal_places=2, default=0)
    discount_percent = models.DecimalField(_("Discount (%)"), max_digits=5, decimal_places=2, null=True, blank=True,
                                           validators=[MinValueValidator(0), MaxValueValidator(100)])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["start_date"]
        indexes = [models.Index(fields=["hall", "start_date", "end_date"]), models.Index(fields=["status", "start_date"])]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=models.F("start_date")), name="booking_end_after_start"),
            models.CheckConstraint(condition=Q(total_rent__gte=0) & Q(discount__gte=0), name="booking_non_negative"),
        ]

    def __str__(self):
        return f"{self.hall} {self.start_date} - {self.customer.name}"

    # ---- money ----
    @property
    def payable(self) -> Decimal:
        return (self.total_rent or 0) - (self.discount or 0)

    @property
    def paid_total(self) -> Decimal:
        """Net received = payments - refunds."""
        agg = self.payments.aggregate(
            p=Sum("amount", filter=Q(kind="payment")), r=Sum("amount", filter=Q(kind="refund")))
        return (agg["p"] or Decimal("0")) - (agg["r"] or Decimal("0"))

    @property
    def balance(self) -> Decimal:
        return self.payable - self.paid_total

    @property
    def payment_status(self) -> str:
        paid = self.paid_total
        if paid <= 0:
            return "pending"
        return "paid" if self.balance <= 0 else "partial"

    # ---- validation ----
    @staticmethod
    def slots_clash(a: str, b: str) -> bool:
        return a == "full" or b == "full" or a == b

    def find_conflicts(self):
        """Active bookings of the same hall that overlap in dates AND clash in slot."""
        qs = Booking.objects.filter(
            hall_id=self.hall_id, start_date__lte=self.end_date, end_date__gte=self.start_date
        ).exclude(status=self.Status.CANCELLED)
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        return [b for b in qs if self.slots_clash(self.slot, b.slot)]

    def clean(self):
        errors = {}
        if self.discount_percent and self.total_rent is not None:   # % discount always follows the current rent
            self.discount = (self.total_rent * self.discount_percent / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if self.start_date and not self.end_date:
            self.end_date = self.start_date
        if self.start_date and self.end_date and self.end_date < self.start_date:
            errors["end_date"] = _("End date cannot be before start date.")
        if self.discount is not None and self.total_rent is not None and self.discount > self.total_rent:
            errors["discount"] = _("Discount cannot be more than the total rent.")
        if not errors and self.hall_id and self.start_date and self.status != self.Status.CANCELLED:
            clash = self.find_conflicts()
            if clash:
                c = clash[0]
                errors["__all__"] = _("%(hall)s is already booked on %(date)s (%(who)s). Please choose another date, slot or hall.") % {
                    "hall": self.hall.name, "date": c.start_date.strftime("%d/%m/%Y"), "who": c.customer.name}
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not kwargs.get("update_fields"):
            self.full_clean()
        super().save(*args, **kwargs)


class BookingLog(models.Model):
    """Audit trail / edit history of a booking."""
    class Action(models.TextChoices):
        CREATED = "created", _("Booking created")
        UPDATED = "updated", _("Booking edited")
        CANCELLED = "cancelled", _("Booking cancelled")
        DELETED = "deleted", _("Booking deleted")
        PAYMENT = "payment", _("Payment added")
        REFUND = "refund", _("Refund given")
        PAYMENT_DELETED = "payment_deleted", _("Payment removed")

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="logs")
    user = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=20, choices=Action.choices)
    details = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
