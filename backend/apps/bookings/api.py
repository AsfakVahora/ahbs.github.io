from apps.accounts.permissions import CapabilityPermission, IsHallStaff, IsManagerOrAbove, StaffNoDelete
import calendar as cal
import datetime as dt
from urllib.parse import urlencode
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.urls import reverse
from django.utils.translation import gettext as _
from rest_framework import mixins, serializers as drf_serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiParameter, extend_schema
from apps.core.services import dashboard_stats
from apps.halls.models import Hall
from apps.payments.models import Payment
from apps.payments.receipts import render_receipt_pdf
from . import services, whatsapp
from .models import BlockedDate, Booking, Customer
from .serializers import BookingSerializer, CustomerSerializer, PaymentSerializer


class BookingViewSet(viewsets.ModelViewSet):
    serializer_class = BookingSerializer
    permission_classes = [StaffNoDelete, CapabilityPermission]
    filterset_fields = {"hall": ["exact"], "status": ["exact"], "event_type": ["exact"], "start_date": ["gte", "lte"]}
    search_fields = ["customer__name", "customer__mobile", "groom_name", "bride_name"]
    ordering_fields = ["start_date", "created_at"]

    def get_queryset(self):
        return services.with_money(Booking.objects.select_related("customer", "hall")).prefetch_related("payments").order_by("-start_date", "-id")

    def perform_destroy(self, instance):
        services.delete_booking(instance, self.request.user)

    @extend_schema(parameters=[OpenApiParameter("type", str, description=", ".join(whatsapp.KEYS)),
                               OpenApiParameter("lang", str, description="gu / hi / en (default: customer language)"),
                               OpenApiParameter("payment", int, description="payment id (for payment_received)")],
                   responses={200: dict})
    @action(detail=True, methods=["get"], url_path="whatsapp")
    def whatsapp_link(self, request, pk=None):
        """wa.me link + message text, so the Android app can open WhatsApp."""
        booking = self.get_object()
        key = request.query_params.get("type", "booking_confirmation")
        if key not in whatsapp.KEYS:
            raise drf_serializers.ValidationError({"type": f"Use one of: {', '.join(whatsapp.KEYS)}"})
        payment = None
        if request.query_params.get("payment", "").isdigit():
            payment = booking.payments.filter(pk=request.query_params["payment"]).first()
        url, text = whatsapp.build_message(booking, key, request.query_params.get("lang"), payment)
        return Response({"url": url, "message": text})

    @action(detail=True, methods=["post"], url_path="approve", permission_classes=[IsManagerOrAbove, CapabilityPermission])
    def approve(self, request, pk=None):
        booking = self.get_object()
        try:
            approved = services.approve_booking(booking, admin_user=request.user)
        except DjangoValidationError as exc:
            raise drf_serializers.ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
        return Response(BookingSerializer(approved, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="reject", permission_classes=[IsManagerOrAbove, CapabilityPermission])
    def reject(self, request, pk=None):
        booking = self.get_object()
        try:
            rejected = services.reject_booking(
                booking, admin_user=request.user, reason=str(request.data.get("reason", ""))
            )
        except DjangoValidationError as exc:
            raise drf_serializers.ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
        return Response(BookingSerializer(rejected, context={"request": request}).data)


class CustomerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Customer.objects.order_by("name")
    serializer_class = CustomerSerializer
    permission_classes = [IsHallStaff, CapabilityPermission]
    search_fields = ["name", "mobile"]


class PaymentViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Payment.objects.select_related("booking").order_by("-date", "-id")
    serializer_class = PaymentSerializer
    permission_classes = [StaffNoDelete, CapabilityPermission]
    filterset_fields = ["booking", "kind", "mode"]

    def perform_destroy(self, instance):
        services.remove_payment(instance, self.request.user)

    @extend_schema(parameters=[OpenApiParameter("lang", str, description="gu / hi / en")], responses={200: bytes})
    @action(detail=True, methods=["get"], url_path="receipt")
    def receipt(self, request, pk=None):
        """Receipt as a PDF file."""
        payment = self.get_object()
        try:
            pdf = render_receipt_pdf(payment, request.query_params.get("lang"))
        except Exception:
            return HttpResponse("PDF engine not available on this server.", status=503, content_type="text/plain")
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="{payment.receipt_no}.pdf"'
        return resp


class CalendarView(APIView):
    permission_classes = [IsHallStaff, CapabilityPermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("month", str, description="YYYY-MM (default: this month)"),
            OpenApiParameter("hall", int, description="Filter by hall ID"),
            OpenApiParameter("status", str, description="Filter by status (approved, pending, rejected, blocked, confirmed, tentative, completed)"),
            OpenApiParameter("include_rejected", bool, description="Include rejected bookings as non-blocking history"),
        ],
        responses={200: dict},
    )
    def get(self, request):
        today = dt.date.today()
        try:
            y, m = map(int, request.query_params.get("month", f"{today.year}-{today.month}").split("-"))
            first = dt.date(y, m, 1)
        except ValueError:
            first = today.replace(day=1)
        last = first.replace(day=cal.monthrange(first.year, first.month)[1])

        hall_param = request.query_params.get("hall", "").strip()
        status_param = request.query_params.get("status", "").strip().lower()
        include_rejected = request.query_params.get("include_rejected", "").strip().lower() in ("1", "true", "yes")

        halls = list(Hall.objects.filter(is_active=True))

        bookings_out = []
        if status_param != "blocked":
            qs = Booking.objects.select_related("customer", "hall").filter(
                start_date__lte=last, end_date__gte=first
            )
            if status_param == "approved":
                qs = qs.filter(status__in=(Booking.Status.CONFIRMED, Booking.Status.COMPLETED, Booking.Status.TENTATIVE))
            elif status_param == Booking.Status.REJECTED:
                qs = qs.filter(status=Booking.Status.REJECTED)
            elif status_param in Booking.Status.values and status_param != Booking.Status.CANCELLED:
                qs = qs.filter(status=status_param)
            elif include_rejected:
                qs = qs.exclude(status=Booking.Status.CANCELLED)
            else:
                qs = qs.exclude(status__in=Booking.INACTIVE_STATUSES)

            if hall_param.isdigit():
                qs = qs.filter(hall_id=int(hall_param))

            bookings_out = [
                {
                    "id": b.id,
                    "booking_code": b.booking_code,
                    "title": b.customer.name,
                    "hall_id": b.hall_id,
                    "hall": b.hall.name,
                    "colour": b.hall.colour,
                    "slot": b.slot,
                    "slot_label": b.get_slot_display(),
                    "status": b.status,
                    "status_label": b.get_status_display(),
                    "is_blocking": b.status not in Booking.INACTIVE_STATUSES,
                    "event_type": b.get_event_type_display(),
                    "start": b.start_date.isoformat(),
                    "end": b.end_date.isoformat(),
                }
                for b in qs
            ]

        blocked_out = []
        if not status_param or status_param == "blocked":
            bqs = BlockedDate.objects.select_related("hall").filter(
                start_date__lte=last, end_date__gte=first
            )
            if hall_param.isdigit():
                bqs = bqs.filter(hall_id=int(hall_param))
            blocked_out = [
                {
                    "id": blk.id,
                    "hall_id": blk.hall_id,
                    "hall": blk.hall.name,
                    "colour": blk.hall.colour,
                    "slot": blk.slot,
                    "slot_label": blk.get_slot_display(),
                    "status": "blocked",
                    "status_label": str(_("Blocked")),
                    "reason": blk.reason,
                    "is_blocking": True,
                    "start": blk.start_date.isoformat(),
                    "end": blk.end_date.isoformat(),
                }
                for blk in bqs
            ]

        return Response({
            "month": first.strftime("%Y-%m"),
            "halls": [{"id": h.id, "name": h.name, "colour": h.colour} for h in halls],
            "bookings": bookings_out,
            "blocked_dates": blocked_out,
        })


class PublicAvailabilityView(APIView):
    """PII-free hall availability lookup powered by bookings.services.check_hall_availability."""
    permission_classes = [AllowAny]

    @staticmethod
    def _parse_time(raw: str, field_name: str):
        val = (raw or "").strip()
        if not val:
            return None
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return dt.datetime.strptime(val, fmt).time()
            except ValueError:
                pass
        raise drf_serializers.ValidationError({field_name: _("Enter a valid time in HH:MM format.")})

    @staticmethod
    def _parse_date(raw: str, field_name: str):
        val = (raw or "").strip()
        if not val:
            return None
        try:
            return dt.date.fromisoformat(val)
        except ValueError as exc:
            raise drf_serializers.ValidationError({field_name: _("Enter a valid date in YYYY-MM-DD format.")}) from exc

    @extend_schema(
        parameters=[
            OpenApiParameter("hall", int, required=True, description="Hall ID"),
            OpenApiParameter("date", str, required=True, description="Event date (YYYY-MM-DD)"),
            OpenApiParameter("end_date", str, required=False, description="Optional end date (YYYY-MM-DD)"),
            OpenApiParameter("start_time", str, required=False, description="Start time (HH:MM)"),
            OpenApiParameter("end_time", str, required=False, description="End time (HH:MM)"),
            OpenApiParameter("slot", str, required=False, description="Optional slot fallback (morning/evening/full)"),
        ],
        responses={200: dict},
    )
    def get(self, request):
        hall_raw = (request.query_params.get("hall") or "").strip()
        if not hall_raw.isdigit():
            raise drf_serializers.ValidationError({"hall": _("Please select a valid hall.")})
        hall = Hall.objects.filter(pk=int(hall_raw), is_active=True).first()
        if hall is None:
            raise drf_serializers.ValidationError({"hall": _("Selected hall is not available.")})

        event_date = self._parse_date(request.query_params.get("date"), "date")
        if event_date is None:
            raise drf_serializers.ValidationError({"date": _("Please choose an event date.")})
        end_date = self._parse_date(request.query_params.get("end_date"), "end_date")
        start_time = self._parse_time(request.query_params.get("start_time"), "start_time")
        end_time = self._parse_time(request.query_params.get("end_time"), "end_time")
        slot = (request.query_params.get("slot") or "").strip().lower() or None

        try:
            res = services.check_hall_availability(
                hall=hall,
                event_date=event_date,
                end_date=end_date,
                slot=slot,
                start_time=start_time,
                end_time=end_time,
            )
        except DjangoValidationError as exc:
            raise drf_serializers.ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)

        query_params = {
            "hall": hall.pk,
            "date": event_date.isoformat(),
        }
        if start_time is not None and end_time is not None:
            query_params["start_time"] = start_time.strftime("%H:%M")
            query_params["end_time"] = end_time.strftime("%H:%M")

        return Response({
            "status": res["status"],
            "status_label": res["status_label"],
            "available": res["available"],
            "hall": {
                "id": hall.id,
                "name": hall.name,
                "hall_type": hall.hall_type,
                "hall_type_label": str(hall.get_hall_type_display()),
                "location": hall.location,
                "capacity": hall.capacity,
                "rate": str(hall.rate),
                "facilities": hall.facilities or [],
            },
            "event_date": res["event_date"].isoformat(),
            "end_date": res["end_date"].isoformat(),
            "start_time": start_time.strftime("%H:%M") if start_time else "",
            "end_time": end_time.strftime("%H:%M") if end_time else "",
            "slot": res["slot"],
            "slot_label": res["slot_label"],
            "message": res["message"],
            "restrictions": res["restrictions"],
            "available_slots": res["available_slots"],
            "book_url": f"{reverse('customer_booking_create')}?{urlencode(query_params)}" if res["available"] else "",
        })


class DashboardView(APIView):
    permission_classes = [IsHallStaff, CapabilityPermission]

    @extend_schema(responses={200: dict})
    def get(self, request):
        d = dashboard_stats(show_money=request.user.is_manager_or_above, fy_year=request.query_params.get("fy"))
        row = lambda b: {"id": b.id, "customer": b.customer.name, "hall": b.hall.name, "slot": b.slot,
                         "start": b.start_date, "end": b.end_date}
        out = {"today": d["today"], "todays": [row(b) for b in d["todays"]], "upcoming": [row(b) for b in d["upcoming"]]}
        if "month_income" in d:
            out.update(month_income=d["month_income"], month_expenses=d["month_expenses"], net_profit=d["net_profit"],
                       pending_total=d["pending_total"],
                       year={"label": d["year"]["label"], "income": d["year"]["income"], "expenses": d["year"]["expenses"], "profit": d["year"]["profit"]},
                       recent_payments=PaymentSerializer(d["recent_payments"], many=True).data)
        return Response(out)
