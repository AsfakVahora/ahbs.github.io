"""Report numbers. Income is cash-based (payments received minus refunds, by payment date);
bookings / pending are counted by event start date. Cancelled bookings are excluded."""
import calendar
import datetime as dt
from collections import OrderedDict, defaultdict
from decimal import Decimal
from django.db.models import Sum
from django.utils import timezone
from apps.bookings.models import Booking
from apps.bookings.services import pay_status, with_money
from apps.core.dates import financial_year_range
from apps.core.models import BusinessProfile
from apps.expenses.models import Expense
from apps.payments.models import Payment

ZERO = Decimal("0")


def parse_filters(params, today=None):
    """Returns (start, end, hall_id|None). Accepts ?from=&to=, ?month=YYYY-MM, ?preset=fy|month. Default = this month."""
    today = today or timezone.localdate()

    def d(v):
        try:
            return dt.date.fromisoformat(v)
        except (TypeError, ValueError):
            return None
    start, end = d(params.get("from")), d(params.get("to"))
    if not (start and end):
        month, preset = params.get("month"), params.get("preset")
        if preset == "fy":
            start, end = financial_year_range(today, BusinessProfile.get().fy_start_month)
        else:
            try:
                y, m = map(int, month.split("-")) if month else (today.year, today.month)
                start = dt.date(y, m, 1)
            except (ValueError, AttributeError):
                start = today.replace(day=1)
            end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    if end < start:
        start, end = end, start
    hall = params.get("hall")
    return start, end, int(hall) if hall and hall.isdigit() else None


def _months(start, end, cap=36):
    y, m, out = start.year, start.month, []
    while (y, m) <= (end.year, end.month) and len(out) < cap:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def build_report(start, end, hall_id=None):
    bq = Booking.objects.exclude(status="cancelled").filter(start_date__gte=start, start_date__lte=end)
    if hall_id:
        bq = bq.filter(hall_id=hall_id)
    rows = list(with_money(bq.select_related("hall", "customer")).order_by("start_date", "id"))
    for b in rows:
        b.pstatus = pay_status(b.net_paid, b.balance_amt)

    pq = Payment.objects.filter(date__gte=start, date__lte=end).select_related("booking__hall")
    if hall_id:
        pq = pq.filter(booking__hall_id=hall_id)
    income, hall_income, month_income = ZERO, defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for p in pq:
        amt = p.amount if p.kind == "payment" else -p.amount
        income += amt
        hall_income[p.booking.hall.name] += amt
        month_income[p.date.strftime("%Y-%m")] += amt

    eq = Expense.objects.filter(date__gte=start, date__lte=end).select_related("category")
    month_exp, cat_exp = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for e in eq:
        month_exp[e.date.strftime("%Y-%m")] += e.amount
        cat_exp[e.category.display_name] += e.amount
    expenses = sum(month_exp.values(), ZERO)

    halls = OrderedDict()
    events = OrderedDict()
    for b in rows:
        h = halls.setdefault(b.hall.name, {"name": b.hall.name, "bookings": 0, "value": ZERO, "income": ZERO})
        h["bookings"] += 1; h["value"] += b.payable_amt
        e = events.setdefault(b.event_type, {"name": b.get_event_type_display(), "bookings": 0, "value": ZERO})
        e["bookings"] += 1; e["value"] += b.payable_amt
    for name, v in hall_income.items():
        halls.setdefault(name, {"name": name, "bookings": 0, "value": ZERO, "income": ZERO})["income"] = v

    months = _months(start, end)
    return {
        "start": start, "end": end, "hall_id": hall_id,
        "total_bookings": len(rows), "booked_value": sum((b.payable_amt for b in rows), ZERO),
        "income": income, "expenses": expenses,
        # expenses are not tied to a hall, so profit is only meaningful when all halls are included
        "net_profit": None if hall_id else income - expenses,
        "pending": sum((b.balance_amt for b in rows if b.balance_amt > 0), ZERO),
        "halls": list(halls.values()), "events": list(events.values()),
        "monthly": [{"month": m, "income": month_income.get(m, ZERO), "expenses": month_exp.get(m, ZERO)} for m in months],
        "expense_categories": sorted(({"name": k, "total": v} for k, v in cat_exp.items()), key=lambda x: -x["total"]),
        "rows": rows,
    }


def jsonable(r):
    """Report without model instances (for the API)."""
    out = {k: v for k, v in r.items() if k != "rows"}
    out["bookings"] = [{"id": b.id, "date": b.start_date, "hall": b.hall.name, "customer": b.customer.name,
                        "total": b.payable_amt, "paid": b.net_paid, "balance": b.balance_amt, "payment_status": b.pstatus}
                       for b in r["rows"]]
    return out


def bar_chart_svg(monthly, w=640, h=200):
    """Small dependency-free SVG bar chart (income vs expenses) for the PDF."""
    if not monthly:
        return ""
    top = max([float(m["income"]) for m in monthly] + [float(m["expenses"]) for m in monthly] + [1])
    gw = (w - 40) / len(monthly)
    bw = min(22, gw / 2.6)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + 28}" width="100%">',
             f'<line x1="30" y1="{h}" x2="{w}" y2="{h}" stroke="#94a3b8"/>']
    for i, m in enumerate(monthly):
        x = 36 + i * gw
        for j, (key, colour) in enumerate((("income", "#0d9488"), ("expenses", "#f59e0b"))):
            v = float(m[key]) / top * (h - 14)
            parts.append(f'<rect x="{x + j * (bw + 2):.1f}" y="{h - v:.1f}" width="{bw:.1f}" height="{v:.1f}" fill="{colour}"/>')
        parts.append(f'<text x="{x:.1f}" y="{h + 14}" font-size="9" fill="#475569">{m["month"][2:]}</text>')
    parts.append("</svg>")
    return "".join(parts)
