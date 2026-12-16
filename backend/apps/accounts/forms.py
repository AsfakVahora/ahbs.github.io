from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from .models import User, mobile_validator
from apps.bookings.models import Customer


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label=_("Mobile number, email, or username"),
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}),
    )
    error_messages = {
        "invalid_login": _("Wrong mobile/email/username or password. Please try again."),
        "inactive": _("This account is inactive."),
    }

    def clean_username(self):
        return (self.cleaned_data.get("username") or "").strip()


class CustomerRegisterForm(forms.Form):
    full_name = forms.CharField(label=_("Full name"), max_length=120)
    mobile = forms.CharField(
        label=_("Mobile number"),
        max_length=10,
        validators=[mobile_validator],
        widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": 10, "autocomplete": "tel"}),
    )
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    password = forms.CharField(
        label=_("Password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    confirm_password = forms.CharField(
        label=_("Confirm password"),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean_mobile(self):
        mobile = self.cleaned_data["mobile"].strip()
        if User.objects.filter(Q(mobile=mobile) | Q(username__iexact=mobile)).exists():
            raise forms.ValidationError(_("An account with this mobile number already exists."))
        return mobile

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("An account with this email already exists."))
        return email

    def clean(self):
        data = super().clean()
        p1 = data.get("password")
        p2 = data.get("confirm_password")
        if p1 and p2 and p1 != p2:
            self.add_error("confirm_password", _("Passwords do not match."))
        if p1:
            password_validation.validate_password(p1)
        return data


class CustomerProfileForm(forms.Form):
    """Edit the customer-facing identity and contact details."""

    full_name = forms.CharField(label=_("Full name"), max_length=120)
    mobile = forms.CharField(
        label=_("Mobile number"),
        max_length=10,
        validators=[mobile_validator],
        widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": 10, "autocomplete": "tel"}),
    )
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    address = forms.CharField(label=_("Address"), max_length=255, required=False)
    language = forms.ChoiceField(
        label=_("Receipt and notification language"),
        choices=(("en", "English"), ("hi", "हिन्दी"), ("gu", "ગુજરાતી")),
    )

    def __init__(self, *args, user, customer=None, **kwargs):
        self.user = user
        self.customer = customer
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial.update({
                "full_name": user.get_full_name() or user.username,
                "mobile": user.mobile or (customer.mobile if customer else ""),
                "email": user.email or (customer.email if customer else ""),
                "address": customer.address if customer else "",
                "language": (customer.language if customer else user.language) or "en",
            })

    def clean_mobile(self):
        mobile = self.cleaned_data["mobile"].strip()
        duplicate_customer = Customer.objects.filter(mobile=mobile).exclude(user=self.user).exists()
        duplicate_user = User.objects.filter(mobile=mobile).exclude(pk=self.user.pk).exists()
        if duplicate_customer or duplicate_user:
            raise forms.ValidationError(_("This mobile number is already linked to another account."))
        return mobile

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError(_("This email is already linked to another account."))
        return email

    def save(self):
        data = self.cleaned_data
        self.user.first_name = data["full_name"]
        self.user.email = data["email"]
        self.user.mobile = data["mobile"]
        self.user.language = data["language"]
        self.user.save(update_fields=["first_name", "email", "mobile", "language"])
        customer = self.customer or Customer(user=self.user)
        customer.name = data["full_name"]
        customer.mobile = data["mobile"]
        customer.email = data["email"]
        customer.address = data["address"]
        customer.language = data["language"]
        customer.save()
        self.customer = customer
        return customer
