import datetime as dt
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlparse
import pytest
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import Booking, Customer
from apps.core.models import BusinessProfile, WhatsAppTemplate
from apps.core.numwords import amount_in_words as words
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall
from apps.payments.models import Payment

pytestmark = pytest.mark.django_db
TODAY = dt.date.today()


def user(role): return User.objects.create_user(username=role, password="x", role=role, language="en")


@pytest.fixture
def setup():
    hall = Hall.objects.create(name="Anand Hall")
    cust = Customer.objects.create(name="Ramesh Patel", mobile="9876543210", language="gu")
    b = Booking.objects.create(customer=cust, hall=hall, start_date=TODAY + dt.timedelta(days=5),
                               end_date=TODAY + dt.timedelta(days=5), total_rent=Decimal("125000"), discount=Decimal("5000"))
    p1 = Payment.objects.create(booking=b, amount=Decimal("25000"), date=TODAY)
    p2 = Payment.objects.create(booking=b, amount=Decimal("40000.50"), date=TODAY)
    return b, p1, p2


# ---------- amount in words ----------
def test_words_english():
    assert words(125000, "en") == "Rupees One Lakh Twenty-Five Thousand Only"
    assert words("25000.50", "en") == "Rupees Twenty-Five Thousand and Fifty Paise Only"
    assert words(10000000, "en") == "Rupees One Crore Only"

def test_words_hindi_gujarati():
    assert words(125000, "hi") == "एक लाख पच्चीस हज़ार रुपये मात्र"
    assert words(125000, "gu") == "એક લાખ પચ્ચીસ હજાર રૂપિયા પૂરા"
    assert words(12500, "gu") == "બાર હજાર પાંચ સો રૂપિયા પૂરા"
    assert words(99, "hi") == "निन्यानवे रुपये मात्र"

def test_words_every_number_below_100_has_a_word():
    from apps.core.numwords import number_to_words
    for lang in ("en", "hi", "gu"):
        assert all(number_to_words(n, lang).strip() for n in range(1, 100))


# ---------- receipts ----------
def test_receipt_page_in_customer_language(client, setup):
    b, p1, _ = setup
    client.force_login(user("staff"))
    html = client.get(f"/payments/{p1.pk}/receipt/").content.decode()     # customer language = Gujarati
    assert p1.receipt_no in html and "પેમેન્ટ રસીદ" in html and "પચ્ચીસ હજાર" in html
    assert "<svg" not in html.split('id="receipt-sheet"')[1]               # no UPI ID saved -> no confusing QR
    en = client.get(f"/payments/{p1.pk}/receipt/?lang=en").content.decode()
    assert "Payment receipt" in en and "Twenty-Five Thousand" in en

def test_receipt_balance_is_after_that_payment(client, setup):
    b, p1, p2 = setup
    client.force_login(user("owner"))
    h1 = client.get(f"/payments/{p1.pk}/receipt/?lang=en").content.decode()
    h2 = client.get(f"/payments/{p2.pk}/receipt/?lang=en").content.decode()
    assert "₹95,000" in h1          # 125000 - 5000 - 25000
    assert "₹54,999.50" in h2       # after second payment

def test_receipt_uses_business_profile(client, setup):
    BusinessProfile.objects.update_or_create(pk=1, defaults={"name": "Shree Anand Party Plot", "gst_no": "24ABCDE1234F1Z5", "receipt_footer": "No refund after event"})
    _, p1, _ = setup
    client.force_login(user("owner"))
    html = client.get(f"/payments/{p1.pk}/receipt/?lang=en").content.decode()
    assert "Shree Anand Party Plot" in html and "24ABCDE1234F1Z5" in html and "No refund after event" in html

def test_receipt_requires_login(client, setup):
    assert client.get(f"/payments/{setup[1].pk}/receipt/").status_code == 302

def test_receipt_pdf(client, setup):
    pytest.importorskip("weasyprint")
    client.force_login(user("owner"))
    for lang in ("gu", "hi", "en"):
        r = client.get(f"/payments/{setup[1].pk}/receipt.pdf?lang={lang}")
        assert r.status_code == 200 and r.content[:4] == b"%PDF", lang
        assert "HB-" in r["Content-Disposition"]

def test_receipt_pdf_api(setup):
    pytest.importorskip("weasyprint")
    c = APIClient(); c.force_authenticate(user("manager"))
    r = c.get(f"/api/v1/payments/{setup[1].pk}/receipt/?lang=hi")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


def test_receipt_whatsapp_pdf_button_fallback_and_translations(client, setup):
    from django.utils.html import escapejs

    _, p1, _ = setup
    client.force_login(user("staff"))

    expected_labels = {
        "en": ("WhatsApp (PDF Receipt)", "attach the downloaded PDF file manually"),
        "hi": ("WhatsApp (PDF रसीद)", "WhatsApp चैट में डाउनलोड की गई PDF"),
        "gu": ("WhatsApp (PDF રસીદ)", "WhatsApp ચેટમાં ડાઉનલોડ કરેલી PDF"),
    }
    for lang, (btn_label, notice_part) in expected_labels.items():
        html = client.get(f"/payments/{p1.pk}/receipt/?lang={lang}").content.decode()
        assert 'id="wa-pdf"' in html
        assert btn_label in html
        assert notice_part in html
        assert f"/payments/{p1.pk}/receipt.pdf?lang={lang}" in html
        assert p1.receipt_no in html
        assert f'var pdfName = "{escapejs(p1.receipt_no)}.pdf";' in html
        assert '"application/pdf"' in html
        assert "navigator.canShare" in html and "navigator.share" in html
        assert "a.download = filename" in html and "window.open(waUrl" in html
        # Existing WhatsApp text and receipt image buttons remain intact
        assert 'id="wa-image"' in html
        assert "https://wa.me/919876543210?text=" in html

    # Verify PDF endpoint returns actual PDF bytes with expected filename
    pdf_resp = client.get(f"/payments/{p1.pk}/receipt.pdf?lang=gu")
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"
    assert f'filename="{p1.receipt_no}.pdf"' in pdf_resp["Content-Disposition"]
    assert pdf_resp.content[:4] == b"%PDF"


# ---------- WhatsApp ----------
def msg(url): return unquote(parse_qs(urlparse(url).query)["text"][0])

def test_whatsapp_redirect_gujarati_default(client, setup):
    b, p1, _ = setup
    client.force_login(user("staff"))
    r = client.get(f"/bookings/{b.pk}/whatsapp/booking_confirmation/")
    assert r.status_code == 302 and r.url.startswith("https://wa.me/919876543210?text=")
    text = msg(r.url)
    assert "નમસ્તે Ramesh Patel" in text and "Anand Hall" in text and "₹1,20,000" in text and "₹65,000.50" in text and "₹54,999.50" in text

def test_whatsapp_payment_received_and_lang_override(client, setup):
    b, p1, p2 = setup
    client.force_login(user("staff"))
    r = client.get(f"/bookings/{b.pk}/whatsapp/payment_received/?payment={p2.pk}&lang=en")
    t = msg(r.url)
    assert "we received ₹40,000.50" in t and p2.receipt_no in t and "Balance: ₹54,999.50" in t

def test_whatsapp_unknown_type_404_and_custom_template(client, setup):
    b, *_ = setup
    client.force_login(user("owner"))
    assert client.get(f"/bookings/{b.pk}/whatsapp/hack/").status_code == 404
    WhatsAppTemplate.objects.create(key="payment_reminder", language="en", body="Pay {balance} {name}! {unknown} {name.__class__}")
    t = msg(client.get(f"/bookings/{b.pk}/whatsapp/payment_reminder/?lang=en").url)
    assert t.startswith("Pay ₹54,999.50 Ramesh Patel!") and "{unknown}" in t and "{name.__class__}" in t  # safe: no code execution

def test_whatsapp_api(setup):
    b, *_ = setup
    c = APIClient(); c.force_authenticate(user("staff"))
    r = c.get(f"/api/v1/bookings/{b.pk}/whatsapp/?type=event_reminder&lang=hi")
    assert r.status_code == 200 and "https://wa.me/91" in r.data["url"] and "आपका स्वागत है" in r.data["message"]
    assert c.get(f"/api/v1/bookings/{b.pk}/whatsapp/?type=bad").status_code == 400


# ---------- expenses ----------
def exp_data(**kw):
    cat = ExpenseCategory.objects.get(name="Electricity")
    d = {"date": TODAY.isoformat(), "category": cat.id, "amount": "4500", "mode": "cash", "note": "Light bill"}
    d.update(kw); return d

def test_default_categories_seeded():
    names = set(ExpenseCategory.objects.values_list("name", flat=True))
    assert {"Electricity", "Salary", "Cleaning", "Decoration", "Repair", "Maintenance", "Other"} <= names

def test_expense_crud_and_totals(client):
    client.force_login(user("manager"))
    assert client.post("/expenses/new/", exp_data()).status_code == 302
    assert client.post("/expenses/new/", exp_data(amount="500", note="Tea")).status_code == 302
    e = Expense.objects.get(note="Tea")
    html = client.get("/expenses/").content.decode()
    assert "₹5,000" in html and "Light bill" in html
    assert client.post(f"/expenses/{e.pk}/edit/", exp_data(amount="700", note="Tea")).status_code == 302
    e.refresh_from_db(); assert e.amount == 700
    assert client.post(f"/expenses/{e.pk}/delete/").status_code == 302 and Expense.objects.count() == 1
    assert client.post("/expenses/new/", exp_data(amount="0")).status_code == 200      # invalid -> form again

def test_expense_category_add_and_hindi_name(client):
    client.force_login(user("owner"))
    client.post("/expenses/categories/add/", {"name": "Generator", "name_hi": "जनरेटर", "name_gu": "જનરેટર"})
    c = ExpenseCategory.objects.get(name="Generator")
    from django.utils import translation
    with translation.override("gu"):
        assert c.display_name == "જનરેટર"
    with translation.override("en"):
        assert c.display_name == "Generator"

def test_expenses_forbidden_for_staff(client):
    staff = user("staff")
    client.force_login(staff)
    assert client.get("/expenses/").status_code == 403
    assert client.post("/expenses/new/", exp_data()).status_code == 403
    api = APIClient(); api.force_authenticate(staff)
    assert api.get("/api/v1/expenses/").status_code == 403


def test_expense_receipt_upload_image_and_pdf_and_display(client, settings, tmp_path):
    import io as pyio
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile

    settings.MEDIA_ROOT = tmp_path
    owner = user("owner")
    client.force_login(owner)

    # 1. Valid JPEG image upload
    img_buf = pyio.BytesIO()
    Image.new("RGB", (20, 20), "teal").save(img_buf, format="JPEG")
    jpg_file = SimpleUploadedFile("receipt.jpg", img_buf.getvalue(), content_type="image/jpeg")
    r_img = client.post("/expenses/new/", exp_data(note="Diesel bill", bill=jpg_file))
    assert r_img.status_code == 302
    exp_img = Expense.objects.get(note="Diesel bill")
    assert exp_img.bill.name.startswith("bills/")
    assert exp_img.bill.url in client.get("/expenses/").content.decode()
    assert exp_img.bill.url in client.get(f"/expenses/{exp_img.pk}/edit/").content.decode()
    media_img = client.get(exp_img.bill.url)
    assert media_img.status_code == 200
    media_img.close()

    # 2. Valid PDF receipt upload
    pdf_bytes = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
    pdf_file = SimpleUploadedFile("vendor_receipt.pdf", pdf_bytes, content_type="application/pdf")
    r_pdf = client.post("/expenses/new/", exp_data(note="Vendor PDF", bill=pdf_file))
    assert r_pdf.status_code == 302
    exp_pdf = Expense.objects.get(note="Vendor PDF")
    assert exp_pdf.bill.name.endswith(".pdf")
    assert exp_pdf.bill.url in client.get("/expenses/").content.decode()
    media_pdf = client.get(exp_pdf.bill.url)
    assert media_pdf.status_code == 200 and "pdf" in media_pdf["Content-Type"].lower()
    media_pdf.close()

    # 3. Editing without re-uploading preserves existing receipt
    r_edit = client.post(f"/expenses/{exp_pdf.pk}/edit/", exp_data(note="Vendor PDF updated"))
    assert r_edit.status_code == 302
    exp_pdf.refresh_from_db()
    assert exp_pdf.bill.name.endswith(".pdf")

    # 4. Invalid / spoofed files are rejected cleanly
    bad_pdf = SimpleUploadedFile("fake.pdf", b"not actually a pdf", content_type="application/pdf")
    r_bad = client.post("/expenses/new/", exp_data(note="Spoofed", bill=bad_pdf))
    assert r_bad.status_code == 200 and not Expense.objects.filter(note="Spoofed").exists()
    assert "Upload a valid JPG, PNG, WebP, or PDF receipt." in r_bad.content.decode()

    bad_ext = SimpleUploadedFile("script.txt", b"hello", content_type="text/plain")
    r_ext = client.post("/expenses/new/", exp_data(note="BadExt", bill=bad_ext))
    assert r_ext.status_code == 200 and not Expense.objects.filter(note="BadExt").exists()

def test_expense_api_and_dashboard_net_profit(setup):
    c = APIClient(); c.force_authenticate(user("owner"))
    assert c.post("/api/v1/expenses/", exp_data(amount="10000"), format="json").status_code == 201
    d = c.get("/api/v1/dashboard/").data
    assert Decimal(str(d["month_expenses"])) == 10000
    assert Decimal(str(d["net_profit"])) == Decimal(str(d["month_income"])) - 10000
    assert c.get("/api/v1/expenses/?search=light").data["count"] == 1

def test_dashboard_and_detail_pages_render(client, setup):
    b, *_ = setup
    client.force_login(user("owner"))
    assert "Net profit" in client.get("/").content.decode()
    html = client.get(f"/bookings/{b.pk}/").content.decode()
    assert "/receipt/" in html and "/whatsapp/booking_confirmation/" in html
