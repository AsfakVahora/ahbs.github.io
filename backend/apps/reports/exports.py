import csv
import io
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import translation
from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from apps.core.models import BusinessProfile
from apps.payments.receipts import _fonts
from .services import bar_chart_svg

MONEY = '[$₹-4009]#,##,##0.00'


def _f(v):
    return float(v) if v is not None else None


def to_csv(r) -> bytes:
    """UTF-8 with BOM so Excel shows Gujarati / Hindi correctly."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([_("Report"), r["start"].isoformat(), r["end"].isoformat()])
    for label, key in ((_("Total bookings"), "total_bookings"), (_("Total income"), "income"), (_("Total expenses"), "expenses"),
                       (_("Net profit"), "net_profit"), (_("Pending balance"), "pending")):
        w.writerow([label, r[key] if r[key] is not None else ""])
    w.writerow([])
    w.writerow([_("Date"), _("Hall"), _("Customer name"), _("Mobile"), _("Event type"), _("Time slot"), _("Status"),
                _("Total rent"), _("Discount"), _("Paid"), _("Balance")])
    for b in r["rows"]:
        w.writerow([b.start_date.strftime("%d/%m/%Y"), b.hall.name, b.customer.name, b.customer.mobile, b.get_event_type_display(),
                    b.get_slot_display(), b.get_status_display(), b.total_rent, b.discount, b.net_paid, b.balance_amt])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def to_xlsx(r) -> bytes:
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0D9488")

    def sheet(title, header, rows, money_cols=()):
        ws = wb.create_sheet(title[:30])
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
        for row in rows:
            ws.append(row)
        for col in money_cols:
            for cell in ws[get_column_letter(col)][1:]:
                cell.number_format = MONEY
        for i in range(1, len(header) + 1):
            width = max(len(str(c.value)) if c.value is not None else 0 for c in ws[get_column_letter(i)])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 3, 12), 40)
        ws.freeze_panes = "A2"
        return ws

    wb.remove(wb.active)
    sheet(_("Summary"), [_("Item"), _("Value")], [
        [_("From"), r["start"].strftime("%d/%m/%Y")], [_("To"), r["end"].strftime("%d/%m/%Y")],
        [_("Total bookings"), r["total_bookings"]], [_("Total rent"), _f(r["booked_value"])], [_("Total income"), _f(r["income"])],
        [_("Total expenses"), _f(r["expenses"])], [_("Net profit"), _f(r["net_profit"])], [_("Pending balance"), _f(r["pending"])]])
    ws = wb[_("Summary")[:30]]
    for row in range(5, 10):
        ws.cell(row=row, column=2).number_format = MONEY
    sheet(_("Bookings"), [_("Date"), _("Hall"), _("Customer name"), _("Mobile"), _("Event type"), _("Time slot"), _("Status"),
                          _("Total rent"), _("Discount"), _("Paid"), _("Balance")],
          [[b.start_date, b.hall.name, b.customer.name, b.customer.mobile, b.get_event_type_display(), b.get_slot_display(),
            b.get_status_display(), _f(b.total_rent), _f(b.discount), _f(b.net_paid), _f(b.balance_amt)] for b in r["rows"]],
          money_cols=(8, 9, 10, 11))
    for row in wb[_("Bookings")[:30]].iter_rows(min_row=2, max_col=1):
        row[0].number_format = "DD/MM/YYYY"
    sheet(_("Hall-wise"), [_("Hall"), _("Bookings"), _("Total rent"), _("Income")],
          [[h["name"], h["bookings"], _f(h["value"]), _f(h["income"])] for h in r["halls"]], money_cols=(3, 4))
    sheet(_("Event type"), [_("Event type"), _("Bookings"), _("Total rent")],
          [[e["name"], e["bookings"], _f(e["value"])] for e in r["events"]], money_cols=(3,))
    sheet(_("Monthly"), [_("Month"), _("Income"), _("Expenses")],
          [[m["month"], _f(m["income"]), _f(m["expenses"])] for m in r["monthly"]], money_cols=(2, 3))
    sheet(_("Expense categories"), [_("Category"), _("Total expenses")],
          [[c["name"], _f(c["total"])] for c in r["expense_categories"]], money_cols=(2,))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf(r, lang=None) -> bytes:
    from weasyprint import HTML
    lang = lang or translation.get_language() or "gu"
    with translation.override(lang):
        html = render_to_string("reports/report_pdf.html", {
            "r": r, "profile": BusinessProfile.get(), "fonts": _fonts(True), "chart": bar_chart_svg(r["monthly"]), "lang": lang})
    return HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()
