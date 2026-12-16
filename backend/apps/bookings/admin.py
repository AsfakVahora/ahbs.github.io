from django.contrib import admin
from .models import BlockedDate, Booking, BookingLog, Customer


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("booking_code", "start_date", "hall", "customer", "slot", "status", "source", "total_rent")
    list_filter = ("hall", "status", "source", "slot")
    search_fields = ("booking_code", "customer__name", "customer__mobile", "submitted_email")

    def get_queryset(self, request):
        return Booking.all_objects.select_related("customer", "hall")


admin.site.register(Customer)
admin.site.register(BlockedDate)
admin.site.register(BookingLog)
