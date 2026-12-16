import datetime as dt
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.accounts.decorators import customer_required
from apps.core.models import Notification
from apps.halls.models import Hall
from . import services
from .forms import CustomerBookingRequestForm, HallAvailabilitySearchForm
from .models import Booking, Customer


def _parse_iso_date(raw: str | None) -> dt.date | None:
    val = (raw or "").strip()
    if not val:
        return None
    try:
        return dt.date.fromisoformat(val)
    except ValueError:
        return None


def _parse_hm_time(raw: str | None) -> dt.time | None:
    val = (raw or "").strip()
    if not val:
        return None
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return dt.datetime.strptime(val, fmt).time()
        except ValueError:
            pass
    return None


def _build_book_url(hall_id: int, event_date: dt.date, start_time: dt.time | None, end_time: dt.time | None) -> str:
    params = {"hall": hall_id, "date": event_date.isoformat()}
    if start_time is not None and end_time is not None:
        params["start_time"] = start_time.strftime("%H:%M")
        params["end_time"] = end_time.strftime("%H:%M")
    return f"{reverse('customer_booking_create')}?{urlencode(params)}"


def public_availability(request):
    """Customer/public hall availability search reusing backend availability logic."""
    active_halls = list(Hall.objects.filter(is_active=True).order_by("name"))
    has_query = any(k in request.GET for k in ("hall", "date", "start_time", "end_time"))
    form = HallAvailabilitySearchForm(request.GET if has_query else None)
    result = None
    result_payload = None
    book_url = ""

    if has_query and form.is_valid():
        cd = form.cleaned_data
        try:
            result = services.check_hall_availability(
                hall=cd["hall"],
                event_date=cd["date"],
                start_time=cd["start_time"],
                end_time=cd["end_time"],
            )
            if result["available"]:
                book_url = _build_book_url(cd["hall"].pk, cd["date"], cd["start_time"], cd["end_time"])
            hall_obj = result["hall"]
            result_payload = {
                "status": result["status"],
                "status_label": result["status_label"],
                "available": result["available"],
                "hall": {
                    "id": hall_obj.id,
                    "name": hall_obj.name,
                    "hall_type": hall_obj.hall_type,
                    "hall_type_label": str(hall_obj.get_hall_type_display()),
                    "location": hall_obj.location,
                    "capacity": hall_obj.capacity,
                    "rate": str(hall_obj.rate),
                    "facilities": hall_obj.facilities or [],
                },
                "event_date": result["event_date"].isoformat(),
                "end_date": result["end_date"].isoformat(),
                "start_time": cd["start_time"].strftime("%H:%M"),
                "end_time": cd["end_time"].strftime("%H:%M"),
                "slot": result["slot"],
                "slot_label": result["slot_label"],
                "message": result["message"],
                "restrictions": result["restrictions"],
                "available_slots": result["available_slots"],
                "book_url": book_url,
            }
        except ValidationError as exc:
            if hasattr(exc, "error_dict"):
                for field, errs in exc.message_dict.items():
                    target = "date" if field == "event_date" else field if field in form.fields else None
                    for err in errs:
                        form.add_error(target, err)
            else:
                for err in exc.messages:
                    form.add_error(None, err)

    halls_meta = {
        str(h.pk): {
            "id": h.pk,
            "name": h.name,
            "hall_type_label": str(h.get_hall_type_display()),
            "location": h.location,
            "capacity": h.capacity,
            "rate": str(h.rate),
            "facilities": h.facilities or [],
            "description": h.description,
            "colour": h.colour,
        }
        for h in active_halls
    }

    return render(
        request,
        "customer/availability.html",
        {
            "form": form,
            "halls": active_halls,
            "halls_meta": halls_meta,
            "result": result,
            "result_payload": result_payload,
            "book_url": book_url,
            "has_query": has_query,
            "today_iso": timezone.localdate().isoformat(),
        },
    )


@login_required
@customer_required
def customer_portal(request):
    """Authenticated customer dashboard showing only the customer's own booking requests."""
    bookings = list(
        Booking.objects.filter(customer__user=request.user)
        .select_related("hall", "customer")
        .order_by("-start_date", "-id")
    )
    notifications = list(
        Notification.objects.filter(
            recipient_user=request.user, recipient_type=Notification.RecipientType.CUSTOMER
        ).order_by("-created_at")[:10]
    )
    counts = {
        "total": len(bookings),
        "pending": sum(1 for b in bookings if b.status == Booking.Status.PENDING),
        "confirmed": sum(1 for b in bookings if b.status in (Booking.Status.CONFIRMED, Booking.Status.COMPLETED)),
        "cancelled": sum(1 for b in bookings if b.status in (Booking.Status.CANCELLED, Booking.Status.REJECTED)),
    }
    return render(
        request,
        "customer/portal.html",
        {
            "bookings": bookings,
            "notifications": notifications,
            "counts": counts,
            "halls_count": Hall.objects.filter(is_active=True).count(),
        },
    )


@login_required
@customer_required
def customer_booking_detail(request, pk):
    """Show only the authenticated customer's own booking request details."""
    booking = get_object_or_404(
        Booking.objects.select_related("hall", "customer"),
        pk=pk,
        customer__user=request.user,
    )
    return render(request, "customer/booking_detail.html", {"booking": booking})


@login_required
@customer_required
def customer_booking_create(request):
    """Submit a customer booking request with server-side availability recheck under hall lock."""
    profile = Customer.objects.filter(user=request.user).first()
    initial = {
        "customer_name": (profile.name if profile else request.user.get_full_name()) or request.user.username,
        "customer_mobile": (profile.mobile if profile else request.user.mobile) or "",
        "customer_email": (profile.email if profile else request.user.email) or request.user.email or "",
    }
    if request.method == "GET":
        if request.GET.get("hall", "").isdigit():
            initial["hall"] = request.GET["hall"]
        parsed_date = _parse_iso_date(request.GET.get("date"))
        if parsed_date:
            initial["event_date"] = parsed_date
        parsed_start = _parse_hm_time(request.GET.get("start_time"))
        if parsed_start:
            initial["start_time"] = parsed_start
        parsed_end = _parse_hm_time(request.GET.get("end_time"))
        if parsed_end:
            initial["end_time"] = parsed_end

    form = CustomerBookingRequestForm(request.POST or None, initial=initial)
    availability_preview = None

    if request.method == "GET" and initial.get("hall") and initial.get("event_date"):
        hall_obj = Hall.objects.filter(pk=initial["hall"], is_active=True).first()
        if hall_obj is not None:
            try:
                availability_preview = services.check_hall_availability(
                    hall=hall_obj,
                    event_date=initial["event_date"],
                    start_time=initial.get("start_time") or dt.time(9, 0),
                    end_time=initial.get("end_time") or dt.time(21, 0),
                )
            except ValidationError:
                availability_preview = None

    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        try:
            booking = services.submit_customer_booking(
                user=request.user,
                hall=cd["hall"],
                event_type=cd["event_type"],
                start_date=cd["event_date"],
                end_date=cd["event_date"],
                slot=cd["slot"],
                guests=cd["guests"],
                customer_name=cd["customer_name"],
                customer_mobile=cd["customer_mobile"],
                customer_email=cd["customer_email"],
                additional_requirements=cd.get("additional_requirements") or "",
                start_time=cd["start_time"],
                end_time=cd["end_time"],
            )
        except ValidationError as exc:
            if hasattr(exc, "error_dict"):
                for field, errs in exc.message_dict.items():
                    target = "event_date" if field == "start_date" else field if field in form.fields else None
                    for err in errs:
                        form.add_error(target, err)
            else:
                for err in exc.messages:
                    form.add_error(None, err)
        else:
            messages.success(
                request,
                _("Booking request %(code)s submitted and pending admin approval.") % {"code": booking.booking_code},
            )
            return redirect("customer_portal")

    return render(
        request,
        "customer/booking_form.html",
        {
            "form": form,
            "availability_preview": availability_preview,
        },
    )
