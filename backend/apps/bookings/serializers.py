from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from apps.accounts.models import mobile_validator
from apps.payments.models import Payment
from . import services
from .models import Booking, Customer


def to_drf_error(exc: DjangoValidationError):
    return serializers.ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "mobile", "address", "language"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "booking", "kind", "amount", "date", "mode", "reference_no", "note", "receipt_no"]
        read_only_fields = ["receipt_no"]

    def create(self, validated):
        try:
            return services.add_payment(validated.pop("booking"), self.context["request"].user, **validated)
        except DjangoValidationError as e:
            raise to_drf_error(e)

    def update(self, instance, validated):
        raise serializers.ValidationError("Payments cannot be edited. Delete and add again.")


class BookingSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    customer_name = serializers.CharField(write_only=True, max_length=120)
    customer_mobile = serializers.CharField(write_only=True, max_length=10, validators=[mobile_validator])
    customer_language = serializers.ChoiceField(write_only=True, required=False, choices=["gu", "hi", "en"])
    advance = serializers.DecimalField(write_only=True, required=False, max_digits=10, decimal_places=2, min_value=0)
    advance_mode = serializers.ChoiceField(write_only=True, required=False, choices=Payment.Mode.choices, default="cash")
    hall_name = serializers.CharField(source="hall.name", read_only=True)
    paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = ["id", "customer", "customer_name", "customer_mobile", "customer_language", "hall", "hall_name", "groom_name",
                  "bride_name", "event_type", "start_date", "end_date", "slot", "guests", "total_rent", "discount", "discount_percent",
                  "status", "notes", "advance", "advance_mode", "paid", "balance", "payment_status", "payments"]
        extra_kwargs = {"end_date": {"required": False}}

    def validate(self, attrs):
        user=self.context['request'].user
        if attrs.get('status') == 'cancelled' and (not self.instance or self.instance.status != 'cancelled') and not user.can_access('bookings_cancel'):
            raise serializers.ValidationError({'status':'Cancellation permission is required.'})
        return attrs

    def _money(self, obj):
        paid = getattr(obj, "net_paid", None)
        if paid is None:
            paid = obj.paid_total
        return paid, obj.payable - paid

    @extend_schema_field(serializers.DecimalField(max_digits=12, decimal_places=2))
    def get_paid(self, obj): return self._money(obj)[0]

    @extend_schema_field(serializers.DecimalField(max_digits=12, decimal_places=2))
    def get_balance(self, obj): return self._money(obj)[1]

    @extend_schema_field(serializers.ChoiceField(choices=["paid", "partial", "pending"]))
    def get_payment_status(self, obj): return services.pay_status(*self._money(obj))

    def _save(self, booking, validated, partial_keep=None):
        name = validated.pop("customer_name", None) or (booking.customer.name if booking.pk else None)
        mobile = validated.pop("customer_mobile", None) or (booking.customer.mobile if booking.pk else None)
        advance, mode = validated.pop("advance", None), validated.pop("advance_mode", "cash")
        language = validated.pop("customer_language", None)
        for k, v in validated.items():
            setattr(booking, k, v)
        if not booking.end_date:
            booking.end_date = booking.start_date
        try:
            return services.save_booking(booking, customer_name=name, customer_mobile=mobile,
                                         user=self.context["request"].user, advance=advance, advance_mode=mode,
                                         changed=list(validated), language=language)
        except DjangoValidationError as e:
            raise to_drf_error(e)

    def create(self, validated):
        return self._save(Booking(), validated)

    def update(self, instance, validated):
        return self._save(instance, validated)
