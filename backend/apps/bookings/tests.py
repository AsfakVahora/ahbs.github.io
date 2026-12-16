import datetime as dt
from decimal import Decimal
import pytest
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import Booking, BookingLog
from apps.halls.models import Hall
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()


def user(role): return User.objects.create_user(username=role, password="x", role=role, language="en")
@pytest.fixture
def hall(): return Hall.objects.create(name="Anand Hall", colour="#0d9488")
@pytest.fixture
def owner(client): u = user("owner"); client.force_login(u); return u


def form_data(hall, day=None, **kw):
    d = (day or TODAY + dt.timedelta(days=10)).isoformat()
    base = {"customer_name": "Ramesh Patel", "customer_mobile": "9876543210", "hall": hall.id, "event_type": "wedding",
            "start_date": d, "end_date": d, "slot": "full", "guests": 300, "total_rent": "100000", "discount": "0",
            "advance": "25000", "advance_mode": "upi", "status": "confirmed"}
    base.update(kw)
    return base


# ---------- website views ----------
def test_create_booking_with_advance(client, owner, hall):
    r = client.post("/bookings/new/", form_data(hall))
    assert r.status_code == 302
    b = Booking.objects.get()
    assert b.customer.mobile == "9876543210" and b.paid_total == 25000 and b.balance == 75000
    assert Payment.objects.get().receipt_no.startswith("HB-")
    assert b.logs.filter(action="created").exists()

def test_double_booking_rejected_in_form(client, owner, hall):
    client.post("/bookings/new/", form_data(hall))
    r = client.post("/bookings/new/", form_data(hall, customer_mobile="9876500000", customer_name="Other"))
    assert r.status_code == 200 and Booking.objects.count() == 1
    assert "already booked" in r.content.decode()

def test_invalid_mobile_and_overadvance(client, owner, hall):
    assert client.post("/bookings/new/", form_data(hall, customer_mobile="123")).status_code == 200
    assert client.post("/bookings/new/", form_data(hall, advance="999999")).status_code == 200
    assert Booking.objects.count() == 0

def test_edit_logs_changes(client, owner, hall):
    client.post("/bookings/new/", form_data(hall))
    b = Booking.objects.get()
    r = client.post(f"/bookings/{b.pk}/edit/", form_data(hall, guests=450, advance="", advance_mode=""))
    assert r.status_code == 302
    b.refresh_from_db(); assert b.guests == 450
    assert "guests" in b.logs.filter(action="updated").first().details

def test_list_search_and_filters(client, owner, hall):
    client.post("/bookings/new/", form_data(hall))
    assert "Ramesh" in client.get("/bookings/?q=ramesh").content.decode()
    assert "Ramesh" in client.get("/bookings/?q=98765").content.decode()
    ds = (TODAY + dt.timedelta(days=10)).strftime("%d/%m/%Y")
    assert "Ramesh" in client.get(f"/bookings/?q={ds}").content.decode()
    assert "Ramesh" in client.get("/bookings/?pay=partial").content.decode()
    assert "Ramesh" not in client.get("/bookings/?pay=paid").content.decode()
    assert "Ramesh" not in client.get("/bookings/?pay=pending").content.decode()
    assert "Ramesh" not in client.get("/bookings/?q=nobody").content.decode()

def test_payment_flow_and_overpayment(client, owner, hall):
    client.post("/bookings/new/", form_data(hall))
    b = Booking.objects.get()
    client.post(f"/bookings/{b.pk}/payments/add/", {"kind": "payment", "amount": "75000", "date": TODAY.isoformat(), "mode": "cash"})
    assert b.payment_status == "paid"
    client.post(f"/bookings/{b.pk}/payments/add/", {"kind": "payment", "amount": "1", "date": TODAY.isoformat(), "mode": "cash"})
    assert b.payments.count() == 2  # overpayment rejected

def test_cancel_frees_slot_and_delete_is_soft(client, owner, hall):
    client.post("/bookings/new/", form_data(hall))
    b = Booking.objects.get()
    client.post(f"/bookings/{b.pk}/cancel/")
    assert client.post("/bookings/new/", form_data(hall, customer_mobile="9876500009", advance="")).status_code == 302
    client.post(f"/bookings/{b.pk}/delete/")
    assert Booking.all_objects.filter(pk=b.pk, is_deleted=True).exists()
    assert client.get(f"/bookings/{b.pk}/").status_code == 404

def test_staff_permissions(client, hall):
    client.force_login(user("staff"))
    assert client.post("/bookings/new/", form_data(hall)).status_code == 302   # staff can add
    b = Booking.objects.get()
    assert client.post(f"/bookings/{b.pk}/delete/").status_code == 403         # but not delete
    assert client.post(f"/bookings/{b.pk}/cancel/").status_code == 403
    p = Payment.objects.get()
    assert client.post(f"/payments/{p.pk}/delete/").status_code == 403
    html = client.get("/").content.decode()
    assert "Pending balance" not in html                                        # no money stats for staff

def test_pages_render(client, owner, hall):
    client.post("/bookings/new/", form_data(hall))
    b = Booking.objects.get()
    for url in ("/", "/calendar/", "/bookings/", "/bookings/new/", f"/bookings/{b.pk}/", f"/bookings/{b.pk}/edit/"):
        assert client.get(url).status_code == 200, url
    assert "₹75,000" in client.get(f"/bookings/{b.pk}/").content.decode()
    assert "Pending balance" in client.get("/").content.decode()

def test_login_required(client):
    for url in ("/", "/bookings/", "/calendar/"):
        assert client.get(url).status_code == 302


# ---------- API ----------
def api(role="manager"):
    c = APIClient(); c.force_authenticate(user(role)); return c

def test_api_booking_create_and_double_booking(hall):
    c = api()
    payload = form_data(hall, advance="10000"); payload["hall"] = hall.id
    r = c.post("/api/v1/bookings/", payload, format="json")
    assert r.status_code == 201, r.data
    assert r.data["paid"] == Decimal("10000") and r.data["payment_status"] == "partial"
    r2 = c.post("/api/v1/bookings/", payload, format="json")
    assert r2.status_code == 400 and "error" in r2.data

def test_api_payment_overpay_and_delete_permission(hall):
    c = api("manager")
    payload = form_data(hall); payload.pop("advance"); payload.pop("advance_mode")
    b = c.post("/api/v1/bookings/", payload, format="json").data
    ok = c.post("/api/v1/payments/", {"booking": b["id"], "amount": "5000", "mode": "cash"}, format="json")
    assert ok.status_code == 201 and ok.data["receipt_no"]
    bad = c.post("/api/v1/payments/", {"booking": b["id"], "amount": "999999", "mode": "cash"}, format="json")
    assert bad.status_code == 400
    staff = api("staff")
    assert staff.delete(f"/api/v1/payments/{ok.data['id']}/").status_code == 403
    assert staff.delete(f"/api/v1/bookings/{b['id']}/").status_code == 403
    assert c.delete(f"/api/v1/bookings/{b['id']}/").status_code == 204

def test_api_filters_calendar_dashboard(hall):
    c = api("owner")
    c.post("/api/v1/bookings/", form_data(hall), format="json")
    assert c.get("/api/v1/bookings/?search=ramesh").data["count"] == 1
    assert c.get(f"/api/v1/bookings/?status=cancelled").data["count"] == 0
    month = (TODAY + dt.timedelta(days=10)).strftime("%Y-%m")
    cal = c.get(f"/api/v1/calendar/?month={month}").data
    assert len(cal["bookings"]) == 1 and cal["bookings"][0]["colour"] == "#0d9488"
    d = c.get("/api/v1/dashboard/").data
    assert Decimal(str(d["pending_total"])) == 75000
    assert "pending_total" not in api("staff").get("/api/v1/dashboard/").data
