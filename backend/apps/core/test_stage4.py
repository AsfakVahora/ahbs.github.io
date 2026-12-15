import datetime as dt
import io
import json
import time
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlparse
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import Booking, BookingLog, Customer
from apps.core import backup
from apps.core.models import BusinessProfile, WhatsAppTemplate
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()


def user(role, **kw): return User.objects.create_user(username=role, password="x", role=role, language="en", **kw)


@pytest.fixture
def world():
    owner = user("owner")
    hall = Hall.objects.create(name="Anand Hall", colour="#112233")
    cust = Customer.objects.create(name="Ramesh Patel", mobile="9876543210", language="hi")
    b = Booking.objects.create(customer=cust, hall=hall, start_date=TODAY + dt.timedelta(days=2), end_date=TODAY + dt.timedelta(days=2), total_rent=100000)
    gone = Booking.objects.create(customer=cust, hall=hall, start_date=TODAY + dt.timedelta(days=30), end_date=TODAY + dt.timedelta(days=30), total_rent=1)
    gone.delete()                                                     # soft deleted - must survive backup
    pay = Payment.objects.create(booking=b, amount=Decimal("25000.50"), created_by=owner)
    Expense.objects.create(category=ExpenseCategory.objects.get(name="Salary"), amount=3000, created_by=owner)
    BookingLog.objects.create(booking=b, user=owner, action="created")
    WhatsAppTemplate.objects.create(key="payment_reminder", language="en", body="Pay {balance}")
    p = BusinessProfile.get(); p.name = "Shree Anand"; p.save()
    return owner, hall, b, pay


# ================= backup / restore =================
def test_backup_roundtrip(world):
    owner, hall, b, pay = world
    raw = backup.backup_bytes()
    data = json.loads(raw)
    assert data["format"] == backup.FORMAT and {u["username"] for u in data["users"]} == {"owner"}
    # damage the live data, then restore
    Payment.objects.all().delete(); Booking.all_objects.all().delete(); Hall.objects.all().delete()
    Expense.objects.all().delete(); BusinessProfile.objects.all().delete()
    Hall.objects.create(name="Junk")
    counts = backup.restore_backup(backup.parse_and_validate(raw))
    assert counts["bookings.booking"] == 2 and counts["payments.payment"] == 1
    assert not Hall.objects.filter(name="Junk").exists()
    p = Payment.objects.get()
    assert p.receipt_no == pay.receipt_no and p.amount == Decimal("25000.50") and p.created_by == owner
    assert Booking.all_objects.filter(is_deleted=True).count() == 1 and Booking.objects.count() == 1
    assert Booking.objects.get().balance == Decimal("74999.50")
    assert Expense.objects.get().created_by == owner and Customer.objects.get().language == "hi"
    assert BusinessProfile.get().name == "Shree Anand" and WhatsAppTemplate.objects.get().body == "Pay {balance}"
    assert BookingLog.objects.count() == 1
    # the app still works after restore (new ids / receipt numbers continue)
    p2 = Payment.objects.create(booking=Booking.objects.get(), amount=1000)
    assert p2.receipt_no != p.receipt_no

@pytest.mark.parametrize("raw", [
    b"not json at all", b"[]", json.dumps({"format": "other", "version": 1, "records": []}).encode(),
    json.dumps({"format": backup.FORMAT, "version": 99, "records": []}).encode(),
    json.dumps({"format": backup.FORMAT, "version": 1, "records": [{"model": "auth.permission", "pk": 1, "fields": {}}]}).encode(),
    json.dumps({"format": backup.FORMAT, "version": 1, "records": "x"}).encode(),
])
def test_invalid_backup_rejected(raw):
    with pytest.raises(backup.BackupError):
        backup.parse_and_validate(raw)

def test_bad_record_rolls_back_everything(world):
    data = json.loads(backup.backup_bytes())
    for r in data["records"]:
        if r["model"] == "payments.payment":
            r["fields"]["nonexistent_field"] = 1                       # breaks loading half-way
    with pytest.raises(backup.BackupError):
        backup.restore_backup(backup.parse_and_validate(json.dumps(data).encode()))
    assert Payment.objects.count() == 1 and Hall.objects.filter(name="Anand Hall").exists()   # nothing was wiped

def test_restore_recreates_missing_users_without_admin_rights(world):
    data = json.loads(backup.backup_bytes())
    data["users"].append({"username": "newbie", "role": "manager", "language": "gu", "is_active": True, "password": "pbkdf2_sha256$x$y$z",
                          "first_name": "", "last_name": "", "email": "", "mobile": None, "pin_hash": ""})
    data["users"][0]["is_superuser"] = True
    backup.restore_backup(backup.parse_and_validate(json.dumps(data).encode()))
    n = User.objects.get(username="newbie")
    assert n.role == "manager" and not n.is_superuser and not n.is_staff
    assert User.objects.get(username="owner").check_password("x")     # existing user untouched

def test_backup_views_permissions_and_flow(client, world, settings, tmp_path):
    settings.BACKUP_DIR = tmp_path
    owner = world[0]
    client.force_login(user("manager"))
    assert client.get("/backup/").status_code == 403 and client.get("/backup/download/").status_code == 403
    client.force_login(owner)
    r = client.get("/backup/download/")
    assert r.status_code == 200 and "attachment" in r["Content-Disposition"] and json.loads(r.content)["format"] == backup.FORMAT
    upload = lambda raw, confirm="RESTORE": client.post("/backup/restore/", {"file": SimpleUploadedFile("b.json", raw), "confirm": confirm}, follow=True)
    assert "Type RESTORE" in upload(r.content, "yes").content.decode() and Booking.objects.count() == 1
    assert "nothing was changed" in upload(b"garbage").content.decode()
    Payment.objects.all().delete()
    ok = upload(r.content)
    assert "Backup restored" in ok.content.decode() and Payment.objects.count() == 1
    assert list(tmp_path.glob("pre-restore-*.json"))                   # safety copy written first

def test_backup_db_command_keeps_only_n(world, settings, tmp_path):
    settings.BACKUP_DIR = tmp_path
    for i in range(3):
        (tmp_path / f"hallbooking-2020010{i}-000000.json").write_text("{}", encoding="utf-8")
    call_command("backup_db", keep=2)
    files = sorted(tmp_path.glob("hallbooking-*.json"))
    assert len(files) == 2 and json.loads(files[-1].read_text(encoding="utf-8"))["format"] == backup.FORMAT


def test_restore_legacy_backup_without_booking_code(world):
    owner, hall, b, pay = world
    c = b.customer
    b_legacy_1 = Booking.objects.create(
        customer=c, hall=hall, start_date=dt.date(2025, 1, 10), end_date=dt.date(2025, 1, 10), total_rent=25000
    )
    b_legacy_2 = Booking.objects.create(
        customer=c, hall=hall, start_date=dt.date(2025, 2, 14), end_date=dt.date(2025, 2, 14), total_rent=30000
    )
    data = json.loads(backup.backup_bytes())
    preserved_code = b.booking_code
    # Simulate a legacy pre-Step-1 backup where old bookings lack booking_code
    for rec in data["records"]:
        if rec["model"] == "bookings.booking" and rec["pk"] in (b_legacy_1.pk, b_legacy_2.pk):
            rec["fields"].pop("booking_code", None)
    data["records"] = [r for r in data["records"] if r["model"] != "payments.payment"]

    counts = backup.restore_backup(backup.parse_and_validate(json.dumps(data).encode("utf-8")))
    assert counts["bookings.booking"] == 4
    restored_preserved = Booking.all_objects.get(pk=b.pk)
    assert restored_preserved.booking_code == preserved_code
    r1 = Booking.all_objects.get(pk=b_legacy_1.pk)
    r2 = Booking.all_objects.get(pk=b_legacy_2.pk)
    assert r1.booking_code.startswith("AHBS-2025-")
    assert r2.booking_code.startswith("AHBS-2025-")
    assert len({preserved_code, r1.booking_code, r2.booking_code}) == 3


# ================= settings / halls / users =================
def test_settings_owner_only_and_save(client, world):
    client.force_login(user("manager"))
    assert client.get("/settings/").status_code == 403
    client.force_login(world[0])
    data = {"name": "New Name", "address": "Khairagarh", "phone": "9999999999", "gst_no": "", "receipt_footer": "Thanks",
            "default_language": "hi", "pin_timeout_minutes": 10, "fy_start_month": 4}
    assert client.post("/settings/", data).status_code == 302
    p = BusinessProfile.get(); assert (p.name, p.pin_timeout_minutes, p.default_language) == ("New Name", 10, "hi")
    assert client.post("/settings/", {**data, "fy_start_month": 13}).status_code == 200

def test_whatsapp_editor_overrides_and_resets(client, world):
    client.force_login(world[0])
    from apps.bookings.whatsapp import DEFAULTS
    post = {"section": "whatsapp", **{f"wa_{k}_{l}": DEFAULTS[k][l] for k in DEFAULTS for l in ("gu", "hi", "en")}}
    post["wa_event_reminder_en"] = "See you on {date}, {name}!"
    post["wa_payment_reminder_en"] = ""                                 # cleared -> custom row removed, default returns
    client.post("/settings/", post)
    assert WhatsAppTemplate.objects.filter(key="event_reminder", language="en").count() == 1
    assert not WhatsAppTemplate.objects.filter(key="payment_reminder").exists()
    assert WhatsAppTemplate.objects.count() == 1                       # untouched defaults are not stored
    b = world[2]
    url = client.get(f"/bookings/{b.pk}/whatsapp/event_reminder/?lang=en").url
    assert unquote(parse_qs(urlparse(url).query)["text"][0]).startswith("See you on ")

def test_halls_pages(client, world):
    client.force_login(user("staff"))
    assert client.get("/halls/").status_code == 403
    client.force_login(user("manager"))
    assert client.get("/halls/").status_code == 200
    r = client.post("/halls/new/", {"name": "Mini Hall", "capacity": 150, "rate": "40000", "colour": "#f59e0b", "is_active": "on"})
    assert r.status_code == 302 and Hall.objects.filter(name="Mini Hall").exists()
    h = Hall.objects.get(name="Mini Hall")
    assert client.post(f"/halls/{h.pk}/edit/", {"name": "Mini Hall 2", "capacity": 150, "rate": "40000", "colour": "#f59e0b"}).status_code == 302
    h.refresh_from_db(); assert h.name == "Mini Hall 2" and not h.is_active
    assert client.post("/halls/new/", {"name": "Bad", "colour": "red"}).status_code == 200

def test_user_management(client, world):
    owner = world[0]
    client.force_login(user("manager"))
    assert client.get("/users/").status_code == 403
    client.force_login(owner)
    r = client.post("/users/new/", {"username": "ravi", "mobile": "9123456780", "role": "staff", "language": "gu", "is_active": "on", "password": "Str0ng!pass99"})
    assert r.status_code == 302
    ravi = User.objects.get(username="ravi"); assert ravi.check_password("Str0ng!pass99") and ravi.role == "staff"
    assert client.post("/users/new/", {"username": "weak", "role": "staff", "language": "gu", "password": "123"}).status_code == 200
    # owner cannot demote / deactivate himself
    r = client.post(f"/users/{owner.pk}/edit/", {"username": "owner", "role": "staff", "language": "en", "is_active": "on"})
    assert r.status_code == 200 and User.objects.get(pk=owner.pk).role == "owner"
    # editing without password keeps the old one
    client.post(f"/users/{ravi.pk}/edit/", {"username": "ravi", "role": "manager", "language": "gu", "is_active": "on", "mobile": "9123456780"})
    ravi.refresh_from_db(); assert ravi.role == "manager" and ravi.check_password("Str0ng!pass99")


# ================= PIN lock =================
def locked_client(client, minutes=5):
    p = BusinessProfile.get(); p.pin_timeout_minutes = minutes; p.save()
    u = user("manager"); u.set_pin("1234")
    client.force_login(u)
    assert client.get("/").status_code == 200                          # first visit starts the idle timer
    return u

def idle(client, seconds):
    s = client.session; s["last_seen"] = time.time() - seconds; s.save()

def test_pin_lock_after_inactivity(client, db):
    locked_client(client)
    assert client.get("/bookings/").status_code == 200
    idle(client, 6 * 60)
    r = client.get("/bookings/")
    assert r.status_code == 302 and r.url.startswith("/accounts/lock/?next=/bookings/")
    assert client.post("/accounts/lock/?next=/bookings/", {"pin": "0000"}).status_code == 200      # wrong
    assert client.get("/bookings/").status_code == 302                                                # still locked
    r = client.post("/accounts/lock/?next=/bookings/", {"pin": "1234"})
    assert r.status_code == 302 and r.url == "/bookings/"
    assert client.get("/bookings/").status_code == 200

def test_pin_lock_disabled_with_zero_and_not_for_users_without_pin(client, db):
    locked_client(client, minutes=0)
    idle(client, 99999)
    assert client.get("/").status_code == 200
    c2 = type(client)(); c2.force_login(user("owner")); c2.get("/")
    s = c2.session; s["last_seen"] = 1; s.save()
    assert c2.get("/").status_code == 200

def test_pin_five_wrong_tries_logout_and_no_open_redirect(client, db):
    u = locked_client(client); idle(client, 3600); client.get("/")
    for _ in range(4):
        assert client.post("/accounts/lock/", {"pin": "9999"}).status_code == 200
    r = client.post("/accounts/lock/", {"pin": "9999"})
    assert r.status_code == 302 and "/accounts/login/" in r.url
    assert client.get("/").status_code == 302 and "/accounts/login/" in client.get("/").url
    client.force_login(u); client.get("/"); idle(client, 3600); client.get("/")
    assert client.post("/accounts/lock/?next=https://evil.example/", {"pin": "1234"}).url == "/"

def test_api_not_blocked_by_pin_lock(client, db):
    locked_client(client); idle(client, 3600)
    assert client.get("/api/v1/halls/").status_code == 200


# ================= notifications =================
def test_notifications(client, world):
    owner, hall, b, pay = world                      # event in 2 days, balance 74,999.50
    st = user("staff"); client.force_login(st)
    page = client.get("/notifications/").content.decode()
    assert "Event in 2 days" in page and "Balance due" not in page          # staff: events only
    assert client.get("/notifications/count/").json() == {"count": 1}
    client.force_login(owner)
    page = client.get("/notifications/").content.decode()
    assert "Balance due soon" in page and "₹74,999.50" in page and "/whatsapp/payment_reminder/" in page
    assert client.get("/notifications/count/").json()["count"] == 2
    api = APIClient(); api.force_authenticate(owner)
    d = api.get("/api/v1/notifications/").data
    assert d["count"] == 2 and {i["type"] for i in d["items"]} == {"event_soon", "balance_due"}

def test_overdue_balance_and_cancelled_excluded(client, world):
    owner, hall, b, pay = world
    past = Booking.objects.create(customer=b.customer, hall=hall, start_date=TODAY - dt.timedelta(days=3), end_date=TODAY - dt.timedelta(days=3), total_rent=5000)
    b.status = "cancelled"; b.save()
    client.force_login(owner)
    page = client.get("/notifications/").content.decode()
    assert "Balance overdue" in page and "Event in 2 days" not in page
    assert client.get("/notifications/count/").json()["count"] == 1

def test_new_pages_render_in_gujarati(client, world):
    owner = world[0]; owner.language = "gu"; owner.save(); client.force_login(owner)
    for url, word in (("/reports/", "રિપોર્ટ"), ("/settings/", "સેટિંગ"), ("/backup/", "બેકઅપ"), ("/halls/", "હૉલ"), ("/users/", "યુઝર"), ("/notifications/", "સૂચનાઓ")):
        r = client.get(url); assert r.status_code == 200 and word in r.content.decode(), url
