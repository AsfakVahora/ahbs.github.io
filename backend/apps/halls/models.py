from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _
from apps.core.models import TimeStampedModel


class Hall(TimeStampedModel):
    class HallType(models.TextChoices):
        WEDDING = "wedding", _("Wedding Hall")
        BANQUET = "banquet", _("Banquet Hall")
        LAWN = "lawn", _("Garden / Lawn")
        MINI = "mini", _("Mini Hall")
        CONFERENCE = "conference", _("Conference Hall")
        OTHER = "other", _("Other")

    name = models.CharField(_("Hall name"), max_length=100, unique=True)
    hall_type = models.CharField(_("Hall type"), max_length=20, choices=HallType.choices, default=HallType.WEDDING)
    location = models.CharField(_("Location"), max_length=200, blank=True, default="")
    description = models.TextField(_("Description"), blank=True, default="")
    facilities = models.JSONField(_("Facilities"), default=list, blank=True)
    capacity = models.PositiveIntegerField(_("Capacity (guests)"), default=0)
    rate = models.DecimalField(_("Default rate (₹)"), max_digits=10, decimal_places=2, default=0)
    colour = models.CharField(_("Calendar colour"), max_length=7, default="#0d9488",
                              validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Use a hex colour like #0d9488")])
    photo = models.ImageField(_("Photo"), upload_to="halls/", blank=True)
    is_active = models.BooleanField(_("Active"), default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class HallImage(TimeStampedModel):
    """Gallery photos associated with a hall."""
    hall = models.ForeignKey(Hall, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(_("Photo"), upload_to="halls/gallery/%Y/%m/")
    caption = models.CharField(_("Caption"), max_length=160, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_primary", "sort_order", "id"]

    def __str__(self):
        return f"{self.hall.name} image #{self.pk or 'new'}"
