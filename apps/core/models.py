from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        return super().update(is_deleted=True, deleted_at=timezone.now())


class SoftDeleteManager(models.Manager):
    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).filter(is_deleted=False)


class SoftDeleteModel(models.Model):
    """Rows are flagged instead of removed. `objects` hides deleted rows, `all_objects` shows all."""
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])


class BusinessProfile(models.Model):
    """Singleton settings row for the hall business (shown on receipts)."""
    name = models.CharField(_("Business name"), max_length=150, default="My Hall")
    logo = models.ImageField(_("Logo"), upload_to="logo/", blank=True)
    address = models.TextField(_("Address"), blank=True)
    phone = models.CharField(_("Phone"), max_length=15, blank=True)
    gst_no = models.CharField(_("GST number"), max_length=20, blank=True)
    upi_id = models.CharField(_("UPI ID (for pay-balance QR on receipts)"), max_length=60, blank=True,
                              validators=[RegexValidator(r"^[\w.\-]{2,}@[A-Za-z]{2,}$", "Enter a UPI ID like name@bank")])
    receipt_footer = models.TextField(_("Receipt footer / terms"), blank=True)
    default_language = models.CharField(max_length=5, default="gu")
    pin_timeout_minutes = models.PositiveSmallIntegerField(default=5, help_text="0 = never lock")
    fy_start_month = models.PositiveSmallIntegerField(default=4, help_text="Financial year starts in this month (4 = April)")

    class Meta:
        verbose_name = _("Business profile")

    def __str__(self):
        return self.name

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class WhatsAppTemplate(models.Model):
    """Owner-edited message text. If no row exists, the built-in default in apps/bookings/whatsapp.py is used."""
    key = models.CharField(max_length=30)
    language = models.CharField(max_length=5)
    body = models.TextField(help_text="Placeholders: {name} {hall} {date} {slot} {total} {paid} {balance} {amount} {receipt} {business}")

    class Meta:
        unique_together = [("key", "language")]

    def __str__(self):
        return f"{self.key}/{self.language}"
