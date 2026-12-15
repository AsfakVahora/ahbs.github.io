"""Amount in words using the Indian system (thousand / lakh / crore) in English, Hindi and Gujarati."""
from decimal import ROUND_HALF_UP, Decimal

EN_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
           "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
EN_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

# index 1..99
HI = ("_ एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस "
      "इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस "
      "सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास "
      "इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ "
      "अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी "
      "बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे "
      "छियानवे सत्तानवे अट्ठानवे निन्यानवे").split(" ")
GU = ("_ એક બે ત્રણ ચાર પાંચ છ સાત આઠ નવ દસ અગિયાર બાર તેર ચૌદ પંદર સોળ સત્તર અઢાર ઓગણીસ વીસ "
      "એકવીસ બાવીસ તેવીસ ચોવીસ પચ્ચીસ છવ્વીસ સત્તાવીસ અઠ્ઠાવીસ ઓગણત્રીસ ત્રીસ એકત્રીસ બત્રીસ તેત્રીસ ચોત્રીસ "
      "પાંત્રીસ છત્રીસ સાડત્રીસ આડત્રીસ ઓગણચાલીસ ચાલીસ એકતાલીસ બેતાલીસ તેંતાલીસ ચુંમાલીસ પિસ્તાલીસ છેતાલીસ "
      "સુડતાલીસ અડતાલીસ ઓગણપચાસ પચાસ એકાવન બાવન ત્રેપન ચોપન પંચાવન છપ્પન સત્તાવન અઠ્ઠાવન ઓગણસાઠ સાઠ એકસઠ "
      "બાસઠ ત્રેસઠ ચોસઠ પાંસઠ છાસઠ સડસઠ અડસઠ ઓગણોસિત્તેર સિત્તેર એકોતેર બોતેર તોતેર ચુમોતેર પંચોતેર છોતેર "
      "સિત્યોતેર ઇઠ્યોતેર ઓગણએંસી એંસી એકાસી બ્યાસી ત્યાસી ચોર્યાસી પંચાસી છ્યાસી સત્યાસી અઠ્યાસી નેવ્યાસી "
      "નેવું એકાણું બાણું ત્રાણું ચોરાણું પંચાણું છન્નું સત્તાણું અઠ્ઠાણું નવ્વાણું").split(" ")
HI[0] = GU[0] = ""
assert len(HI) == 100 and len(GU) == 100, (len(HI), len(GU))

UNITS = {  # (crore, lakh, thousand, hundred)
    "hi": ("करोड़", "लाख", "हज़ार", "सौ"),
    "gu": ("કરોડ", "લાખ", "હજાર", "સો"),
    "en": ("Crore", "Lakh", "Thousand", "Hundred"),
}
ZERO = {"en": "Zero", "hi": "शून्य", "gu": "શૂન્ય"}
RUPEES = {"en": ("Rupees", "Only"), "hi": ("रुपये", "मात्र"), "gu": ("રૂપિયા", "પૂરા")}
PAISE = {"en": ("and", "Paise"), "hi": ("और", "पैसे"), "gu": ("અને", "પૈસા")}


def _below_100(n: int, lang: str) -> str:
    if lang == "hi":
        return HI[n]
    if lang == "gu":
        return GU[n]
    if n < 20:
        return EN_ONES[n]
    return EN_TENS[n // 10] + ("-" + EN_ONES[n % 10] if n % 10 else "")


def number_to_words(n: int, lang: str = "en") -> str:
    """Whole number in Indian grouping. lang in en/hi/gu."""
    lang = lang if lang in UNITS else "en"
    if n == 0:
        return ZERO[lang]
    parts = []
    crore, rest = divmod(n, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1000)
    hundred, below = divmod(rest, 100)
    u_cr, u_lk, u_th, u_hu = UNITS[lang]
    if crore:
        parts.append(f"{number_to_words(crore, lang)} {u_cr}")  # crore itself may be >= 100
    if lakh:
        parts.append(f"{_below_100(lakh, lang)} {u_lk}")
    if thousand:
        parts.append(f"{_below_100(thousand, lang)} {u_th}")
    if hundred:
        parts.append(f"{_below_100(hundred, lang)} {u_hu}")
    if below:
        parts.append(_below_100(below, lang))
    return " ".join(parts)


def amount_in_words(amount, lang: str = "en") -> str:
    """12500.50 -> 'Rupees Twelve Thousand Five Hundred and Fifty Paise Only' (en) / '... रुपये ... मात्र' (hi)."""
    lang = lang if lang in UNITS else "en"
    amt = Decimal(amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rupees, paise = int(amt), int((amt - int(amt)) * 100)
    words = number_to_words(rupees, lang)
    r_word, end = RUPEES[lang]
    and_w, p_word = PAISE[lang]
    paise_part = f" {and_w} {number_to_words(paise, lang)} {p_word}" if paise else ""
    if lang == "en":
        return f"{r_word} {words}{paise_part} {end}"
    return f"{words} {r_word}{paise_part} {end}"
