from apps.accounts.permissions import CapabilityPermission
import calendar as cal
import datetime as dt
from django.http import HttpResponse
from rest_framework import mixins, serializers as drf_serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiParameter, extend_schema
from apps.accounts.permissions import StaffNoDelete
from apps.core.services import dashboard_stats
from apps.halls.models import Hall
from apps.payments.models import Payment
from apps.payments.receipts import render_receipt_pdf
from . import services, whatsapp
from .models import Booking, Customer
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


class CustomerViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Customer.objects.order_by("name")
    serializer_class = CustomerSerializer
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
    @extend_schema(parameters=[OpenApiParameter("month", str, description="YYYY-MM (default: this month)")],
                   responses={200: dict})
    def get(self, request):
        today = dt.date.today()
        try:
            y, m = map(int, request.query_params.get("month", f"{today.year}-{today.month}").split("-"))
            first = dt.date(y, m, 1)
        except ValueError:
            first = today.replace(day=1)
        last = first.replace(day=cal.monthrange(first.year, first.month)[1])
        qs = Booking.objects.select_related("customer", "hall").exclude(status="cancelled").filter(
            start_date__lte=last, end_date__gte=first)
        return Response({
            "month": first.strftime("%Y-%m"),
            "halls": [{"id": h.id, "name": h.name, "colour": h.colour} for h in Hall.objects.filter(is_active=True)],
            "bookings": [{"id": b.id, "title": b.customer.name, "hall_id": b.hall_id, "hall": b.hall.name,
                          "colour": b.hall.colour, "slot": b.slot, "slot_label": b.get_slot_display(),
                          "status": b.status, "event_type": b.get_event_type_display(),
                          "start": b.start_date.isoformat(), "end": b.end_date.isoformat()} for b in qs]})


class DashboardView(APIView):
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
