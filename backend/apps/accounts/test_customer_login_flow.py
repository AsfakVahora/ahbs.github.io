import datetime as dt
from decimal import Decimal

import pytest
from django.contrib.auth import authenticate
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings import services
from apps.bookings.models import Booking, Customer
from apps.halls.models import Hall

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()


def test_customer_repeated_login_before_and_after_booking(client):
    hall = Hall.objects.create(
        name="Anand Grand Hall",
        capacity=500,
        rate=Decimal("50000.00"),
        is_active=True,
    )
    owner = User.objects.create_user(
        username="owner_login",
        password="Owner!Pass99",
        role=User.Role.OWNER,
        mobile="9999900001",
        email="owner_login@example.com",
        language="en",
    )
    day1 = TODAY + dt.timedelta(days=12)
    day2 = TODAY + dt.timedelta(days=14)

    # 1. Customer registers
    reg = client.post(
        "/accounts/register/",
        {
            "full_name": "Laiba Vahora",
            "mobile": "9925179316",
            "email": "Laiba.Test@Example.com",
            "password": "Customer!Pass99",
            "confirm_password": "Customer!Pass99",
        },
    )
    assert reg.status_code == 302 and reg.url == "/portal/"

    user = User.objects.get(mobile="9925179316")
    original_pw_hash = user.password
    assert user.username == "9925179316"
    assert user.email == "laiba.test@example.com"
    assert user.role == User.Role.CUSTOMER
    assert user.is_active is True
    assert user.is_staff is False
    assert user.check_password("Customer!Pass99")

    # 2. Logout and log in again BEFORE booking (mobile + email)
    assert client.post("/accounts/logout/").status_code == 302
    r_pre = client.post("/accounts/login/", {"username": "9925179316", "password": "Customer!Pass99"})
    assert r_pre.status_code == 302 and r_pre.url == "/portal/"

    # 3. Customer submits booking request -> booking created, User credentials completely untouched
    book_resp = client.post(
        "/portal/book/",
        {
            "hall": hall.pk,
            "event_date": day1.isoformat(),
            "start_time": "09:00",
            "end_time": "21:00",
            "event_type": Booking.EventType.WEDDING,
            "guests": 200,
            "customer_name": "Laiba Vahora",
            "customer_mobile": "9925179316",
            "customer_email": "laiba.test@example.com",
            "additional_requirements": "Stage setup",
        },
    )
    assert book_resp.status_code == 302 and book_resp.url == "/portal/"
    booking = Booking.objects.get(customer__user=user)
    assert booking.status == Booking.Status.PENDING

    # Admin reviews/approves booking -> must not alter customer's login credentials
    services.approve_booking(booking, admin_user=owner)

    user.refresh_from_db()
    assert user.username == "9925179316"
    assert user.mobile == "9925179316"
    assert user.email == "laiba.test@example.com"
    assert user.role == User.Role.CUSTOMER
    assert user.is_active is True
    assert user.password == original_pw_hash

    # 4. Logout and repeatedly log in AFTER booking using mobile, formatted mobile, and email
    for login_identifier in (
        "9925179316",
        " 9925179316 ",
        "+919925179316",
        "+91 99251-79316",
        "09925179316",
        "laiba.test@example.com",
        "LAIBA.TEST@EXAMPLE.COM",
    ):
        client.post("/accounts/logout/")
        res = client.post("/accounts/login/", {"username": login_identifier, "password": "Customer!Pass99"})
        assert res.status_code == 302 and res.url == "/portal/", f"Failed repeated login with {login_identifier!r}"
        portal = client.get("/portal/")
        assert portal.status_code == 200 and booking.booking_code in portal.content.decode()

    # 5. Customer submits another booking after re-logging in
    res2 = client.post(
        "/portal/book/",
        {
            "hall": hall.pk,
            "event_date": day2.isoformat(),
            "start_time": "14:00",
            "end_time": "22:00",
            "event_type": Booking.EventType.ENGAGEMENT,
            "guests": 150,
            "customer_name": "Laiba Vahora",
            "customer_mobile": "9925179316",
            "customer_email": "laiba.test@example.com",
        },
    )
    assert res2.status_code == 302 and Booking.objects.filter(customer__user=user).count() == 2

    # 6. Wrong password still fails cleanly (no bypass)
    client.post("/accounts/logout/")
    bad = client.post("/accounts/login/", {"username": "9925179316", "password": "Wrong!Password"})
    assert bad.status_code == 200
    assert "Wrong mobile/email/username or password" in bad.content.decode()


def test_username_mobile_email_admin_manager_login_and_duplicate_email_safety(client):
    owner = User.objects.create_user(
        username="AnandOwner",
        password="Owner!Pass99",
        role=User.Role.OWNER,
        mobile="9876500011",
        email="owner@ahbs.local",
        language="en",
    )
    manager = User.objects.create_user(
        username="AnandManager",
        password="Manager!Pass99",
        role=User.Role.MANAGER,
        mobile="9876500022",
        email="shared@ahbs.local",
        language="en",
    )
    cust = User.objects.create_user(
        username="cust_named",
        password="Cust!Pass99",
        role=User.Role.CUSTOMER,
        mobile="9876500033",
        email="shared@ahbs.local",
        language="en",
    )
    Customer.objects.create(user=cust, name="Named Customer", mobile="9876500033", email="shared@ahbs.local")

    # Owner & Manager can log in by username (case-insensitive) or mobile and reach /
    for ident, pw in (("anandowner", "Owner!Pass99"), ("9876500011", "Owner!Pass99"), ("owner@ahbs.local", "Owner!Pass99")):
        r = client.post("/accounts/login/", {"username": ident, "password": pw})
        assert r.status_code == 302 and r.url == "/"
        client.post("/accounts/logout/")

    r_mgr = client.post("/accounts/login/", {"username": "9876500022", "password": "Manager!Pass99"})
    assert r_mgr.status_code == 302 and r_mgr.url == "/"
    client.post("/accounts/logout/")

    # Customer with explicit username != mobile can log in with either username or mobile
    for ident in ("cust_named", "CUST_NAMED", "9876500033", "+91 9876500033"):
        r_cust = client.post("/accounts/login/", {"username": ident, "password": "Cust!Pass99"})
        assert r_cust.status_code == 302 and r_cust.url == "/portal/"
        client.post("/accounts/logout/")

    # Ambiguous duplicate email does NOT crash MultipleObjectsReturned or authenticate wrongly
    assert authenticate(username="shared@ahbs.local", password="Cust!Pass99") is None

    # JWT API login works with username, normalized mobile, and unique email
    api = APIClient()
    assert api.post("/api/v1/auth/token/", {"username": "+91 9876500011", "password": "Owner!Pass99"}, format="json").status_code == 200
    assert api.post("/api/v1/auth/token/", {"username": "owner@ahbs.local", "password": "Owner!Pass99"}, format="json").status_code == 200
