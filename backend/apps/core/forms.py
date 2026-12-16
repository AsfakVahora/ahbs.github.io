from django import forms
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import User
from apps.bookings.forms import style
from apps.halls.models import Hall
from .models import BusinessProfile

LANG_CHOICES = [("gu", "ગુજરાતી"), ("hi", "हिन्दी"), ("en", "English")]


class ProfileForm(forms.ModelForm):
    default_language = forms.ChoiceField(label=_("Default language"), choices=LANG_CHOICES)

    class Meta:
        model = BusinessProfile
        fields = ["name", "logo", "address", "phone", "gst_no", "upi_id", "receipt_footer", "default_language", "pin_timeout_minutes", "fy_start_month"]
        labels = {"pin_timeout_minutes": _("PIN lock after (minutes, 0 = never)"), "fy_start_month": _("Financial year starts in month (4 = April)")}
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "receipt_footer": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        style(self)
        self.fields["logo"].widget.attrs["class"] = "w-full"
        self.fields["pin_timeout_minutes"].widget.attrs.update(min=0, max=240)
        self.fields["fy_start_month"].widget.attrs.update(min=1, max=12)

    def clean_fy_start_month(self):
        v = self.cleaned_data["fy_start_month"]
        if not 1 <= v <= 12:
            raise forms.ValidationError(_("Enter a month number from 1 to 12."))
        return v


class HallForm(forms.ModelForm):
    class Meta:
        model = Hall
        fields = ["name", "capacity", "rate", "colour", "photo", "is_active"]
        widgets = {"colour": forms.TextInput(attrs={"type": "color"})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        style(self)
        self.fields["colour"].widget.attrs["class"] = "h-12 w-24 border rounded-lg"
        self.fields["photo"].widget.attrs["class"] = "w-full"


class UserForm(forms.ModelForm):
    password = forms.CharField(label=_("Password"), required=False, widget=forms.PasswordInput(render_value=False),
                               help_text=_("Leave empty to keep the current password."))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "mobile", "role", "language", "is_active"]   # password is handled in save()
        labels = {"email": _("Email (for password reset)"), "first_name": _("First name"), "last_name": _("Last name"), "role": _("Role"), "language": _("Language"), "is_active": _("Active")}

    def __init__(self, *a, editing_self=False, **kw):
        super().__init__(*a, **kw)
        self.editing_self = editing_self
        style(self)
        if not self.instance.pk:
            self.fields["password"].required = True
            self.fields["password"].help_text = ""

    def clean_password(self):
        pw = self.cleaned_data.get("password")
        if pw:
            validate_password(pw, self.instance)
        return pw

    def clean(self):
        data = super().clean()
        if self.editing_self and (data.get("role") != User.Role.OWNER or not data.get("is_active", True)):
            raise forms.ValidationError(_("You cannot remove your own Owner access."))
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user
