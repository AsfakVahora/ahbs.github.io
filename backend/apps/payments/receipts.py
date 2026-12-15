"""Receipt HTML / PDF rendering."""
from decimal import Decimal
from urllib.parse import quote
import segno
from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.template.loader import render_to_string
from django.utils import translation
from apps.core.models import BusinessProfile
from apps.core.numwords import amount_in_words

LANGS = ("gu", "hi", "en")
FONT_FILES = {"sans_r": "NotoSans-Regular.ttf", "sans_b": "NotoSans-Bold.ttf",
              "gu_r": "NotoSansGujarati-Regular.ttf", "gu_b": "NotoSansGujarati-Bold.ttf",
              "hi_r": "NotoSansDevanagari-Regular.ttf", "hi_b": "NotoSansDevanagari-Bold.ttf"}


def pick_language(payment, lang=None):
    if lang in LANGS:
        return lang
    c_lang = payment.booking.customer.language
    return c_lang if c_lang in LANGS else "gu"


def _fonts(pdf: bool):
    if pdf:
        base = settings.BASE_DIR / "static" / "fonts"
        return {k: (base / f).as_uri() for k, f in FONT_FILES.items()}
    return {k: staticfiles_storage.url(f"fonts/{f}") for k, f in FONT_FILES.items()}


def render_receipt_html(payment, lang=None, pdf=False, request=None):
    """Render inside translation.override(lang) so labels, choices and amount-in-words share one language."""
    lang = pick_language(payment, lang)
    booking, customer = payment.booking, payment.booking.customer
    with translation.override(lang):
        profile = BusinessProfile.get()
        net = Decimal("0")
        for p in booking.payments.filter(id__lte=payment.id):  # money position right after this entry
            net += p.amount if p.kind == "payment" else -p.amount
        balance_after = booking.payable - net
        # QR = "scan to pay the remaining balance" (any UPI app). Shown only if a UPI ID is saved in Settings and money is pending.
        qr_svg = ""
        if profile.upi_id and balance_after > 0 and payment.kind == "payment" and booking.status != "cancelled":
            upi = (f"upi://pay?pa={quote(profile.upi_id)}&pn={quote(profile.name[:40])}&am={balance_after:.2f}"
                   f"&cu=INR&tn={quote(payment.receipt_no)}")
            qr_svg = segno.make(upi, error="m").svg_inline(scale=3, border=1, dark="#111")
        wa_url = wa_text = ""
        if not pdf:
            from apps.bookings.whatsapp import build_message
            wa_url, wa_text = build_message(booking, "payment_received", lang, payment)
        logo = ""
        if profile.logo:
            logo = (settings.BASE_DIR / profile.logo.path).as_uri() if pdf else profile.logo.url
        ctx = {
            "p": payment, "b": booking, "c": customer, "profile": profile, "lang": lang, "pdf": pdf, "logo": logo,
            "words": amount_in_words(payment.amount, lang), "paid_upto": net, "balance_after": balance_after,
            "qr_svg": qr_svg, "wa_url": wa_url, "wa_text": wa_text, "fonts": _fonts(pdf),
            "langs": [("gu", "ગુજરાતી"), ("hi", "हिन्दी"), ("en", "English")],
        }
        return render_to_string("payments/receipt.html", ctx, request=request)


def render_receipt_pdf(payment, lang=None) -> bytes:
    from weasyprint import HTML  # imported lazily: needs pango (see Dockerfile)
    html = render_receipt_html(payment, lang, pdf=True)
    return HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()
