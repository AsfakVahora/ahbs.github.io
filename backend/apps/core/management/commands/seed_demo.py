"""python manage.py seed_demo - create demo halls, bookings and payments."""
import datetime as dt
from decimal import Decimal
from django.core.management.base import BaseCommand
from apps.bookings.models import Booking, Customer
from apps.halls.models import Hall
from apps.payments.models import Payment

DEMO = "DEMO"


class Command(BaseCommand):
    help = "Create demo data (remove later with clear_demo)."

    def handle(self, *args, **opts):
        anand, _ = Hall.objects.get_or_create(name="Demo Anand Hall", defaults={"capacity": 600, "rate": 150000, "colour": "#0d9488"})
        mini, _ = Hall.objects.get_or_create(name="Demo Mini Hall", defaults={"capacity": 200, "rate": 50000, "colour": "#f59e0b"})
        today = dt.date.today()
        rows = [("Ramesh Patel", "9876500001", anand, 5, "full", 150000, 50000),
                ("Kiran Shah", "9876500002", anand, 12, "full", 160000, 160000),
                ("Meena Joshi", "9876500003", mini, 8, "morning", 30000, 10000),
                ("Dilip Desai", "9876500004", mini, 8, "evening", 35000, 0)]
        for name, mob, hall, days, slot, total, paid in rows:
            cust, _ = Customer.objects.get_or_create(mobile=mob, defaults={"name": name, "address": DEMO})
            d = today + dt.timedelta(days=days)
            if Booking.objects.filter(customer=cust, start_date=d).exists():
                continue
            b = Booking.objects.create(customer=cust, hall=hall, start_date=d, end_date=d, slot=slot,
                                       total_rent=Decimal(total), event_type="wedding", guests=300)
            if paid:
                Payment.objects.create(booking=b, amount=Decimal(paid), mode="upi", note="Advance")
        self.stdout.write(self.style.SUCCESS("Demo data created."))
