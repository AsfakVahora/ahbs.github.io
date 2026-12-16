import datetime as dt
from decimal import Decimal

import pytest

from apps.accounts.models import User
from apps.bookings.models import Booking, Customer
from apps.halls.models import Hall

pytestmark = pytest.mark.django_db


def test_customer_booking_detail_is_owner_only(client):
    hall = Hall.objects.create(name="Detail Hall", capacity=300, rate=Decimal("50000"))
    owner = User.objects.create_user(username="detail-owner", password="Strong!Pass99", role=User.Role.CUSTOMER)
    other = User.objects.create_user(username="detail-other", password="Strong!Pass99", role=User.Role.CUSTOMER)
    owner_profile = Customer.objects.create(user=owner, name="Owner Customer", mobile="9876500011")
    other_profile = Customer.objects.create(user=other, name="Other Customer", mobile="9876500012")
    booking = Booking.objects.create(
        customer=owner_profile,
        hall=hall,
        start_date=dt.date.today() + dt.timedelta(days=10),
        end_date=dt.date.today() + dt.timedelta(days=10),
        slot=Booking.Slot.EVENING,
        event_type=Booking.EventType.WEDDING,
        guests=120,
        total_rent=Decimal("50000"),
        status=Booking.Status.PENDING,
        additional_requirements="Stage flowers",
    )

    client.force_login(owner)
    response = client.get(f"/portal/bookings/{booking.pk}/")
    assert response.status_code == 200
    html = response.content.decode()
    assert booking.booking_code in html and "Stage flowers" in html
    assert f"/portal/bookings/{booking.pk}/" in client.get("/portal/").content.decode()

    client.force_login(other)
    assert client.get(f"/portal/bookings/{booking.pk}/").status_code == 404

    staff = User.objects.create_user(username="detail-staff", password="Strong!Pass99", role=User.Role.STAFF)
    client.force_login(staff)
    assert client.get(f"/portal/bookings/{booking.pk}/").status_code == 403
