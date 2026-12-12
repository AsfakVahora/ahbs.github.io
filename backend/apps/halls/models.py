from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _
from apps.core.models import TimeStampedModel


class Hall(TimeStampedModel):
    name = models.CharField(_("Hall name"), max_length=100, unique=True)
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
