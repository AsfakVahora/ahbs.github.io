"""Guards against N+1 queries: query counts must NOT grow with the number of rows."""
import datetime as dt
from decimal import Decimal
import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from apps.accounts.models import User
from apps.bookings import services
from apps.bookings.models import Booking, Customer
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
D = dt.date.today()


def user(role): return User.objects.create_user(username=role, password="x", role=role, language="en")


def seed(n):
    hall = Hall.objects.first() or Hall.objects.create(name="H")
    cat = ExpenseCategory.objects.first()
    start = Booking.objects.count()
    for i in range(start, start + n):
        c = Customer.objects.create(name=f"C{i}", mobile=f"9{i:09d}")
        day = D + dt.timedelta(days=i)                      # one booking per day -> no double-booking clash
        b = Booking.objects.create(customer=c, hall=hall, start_date=day, end_date=day, slot="full", total_rent=100000 + i, discount=i)
        Payment.objects.create(booking=b, amount=1000 + i, date=D)
        Expense.objects.create(category=cat, amount=10 + i, date=D)


def count(client, url):
    with CaptureQueriesContext(connection) as q:
        r = client.get(url)
    assert r.status_code == 200, url
    return len(q)


@pytest.mark.parametrize("url", ["/", "/bookings/", "/expenses/", "/reports/", "/notifications/", "/api/v1/bookings/", "/api/v1/dashboard/",
                                 "/api/v1/payments/", "/api/v1/expenses/", "/api/v1/calendar/"])
def test_query_count_does_not_grow(client, url):
    client.force_login(user("owner"))
    seed(4);  small = count(client, url)
    seed(40); big = count(client, url)
    assert big <= small + 1, f"{url}: {small} queries for 4 rows but {big} for 44 rows (N+1?)"
    assert big <= 30, f"{url}: too many queries ({big})"

def test_pending_total_matches_python_calculation():
    seed(15)
    b = Booking.objects.first()
    Payment.objects.create(booking=b, amount=b.balance)                         # fully paid
    Booking.objects.filter(pk=Booking.objects.last().pk).update(status="cancelled")
    expected = sum((x.balance_amt for x in services.with_money(Booking.objects.exclude(status="cancelled")) if x.balance_amt > 0), Decimal("0"))
    assert services.pending_total() == expected and expected > 0

def test_detail_page_query_count_is_constant(client):
    client.force_login(user("owner"))
    seed(3)
    b = Booking.objects.first()
    for _ in range(25):
        Payment.objects.create(booking=b, amount=1, date=D)
    assert count(client, f"/bookings/{b.pk}/") <= 20
