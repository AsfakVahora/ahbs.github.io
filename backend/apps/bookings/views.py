import datetime as dt
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from apps.accounts.decorators import manager_required, staff_required
from apps.halls.models import Hall
from apps.payments.models import Payment
from . import services, whatsapp
from .forms import BookingForm, PaymentForm
from .models import Booking


def parse_date(text):
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass


def flash_validation(request, exc: ValidationError):
    for msg in exc.messages:
        messages.error(request, msg)


@login_required
@staff_required
def booking_list(request):
    qs = services.with_money(Booking.objects.select_related("customer", "hall"))
    q = request.GET.get("q", "").strip()
    if q:
        cond = Q(customer__name__icontains=q) | Q(customer__mobile__icontains=q) | \
               Q(groom_name__icontains=q) | Q(bride_name__icontains=q)
        d = parse_date(q)
        if d:
            cond |= Q(start_date__lte=d, end_date__gte=d)
        qs = qs.filter(cond)
    hall, status, month, pay = (request.GET.get(k, "") for k in ("hall", "status", "month", "pay"))
    if hall.isdigit():
        qs = qs.filter(hall_id=hall)
    if status in Booking.Status.values:
        qs = qs.filter(status=status)
    if month:
        try:
            y, m = map(int, month.split("-"))
            qs = qs.filter(start_date__year=y, start_date__month=m)
        except ValueError:
            pass
    if pay == "pending":
        qs = qs.filter(net_paid__lte=0)
    elif pay == "partial":
        qs = qs.filter(net_paid__gt=0, balance_amt__gt=0)
    elif pay == "paid":
        qs = qs.filter(net_paid__gt=0, balance_amt__lte=0)
    page = Paginator(qs.order_by("-start_date", "-id"), 15).get_page(request.GET.get("page"))
    for b in page.object_list:
        b.pstatus = services.pay_status(b.net_paid, b.balance_amt)
    params = request.GET.copy(); params.pop("page", None)
    return render(request, "bookings/list.html", {
        "page": page, "halls": Hall.objects.all(), "statuses": Booking.Status.choices,
        "q": q, "f": {"hall": hall, "status": status, "month": month, "pay": pay}, "qs": params.urlencode()})


def _form_view(request, instance=None):
    initial = {}
    if instance is None and request.GET.get("date"):
        d = parse_date(request.GET["date"])
        if d:
            initial = {"start_date": d, "end_date": d}
        if request.GET.get("hall", "").isdigit():
            initial["hall"] = request.GET["hall"]
    form = BookingForm(request.POST or None, instance=instance, initial=initial)
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        try:
            booking = services.save_booking(
                form.instance, customer_name=cd["customer_name"], customer_mobile=cd["customer_mobile"],
                user=request.user, advance=cd.get("advance"), advance_mode=cd.get("advance_mode") or "cash",
                changed=form.changed_data, language=cd.get("customer_language"))
        except ValidationError as e:
            flash_validation(request, e)
        else:
            messages.success(request, _("Booking saved."))
            return redirect("booking_detail", pk=booking.pk)
    return render(request, "bookings/form.html", {"form": form, "booking": instance})


@login_required
@staff_required
def booking_create(request):
    return _form_view(request)


@login_required
@staff_required
def booking_edit(request, pk):
    return _form_view(request, get_object_or_404(Booking.objects.select_related("customer", "hall"), pk=pk))


@login_required
@staff_required
def booking_detail(request, pk):
    booking = get_object_or_404(services.with_money(Booking.objects.select_related("customer", "hall")), pk=pk)
    booking.pstatus = services.pay_status(booking.net_paid, booking.balance_amt)
    return render(request, "bookings/detail.html", {
        "b": booking, "payments": booking.payments.all(), "logs": booking.logs.select_related("user")[:20],
        "pform": PaymentForm(initial={"date": dt.date.today()})})


@login_required
@staff_required
@require_POST
def payment_add(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    form = PaymentForm(request.POST)
    if form.is_valid():
        try:
            services.add_payment(booking, request.user, **form.cleaned_data)
            messages.success(request, _("Payment saved."))
        except ValidationError as e:
            flash_validation(request, e)
    else:
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, e)
    return redirect("booking_detail", pk=pk)


@manager_required
@require_POST
def payment_delete(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    booking_pk = payment.booking_id
    services.remove_payment(payment, request.user)
    messages.success(request, _("Payment removed."))
    return redirect("booking_detail", pk=booking_pk)


@manager_required
@require_POST
def booking_approve(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    try:
        approved = services.approve_booking(booking, admin_user=request.user)
    except ValidationError as e:
        flash_validation(request, e)
    else:
        messages.success(request, _("Booking %(code)s approved.") % {"code": approved.booking_code})
    return redirect("booking_detail", pk=pk)


@manager_required
@require_POST
def booking_reject(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    try:
        rejected = services.reject_booking(booking, admin_user=request.user, reason=request.POST.get("reason", ""))
    except ValidationError as e:
        flash_validation(request, e)
    else:
        messages.success(request, _("Booking %(code)s rejected.") % {"code": rejected.booking_code})
    return redirect("booking_detail", pk=pk)


@manager_required
@require_POST
def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    services.cancel_booking(booking, request.user)
    messages.success(request, _("Booking cancelled."))
    return redirect("booking_detail", pk=pk)


@manager_required
@require_POST
def booking_delete(request, pk):
    services.delete_booking(get_object_or_404(Booking, pk=pk), request.user)
    messages.success(request, _("Booking deleted."))
    return redirect("booking_list")


@login_required
@staff_required
def calendar_page(request):
    return render(request, "bookings/calendar.html", {"halls": Hall.objects.filter(is_active=True)})


@login_required
@staff_required
def booking_whatsapp(request, pk, key):
    """Redirects to wa.me with a ready message (customer's language unless ?lang= is given)."""
    if key not in whatsapp.KEYS:
        raise Http404
    booking = get_object_or_404(Booking.objects.select_related("customer", "hall"), pk=pk)
    payment = None
    if request.GET.get("payment", "").isdigit():
        payment = get_object_or_404(Payment, pk=request.GET["payment"], booking=booking)
    url, _text = whatsapp.build_message(booking, key, request.GET.get("lang"), payment)
    return redirect(url)
