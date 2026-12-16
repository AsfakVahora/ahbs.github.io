import datetime as dt
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings import services
from apps.bookings.models import BlockedDate, Booking, BookingLog
from apps.core.models import Notification
from apps.halls.models import Hall
from apps.workspace.models import AdminAudit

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
def setup_data():
    owner = make_user(User.Role.OWNER, "adm_owner")
    manager = make_user(User.Role.MANAGER, "adm_manager")
    staff = make_user(User.Role.STAFF, "adm_staff")
    cust_a = make_user(User.Role.CUSTOMER, "cust_a_notif", mobile="9876510001", email="cust_a@example.com")
    cust_b = make_user(User.Role.CUSTOMER, "cust_b_notif", mobile="9876510002", email="cust_b@example.com")
    hall = Hall.objects.create(
        name="Royal Hall",
        hall_type=Hall.HallType.WEDDING,
        location="Anand",
        capacity=500,
        rate=Decimal("75000.00"),
        colour="#0d9488",
        is_active=True,
    )
    return owner, manager, staff, cust_a, cust_b, hall


def _submit_request(cust_user, hall, day, *, start_time=dt.time(14, 0), end_time=dt.time(22, 0), name="Nisha Patel", mobile="9876510001", email="cust_a@example.com"):
    return services.submit_customer_booking(
        user=cust_user,
        hall=hall,
        event_type=Booking.EventType.WEDDING,
        start_date=day,
        end_date=day,
        slot=Booking.Slot.EVENING,
        guests=350,
        customer_name=name,
        customer_mobile=mobile,
        customer_email=email,
        additional_requirements="Floral mandap setup",
        start_time=start_time,
        end_time=end_time,
    )


def test_admin_notification_creation_duplicate_prevention_and_dashboard_visibility(client, setup_data):
    owner, _manager, staff, cust_a, _cust_b, hall = setup_data
    day = TODAY + dt.timedelta(days=20)
    booking = _submit_request(cust_a, hall, day)

    # Exactly 1 admin notification created; calling ensure_booking_request_notification again does not duplicate
    assert Notification.objects.filter(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
        is_read=False,
    ).count() == 1
    services.ensure_booking_request_notification(booking)
    assert Notification.objects.filter(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
    ).count() == 1

    # Owner dashboard & notifications reflect the pending request + full details
    client.force_login(owner)
    assert client.get("/notifications/count/").json() == {"count": 1}

    dash_html = client.get("/").content.decode()
    assert "Pending Booking Requests" in dash_html
    assert "Nisha Patel" in dash_html
    assert "9876510001" in dash_html
    assert "cust_a@example.com" in dash_html
    assert "Royal Hall" in dash_html
    assert day.strftime("%d/%m/%Y") in dash_html
    assert "14:00 – 22:00" in dash_html
    assert "Wedding" in dash_html
    assert "350" in dash_html
    assert "₹75,000" in dash_html
    assert booking.booking_code in dash_html
    assert f"/bookings/{booking.pk}/" in dash_html

    notif_html = client.get("/notifications/").content.decode()
    assert booking.booking_code in notif_html
    assert "Nisha Patel" in notif_html
    assert f"/bookings/{booking.pk}/" in notif_html

    # Opening detail page alone does NOT dismiss the pending request or mark notification read
    detail_html = client.get(f"/bookings/{booking.pk}/").content.decode()
    assert "Approve Booking" in detail_html and "Reject Booking" in detail_html
    assert "14:00 – 22:00" in detail_html
    assert "Floral mandap setup" in detail_html
    assert client.get("/notifications/count/").json() == {"count": 1}

    # Notifications REST API exposes pending request fields cleanly
    api = APIClient()
    api.force_authenticate(owner)
    api_data = api.get("/api/v1/notifications/").json()
    assert api_data["count"] == 1
    assert api_data["items"][0]["type"] == "booking_request"
    assert api_data["items"][0]["booking_code"] == booking.booking_code

    # Staff sees notification count and detail contact info, but NOT approve/reject buttons or money
    client.force_login(staff)
    staff_dash = client.get("/").content.decode()
    assert "Pending Booking Requests" in staff_dash and "Nisha Patel" in staff_dash
    assert "₹75,000" not in staff_dash
    staff_detail = client.get(f"/bookings/{booking.pk}/").content.decode()
    assert "Approve Booking" not in staff_detail and "Reject Booking" not in staff_detail


def test_admin_approval_workflow_updates_status_logs_clears_bell_and_notifies_customer(client, setup_data):
    _owner, manager, _staff, cust_a, cust_b, hall = setup_data
    day = TODAY + dt.timedelta(days=25)
    booking = _submit_request(cust_a, hall, day)

    client.force_login(manager)
    resp = client.post(f"/bookings/{booking.pk}/approve/")
    assert resp.status_code == 302 and resp.url == f"/bookings/{booking.pk}/"

    booking.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
    assert booking.reviewed_by == manager
    assert booking.reviewed_at is not None

    # Admin notification marked read & bell count drops to 0
    admin_notif = Notification.objects.get(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
    )
    assert admin_notif.is_read is True and admin_notif.read_at is not None
    assert client.get("/notifications/count/").json() == {"count": 0}
    assert "No pending customer booking requests right now" in client.get("/").content.decode()

    # BookingLog & AdminAudit created
    assert BookingLog.objects.filter(booking=booking, action=BookingLog.Action.APPROVED, user=manager).exists()
    assert AdminAudit.objects.filter(action="Booking approved", subject=booking.booking_code).exists()

    # Customer notification created once and visible on Customer A's portal, hidden from Customer B
    assert Notification.objects.filter(
        recipient_user=cust_a,
        recipient_type=Notification.RecipientType.CUSTOMER,
        kind=Notification.Kind.BOOKING_APPROVED,
        booking=booking,
    ).count() == 1
    client.force_login(cust_a)
    portal_a = client.get("/portal/").content.decode()
    assert booking.booking_code in portal_a
    assert "Confirmed" in portal_a
    assert "has been approved" in portal_a

    client.force_login(cust_b)
    portal_b = client.get("/portal/").content.decode()
    assert booking.booking_code not in portal_b
    assert "Nisha Patel" not in portal_b


def test_admin_rejection_workflow_frees_slot_clears_bell_and_notifies_customer(client, setup_data):
    owner, _manager, _staff, cust_a, cust_b, hall = setup_data
    day = TODAY + dt.timedelta(days=28)
    booking = _submit_request(cust_a, hall, day)

    client.force_login(owner)
    resp = client.post(f"/bookings/{booking.pk}/reject/", {"reason": "Hall maintenance scheduled later"})
    assert resp.status_code == 302 and resp.url == f"/bookings/{booking.pk}/"

    booking.refresh_from_db()
    assert booking.status == Booking.Status.REJECTED
    assert booking.rejection_reason == "Hall maintenance scheduled later"
    assert booking.reviewed_by == owner

    # Admin notification marked read & bell cleared
    admin_notif = Notification.objects.get(
        recipient_type=Notification.RecipientType.ADMIN,
        kind=Notification.Kind.BOOKING_REQUESTED,
        booking=booking,
    )
    assert admin_notif.is_read is True
    assert client.get("/notifications/count/").json() == {"count": 0}

    # Customer notified of rejection with reason
    assert BookingLog.objects.filter(booking=booking, action=BookingLog.Action.REJECTED).exists()
    assert Notification.objects.filter(
        recipient_user=cust_a,
        recipient_type=Notification.RecipientType.CUSTOMER,
        kind=Notification.Kind.BOOKING_REJECTED,
        booking=booking,
    ).exists()

    # Rejected slot is now available for Customer B again
    avail = services.check_hall_availability(
        hall=hall, event_date=day, start_time=dt.time(14, 0), end_time=dt.time(22, 0)
    )
    assert avail["available"] is True


def test_unauthorized_approval_and_rejection_blocked(client, setup_data):
    owner, manager, staff, cust_a, cust_b, hall = setup_data
    day = TODAY + dt.timedelta(days=30)
    booking = _submit_request(cust_a, hall, day)

    # Customers and Staff cannot approve or reject via web views
    for actor in (cust_a, cust_b, staff):
        client.force_login(actor)
        assert client.post(f"/bookings/{booking.pk}/approve/").status_code == 403
        assert client.post(f"/bookings/{booking.pk}/reject/", {"reason": "No"}).status_code == 403

    # Customers and Staff cannot approve or reject via DRF API
    for actor in (cust_a, staff):
        api = APIClient()
        api.force_authenticate(actor)
        assert api.post(f"/api/v1/bookings/{booking.pk}/approve/").status_code == 403
        assert api.post(f"/api/v1/bookings/{booking.pk}/reject/").status_code == 403

    # Manager with revoked bookings_edit capability is blocked too
    manager.access_rules = {"bookings_edit": False}
    manager.save(update_fields=["access_rules"])
    client.force_login(manager)
    assert client.post(f"/bookings/{booking.pk}/approve/").status_code == 403
    assert client.post(f"/bookings/{booking.pk}/reject/").status_code == 403

    booking.refresh_from_db()
    assert booking.status == Booking.Status.PENDING

    # Re-enable manager capability -> API approval succeeds cleanly
    manager.access_rules = {}
    manager.save(update_fields=["access_rules"])
    api = APIClient()
    api.force_authenticate(manager)
    ok = api.post(f"/api/v1/bookings/{booking.pk}/approve/")
    assert ok.status_code == 200
    booking.refresh_from_db()
    assert booking.status == Booking.Status.CONFIRMED
