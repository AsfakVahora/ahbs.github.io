from django.contrib import admin
from .models import Booking, Customer


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("start_date", "hall", "customer", "slot", "status", "total_rent")
    list_filter = ("hall", "status", "slot")
    search_fields = ("customer__name", "customer__mobile")

    def get_queryset(self, request):
        return Booking.all_objects.select_related("customer", "hall")


admin.site.register(Customer)
