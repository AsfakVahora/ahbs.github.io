import datetime as dt
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import quote

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.bookings import services
from apps.bookings.models import BlockedDate, Booking, Customer
from apps.core.models import Notification
from apps.halls.models import Hall

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()


def make_user(role, username, mobile=None, **kwargs):
    return User.objects.create_user(
        username=username,
        password="Strong!Pass99",
        role=role,
        mobile=mobile,
        language="en",
        **kwargs,
    )


@pytest.fixture
def halls():
    main = Hall.objects.create(
        name="Anand Grand Hall",
        hall_type=Hall.HallType.WEDDING,
        location="Anand",
        description="Spacious AC wedding venue.",
        facilities=["AC", "Parking", "Stage"],
        capacity=500,
        rate=Decimal("75000.00"),
        colour="#0d9488",
        is_active=True,
    )
    mini = Hall.objects.create(
        name="Mini Banquet",
        hall_type=Hall.HallType.MINI,
        location="Vidyanagar",
        capacity=150,
        rate=Decimal("25000.00"),
        colour="#a17d20",
        is_active=True,
    )
    inactive = Hall.objects.create(
        name="Closed Hall",
        capacity=100,
        rate=Decimal("10000.00"),
        is_active=False,
    )
    return main, mini, inactive


def test_resolve_slot_for_times():
    assert services.resolve_slot_for_times(dt.time(6, 0), dt.time(12, 0)) == Booking.Slot.MORNING
    assert services.resolve_slot_for_times(dt.time(8, 30), dt.time(11, 30)) == Booking.Slot.MORNING
    assert services.resolve_slot_for_times(dt.time(12, 0), dt.time(22, 0)) == Booking.Slot.EVENING
    assert services.resolve_slot_for_times(dt.time(14, 0), dt.time(23, 30)) == Booking.Slot.EVENING
    assert services.resolve_slot_for_times(dt.time(9, 0), dt.time(21, 0)) == Booking.Slot.FULL
    assert services.resolve_slot_for_times(dt.time(10, 0), dt.time(14, 0)) == Booking.Slot.FULL

    with pytest.raises(ValidationError):
        services.resolve_slot_for_times(dt.time(15, 0), dt.time(15, 0))
    with pytest.raises(ValidationError):
        services.resolve_slot_for_times(dt.time(18, 0), dt.time(10, 0))


def test_public_availability_api_statuses_halls_and_no_pii(client, halls):
    main, mini, inactive = halls
    day = TODAY + dt.timedelta(days=12)
    other_day = TODAY + dt.timedelta(days=13)
    blocked_day = TODAY + dt.timedelta(days=14)
    owner = make_user(User.Role.OWNER, "owner_avail")

    secret_customer = Customer.objects.create(
        name="Confidential VIP",
        mobile="9898012345",
        email="vip-secret@example.com",
        address="Secret Villa 99",
    )
    Booking.objects.create(
        customer=secret_customer,
        hall=main,
        start_date=day,
        end_date=day,
        slot=Booking.Slot.MORNING,
        status=Booking.Status.CONFIRMED,
        total_rent=Decimal("75000.00"),
        notes="Private staff note",
        additional_requirements="VIP confidential security",
    )
    Booking.objects.create(
        customer=secret_customer,
        hall=main,
        start_date=other_day,
        end_date=other_day,
        slot=Booking.Slot.FULL,
        status=Booking.Status.REJECTED,
        total_rent=Decimal("75000.00"),
    )
    BlockedDate.objects.create(
        hall=main,
        start_date=blocked_day,
        end_date=blocked_day,
        slot=Booking.Slot.FULL,
        reason="Annual maintenance",
        created_by=owner,
    )

    # 1. Morning booked -> Full Day & Morning Not Available, Evening Available (no customer PII leaked)
    r_not_avail = client.get(
        f"/api/v1/public/availability/?hall={main.pk}&date={day.isoformat()}&start_time=09:00&end_time=21:00"
    )
    assert r_not_avail.status_code == 200
    data = r_not_avail.json()
    assert data["status"] == "not_available"
    assert data["status_label"] == "Not Available"
    assert data["available"] is False
    assert data["book_url"] == ""
    assert [s["slot"] for s in data["available_slots"]] == ["evening"]
    assert len(data["restrictions"]) == 1 and data["restrictions"][0]["slot"] == "morning"
    raw = r_not_avail.content.decode()
    for pii in ("Confidential VIP", "9898012345", "vip-secret@example.com", "Secret Villa 99", "Private staff note", "VIP confidential security"):
        assert pii not in raw

    # Evening on the same day is Available and returns Book This Hall link
    r_eve = client.get(
        f"/api/v1/public/availability/?hall={main.pk}&date={day.isoformat()}&start_time=14:00&end_time=22:00"
    )
    assert r_eve.status_code == 200
    eve_data = r_eve.json()
    assert eve_data["status"] == "available"
    assert eve_data["status_label"] == "Available"
    assert eve_data["available"] is True
    assert eve_data["slot"] == "evening"
    assert f"/portal/book/?hall={main.pk}&date={day.isoformat()}&start_time=14%3A00&end_time=22%3A00" == eve_data["book_url"]

    # 2. Mini hall on the same day is independently Available
    r_mini = client.get(
        f"/api/v1/public/availability/?hall={mini.pk}&date={day.isoformat()}&start_time=09:00&end_time=21:00"
    )
    assert r_mini.status_code == 200 and r_mini.json()["status"] == "available"

    # 3. Rejected booking does NOT block availability
    r_rej = client.get(
        f"/api/v1/public/availability/?hall={main.pk}&date={other_day.isoformat()}&start_time=09:00&end_time=21:00"
    )
    assert r_rej.status_code == 200 and r_rej.json()["status"] == "available"

    # 4. Blocked Date shows Blocked Date status
    r_blk = client.get(
        f"/api/v1/public/availability/?hall={main.pk}&date={blocked_day.isoformat()}&start_time=14:00&end_time=22:00"
    )
    assert r_blk.status_code == 200
    blk_data = r_blk.json()
    assert blk_data["status"] == "blocked"
    assert blk_data["status_label"] == "Blocked Date"
    assert blk_data["available"] is False
    assert "Annual maintenance" in blk_data["message"]

    # 5. Date, time, and inactive hall validation
    yesterday = (TODAY - dt.timedelta(days=1)).isoformat()
    assert client.get(f"/api/v1/public/availability/?hall={main.pk}&date={yesterday}&start_time=09:00&end_time=18:00").status_code == 400
    assert client.get(f"/api/v1/public/availability/?hall={main.pk}&date={day.isoformat()}&start_time=18:00&end_time=10:00").status_code == 400
    assert client.get(f"/api/v1/public/availability/?hall={inactive.pk}&date={day.isoformat()}&start_time=09:00&end_time=18:00").status_code == 400


def test_availability_page_ssr_and_customer_access(client, halls):
    main, _, _ = halls
    day = TODAY + dt.timedelta(days=16)

    # Public availability search page renders clean UI + search controls
    r = client.get("/availability/")
    assert r.status_code == 200
    html = r.content.decode()
    assert "Search Availability" in html
    assert "Anand Grand Hall" in html
    assert "Closed Hall" not in html

    # Query with available hall/date/time shows Available + Book This Hall link
    r_ok = client.get(f"/availability/?hall={main.pk}&date={day.isoformat()}&start_time=09:00&end_time=21:00")
    assert r_ok.status_code == 200
    ok_html = r_ok.content.decode()
    assert "Available" in ok_html
    assert "Book This Hall" in ok_html
    assert f"hall={main.pk}" in ok_html

    # Past date query shows validation error and never offers Book This Hall
    yesterday = (TODAY - dt.timedelta(days=1)).isoformat()
    r_past = client.get(f"/availability/?hall={main.pk}&date={yesterday}&start_time=09:00&end_time=21:00")
    assert r_past.status_code == 200
    past_html = r_past.content.decode()
    assert "Past dates cannot be booked" in past_html

    # Logged-in customer can also access availability page and API (CapabilityMiddleware permits public_*)
    cust_user = make_user(User.Role.CUSTOMER, "cust_avail", mobile="9876543211", email="c@example.com")
    client.force_login(cust_user)
    assert client.get("/availability/").status_code == 200
    assert client.get(
        f"/api/v1/public/availability/?hall={main.pk}&date={day.isoformat()}&start_time=09:00&end_time=21:00"
    ).status_code == 200


def test_customer_registration_book_this_hall_and_server_recheck(client, halls):
    main, _, _ = halls
    day = TODAY + dt.timedelta(days=18)
    book_url = f"/portal/book/?hall={main.pk}&date={day.isoformat()}&start_time=14:00&end_time=22:00"

    # Clicking Book This Hall while anonymous redirects cleanly to login
    anon_resp = client.get(book_url)
    assert anon_resp.status_code == 302 and "/accounts/login/" in anon_resp.url

    # Registering preserves ?next= and logs in as CUSTOMER, landing on prefilled booking request page
    reg_resp = client.post(
        f"/accounts/register/?next={quote(book_url, safe='')}",
        {
            "full_name": "Asha Patel",
            "mobile": "9876511111",
            "email": "asha@example.com",
            "password": "Strong!Pass99",
            "confirm_password": "Strong!Pass99",
        },
    )
    assert reg_resp.status_code == 302 and reg_resp.url == book_url
    user_obj = User.objects.get(mobile="9876511111")
    assert user_obj.is_customer and not user_obj.is_staff

    prefilled = client.get(book_url)
    assert prefilled.status_code == 200
    prefill_html = prefilled.content.decode()
    assert "Available" in prefill_html
    assert "14:00" in prefill_html and "22:00" in prefill_html

    # Submit customer booking request -> pending approval, hall lock invoked
    with patch.object(services, "_lock_halls", wraps=services._lock_halls) as lock_spy:
        submit_resp = client.post(
            book_url,
            {
                "hall": main.pk,
                "event_date": day.isoformat(),
                "start_time": "14:00",
                "end_time": "22:00",
                "event_type": Booking.EventType.ENGAGEMENT,
                "guests": 250,
                "customer_name": "Asha Patel",
                "customer_mobile": "9876511111",
                "customer_email": "asha@example.com",
                "additional_requirements": "Stage flower decor",
            },
        )
        assert lock_spy.called
    assert submit_resp.status_code == 302 and submit_resp.url == "/portal/"

    created = Booking.objects.get(customer__user=user_obj)
    assert created.status == Booking.Status.PENDING
    assert created.source == Booking.Source.CUSTOMER
    assert created.slot == Booking.Slot.EVENING
    assert "14:00" in created.additional_requirements and "Stage flower decor" in created.additional_requirements
    assert Notification.objects.filter(booking=created, recipient_type=Notification.RecipientType.ADMIN).exists()

    # Customer portal lists customer's own booking request
    portal_html = client.get("/portal/").content.decode()
    assert created.booking_code in portal_html
    assert "Pending approval" in portal_html

    # Customer cannot access admin dashboard or admin booking list
    assert client.get("/").status_code == 403
    assert client.get("/bookings/").status_code == 403

    # Simulate race condition: Customer B tries to book overlapping slot after opening the form
    cust_b = make_user(User.Role.CUSTOMER, "cust_b", mobile="9876522222", email="b@example.com")
    client.force_login(cust_b)
    race_resp = client.post(
        "/portal/book/",
        {
            "hall": main.pk,
            "event_date": day.isoformat(),
            "start_time": "09:00",
            "end_time": "21:00",
            "event_type": Booking.EventType.WEDDING,
            "guests": 200,
            "customer_name": "Customer B",
            "customer_mobile": "9876522222",
            "customer_email": "b@example.com",
        },
    )
    assert race_resp.status_code == 200
    assert Booking.objects.count() == 1
    race_html = race_resp.content.decode()
    assert "not available" in race_html.lower()
    assert "Asha Patel" not in race_html
    assert "9876511111" not in race_html

    # Customer B's portal does NOT show Customer A's booking
    portal_b_html = client.get("/portal/").content.decode()
    assert created.booking_code not in portal_b_html
    assert "Asha Patel" not in portal_b_html

    # Past date submission rejected on server
    past_resp = client.post(
        "/portal/book/",
        {
            "hall": main.pk,
            "event_date": (TODAY - dt.timedelta(days=2)).isoformat(),
            "start_time": "09:00",
            "end_time": "21:00",
            "event_type": Booking.EventType.WEDDING,
            "guests": 100,
            "customer_name": "Customer B",
            "customer_mobile": "9876522222",
            "customer_email": "b@example.com",
        },
    )
    assert past_resp.status_code == 200
    assert "Past dates cannot be booked" in past_resp.content.decode()
    assert Booking.objects.count() == 1
