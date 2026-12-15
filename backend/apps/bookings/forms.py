import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from apps.accounts.models import mobile_validator
from apps.halls.models import Hall
from apps.payments.models import Payment
from . import services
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


class HallAvailabilitySearchForm(forms.Form):
    hall = forms.ModelChoiceField(
        queryset=Hall.objects.filter(is_active=True).order_by("name"),
        label=_("Hall"),
        empty_label=_("Select a hall"),
    )
    date = forms.DateField(
        label=_("Event date"),
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    start_time = forms.TimeField(
        label=_("Start time"),
        initial=dt.time(9, 0),
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    end_time = forms.TimeField(
        label=_("End time"),
        initial=dt.time(21, 0),
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today_iso = timezone.localdate().isoformat()
        self.fields["date"].widget.attrs["min"] = today_iso
        style(self)

    def clean(self):
        data = super().clean()
        event_date = data.get("date")
        start_time = data.get("start_time")
        end_time = data.get("end_time")
        if event_date and event_date < timezone.localdate():
            self.add_error("date", _("Past dates cannot be booked. Please select today or a future date."))
        if start_time is not None and end_time is not None:
            try:
                data["slot"] = services.resolve_slot_for_times(start_time, end_time)
            except ValidationError as exc:
                for field, errs in exc.message_dict.items():
                    for err in errs:
                        self.add_error(field if field in self.fields else None, err)
        return data


class CustomerBookingRequestForm(forms.Form):
    hall = forms.ModelChoiceField(
        queryset=Hall.objects.filter(is_active=True).order_by("name"),
        label=_("Hall"),
        empty_label=_("Select a hall"),
    )
    event_date = forms.DateField(
        label=_("Event date"),
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    start_time = forms.TimeField(
        label=_("Start time"),
        initial=dt.time(9, 0),
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    end_time = forms.TimeField(
        label=_("End time"),
        initial=dt.time(21, 0),
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    event_type = forms.ChoiceField(
        label=_("Event type"),
        choices=Booking.EventType.choices,
        initial=Booking.EventType.WEDDING,
    )
    guests = forms.IntegerField(label=_("Guests"), min_value=1, initial=100)
    customer_name = forms.CharField(label=_("Customer name"), max_length=120)
    customer_mobile = forms.CharField(
        label=_("Mobile"),
        max_length=10,
        validators=[mobile_validator],
        widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": 10}),
    )
    customer_email = forms.EmailField(label=_("Email"))
    additional_requirements = forms.CharField(
        label=_("Additional requirements"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["event_date"].widget.attrs["min"] = timezone.localdate().isoformat()
        style(self)

    def clean(self):
        data = super().clean()
        hall = data.get("hall")
        event_date = data.get("event_date")
        start_time = data.get("start_time")
        end_time = data.get("end_time")
        guests = data.get("guests")

        if event_date and event_date < timezone.localdate():
            self.add_error("event_date", _("Past dates cannot be booked. Please select today or a future date."))
        if hall and guests and hall.capacity and guests > hall.capacity:
            self.add_error(
                "guests",
                _("Guests (%(guests)s) cannot exceed %(hall)s capacity of %(cap)s.")
                % {"guests": guests, "hall": hall.name, "cap": hall.capacity},
            )
        if hall and event_date and start_time is not None and end_time is not None and not self.errors:
            try:
                avail = services.check_hall_availability(
                    hall=hall,
                    event_date=event_date,
                    start_time=start_time,
                    end_time=end_time,
                )
            except ValidationError as exc:
                for field, errs in exc.message_dict.items():
                    for err in errs:
                        target = "event_date" if field == "event_date" else field if field in self.fields else None
                        self.add_error(target, err)
            else:
                data["slot"] = avail["slot"]
                data["availability"] = avail
                if not avail["available"]:
                    self.add_error(None, avail["message"])
        return data
