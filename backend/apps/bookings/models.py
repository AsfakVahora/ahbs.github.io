from decimal import ROUND_HALF_UP, Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import IntegrityError, models, transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import mobile_validator
from apps.core.models import SoftDeleteModel, TimeStampedModel


class Customer(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="customer_profile"
    )
    name = models.CharField(_("Customer name"), max_length=120)
    mobile = models.CharField(_("Mobile"), max_length=10, unique=True, validators=[mobile_validator])
    email = models.EmailField(_("Email"), blank=True, default="")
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
        PENDING = "pending", _("Pending approval")
        TENTATIVE = "tentative", _("Tentative")
        CONFIRMED = "confirmed", _("Confirmed")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        REJECTED = "rejected", _("Rejected")

    INACTIVE_STATUSES = (Status.CANCELLED, Status.REJECTED)

    class Source(models.TextChoices):
        ADMIN = "admin", _("Admin")
        CUSTOMER = "customer", _("Customer portal")

    class EventType(models.TextChoices):
        WEDDING = "wedding", _("Wedding")
        ENGAGEMENT = "engagement", _("Engagement")
        RECEPTION = "reception", _("Reception")
        BIRTHDAY = "birthday", _("Birthday")
        OTHER = "other", _("Other")

    booking_code = models.CharField(_("Booking ID"), max_length=24, unique=True, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="bookings")
    hall = models.ForeignKey("halls.Hall", on_delete=models.PROTECT, related_name="bookings")
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.ADMIN, db_index=True)
    submitted_email = models.EmailField(_("Customer email"), blank=True, default="")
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
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CONFIRMED, db_index=True)
    notes = models.TextField(blank=True)
    additional_requirements = models.TextField(_("Additional requirements"), blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_bookings"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.CharField(_("Rejection reason"), max_length=500, blank=True, default="")

    class Meta:
        ordering = ["start_date"]
        indexes = [models.Index(fields=["hall", "start_date", "end_date"]), models.Index(fields=["status", "start_date"])]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=models.F("start_date")), name="booking_end_after_start"),
            models.CheckConstraint(condition=Q(total_rent__gte=0) & Q(discount__gte=0), name="booking_non_negative"),
        ]

    def __str__(self):
        return f"{self.booking_code} · {self.hall} {self.start_date} - {self.customer.name}" if self.booking_code else f"{self.hall} {self.start_date} - {self.customer.name}"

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

    @property
    def requested_time_range(self) -> str:
        """Extract exact customer-requested HH:MM – HH:MM window if present, else standard slot range."""
        for line in (self.additional_requirements or "").splitlines():
            clean = line.strip()
            if clean.startswith("Time:"):
                val = clean.split(":", 1)[1].strip()
                if val:
                    return val
        slot_ranges = {
            self.Slot.MORNING: "00:00 – 12:00",
            self.Slot.EVENING: "12:00 – 24:00",
            self.Slot.FULL: "00:00 – 24:00",
        }
        return slot_ranges.get(self.slot, "")

    @property
    def time_display(self) -> str:
        window = self.requested_time_range
        label = self.get_slot_display()
        return f"{window} ({label})" if window else str(label)

    # ---- validation ----
    @staticmethod
    def slots_clash(a: str, b: str) -> bool:
        return a == "full" or b == "full" or a == b

    def find_conflicts(self):
        """Active bookings of the same hall that overlap in dates AND clash in slot."""
        qs = Booking.objects.filter(
            hall_id=self.hall_id, start_date__lte=self.end_date, end_date__gte=self.start_date
        ).exclude(status__in=self.INACTIVE_STATUSES)
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        return [b for b in qs if self.slots_clash(self.slot, b.slot)]

    def find_blocked_conflicts(self):
        """Admin-blocked dates of the same hall that overlap in dates AND clash in slot."""
        qs = BlockedDate.objects.filter(
            hall_id=self.hall_id, start_date__lte=self.end_date, end_date__gte=self.start_date
        )
        return [blk for blk in qs if self.slots_clash(self.slot, blk.slot)]

    @staticmethod
    def next_booking_code(year: int, offset: int = 0) -> str:
        prefix = f"AHBS-{year}-"
        last = Booking.all_objects.filter(booking_code__startswith=prefix).order_by("-booking_code").first()
        if last and last.booking_code:
            try:
                seq = int(last.booking_code.rsplit("-", 1)[1]) + 1
            except (ValueError, IndexError):
                seq = 1
        else:
            seq = 1
        return f"{prefix}{seq + offset:04d}"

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
        if not errors and self.hall_id and self.start_date and self.status not in self.INACTIVE_STATUSES:
            blocked = self.find_blocked_conflicts()
            if blocked:
                blk = blocked[0]
                errors["__all__"] = _("%(hall)s is blocked by administration on %(date)s. Please choose another date, slot or hall.") % {
                    "hall": self.hall.name, "date": blk.start_date.strftime("%d/%m/%Y")}
        if not errors and self.hall_id and self.start_date and self.status not in self.INACTIVE_STATUSES:
            clash = self.find_conflicts()
            if clash:
                c = clash[0]
                errors["__all__"] = _("%(hall)s is already booked on %(date)s (%(who)s). Please choose another date, slot or hall.") % {
                    "hall": self.hall.name, "date": c.start_date.strftime("%d/%m/%Y"), "who": c.customer.name}
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not kwargs.get("update_fields"):
            self.full_clean(exclude=["booking_code"])
        if self.booking_code:
            super().save(*args, **kwargs)
            return
        year = (self.start_date or timezone.localdate()).year
        for attempt in range(10):
            self.booking_code = self.next_booking_code(year, offset=attempt)
            try:
                with transaction.atomic():
                    super().save(*args, **kwargs)
                return
            except IntegrityError as exc:
                # Only retry on unique booking_code collisions; re-raise exclusion/check errors immediately.
                msg = str(exc).lower()
                if "booking_code" in msg and attempt < 9:
                    self.booking_code = ""
                    continue
                raise


class BlockedDate(TimeStampedModel):
    """Admin-blocked date range and slot per hall (maintenance, private hold, holidays)."""
    hall = models.ForeignKey("halls.Hall", on_delete=models.CASCADE, related_name="blocked_dates")
    start_date = models.DateField(_("Start date"), db_index=True)
    end_date = models.DateField(_("End date"), db_index=True)
    slot = models.CharField(_("Time slot"), max_length=8, choices=Booking.Slot.choices, default=Booking.Slot.FULL)
    reason = models.CharField(_("Reason"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["start_date", "id"]
        indexes = [models.Index(fields=["hall", "start_date", "end_date"], name="bookings_bl_hall_id_0f6a6c_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=models.F("start_date")), name="blocked_date_end_after_start"),
        ]

    def __str__(self):
        return f"Blocked: {self.hall.name} ({self.start_date} – {self.end_date}, {self.slot})"

    def clean(self):
        if self.start_date and not self.end_date:
            self.end_date = self.start_date
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": _("End date cannot be before start date.")})
        if self.hall_id and self.start_date:
            qs = Booking.objects.filter(
                hall_id=self.hall_id, start_date__lte=self.end_date, end_date__gte=self.start_date
            ).exclude(status__in=Booking.INACTIVE_STATUSES)
            conflicts = [b for b in qs if Booking.slots_clash(self.slot, b.slot)]
            if conflicts:
                c = conflicts[0]
                raise ValidationError(
                    _("Cannot block %(hall)s on %(date)s because an active booking (%(code)s) exists.") % {
                        "hall": self.hall.name, "date": c.start_date.strftime("%d/%m/%Y"), "code": c.booking_code or c.pk
                    }
                )

    def save(self, *args, **kwargs):
        from apps.halls.models import Hall

        with transaction.atomic():
            if self.hall_id:
                list(Hall.objects.select_for_update().filter(pk=self.hall_id).order_by("pk"))
            if not kwargs.get("update_fields"):
                self.full_clean()
            super().save(*args, **kwargs)


class BookingLog(models.Model):
    """Audit trail / edit history of a booking."""
    class Action(models.TextChoices):
        REQUESTED = "requested", _("Booking requested")
        APPROVED = "approved", _("Booking approved")
        REJECTED = "rejected", _("Booking rejected")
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
