"""python manage.py clear_demo - remove everything created by seed_demo."""
from django.core.management.base import BaseCommand
from apps.bookings.models import Booking, Customer
from apps.halls.models import Hall
from apps.payments.models import Payment


class Command(BaseCommand):
    help = "Remove demo data."

    def handle(self, *args, **opts):
        custs = Customer.objects.filter(address="DEMO")
        bookings = Booking.all_objects.filter(customer__in=custs)
        Payment.objects.filter(booking__in=bookings).delete()
        bookings.delete()  # QuerySet of all_objects -> plain manager => hard delete
        custs.delete()
        Hall.objects.filter(name__startswith="Demo ").delete()
        self.stdout.write(self.style.SUCCESS("Demo data removed."))
