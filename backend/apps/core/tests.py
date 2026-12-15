import datetime as dt
from decimal import Decimal
import pytest
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import Booking, Customer
from apps.halls.models import Hall
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def hall(): return Hall.objects.create(name="Anand Hall", capacity=500)
@pytest.fixture
def cust(): return Customer.objects.create(name="Ramesh Patel", mobile="9876543210")


def make(hall, cust, start, end=None, slot="full", **kw):
    return Booking.objects.create(customer=cust, hall=hall, start_date=start, end_date=end or start,
                                  slot=slot, total_rent=Decimal("100000"), **kw)


# ---- double booking ----
def test_same_hall_same_day_blocked(hall, cust):
    make(hall, cust, D(2026, 12, 10))
    with pytest.raises(ValidationError):
        make(hall, cust, D(2026, 12, 10))

def test_overlapping_range_blocked(hall, cust):
    make(hall, cust, D(2026, 12, 10), D(2026, 12, 12))
    with pytest.raises(ValidationError):
        make(hall, cust, D(2026, 12, 12))

def test_morning_and_evening_allowed_but_full_clashes(hall, cust):
    make(hall, cust, D(2026, 12, 10), slot="morning")
    make(hall, cust, D(2026, 12, 10), slot="evening")
    with pytest.raises(ValidationError):
        make(hall, cust, D(2026, 12, 10), slot="full")

def test_other_hall_and_cancelled_ok(hall, cust):
    other = Hall.objects.create(name="Mini Hall")
    make(hall, cust, D(2026, 12, 10))
    make(other, cust, D(2026, 12, 10))
    b = Booking.objects.get(hall=hall)
    b.status = "cancelled"; b.save()
    make(hall, cust, D(2026, 12, 10))  # slot is free again

def test_soft_delete_frees_date(hall, cust):
    b = make(hall, cust, D(2026, 12, 10))
    b.delete()
    assert Booking.objects.count() == 0 and Booking.all_objects.count() == 1
    make(hall, cust, D(2026, 12, 10))


# ---- payments ----
def test_balance_and_status(hall, cust):
    b = make(hall, cust, D(2026, 12, 10), discount=Decimal("10000"))
    assert b.payment_status == "pending" and b.balance == 90000
    Payment.objects.create(booking=b, amount=Decimal("30000"))
    assert b.payment_status == "partial" and b.balance == 60000
    Payment.objects.create(booking=b, amount=Decimal("60000"))
    assert b.payment_status == "paid" and b.balance == 0

def test_overpayment_blocked(hall, cust):
    b = make(hall, cust, D(2026, 12, 10))
    with pytest.raises(ValidationError):
        Payment.objects.create(booking=b, amount=Decimal("100001"))

def test_refund_limits(hall, cust):
    b = make(hall, cust, D(2026, 12, 10))
    Payment.objects.create(booking=b, amount=Decimal("20000"))
    Payment.objects.create(booking=b, kind="refund", amount=Decimal("5000"))
    assert b.paid_total == 15000
    with pytest.raises(ValidationError):
        Payment.objects.create(booking=b, kind="refund", amount=Decimal("16000"))

def test_receipt_numbering(hall, cust):
    b = make(hall, cust, D(2026, 12, 10))
    p1 = Payment.objects.create(booking=b, amount=1000, date=D(2026, 11, 1))
    p2 = Payment.objects.create(booking=b, amount=1000, date=D(2026, 11, 2))
    p3 = Payment.objects.create(booking=b, amount=1000, date=D(2027, 1, 2))
    assert (p1.receipt_no, p2.receipt_no, p3.receipt_no) == ("HB-2026-0001", "HB-2026-0002", "HB-2027-0001")


# ---- auth & permissions ----
def mk_user(role, **kw):
    return User.objects.create_user(username=role, password="Str0ng!pass99", role=role, **kw)

def test_login_with_mobile():
    mk_user("manager", mobile="9123456780")
    from django.contrib.auth import authenticate
    assert authenticate(username="9123456780", password="Str0ng!pass99")
    assert authenticate(username="manager", password="Str0ng!pass99")
    assert authenticate(username="9123456780", password="wrong") is None

def test_invalid_mobile_rejected():
    u = User(username="x", mobile="12345")
    with pytest.raises(ValidationError):
        u.full_clean(exclude=["password"])

def test_hall_api_permissions(hall):
    c = APIClient()
    assert c.get("/api/v1/halls/").status_code == 401
    c.force_authenticate(mk_user("staff"))
    assert c.get("/api/v1/halls/").status_code == 200
    assert c.post("/api/v1/halls/", {"name": "New"}).status_code == 403
    c.force_authenticate(mk_user("manager"))
    assert c.post("/api/v1/halls/", {"name": "New"}).status_code == 201

def test_user_management_owner_only():
    c = APIClient()
    c.force_authenticate(mk_user("manager"))
    assert c.get("/api/v1/users/").status_code == 403
    c.force_authenticate(mk_user("owner"))
    assert c.get("/api/v1/users/").status_code == 200

def test_jwt_login_and_error_format():
    mk_user("owner", mobile="9000000001")
    c = APIClient()
    r = c.post("/api/v1/auth/token/", {"username": "9000000001", "password": "Str0ng!pass99"})
    assert r.status_code == 200 and "access" in r.data
    r = c.post("/api/v1/auth/token/", {"username": "9000000001", "password": "bad"})
    assert r.status_code == 401 and "error" in r.data
