import datetime as dt
import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings import services
from apps.bookings.models import BlockedDate, Booking, BookingLog, Customer
from apps.core import backup
from apps.core.models import Notification
from apps.halls.models import Hall, HallImage
from apps.payments.models import Payment
from apps.workspace.models import AdminAudit

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make_user(role, username=None, **kwargs):
    return User.objects.create_user(
        username=username or f"{role}_user",
        password="Strong!Pass99",
        role=role,
        language="en",
        **kwargs,
    )


@pytest.fixture
def hall():
    return Hall.objects.create(
        name="Anand Grand Hall",
        hall_type=Hall.HallType.WEDDING,
        location="Anand, Gujarat",
        description="Main AC banquet hall with dining area.",
        facilities=["AC", "Parking", "Stage", "Dining Hall"],
        capacity=600,
        rate=Decimal("75000.00"),
        colour="#0d9488",
    )


def test_customer_role_helpers_and_staff_flag():
    cust = make_user(User.Role.CUSTOMER, username="cust1", email="c1@example.com", is_staff=True)
    cust.refresh_from_db()
    assert cust.is_customer is True
    assert cust.is_hall_staff is False
    assert cust.is_owner is False
    assert cust.is_manager_or_above is False
    assert cust.is_staff is False
    assert cust.email_verified is False
    assert cust.can_access("bookings_view") is False
    assert cust.can_access("bookings_create") is False

    staff = make_user(User.Role.STAFF, username="staff1")
    assert staff.is_hall_staff is True
    assert staff.is_customer is False
    assert staff.can_access("bookings_view") is True


def test_customer_profile_optional_user_link_and_walkin_preserved():
    walkin = Customer.objects.create(name="Walk In Guest", mobile="9876543210")
    assert walkin.user is None and walkin.email == ""

    u = make_user(User.Role.CUSTOMER, username="cust_link", email="guest@example.com")
    registered = Customer.objects.create(user=u, name="Registered Guest", mobile="9876543211", email="guest@example.com")
    assert registered.user == u
    assert u.customer_profile == registered


def test_hall_extended_fields_and_gallery_ordering(settings, tmp_path, hall):
    settings.MEDIA_ROOT = tmp_path
    assert hall.hall_type == Hall.HallType.WEDDING
    assert hall.location == "Anand, Gujarat"
    assert "Parking" in hall.facilities

    img2 = HallImage(hall=hall, caption="Stage", sort_order=2, is_primary=False)
    img2.image.save("stage.png", ContentFile(PNG), save=True)
    img1 = HallImage(hall=hall, caption="Front", sort_order=1, is_primary=True)
    img1.image.save("front.png", ContentFile(PNG), save=True)

    ordered = list(hall.images.all())
    assert ordered == [img1, img2]


def test_booking_code_generation_and_soft_delete_uniqueness(hall):
    cust = Customer.objects.create(name="Ramesh", mobile="9876543210")
    d1 = TODAY + dt.timedelta(days=10)
    d2 = TODAY + dt.timedelta(days=11)
    b1 = Booking.objects.create(customer=cust, hall=hall, start_date=d1, end_date=d1, total_rent=50000)
    assert b1.booking_code == f"AHBS-{d1.year}-0001"
    b1.delete()  # soft delete

    b2 = Booking.objects.create(customer=cust, hall=hall, start_date=d2, end_date=d2, total_rent=50000)
    assert b2.booking_code == f"AHBS-{d2.year}-0002"
    assert b2.booking_code != b1.booking_code


def test_blocked_date_blocks_bookings_and_allows_non_clashing_slot(hall):
    owner = make_user(User.Role.OWNER, username="owner_blk")
    cust = Customer.objects.create(name="Meera", mobile="9876543210")
    day = TODAY + dt.timedelta(days=15)

    BlockedDate.objects.create(hall=hall, start_date=day, end_date=day, slot=Booking.Slot.MORNING, reason="Maintenance", created_by=owner)

    with pytest.raises(ValidationError):
        Booking.objects.create(customer=cust, hall=hall, start_date=day, end_date=day, slot=Booking.Slot.MORNING, total_rent=50000)
    with pytest.raises(ValidationError):
        Booking.objects.create(customer=cust, hall=hall, start_date=day, end_date=day, slot=Booking.Slot.FULL, total_rent=50000)

    evening_booking = Booking.objects.create(customer=cust, hall=hall, start_date=day, end_date=day, slot=Booking.Slot.EVENING, total_rent=40000)
    assert evening_booking.pk is not None

    with pytest.raises(ValidationError):
        BlockedDate.objects.create(hall=hall, start_date=day, end_date=day, slot=Booking.Slot.EVENING, reason="Conflict")


def test_customer_booking_request_approval_and_rejection_workflow(hall):
    cust_user = make_user(User.Role.CUSTOMER, username="cust_req", email="cust@example.com")
    other_cust = make_user(User.Role.CUSTOMER, username="cust_other", email="other@example.com")
    manager = make_user(User.Role.MANAGER, username="mgr_rev")
    day1 = TODAY + dt.timedelta(days=20)
    day2 = TODAY + dt.timedelta(days=22)

    req = services.submit_customer_booking(
        user=cust_user,
        hall=hall,
        event_type=Booking.EventType.WEDDING,
        start_date=day1,
        end_date=day1,
        slot=Booking.Slot.FULL,
        guests=450,
        customer_name="Priya Shah",
        customer_mobile="9876500001",
        customer_email="cust@example.com",
        additional_requirements="Extra stage lighting",
    )
    assert req.status == Booking.Status.PENDING
    assert req.source == Booking.Source.CUSTOMER
    assert req.total_rent == hall.rate
    assert req.booking_code.startswith(f"AHBS-{day1.year}-")
    assert BookingLog.objects.filter(booking=req, action=BookingLog.Action.REQUESTED).exists()
    assert Notification.objects.filter(booking=req, recipient_type=Notification.RecipientType.ADMIN, kind=Notification.Kind.BOOKING_REQUESTED).exists()

    # Overlapping customer booking request on the same hall/date/slot is blocked
    with pytest.raises(ValidationError):
        services.submit_customer_booking(
            user=other_cust,
            hall=hall,
            event_type=Booking.EventType.RECEPTION,
            start_date=day1,
            end_date=day1,
            slot=Booking.Slot.MORNING,
            guests=200,
            customer_name="Other Guest",
            customer_mobile="9876500002",
            customer_email="other@example.com",
        )

    # Customer cannot hijack another customer's mobile profile
    with pytest.raises(ValidationError):
        services.submit_customer_booking(
            user=other_cust,
            hall=hall,
            event_type=Booking.EventType.BIRTHDAY,
            start_date=day2,
            end_date=day2,
            slot=Booking.Slot.EVENING,
            guests=100,
            customer_name="Spoof",
            customer_mobile="9876500001",
            customer_email="other@example.com",
        )

    # Customers cannot approve their own booking
    with pytest.raises(ValidationError):
        services.approve_booking(req, admin_user=cust_user)

    # Manager approves pending request -> status confirmed, audit + customer notification created
    approved = services.approve_booking(req, admin_user=manager, discount=Decimal("5000.00"))
    assert approved.status == Booking.Status.CONFIRMED
    assert approved.reviewed_by == manager
    assert approved.reviewed_at is not None
    assert approved.discount == Decimal("5000.00")
    assert BookingLog.objects.filter(booking=approved, action=BookingLog.Action.APPROVED).exists()
    assert AdminAudit.objects.filter(action="Booking approved", subject=approved.booking_code).exists()
    assert Notification.objects.filter(
        booking=approved, recipient_user=cust_user, recipient_type=Notification.RecipientType.CUSTOMER, kind=Notification.Kind.BOOKING_APPROVED
    ).exists()

    # Pending request #2 rejected -> frees the slot for a new booking
    req2 = services.submit_customer_booking(
        user=other_cust,
        hall=hall,
        event_type=Booking.EventType.ENGAGEMENT,
        start_date=day2,
        end_date=day2,
        slot=Booking.Slot.FULL,
        guests=250,
        customer_name="Kiran Patel",
        customer_mobile="9876500002",
        customer_email="other@example.com",
    )
    rejected = services.reject_booking(req2, admin_user=manager, reason="Private event conflict")
    assert rejected.status == Booking.Status.REJECTED
    assert rejected.rejection_reason == "Private event conflict"
    assert BookingLog.objects.filter(booking=rejected, action=BookingLog.Action.REJECTED).exists()
    assert Notification.objects.filter(
        booking=rejected, recipient_user=other_cust, recipient_type=Notification.RecipientType.CUSTOMER, kind=Notification.Kind.BOOKING_REJECTED
    ).exists()

    # Slot on day2 is now free again
    new_req = services.submit_customer_booking(
        user=cust_user,
        hall=hall,
        event_type=Booking.EventType.BIRTHDAY,
        start_date=day2,
        end_date=day2,
        slot=Booking.Slot.FULL,
        guests=150,
        customer_name="Priya Shah",
        customer_mobile="9876500001",
        customer_email="cust@example.com",
    )
    assert new_req.status == Booking.Status.PENDING


def test_approve_booking_rechecks_blocked_dates_and_exclusion_constraint_translation(hall):
    cust_user = make_user(User.Role.CUSTOMER, username="cust_recheck")
    manager = make_user(User.Role.MANAGER, username="mgr_recheck")
    day = TODAY + dt.timedelta(days=25)

    req = services.submit_customer_booking(
        user=cust_user,
        hall=hall,
        event_type=Booking.EventType.WEDDING,
        start_date=day,
        end_date=day,
        slot=Booking.Slot.FULL,
        guests=300,
        customer_name="Neha",
        customer_mobile="9876500010",
        customer_email="neha@example.com",
    )
    # Simulate a blocked date created via raw bulk_create bypassing clean()
    BlockedDate.objects.bulk_create([
        BlockedDate(hall=hall, start_date=day, end_date=day, slot=Booking.Slot.FULL, reason="Emergency repair")
    ])
    with pytest.raises(ValidationError):
        services.approve_booking(req, admin_user=manager)

    # Verify PostgreSQL exclusion constraint IntegrityError translates to ValidationError
    BlockedDate.objects.all().delete()
    with patch.object(Booking, "save", side_effect=IntegrityError("booking_no_overlapping_active_slot")):
        with pytest.raises(ValidationError):
            services._save_booking_checked(req)


def test_receipt_number_uniqueness_and_collision_retry(hall):
    cust = Customer.objects.create(name="Amit", mobile="9876543299")
    b1 = Booking.objects.create(customer=cust, hall=hall, start_date=TODAY + dt.timedelta(days=30), end_date=TODAY + dt.timedelta(days=30), total_rent=100000)
    b2 = Booking.objects.create(customer=cust, hall=hall, start_date=TODAY + dt.timedelta(days=31), end_date=TODAY + dt.timedelta(days=31), total_rent=100000)

    p1 = Payment.objects.create(booking=b1, amount=Decimal("10000"), date=TODAY)
    # Simulate next_receipt_no returning a colliding receipt number on the first attempt
    orig_next = Payment.next_receipt_no
    calls = {"n": 0}

    def colliding_next(year, offset=0):
        calls["n"] += 1
        if calls["n"] == 1:
            return p1.receipt_no
        return orig_next(year, offset=offset)

    with patch.object(Payment, "next_receipt_no", side_effect=colliding_next):
        p2 = Payment.objects.create(booking=b2, amount=Decimal("15000"), date=TODAY)

    assert p2.receipt_no != p1.receipt_no
    assert p2.receipt_no.startswith(f"HB-{TODAY.year}-")


def test_customer_blocked_from_admin_pages_apis_and_pin_lock(client, settings, tmp_path, hall):
    settings.MEDIA_ROOT = tmp_path
    cust_user = make_user(User.Role.CUSTOMER, username="cust_iso", email="iso@example.com")
    cust_user.pin_hash = "dummy"
    cust_user.save(update_fields=["pin_hash"])

    cust = Customer.objects.create(name="Someone", mobile="9876543288")
    b = Booking.objects.create(customer=cust, hall=hall, start_date=TODAY + dt.timedelta(days=40), end_date=TODAY + dt.timedelta(days=40), total_rent=50000)
    p = Payment.objects.create(booking=b, amount=Decimal("10000"), date=TODAY)

    hall.photo.save("hall.png", ContentFile(PNG), save=True)
    from apps.expenses.models import Expense, ExpenseCategory
    cat = ExpenseCategory.objects.first() or ExpenseCategory.objects.create(name="Misc")
    exp = Expense.objects.create(category=cat, amount=100)
    exp.bill.save("bill.png", ContentFile(PNG), save=True)

    client.force_login(cust_user)

    admin_paths = [
        "/",
        "/bookings/",
        "/bookings/new/",
        f"/bookings/{b.pk}/",
        "/calendar/",
        "/expenses/",
        "/reports/",
        "/halls/",
        "/users/",
        "/backup/",
        "/settings/",
        "/insights/",
        "/social/",
        "/team/",
        "/audit/",
        "/notifications/",
        "/notifications/count/",
        "/accounts/pin/",
        f"/payments/{p.pk}/receipt/",
        f"/payments/{p.pk}/receipt.pdf",
        "/" + exp.bill.url.lstrip("/"),
    ]
    for path in admin_paths:
        resp = client.get(path)
        assert resp.status_code == 403, f"Expected 403 for customer on {path}, got {resp.status_code}"

    # Hall photos remain accessible for authenticated customers
    assert client.get("/" + hall.photo.url.lstrip("/")).status_code == 200

    api = APIClient()
    api.force_authenticate(cust_user)
    for api_path in [
        "/api/v1/auth/me/",
        "/api/v1/bookings/",
        "/api/v1/payments/",
        "/api/v1/customers/",
        "/api/v1/halls/",
        "/api/v1/calendar/",
        "/api/v1/dashboard/",
        "/api/v1/notifications/",
        "/api/v1/users/",
        "/api/v1/expenses/",
        "/api/v1/reports/summary/",
    ]:
        resp = api.get(api_path)
        assert resp.status_code == 403, f"Expected 403 for customer on {api_path}, got {resp.status_code}"


def test_backup_roundtrip_preserves_new_step1_models(hall):
    owner = make_user(User.Role.OWNER, username="owner_bak")
    cust_user = make_user(User.Role.CUSTOMER, username="cust_bak", email="bak@example.com")
    day = TODAY + dt.timedelta(days=50)

    req = services.submit_customer_booking(
        user=cust_user,
        hall=hall,
        event_type=Booking.EventType.WEDDING,
        start_date=day,
        end_date=day,
        slot=Booking.Slot.FULL,
        guests=200,
        customer_name="Backup Guest",
        customer_mobile="9876543277",
        customer_email="bak@example.com",
    )
    services.approve_booking(req, admin_user=owner)
    BlockedDate.objects.create(
        hall=hall,
        start_date=day + dt.timedelta(days=2),
        end_date=day + dt.timedelta(days=2),
        slot=Booking.Slot.MORNING,
        reason="Cleaning",
        created_by=owner,
    )

    raw = backup.backup_bytes()
    counts = backup.restore_backup(backup.parse_and_validate(raw))
    assert counts["bookings.booking"] == 1
    assert counts["bookings.blockeddate"] == 1
    assert counts["core.notification"] >= 2
    restored = Booking.objects.get()
    assert restored.booking_code == req.booking_code
    assert restored.reviewed_by == owner
    assert restored.customer.user == cust_user


def test_blocked_date_service_locks_hall_and_prevents_concurrent_overlap(hall):
    cust_user = make_user(User.Role.CUSTOMER, username="cust_blk_srv", email="cblk@example.com")
    manager = make_user(User.Role.MANAGER, username="mgr_blk_srv")
    day = TODAY + dt.timedelta(days=55)

    with pytest.raises(ValidationError):
        services.create_blocked_date(hall=hall, start_date=day, reason="Unauthorized", user=cust_user)

    with patch.object(services, "_lock_halls", wraps=services._lock_halls) as lock_spy:
        blk = services.create_blocked_date(hall=hall, start_date=day, slot=Booking.Slot.FULL, reason="Renovation", user=manager)
        assert lock_spy.called
    assert AdminAudit.objects.filter(action="Hall date blocked", subject=hall.name).exists()

    # Once blocked, customer booking request for that hall/date fails
    with pytest.raises(ValidationError):
        services.submit_customer_booking(
            user=cust_user, hall=hall, event_type=Booking.EventType.WEDDING,
            start_date=day, end_date=day, slot=Booking.Slot.MORNING,
            guests=100, customer_name="A", customer_mobile="9876500111", customer_email="cblk@example.com",
        )

    # Unblocking frees the date again
    services.unblock_date(blk, user=manager)
    assert AdminAudit.objects.filter(action="Hall date unblocked", subject=hall.name).exists()
    booking = services.submit_customer_booking(
        user=cust_user, hall=hall, event_type=Booking.EventType.WEDDING,
        start_date=day, end_date=day, slot=Booking.Slot.MORNING,
        guests=100, customer_name="A", customer_mobile="9876500111", customer_email="cblk@example.com",
    )
    assert booking.status == Booking.Status.PENDING

    # Attempting to block an already-booked slot fails atomically
    with pytest.raises(ValidationError):
        services.create_blocked_date(hall=hall, start_date=day, slot=Booking.Slot.FULL, reason="Too late", user=manager)

    # Direct BlockedDate.save() also executes inside transaction with Hall row lock
    with patch.object(Hall.objects, "select_for_update", wraps=Hall.objects.select_for_update) as select_for_update_spy:
        BlockedDate(hall=hall, start_date=day + dt.timedelta(days=5), end_date=day + dt.timedelta(days=5), slot=Booking.Slot.FULL).save()
        assert select_for_update_spy.called


def test_login_rate_limit_blocks_xff_spoofing_and_supports_trusted_proxy(client, settings):
    make_user(User.Role.OWNER, username="rate_owner")
    cache.clear()
    try:
        # Untrusted proxy mode (TRUSTED_PROXY_COUNT=0): spoofed X-Forwarded-For cannot bypass limit
        with override_settings(TRUSTED_PROXY_COUNT=0, LOGIN_MAX_ATTEMPTS=3):
            for i in range(3):
                r = client.post(
                    "/accounts/login/",
                    {"username": "rate_owner", "password": "wrong"},
                    REMOTE_ADDR="203.0.113.10",
                    HTTP_X_FORWARDED_FOR=f"1.2.3.{i}",
                )
                assert r.status_code == 200
            blocked = client.post(
                "/accounts/login/",
                {"username": "rate_owner", "password": "wrong"},
                REMOTE_ADDR="203.0.113.10",
                HTTP_X_FORWARDED_FOR="9.9.9.9",
            )
            assert blocked.status_code == 429

        cache.clear()
        # Trusted proxy mode (TRUSTED_PROXY_COUNT=1): uses rightmost proxy-appended IP, ignores spoofed left IP
        with override_settings(TRUSTED_PROXY_COUNT=1, LOGIN_MAX_ATTEMPTS=3):
            for i in range(3):
                r = client.post(
                    "/accounts/login/",
                    {"username": "rate_owner", "password": "wrong"},
                    REMOTE_ADDR="10.0.0.1",
                    HTTP_X_FORWARDED_FOR=f"8.8.8.{i}, 198.51.100.77",
                )
                assert r.status_code == 200
            blocked = client.post(
                "/accounts/login/",
                {"username": "rate_owner", "password": "wrong"},
                REMOTE_ADDR="10.0.0.1",
                HTTP_X_FORWARDED_FOR="7.7.7.7, 198.51.100.77",
            )
            assert blocked.status_code == 429
            # Different real client behind same proxy is unaffected, and valid login clears counter
            other_ok = client.post(
                "/accounts/login/",
                {"username": "rate_owner", "password": "Strong!Pass99"},
                REMOTE_ADDR="10.0.0.1",
                HTTP_X_FORWARDED_FOR="198.51.100.88",
            )
            assert other_ok.status_code == 302
    finally:
        cache.clear()


def test_login_rate_limit_works_with_shared_database_cache(client):
    make_user(User.Role.OWNER, username="db_cache_owner")
    with override_settings(
        TRUSTED_PROXY_COUNT=0,
        LOGIN_MAX_ATTEMPTS=3,
        CACHES={"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "ahbs_cache"}},
    ):
        cache.clear()
        try:
            for _ in range(3):
                r = client.post("/accounts/login/", {"username": "db_cache_owner", "password": "wrong"}, REMOTE_ADDR="192.0.2.50")
                assert r.status_code == 200
            blocked = client.post("/accounts/login/", {"username": "db_cache_owner", "password": "wrong"}, REMOTE_ADDR="192.0.2.50")
            assert blocked.status_code == 429
        finally:
            cache.clear()
