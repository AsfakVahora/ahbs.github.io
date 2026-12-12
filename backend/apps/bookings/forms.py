from decimal import ROUND_HALF_UP, Decimal
from django import forms
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import mobile_validator
from apps.halls.models import Hall
from apps.payments.models import Payment
from .models import Booking

INPUT = "w-full border border-slate-300 rounded-lg px-3 py-3 focus:ring-2 focus:ring-teal-500 focus:outline-none bg-white"


def style(form):
    for f in form.fields.values():
        w = f.widget
        if isinstance(w, forms.CheckboxInput):
            continue
        w.attrs["class"] = INPUT
        if isinstance(w, forms.Textarea):
            w.attrs["rows"] = 3


class BookingForm(forms.ModelForm):
    customer_name = forms.CharField(label=_("Customer name"), max_length=120)
    customer_mobile = forms.CharField(label=_("Mobile"), max_length=10, validators=[mobile_validator],
                                      widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": 10}))
    customer_language = forms.ChoiceField(label=_("Customer's language (receipt / WhatsApp)"), initial="gu", required=False,
                                          choices=[("gu", "ગુજરાતી"), ("hi", "हिन्दी"), ("en", "English")])
    advance = forms.DecimalField(label=_("Advance payment"), required=False, min_value=0, max_digits=10, decimal_places=2)
    advance_mode = forms.ChoiceField(label=_("Payment mode"), required=False, choices=Payment.Mode.choices)

    class Meta:
        model = Booking
        fields = ["hall", "event_type", "start_date", "end_date", "slot", "guests", "total_rent", "discount", "discount_percent",
                  "status", "notes", "groom_name", "bride_name"]
        widgets = {"start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        labels = {"hall": _("Hall"), "event_type": _("Event type"), "slot": _("Time slot"), "guests": _("Guests"),
                  "status": _("Status"), "notes": _("Notes"), "groom_name": _("Groom"), "bride_name": _("Bride"),
                  "end_date": _("End date"), "discount": _("Discount (₹)"), "discount_percent": _("Discount (%)")}

    field_order = ["customer_name", "customer_mobile", "customer_language", "groom_name", "bride_name", "event_type", "hall",
                   "start_date", "end_date", "slot", "guests", "total_rent", "discount", "discount_percent", "advance",
                   "advance_mode", "status", "notes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hall"].queryset = Hall.objects.filter(is_active=True)
        self.fields["end_date"].required = False
        self.fields["discount"].required = False
        self.fields["discount"].help_text = _("Use either ₹ or % - not both.")
        if self.instance.pk and self.instance.discount_percent:
            self.initial["discount"] = None       # the amount is calculated from the % (shown on the booking page)
        self.fields["guests"].required = False
        if self.instance.pk:
            self.initial["customer_name"] = self.instance.customer.name
            self.initial["customer_mobile"] = self.instance.customer.mobile
            self.initial["customer_language"] = self.instance.customer.language
            del self.fields["advance"], self.fields["advance_mode"]  # payments are managed on the booking page
        style(self)

    def clean(self):
        data = super().clean()
        if data.get("start_date") and not data.get("end_date"):
            data["end_date"] = data["start_date"]
        pct = data.get("discount_percent")
        if pct is not None and pct == 0:
            data["discount_percent"] = pct = None
        if data.get("discount") is None:
            data["discount"] = 0
        if pct and data["discount"] > 0:
            self.add_error("discount_percent", _("Use either Discount (₹) or Discount (%), not both."))
        elif pct and data.get("total_rent") is not None:
            data["discount"] = (data["total_rent"] * pct / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if data.get("guests") is None:
            data["guests"] = 0
        adv, total = data.get("advance"), data.get("total_rent")
        if adv and total is not None and adv > total - data["discount"]:
            self.add_error("advance", _("Advance cannot be more than the rent to pay."))
        return data


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["kind", "amount", "date", "mode", "reference_no", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)
