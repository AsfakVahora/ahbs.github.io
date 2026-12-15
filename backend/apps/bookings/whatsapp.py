"""WhatsApp click-to-chat (wa.me) links with ready-made messages in English / Hindi / Gujarati."""
import re
from urllib.parse import quote
from django.utils import translation
from apps.core.models import BusinessProfile, WhatsAppTemplate
from apps.core.templatetags.hb import inr

KEYS = ("booking_confirmation", "payment_received", "payment_reminder", "event_reminder")

DEFAULTS = {
    "booking_confirmation": {
        "en": "Hello {name}, your booking at {hall} on {date} ({slot}) is confirmed. Total: {total}, Paid: {paid}, Balance: {balance}. Thank you! - {business}",
        "hi": "नमस्ते {name}, {hall} में {date} ({slot}) की आपकी बुकिंग पक्की हो गई है। कुल: {total}, चुकाया: {paid}, बाकी: {balance}। धन्यवाद! - {business}",
        "gu": "નમસ્તે {name}, {hall} માં {date} ({slot}) નું તમારું બુકિંગ પાકું થયું છે. કુલ: {total}, ચૂકવેલ: {paid}, બાકી: {balance}. આભાર! - {business}"},
    "payment_received": {
        "en": "Hello {name}, we received {amount} (receipt {receipt}) for your booking on {date} at {hall}. Balance: {balance}. Thank you! - {business}",
        "hi": "नमस्ते {name}, {date} को {hall} की बुकिंग के लिए {amount} प्राप्त हुए (रसीद {receipt})। बाकी: {balance}। धन्यवाद! - {business}",
        "gu": "નમસ્તે {name}, {date} ના {hall} ના બુકિંગ માટે {amount} મળ્યા (રસીદ {receipt}). બાકી: {balance}. આભાર! - {business}"},
    "payment_reminder": {
        "en": "Hello {name}, a gentle reminder: {balance} is pending for your booking at {hall} on {date}. Please pay at your earliest convenience. - {business}",
        "hi": "नमस्ते {name}, विनम्र याद: {date} को {hall} की बुकिंग के {balance} बाकी हैं। कृपया जल्द भुगतान करें। - {business}",
        "gu": "નમસ્તે {name}, નમ્ર યાદ: {date} ના {hall} ના બુકિંગના {balance} બાકી છે. કૃપા કરીને જલ્દી ચૂકવણી કરો. - {business}"},
    "event_reminder": {
        "en": "Hello {name}, your event at {hall} is on {date} ({slot}). Pending balance: {balance}. We look forward to hosting you! - {business}",
        "hi": "नमस्ते {name}, {hall} में आपका कार्यक्रम {date} ({slot}) को है। बाकी राशि: {balance}। आपका स्वागत है! - {business}",
        "gu": "નમસ્તે {name}, {hall} માં તમારો પ્રસંગ {date} ({slot}) ના રોજ છે. બાકી રકમ: {balance}. તમારું સ્વાગત છે! - {business}"},
}


def get_body(key: str, lang: str) -> str:
    row = WhatsAppTemplate.objects.filter(key=key, language=lang).first()
    return row.body if row and row.body.strip() else DEFAULTS[key][lang]


def fill(body: str, values: dict) -> str:
    """Replace {placeholders}; unknown ones are left as typed (no code execution, unlike str.format)."""
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), body)


def build_message(booking, key: str, lang: str | None = None, payment=None):
    """Return (wa.me url, message text)."""
    if key not in KEYS:
        raise ValueError("unknown message type")
    customer = booking.customer
    lang = lang if lang in ("en", "hi", "gu") else (customer.language if customer.language in ("en", "hi", "gu") else "gu")
    with translation.override(lang):
        paid = booking.paid_total
        values = {
            "name": customer.name, "hall": booking.hall.name, "date": booking.start_date.strftime("%d/%m/%Y"),
            "slot": str(booking.get_slot_display()), "total": inr(booking.payable), "paid": inr(paid),
            "balance": inr(booking.payable - paid), "business": BusinessProfile.get().name,
            "amount": inr(payment.amount) if payment else "", "receipt": payment.receipt_no if payment else "",
        }
        text = fill(get_body(key, lang), values)
    return f"https://wa.me/91{customer.mobile}?text={quote(text)}", text
