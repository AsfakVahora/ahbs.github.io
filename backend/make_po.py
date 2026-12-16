"""Generate locale/hi + locale/gu django.po files (run build_translations.py afterwards to compile)."""
import os, polib
T = {  # english: (hindi, gujarati)
 "Owner": ("मालिक", "માલિક"), "Manager": ("मैनेजर", "મેનેજર"), "Staff": ("स्टाफ", "સ્ટાફ"),
 "Mobile": ("मोबाइल", "મોબાઇલ"), "Login": ("लॉगिन", "લોગિન"), "Logout": ("लॉगआउट", "લોગઆઉટ"),
 "Password": ("पासवर्ड", "પાસવર્ડ"), "Save": ("सहेजें", "સાચવો"),
 "Mobile number or username": ("मोबाइल नंबर या यूज़रनेम", "મોબાઇલ નંબર અથવા યુઝરનેમ"),
 "Please login to continue": ("जारी रखने के लिए लॉगिन करें", "આગળ વધવા માટે લોગિન કરો"),
 "Forgot password?": ("पासवर्ड भूल गए?", "પાસવર્ડ ભૂલી ગયા?"),
 "Change password": ("पासवर्ड बदलें", "પાસવર્ડ બદલો"), "Set PIN": ("पिन सेट करें", "પિન સેટ કરો"),
 "Set 4-digit PIN": ("4 अंकों का पिन सेट करें", "4 અંકનો પિન સેટ કરો"),
 "Enter PIN": ("पिन दर्ज करें", "પિન દાખલ કરો"), "Unlock": ("अनलॉक", "અનલૉક"),
 "Incorrect PIN.": ("गलत पिन।", "ખોટો પિન."), "PIN saved.": ("पिन सहेजा गया।", "પિન સાચવાયો."),
 "PIN must be exactly 4 digits.": ("पिन ठीक 4 अंकों का होना चाहिए।", "પિન બરાબર 4 અંકનો હોવો જોઈએ."),
 "Wrong mobile/username or password. Please try again.": ("मोबाइल/यूज़रनेम या पासवर्ड गलत है। फिर कोशिश करें।", "મોબાઇલ/યુઝરનેમ અથવા પાસવર્ડ ખોટો છે. ફરી પ્રયત્ન કરો."),
 "This account is inactive.": ("यह खाता निष्क्रिय है।", "આ ખાતું નિષ્ક્રિય છે."),
 "Too many failed attempts. Try again in a few minutes.": ("बहुत ज़्यादा गलत प्रयास। कुछ मिनट बाद कोशिश करें।", "ઘણા ખોટા પ્રયાસો. થોડીવાર પછી ફરી પ્રયત્ન કરો."),
 "Enter a valid 10-digit Indian mobile number.": ("सही 10 अंकों का मोबाइल नंबर दर्ज करें।", "સાચો 10 અંકનો મોબાઇલ નંબર દાખલ કરો."),
 "Active halls": ("सक्रिय हॉल", "સક્રિય હૉલ"), "Your role": ("आपकी भूमिका", "તમારી ભૂમિકા"),
 "Welcome, %(name)s": ("स्वागत है, %(name)s", "સ્વાગત છે, %(name)s"),
 "Bookings, calendar and payments arrive in Stage 2.": ("बुकिंग, कैलेंडर और पेमेंट स्टेज 2 में आएंगे।", "બુકિંગ, કેલેન્ડર અને પેમેન્ટ સ્ટેજ 2 માં આવશે."),
 "Morning": ("सुबह", "સવાર"), "Evening": ("शाम", "સાંજ"), "Full day": ("पूरा दिन", "આખો દિવસ"),
 "Tentative": ("अस्थायी", "કામચલાઉ"), "Confirmed": ("पक्का", "પાકું"), "Completed": ("पूर्ण", "પૂર્ણ"), "Cancelled": ("रद्द", "રદ"),
 "Wedding": ("शादी", "લગ્ન"), "Engagement": ("सगाई", "સગાઈ"), "Reception": ("रिसेप्शन", "રિસેપ્શન"), "Birthday": ("जन्मदिन", "જન્મદિવસ"), "Other": ("अन्य", "અન્ય"),
 "Cash": ("नकद", "રોકડ"), "UPI": ("यूपीआई", "યુપીઆઈ"), "Bank": ("बैंक", "બેંક"), "Cheque": ("चेक", "ચેક"),
 "Payment": ("भुगतान", "ચુકવણી"), "Refund": ("रिफंड", "રિફંડ"),
 "End date cannot be before start date.": ("समाप्ति तिथि शुरुआत से पहले नहीं हो सकती।", "અંતિમ તારીખ શરૂઆતની તારીખ પહેલાં ન હોઈ શકે."),
 "Discount cannot be more than the total rent.": ("छूट कुल किराए से ज़्यादा नहीं हो सकती।", "ડિસ્કાઉન્ટ કુલ ભાડા કરતાં વધુ ન હોઈ શકે."),
 "%(hall)s is already booked on %(date)s (%(who)s). Please choose another date, slot or hall.": (
   "%(hall)s %(date)s को पहले से बुक है (%(who)s)। कृपया दूसरी तारीख, समय या हॉल चुनें।",
   "%(hall)s %(date)s ના રોજ પહેલેથી બુક છે (%(who)s). કૃપા કરીને બીજી તારીખ, સમય અથવા હૉલ પસંદ કરો."),
 "Amount must be more than zero.": ("राशि शून्य से ज़्यादा होनी चाहिए।", "રકમ શૂન્યથી વધુ હોવી જોઈએ."),
 "Overpayment: only ₹%(due)s is pending.": ("अधिक भुगतान: केवल ₹%(due)s बाकी है।", "વધારે ચુકવણી: ફક્ત ₹%(due)s બાકી છે."),
 "Refund cannot be more than the amount received (₹%(paid)s).": ("रिफंड प्राप्त राशि (₹%(paid)s) से ज़्यादा नहीं हो सकता।", "રિફંડ મળેલી રકમ (₹%(paid)s) કરતાં વધુ ન હોઈ શકે."),
}
from translations_stage2 import T2
T.update(T2)
from translations_stage3 import T3
T.update(T3)
from translations_stage4 import T4
T.update(T4)
from translations_stage4b import T5
T.update(T5)
from translations_stage5 import T6
T.update(T6)
for idx, lang in ((0, "hi"), (1, "gu")):
    po = polib.POFile()
    po.metadata = {"Content-Type": "text/plain; charset=utf-8", "Language": lang,
                   "Plural-Forms": "nplurals=2; plural=(n != 1);", "MIME-Version": "1.0",
                   "Content-Transfer-Encoding": "8bit"}
    for k, v in T.items():
        po.append(polib.POEntry(msgid=k, msgstr=v[idx]))
    d = f"locale/{lang}/LC_MESSAGES"
    os.makedirs(d, exist_ok=True)
    po.save(f"{d}/django.po")
