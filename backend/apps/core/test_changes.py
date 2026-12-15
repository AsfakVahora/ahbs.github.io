"""Tests for the owner's change requests: email reset, PIN, receipts on WhatsApp, calendar, yearly profit, refund history, discount %, UPI QR."""
import datetime as dt
import re
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlparse
import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import BlockedDate, Booking, BookingLog, Customer
from apps.core.models import BusinessProfile
from apps.core.services import dashboard_stats
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()


def user(role, **kw): return User.objects.create_user(username=role, password="Str0ng!pass99", role=role, language="en", **kw)


@pytest.fixture
def hall(): return Hall.objects.create(name="Anand Hall")


def form(hall, **kw):
    d = (TODAY + dt.timedelta(days=9)).isoformat()
    base = {"customer_name": "Abc", "customer_mobile": "9876543210", "customer_language": "gu", "hall": hall.id, "event_type": "wedding",
            "start_date": d, "end_date": d, "slot": "full", "guests": 100, "total_rent": "500000", "discount": "", "discount_percent": "",
            "advance": "", "advance_mode": "cash", "status": "confirmed"}
    base.update(kw); return base


# ---------- email password reset ----------
def test_password_reset_sends_email_with_working_link(client):
    user("owner", email="owner@example.com")
    r = client.post("/accounts/password-reset/", {"email": "owner@example.com"})
    assert r.status_code == 302 and r.url.endswith("/accounts/password-reset/done/")
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["owner@example.com"]
    link = re.search(r"https?://\S+/accounts/reset/\S+/", mail.outbox[0].body).group(0)
    path = urlparse(link).path
    page = client.get(path, follow=True)
    assert page.status_code == 200 and "new_password1" in page.content.decode()
    done = client.post(page.request["PATH_INFO"], {"new_password1": "Another!pass77", "new_password2": "Another!pass77"})
    assert done.status_code == 302 and User.objects.get(username="owner").check_password("Another!pass77")
    assert client.post("/accounts/login/", {"username": "owner", "password": "Another!pass77"}).status_code == 302

def test_password_reset_unknown_or_missing_email_sends_nothing(client):
    user("owner")                                                      # user has no email saved
    for email in ("nobody@example.com", ""):
        client.post("/accounts/password-reset/", {"email": email})
    assert len(mail.outbox) == 0
    assert "Forgot password" in client.get("/accounts/login/").content.decode()

def test_owner_can_save_email_for_user(client):
    owner = user("owner"); client.force_login(owner)
    r = client.post("/users/new/", {"username": "ravi", "email": "ravi@example.com", "role": "staff", "language": "gu", "is_active": "on", "password": "Str0ng!pass99"})
    assert r.status_code == 302 and User.objects.get(username="ravi").email == "ravi@example.com"


# ---------- PIN ----------
def test_set_change_remove_pin_and_lock_now(client):
    u = user("manager"); client.force_login(u)
    assert "What is this PIN for?" in client.get("/accounts/pin/").content.decode()
    assert client.post("/accounts/pin/", {"pin": "1234"}).status_code == 302
    u.refresh_from_db(); assert u.check_pin("1234")
    assert "Lock now" in client.get("/").content.decode()
    # changing needs the current PIN
    client.post("/accounts/pin/", {"pin": "5555", "current_pin": "0000"}); u.refresh_from_db(); assert u.check_pin("1234")
    client.post("/accounts/pin/", {"pin": "5555", "current_pin": "1234"}); u.refresh_from_db(); assert u.check_pin("5555")
    # lock now -> PIN screen -> unlock
    r = client.post("/accounts/lock-now/"); assert r.status_code == 302 and "/accounts/lock/" in r.url
    assert client.get("/bookings/").status_code == 302
    assert client.post("/accounts/lock/?next=/bookings/", {"pin": "5555"}).url == "/bookings/"
    assert client.get("/bookings/").status_code == 200
    # remove needs the current PIN
    client.post("/accounts/pin/remove/", {"current_pin": "1111"}); u.refresh_from_db(); assert u.pin_hash
    client.post("/accounts/pin/remove/", {"current_pin": "5555"}); u.refresh_from_db(); assert not u.pin_hash
    assert client.post("/accounts/lock-now/").status_code == 302 and client.get("/").status_code == 200   # no PIN -> nothing locks


# ---------- discount in percent ----------
def test_discount_percent_form(client, hall):
    client.force_login(user("owner"))
    assert client.post("/bookings/new/", form(hall, discount_percent="10")).status_code == 302
    b = Booking.objects.get()
    assert b.discount == Decimal("50000.00") and b.discount_percent == Decimal("10") and b.payable == Decimal("450000.00")
    html = client.get(f"/bookings/{b.pk}/").content.decode()
    assert "Discount (10%)" in html and "₹4,50,000" in html

def test_discount_percent_follows_rent_edit_and_clears(client, hall):
    client.force_login(user("owner"))
    client.post("/bookings/new/", form(hall, discount_percent="10")); b = Booking.objects.get()
    client.post(f"/bookings/{b.pk}/edit/", form(hall, discount_percent="10", total_rent="200000", advance="", advance_mode=""))
    b.refresh_from_db(); assert b.discount == Decimal("20000.00")
    client.post(f"/bookings/{b.pk}/edit/", form(hall, discount="500", discount_percent="", total_rent="200000"))
    b.refresh_from_db(); assert b.discount == 500 and b.discount_percent is None

def test_discount_both_or_invalid_rejected(client, hall):
    client.force_login(user("owner"))
    assert client.post("/bookings/new/", form(hall, discount="100", discount_percent="10")).status_code == 200
    assert client.post("/bookings/new/", form(hall, discount_percent="150")).status_code == 200
    assert client.post("/bookings/new/", form(hall, discount_percent="-5")).status_code == 200
    assert Booking.objects.count() == 0
    assert client.post("/bookings/new/", form(hall, discount_percent="50", advance="300000")).status_code == 200   # advance > rent to pay (250000)

def test_discount_percent_model_and_api(hall):
    c = Customer.objects.create(name="A", mobile="9876543210")
    b = Booking.objects.create(customer=c, hall=hall, start_date=TODAY, end_date=TODAY, total_rent=1000, discount_percent=Decimal("12.5"))
    assert b.discount == Decimal("125.00")
    api = APIClient(); api.force_authenticate(user("manager"))
    p = form(hall, customer_language="hi", discount_percent="10")
    for k in ("discount", "advance", "advance_mode"): p.pop(k)
    r = api.post("/api/v1/bookings/", p, format="json")
    assert r.status_code == 201 and Decimal(str(r.data["discount"])) == Decimal("50000") and Decimal(str(r.data["balance"])) == Decimal("450000")


# ---------- refund shown as refund in history ----------
def test_history_labels_refund_correctly(client, hall):
    client.force_login(user("owner"))
    client.post("/bookings/new/", form(hall)); b = Booking.objects.get()
    pay = lambda **k: client.post(f"/bookings/{b.pk}/payments/add/", {"date": TODAY.isoformat(), "mode": "cash", **k})
    pay(kind="payment", amount="40000"); pay(kind="refund", amount="4000")
    logs = list(b.logs.values_list("action", "details"))
    assert ("payment", "HB-%d-0001 ₹40000" % TODAY.year) in logs and ("refund", "HB-%d-0002 -₹4000" % TODAY.year) in logs
    html = client.get(f"/bookings/{b.pk}/").content.decode()
    assert "Refund given" in html and "-₹4000" in html
    assert html.count("Payment added") == 1

def test_api_refund_logged_as_refund(hall):
    api = APIClient(); api.force_authenticate(user("owner"))
    p = form(hall); p["hall"] = hall.id; p.pop("advance"); p.pop("advance_mode"); p["discount"] = 0; p["discount_percent"] = None
    b = api.post("/api/v1/bookings/", p, format="json").data["id"]
    api.post("/api/v1/payments/", {"booking": b, "amount": "5000", "mode": "cash"}, format="json")
    api.post("/api/v1/payments/", {"booking": b, "kind": "refund", "amount": "1000", "mode": "cash"}, format="json")
    assert list(BookingLog.objects.filter(booking_id=b).values_list("action", flat=True).order_by("id")) == ["created", "payment", "refund"]


# ---------- receipt: UPI QR + WhatsApp ----------
@pytest.fixture
def paid(hall):
    c = Customer.objects.create(name="Abc", mobile="6476456464", language="gu")
    b = Booking.objects.create(customer=c, hall=hall, start_date=TODAY + dt.timedelta(days=5), end_date=TODAY + dt.timedelta(days=5), total_rent=500000, discount_percent=Decimal("10"))
    return b, Payment.objects.create(booking=b, amount=40000)

def test_receipt_qr_is_upi_pay_balance(client, paid):
    b, p = paid
    client.force_login(user("owner"))
    assert 'class="qr"' not in client.get(f"/payments/{p.pk}/receipt/").content.decode()          # no UPI id -> no QR
    prof = BusinessProfile.get(); prof.upi_id = "shree@okhdfc"; prof.name = "Shree Anand"; prof.save()
    html = client.get(f"/payments/{p.pk}/receipt/?lang=en").content.decode()
    assert 'class="qr"' in html and "Scan to pay balance" in html and "Discount (10%)" in html
    from apps.payments import receipts
    import segno
    captured = {}
    orig = segno.make
    segno.make = lambda text, **kw: captured.setdefault("text", text) and orig(text, **kw)
    try: receipts.render_receipt_html(p, "en")
    finally: segno.make = orig
    q = parse_qs(urlparse(captured["text"]).query)
    assert captured["text"].startswith("upi://pay?") and q["pa"] == ["shree@okhdfc"] and q["am"] == ["410000.00"] and q["cu"] == ["INR"] and q["tn"] == [p.receipt_no]

def test_receipt_no_qr_when_fully_paid(client, paid):
    b, p = paid
    prof = BusinessProfile.get(); prof.upi_id = "shree@okhdfc"; prof.save()
    p2 = Payment.objects.create(booking=b, amount=410000)
    client.force_login(user("owner"))
    assert 'class="qr"' not in client.get(f"/payments/{p2.pk}/receipt/").content.decode()

def test_upi_id_validation(client):
    client.force_login(user("owner"))
    data = {"name": "X", "default_language": "gu", "pin_timeout_minutes": 5, "fy_start_month": 4, "upi_id": "not a upi"}
    assert client.post("/settings/", data).status_code == 200
    assert client.post("/settings/", {**data, "upi_id": "shree@okhdfc"}).status_code == 302 and BusinessProfile.get().upi_id == "shree@okhdfc"

def test_receipt_page_has_whatsapp_buttons_in_each_language(client, paid):
    b, p = paid
    client.force_login(user("staff"))
    for lang, word in (("gu", "નમસ્તે"), ("hi", "नमस्ते"), ("en", "Hello")):
        html = client.get(f"/payments/{p.pk}/receipt/?lang={lang}").content.decode()
        assert 'id="wa-image"' in html and "html2canvas" in html
        url = re.search(r'href="(https://wa\.me/916476456464\?text=[^"]+)"', html).group(1)
        assert word in unquote(parse_qs(urlparse(url.replace("&amp;", "&")).query)["text"][0]), lang

def test_booking_page_whatsapp_language_chooser(client, paid):
    b, p = paid
    client.force_login(user("owner"))
    html = client.get(f"/bookings/{b.pk}/").content.decode()
    assert 'x-model="lang"' in html and ">ગુજરાતી<" in html and ">English<" in html
    for lang, word in (("hi", "नमस्ते"), ("en", "Hello"), ("gu", "નમસ્તે")):
        t = unquote(parse_qs(urlparse(client.get(f"/bookings/{b.pk}/whatsapp/booking_confirmation/?lang={lang}").url).query)["text"][0])
        assert word in t


# ---------- calendar: any month / year ----------
def test_calendar_any_year_api_and_page(client, hall, settings):
    client.force_login(user("owner"))
    c = Customer.objects.create(name="Old", mobile="9876500000")
    Booking.objects.create(customer=c, hall=hall, start_date=dt.date(2023, 5, 14), end_date=dt.date(2023, 5, 14), total_rent=1000)
    assert [b["title"] for b in client.get("/api/v1/calendar/?month=2023-05").json()["bookings"]] == ["Old"]
    assert client.get("/api/v1/calendar/?month=2023-06").json()["bookings"] == []
    html = client.get("/calendar/?month=2023-05").content.decode()
    js = (settings.BASE_DIR / "static" / "js" / "booking-calendar.js").read_text(encoding="utf-8")
    assert 'x-model.number="y"' in html and 'x-model.number="m"' in html and "goToday()" in html
    assert "booking-calendar.js" in html and "URLSearchParams" in js


def test_calendar_statuses_blocked_dates_and_filters(client, hall):
    owner = user("owner")
    client.force_login(owner)
    hall2 = Hall.objects.create(name="Mini Lawn", colour="#a17d20")
    c = Customer.objects.create(name="Priya", mobile="9876500001")

    confirmed = Booking.objects.create(
        customer=c, hall=hall, start_date=dt.date(2026, 7, 10), end_date=dt.date(2026, 7, 10),
        slot="morning", status=Booking.Status.CONFIRMED, total_rent=50000,
    )
    pending = Booking.objects.create(
        customer=c, hall=hall, start_date=dt.date(2026, 7, 11), end_date=dt.date(2026, 7, 11),
        slot="evening", status=Booking.Status.PENDING, total_rent=50000,
    )
    rejected = Booking.objects.create(
        customer=c, hall=hall2, start_date=dt.date(2026, 7, 12), end_date=dt.date(2026, 7, 12),
        slot="full", status=Booking.Status.REJECTED, total_rent=30000,
    )
    BlockedDate.objects.create(
        hall=hall, start_date=dt.date(2026, 7, 15), end_date=dt.date(2026, 7, 15),
        slot="full", reason="Maintenance", created_by=owner,
    )

    # Default excludes rejected, includes active bookings and blocked dates
    default_data = client.get("/api/v1/calendar/?month=2026-07").json()
    assert {b["id"] for b in default_data["bookings"]} == {confirmed.id, pending.id}
    assert len(default_data["blocked_dates"]) == 1 and default_data["blocked_dates"][0]["status"] == "blocked"

    # include_rejected=1 includes rejected booking as non-blocking history
    full_data = client.get("/api/v1/calendar/?month=2026-07&include_rejected=1").json()
    by_id = {b["id"]: b for b in full_data["bookings"]}
    assert set(by_id) == {confirmed.id, pending.id, rejected.id}
    assert by_id[confirmed.id]["is_blocking"] is True
    assert by_id[pending.id]["is_blocking"] is True
    assert by_id[rejected.id]["is_blocking"] is False

    # Combined hall + status filtering
    assert [b["id"] for b in client.get(f"/api/v1/calendar/?month=2026-07&hall={hall2.id}&include_rejected=1").json()["bookings"]] == [rejected.id]
    assert [b["id"] for b in client.get(f"/api/v1/calendar/?month=2026-07&hall={hall.id}&status=pending").json()["bookings"]] == [pending.id]
    assert [b["id"] for b in client.get("/api/v1/calendar/?month=2026-07&status=approved").json()["bookings"]] == [confirmed.id]
    assert [b["id"] for b in client.get("/api/v1/calendar/?month=2026-07&status=rejected").json()["bookings"]] == [rejected.id]
    blocked_only = client.get(f"/api/v1/calendar/?month=2026-07&hall={hall.id}&status=blocked").json()
    assert blocked_only["bookings"] == [] and len(blocked_only["blocked_dates"]) == 1

    # Rejected bookings do NOT block new bookings; BlockedDates DO block new bookings
    replacement = Booking.objects.create(
        customer=c, hall=hall2, start_date=dt.date(2026, 7, 12), end_date=dt.date(2026, 7, 12),
        slot="full", status=Booking.Status.CONFIRMED, total_rent=30000,
    )
    assert replacement.pk is not None
    with pytest.raises(ValidationError):
        Booking.objects.create(
            customer=c, hall=hall, start_date=dt.date(2026, 7, 15), end_date=dt.date(2026, 7, 15),
            slot="morning", status=Booking.Status.CONFIRMED, total_rent=20000,
        )


def test_calendar_api_omits_sensitive_customer_info(client, hall):
    client.force_login(user("owner"))
    c = Customer.objects.create(name="Secret Guest", mobile="9898989898", email="secret@example.com", address="123 Private Street")
    Booking.objects.create(
        customer=c, hall=hall, start_date=dt.date(2026, 8, 5), end_date=dt.date(2026, 8, 5),
        slot="full", total_rent=123456, discount=5000, submitted_email="sub@example.com",
        notes="Internal staff note", additional_requirements="Private VIP security",
    )
    resp = client.get("/api/v1/calendar/?month=2026-08&include_rejected=1")
    raw = resp.content.decode()
    for sensitive in ("9898989898", "secret@example.com", "sub@example.com", "123 Private Street", "123456", "Internal staff note", "Private VIP security"):
        assert sensitive not in raw
    item = resp.json()["bookings"][0]
    assert not ({"mobile", "email", "submitted_email", "address", "total_rent", "discount", "notes", "additional_requirements"} & set(item))


def test_calendar_page_renders_views_filters_and_legend(client, hall):
    client.force_login(user("owner"))
    html = client.get("/calendar/").content.decode()
    for expected in (
        'setView(\'month\')',
        'setView(\'week\')',
        'setView(\'day\')',
        'x-model="hall"',
        'x-model="statusFilter"',
        'bc-status-approved',
        'bc-status-pending',
        'bc-status-rejected',
        'bc-status-blocked',
        'data-calendar-url="/api/v1/calendar/"',
    ):
        assert expected in html, expected


# ---------- yearly profit on dashboard ----------
def test_yearly_profit_financial_year(hall, client):
    c = Customer.objects.create(name="A", mobile="9876543210")
    b = Booking.objects.create(customer=c, hall=hall, start_date=dt.date(2026, 6, 1), end_date=dt.date(2026, 6, 1), total_rent=900000)
    Payment.objects.create(booking=b, amount=300000, date=dt.date(2026, 3, 20))      # FY 2025-26
    Payment.objects.create(booking=b, amount=500000, date=dt.date(2026, 4, 10))      # FY 2026-27
    Payment.objects.create(booking=b, kind="refund", amount=50000, date=dt.date(2026, 5, 1))
    cat = ExpenseCategory.objects.get(name="Salary")
    Expense.objects.create(category=cat, amount=100000, date=dt.date(2026, 3, 31)); Expense.objects.create(category=cat, amount=120000, date=dt.date(2026, 8, 1))
    d = dashboard_stats(True, today=dt.date(2026, 12, 2))
    assert d["year"]["label"] == "2026-27" and d["year"]["income"] == 450000 and d["year"]["expenses"] == 120000 and d["year"]["profit"] == 330000
    old = dashboard_stats(True, today=dt.date(2026, 12, 2), fy_year=2025)
    assert old["year"]["label"] == "2025-26" and old["year"]["income"] == 300000 and old["year"]["profit"] == 200000
    assert [o["label"] for o in d["fy_options"]] == ["2026-27", "2025-26"]
    assert dashboard_stats(True, today=dt.date(2026, 12, 2), fy_year="junk")["fy_selected"] == 2026
    assert dashboard_stats(True, today=dt.date(2026, 12, 2), fy_year=1990)["fy_selected"] == 2025      # clamped
    assert "year" not in dashboard_stats(False)

def test_dashboard_shows_yearly_profit_for_manager_not_staff(client):
    client.force_login(user("manager"))
    assert "Yearly profit" in client.get("/").content.decode()
    other = type(client)(); other.force_login(user("staff"))
    assert "Yearly profit" not in other.get("/").content.decode()
    api = APIClient(); api.force_authenticate(User.objects.get(username="manager"))
    assert "profit" in api.get("/api/v1/dashboard/").data["year"]
