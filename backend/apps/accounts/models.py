from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

mobile_validator = RegexValidator(r"^[6-9]\d{9}$", _("Enter a valid 10-digit Indian mobile number."))


class User(AbstractUser):
    class Role(models.TextChoices):
        OWNER = "owner", _("Owner")
        MANAGER = "manager", _("Manager")
        STAFF = "staff", _("Staff")
        CUSTOMER = "customer", _("Customer")

    mobile = models.CharField(_("Mobile"), max_length=10, unique=True, null=True, blank=True,
                              validators=[mobile_validator])
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STAFF)
    email_verified = models.BooleanField(_("Email verified"), default=False)
    language = models.CharField(max_length=5, choices=[("en", "English"), ("hi", "हिन्दी"), ("gu", "ગુજરાતી")],
                                default="gu")
    pin_hash = models.CharField(max_length=128, blank=True)

    def save(self, *args, **kwargs):
        if self.mobile == "":
            self.mobile = None  # keep unique constraint happy
        if self.is_superuser:
            self.role = self.Role.OWNER
        elif self.role == self.Role.CUSTOMER:
            self.is_staff = False
        super().save(*args, **kwargs)

    access_rules = models.JSONField(default=dict, blank=True)
    access_version = models.PositiveIntegerField(default=0)

    def can_access(self, key):
        from .access import can_access
        return can_access(self, key)

    # --- role helpers ---
    @property
    def is_owner(self): return self.role == self.Role.OWNER
    @property
    def is_manager_or_above(self): return self.role in (self.Role.OWNER, self.Role.MANAGER)
    @property
    def is_hall_staff(self): return self.role in (self.Role.OWNER, self.Role.MANAGER, self.Role.STAFF)
    @property
    def is_customer(self): return self.role == self.Role.CUSTOMER

    # --- optional 4-digit lock PIN ---
    def set_pin(self, pin: str):
        if not (pin.isdigit() and len(pin) == 4):
            raise ValueError("PIN must be 4 digits")
        self.pin_hash = make_password(pin)
        self.save(update_fields=["pin_hash"])

    def check_pin(self, pin: str) -> bool:
        return bool(self.pin_hash) and check_password(pin, self.pin_hash)
