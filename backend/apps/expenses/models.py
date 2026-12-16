from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _
from apps.core.models import TimeStampedModel
from apps.payments.models import Payment


class ExpenseCategory(models.Model):
    name = models.CharField(_("Category"), max_length=60, unique=True)
    name_hi = models.CharField(max_length=60, blank=True)
    name_gu = models.CharField(max_length=60, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "expense categories"

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        lang = translation.get_language() or "en"
        return (getattr(self, f"name_{lang[:2]}", "") if lang[:2] in ("hi", "gu") else "") or self.name


def validate_bill(f):
    if f.size > 5 * 1024 * 1024:
        raise ValidationError(_("Bill photo must be smaller than 5 MB."))
    if not isinstance(f, UploadedFile) and getattr(f, "_committed", True):
        return
    ext = Path(f.name).suffix.lower()
    pos = f.tell()
    head = f.read(32)
    f.seek(pos)
    signatures = {
        ".jpg": head.startswith(b"\xff\xd8\xff"),
        ".jpeg": head.startswith(b"\xff\xd8\xff"),
        ".png": head.startswith(b"\x89PNG\r\n\x1a\n"),
        ".webp": head.startswith(b"RIFF") and head[8:12] == b"WEBP",
        ".pdf": head.lstrip().startswith(b"%PDF-"),
    }
    if not signatures.get(ext):
        raise ValidationError(_("Upload a valid JPG, PNG, WebP, or PDF receipt."))
    if ext != ".pdf":
        from PIL import Image, UnidentifiedImageError

        try:
            img = Image.open(f)
            img.verify()
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ValidationError(_("Upload a valid JPG, PNG, WebP, or PDF receipt.")) from exc
        finally:
            f.seek(pos)


class Expense(TimeStampedModel):
    date = models.DateField(_("Date"), default=timezone.localdate, db_index=True)
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses", verbose_name=_("Category"))
    amount = models.DecimalField(_("Amount"), max_digits=10, decimal_places=2)
    mode = models.CharField(_("Payment mode"), max_length=8, choices=Payment.Mode.choices, default=Payment.Mode.CASH)
    note = models.CharField(_("Note"), max_length=255, blank=True)
    bill = models.FileField(
        _("Bill photo"),
        upload_to="bills/%Y/%m/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp", "pdf"]), validate_bill],
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name="expense_amount_positive")]

    def __str__(self):
        return f"{self.date} {self.category} ₹{self.amount}"
