import csv
import datetime as dt
import io
from decimal import Decimal
import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import Booking, Customer
from apps.core.models import BusinessProfile
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall
from apps.payments.models import Payment
from apps.reports import services

pytestmark = pytest.mark.django_db
D = dt.date


def user(role): return User.objects.create_user(username=role, password="x", role=role, language="en")


@pytest.fixture
def data():
    h1, h2 = Hall.objects.create(name="Anand Hall"), Hall.objects.create(name="Mini Hall")
    c = Customer.objects.create(name="Ramesh Patel", mobile="9876543210")
    a = Booking.objects.create(customer=c, hall=h1, start_date=D(2026, 12, 10), end_date=D(2026, 12, 10), total_rent=125000,
                               discount=5000, event_type="wedding")
    b = Booking.objects.create(customer=c, hall=h2, start_date=D(2026, 12, 12), end_date=D(2026, 12, 12), total_rent=30000, event_type="birthday")
    x = Booking.objects.create(customer=c, hall=h1, start_date=D(2026, 12, 20), end_date=D(2026, 12, 20), total_rent=99999, status="cancelled")
    Booking.objects.create(customer=c, hall=h1, start_date=D(2027, 1, 5), end_date=D(2027, 1, 5), total_rent=50000)  # other month
    Payment.objects.create(booking=a, amount=65000.50, date=D(2026, 12, 1))
    Payment.objects.create(booking=a, kind="refund", amount=5000, date=D(2026, 12, 2))
    Payment.objects.create(booking=b, amount=10000, date=D(2026, 12, 3))
    Expense.objects.create(category=ExpenseCategory.objects.get(name="Electricity"), amount=10000, date=D(2026, 12, 5))
    Expense.objects.create(category=ExpenseCategory.objects.get(name="Salary"), amount=2000, date=D(2026, 12, 6))
    return h1, h2


def dec(x): return Decimal(str(x))


def test_report_numbers(data):
    r = services.build_report(D(2026, 12, 1), D(2026, 12, 31))
    assert r["total_bookings"] == 2                                   # cancelled + other month excluded
    assert r["booked_value"] == 120000 + 30000
    assert r["income"] == dec("70000.50")                             # 65000.50 - 5000 refund + 10000
    assert r["expenses"] == 12000 and r["net_profit"] == dec("58000.50")
    assert r["pending"] == (120000 - dec("60000.50")) + (30000 - 10000)
    assert {h["name"]: h["bookings"] for h in r["halls"]} == {"Anand Hall": 1, "Mini Hall": 1}
    assert {e["name"] for e in r["events"]} == {"Wedding", "Birthday"}
    assert r["monthly"] == [{"month": "2026-12", "income": dec("70000.50"), "expenses": Decimal("12000")}]
    assert r["expense_categories"][0] == {"name": "Electricity", "total": Decimal("10000")}

def test_report_hall_filter_hides_profit(data):
    h1, _ = data
    r = services.build_report(D(2026, 12, 1), D(2026, 12, 31), h1.id)
    assert r["total_bookings"] == 1 and r["income"] == dec("60000.50") and r["net_profit"] is None

def test_report_multi_month_and_filters():
    r = services.build_report(D(2026, 11, 15), D(2027, 2, 10))
    assert [m["month"] for m in r["monthly"]] == ["2026-11", "2026-12", "2027-01", "2027-02"]
    assert services.parse_filters({"month": "2026-02"}, D(2026, 5, 5))[:2] == (D(2026, 2, 1), D(2026, 2, 28))
    assert services.parse_filters({}, D(2026, 5, 5))[:2] == (D(2026, 5, 1), D(2026, 5, 31))
    assert services.parse_filters({"from": "2026-03-10", "to": "2026-01-01"}, D(2026, 5, 5))[:2] == (D(2026, 1, 1), D(2026, 3, 10))

def test_financial_year_preset():
    assert services.parse_filters({"preset": "fy"}, D(2026, 2, 1))[:2] == (D(2025, 4, 1), D(2026, 3, 31))
    assert services.parse_filters({"preset": "fy"}, D(2026, 8, 1))[:2] == (D(2026, 4, 1), D(2027, 3, 31))
    p = BusinessProfile.get(); p.fy_start_month = 1; p.save()
    assert services.parse_filters({"preset": "fy"}, D(2026, 8, 1))[:2] == (D(2026, 1, 1), D(2026, 12, 31))

def test_report_page_and_permissions(client, data):
    client.force_login(user("manager"))
    html = client.get("/reports/?from=2026-12-01&to=2026-12-31").content.decode()
    assert "Total income" in html and "₹70,000.50" in html and "chart.js" in html
    other = type(client)(); other.force_login(user("staff"))
    for url in ("/reports/", "/reports/export.xlsx", "/reports/export.csv", "/reports/export.pdf"):
        assert other.get(url).status_code == 403, url

def test_xlsx_export(client, data):
    client.force_login(user("owner"))
    r = client.get("/reports/export.xlsx?from=2026-12-01&to=2026-12-31")
    assert r.status_code == 200 and "spreadsheetml" in r["Content-Type"]
    wb = load_workbook(io.BytesIO(r.content))
    assert {"Summary", "Bookings", "Hall-wise", "Event type", "Monthly", "Expense categories"} <= set(wb.sheetnames)
    ws = wb["Bookings"]
    assert ws.max_row == 3 and ws["C2"].value == "Ramesh Patel" and ws["H2"].value == 125000
    assert wb["Summary"]["B5"].value == 150000 or wb["Summary"]["B6"].value == pytest.approx(70000.5)

def test_csv_export_has_bom_and_rows(client, data):
    client.force_login(user("owner"))
    r = client.get("/reports/export.csv?from=2026-12-01&to=2026-12-31")
    assert r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][:1] == ["Report"] and any(row[:1] == ["Total income"] and row[1] == "70000.50" for row in rows)
    assert sum(1 for row in rows if len(row) == 11 and row[2] == "Ramesh Patel") == 2

def test_pdf_export_all_languages(client, data):
    pytest.importorskip("weasyprint")
    client.force_login(user("owner"))
    for lang in ("gu", "hi", "en"):
        r = client.get(f"/reports/export.pdf?from=2026-12-01&to=2026-12-31&lang={lang}")
        assert r.status_code == 200 and r.content[:4] == b"%PDF", lang

def test_report_api(data):
    c = APIClient(); c.force_authenticate(user("manager"))
    d = c.get("/api/v1/reports/summary/?month=2026-12").data
    assert d["total_bookings"] == 2 and len(d["bookings"]) == 2 and "rows" not in d
    s = APIClient(); s.force_authenticate(user("staff"))
    assert s.get("/api/v1/reports/summary/").status_code == 403
