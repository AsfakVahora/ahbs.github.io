# Anand Hall Admin Studio

Complete **admin-only Django booking system** with a GitHub Pages design preview.

- Preview: https://asfakvahora.github.io/ahbs.github.io/
- Mobile preview: https://asfakvahora.github.io/ahbs.github.io/mobile.html
- Django application: repository root (`manage.py`, `apps/`, `templates/`, `static/`).
- GitHub Pages publishing source: `main` branch, `/docs` folder (confirmed in the Pages build logs).

## Hosting boundary
GitHub Pages serves static HTML/CSS/JavaScript. The Pages site contains fictitious
sample records and disabled database writes. It does not provide Django login,
persistent bookings/payments, staff revocation or live social publishing.
Deploy this repository on a Python host using `DEPLOY.md` or `render.yaml` for
the complete authenticated application. Do not enter real customer data on the demo.

## Deploy the full application
Run `python manage.py migrate` and `python manage.py collectstatic --noinput`
after installing requirements. Configure real production environment variables.
See `UI_UPDATE.md` for new analytics, social workflows and staff access controls.
No database, session data, passwords, API tokens, uploaded media or `.env` file
is included in this repository. The Pages demo has no production integration.

---

# Hall Booking Manager

Booking, payments, receipts, WhatsApp, expenses and reports for wedding / event halls in India.
Languages: **English, हिन्दी, ગુજરાતી**. Website + installable phone app (PWA) + REST API for a native Android app.

## Features
Bookings with double-booking protection (per hall, date and slot) - monthly calendar (any month/year) - payments & refunds with
balance and Paid/Partial/Pending - receipts (print / PDF / WhatsApp, amount in words, UPI "pay balance" QR) - WhatsApp reminders in 3 languages
(editable texts) - expenses with bill photos - dashboard (today, next 7 days, month and yearly profit) - reports (PDF / Excel / CSV, charts) -
backup & restore - roles Owner / Manager / Staff - PIN quick-lock - notifications - installable on Android / iPhone.

## Quick start (local)
**Windows PowerShell**
```powershell
cd hallbooking
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python build_translations.py
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo          # optional demo data (python manage.py clear_demo removes it)
python manage.py runserver
```
**Linux / macOS:** same, but `source venv/bin/activate` and `cp .env.example .env`. Open http://127.0.0.1:8000
(PDF needs pango on Linux: `sudo apt install libpango-1.0-0 libpangoft2-1.0-0`; on Windows use Print -> Save as PDF if PDF download shows a message).

## Roles
| | Owner | Manager | Staff |
|---|---|---|---|
| Bookings / payments / calendar | all | all | add + edit (no cancel / delete) |
| Expenses, reports, halls | all | all | - |
| Settings, users, backup & restore | all | - | - |

## Documentation
* **[DEPLOY.md](DEPLOY.md)** - go live: Docker / Ubuntu VPS / Render / Railway, PostgreSQL, HTTPS, backups, install on phone.
* **[docs/API.md](docs/API.md)** + `docs/openapi.yaml` + `/api/docs/` - REST API for the Android app (JWT, endpoints, examples).
* `.env.example` - all settings.

## Tests
`pytest` (SQLite, 116 tests). Against PostgreSQL: `DATABASE_URL=postgres://user:pass@localhost:5432/test pytest`.
Includes double-booking, payments, receipts, permissions, backup/restore, reports, PIN lock, PWA, protected media and query-count (N+1) guards.

## Project layout
`apps/accounts` users, roles, PIN - `apps/halls` - `apps/bookings` bookings, calendar, WhatsApp - `apps/payments` payments, receipts -
`apps/expenses` - `apps/reports` - `apps/core` dashboard, settings, backup, PWA, notifications - `locale/` translations -
`templates/` `static/` - `deploy/` nginx, systemd, cron - `docs/` API docs.
Translations: edit `translations_stage*.py`, then `python make_po.py && python build_translations.py` (`python check_translations.py` lists missing ones).

## Known limits
One hall per booking - media files are stored on the server disk (back up `media/`) - no push notifications (in-app bell + WhatsApp links) -
PWA shows an offline page only; bookings need internet - WhatsApp links open a chat, they cannot attach files automatically.

---
# Change history
## Stage 2 adds
- Booking list (search by name/mobile/date, filters: hall, status, month, payment status, pagination), create/edit form with customer auto-create + advance payment, detail page, cancel, soft delete, edit history
- Payments per booking (cash/UPI/bank/cheque, refunds, overpayment blocked, Paid/Partial/Pending badges)
- Monthly calendar (hall colours, tap a date -> bookings or "New booking" with the date pre-filled)
- Dashboard: today, next 7 days, this month income, total pending balance, recent payments (money stats hidden from Staff)
- Roles: Staff can add/edit bookings and payments; only Owner/Manager can cancel/delete
- Indian number format (Rs 1,25,000), dates DD/MM/YYYY
- `python check_translations.py` lists strings still missing Hindi/Gujarati; edit `translations_stage2.py` then run `python make_po.py && python build_translations.py`

More API endpoints (all under /api/v1/, JWT):
| Endpoint | Purpose |
|---|---|
| /bookings/ | CRUD, `?search=`, `?hall=`, `?status=`, `?start_date__gte=`; DELETE = Owner/Manager |
| /payments/ | list/create/delete (refund = kind "refund"); overpayment returns 400 |
| /customers/ | read-only list + search |
| /calendar/?month=YYYY-MM | bookings + halls (colours) for the month |
| /dashboard/ | today / next 7 days / income / pending |

## Stage 3 adds
- **Receipts:** `/payments/<id>/receipt/` (print view) and `/payments/<id>/receipt.pdf` (download). Business name/logo/address/GST/footer come from the Business profile (edit in /admin/ -> Business profiles until the Stage 4 settings page). Amount in figures + words (English / Hindi / Gujarati, Indian lakh-crore system), QR code, receipt number HB-YYYY-0001, signature area. Language = customer's language, switchable on the receipt page. Noto fonts are bundled in `static/fonts/` so PDFs render Gujarati/Hindi on any server.
- **PDF engine:** WeasyPrint. On Linux install pango (`apt install libpango-1.0-0 libpangoft2-1.0-0`; already in the Dockerfile). If it is missing, the PDF link shows a message and you can still use Print -> Save as PDF.
- **WhatsApp:** buttons on the booking page (confirmation, payment reminder, event reminder) and per payment (payment received). Opens `wa.me/91<mobile>` with the message in the customer's language. Edit message texts in /admin/ -> WhatsApp templates (placeholders: `{name} {hall} {date} {slot} {total} {paid} {balance} {amount} {receipt} {business}`); the Stage 4 settings page will get an editor.
- **Expenses (Owner/Manager only):** daily grouped list with daily + monthly totals, category totals, filters (month / date / category), add/edit/delete, bill photo upload (max 5 MB), add your own categories (English/Hindi/Gujarati names).
- Dashboard now also shows this month's expenses and net profit.
- Media files (logo, bill photos) are served by Django only in DEBUG; in production serve `/media/` with nginx or object storage.

New API endpoints: `GET /api/v1/payments/{id}/receipt/?lang=gu` (PDF), `GET /api/v1/bookings/{id}/whatsapp/?type=payment_reminder&lang=hi` (returns `url` + `message`), `/api/v1/expenses/`, `/api/v1/expense-categories/`; dashboard now includes `month_expenses` and `net_profit`.

## Stage 4 adds
- **Reports** (`/reports/`, Owner/Manager): date range / month / this financial year / hall filter; totals (bookings, income, expenses, net profit, pending), hall-wise and event-type-wise tables, monthly income-vs-expenses bar chart, expense-category doughnut. Export to **PDF**, **Excel** (6 sheets) and **CSV** (UTF-8 with BOM so Gujarati/Hindi open correctly in Excel).
  - Income = payments received minus refunds, by payment date. Bookings / pending = by event start date, cancelled bookings excluded. Expenses are not tied to a hall, so net profit is shown only when "All halls" is selected.
- **Backup & Restore** (`/backup/`, Owner): download one JSON file (bookings incl. soft-deleted, payments, expenses, halls, settings, WhatsApp texts, users). Restore needs a file + typing RESTORE; the file is validated first, a safety copy of the current data is written to `backups/pre-restore-*.json`, and the restore is all-or-nothing. Existing users are never overwritten (no lock-out); users only present in the file are re-created without admin-site rights. Logo / bill photos live in `media/` - back that folder up separately.
- **Automatic backups:** `python manage.py backup_db --keep 30` writes `backups/hallbooking-YYYYMMDD-HHMMSS.json` and removes older ones. Cron example (daily 2 am): `0 2 * * * cd /path/to/hallbooking && venv/bin/python manage.py backup_db --keep 30`
- **Settings** (`/settings/`, Owner): business name, logo, address, phone, GST, receipt footer, default language, PIN timeout, financial-year start month, and an editor for all WhatsApp messages (3 languages; clear a box to go back to the built-in text).
- **Halls** (`/halls/`, Owner/Manager) and **Users** (`/users/`, Owner) management pages.
- **PIN lock:** users who set a 4-digit PIN (menu -> Set PIN) must enter it again after the idle time set in Settings; 5 wrong tries log out. The REST API is not affected (it uses JWT).
- **Notifications** (bell in the top bar, `/notifications/`): events in the next 3 days (everyone) and balances due / overdue (Owner/Manager), each with a one-tap WhatsApp reminder.

New API endpoints: `GET /api/v1/reports/summary/?from=&to=&hall=` (or `?month=YYYY-MM`), `GET /api/v1/notifications/`.

## Update 4.1 (owner's change requests)
- **Forgot-password email:** works only if the user has an email saved (Users page) and the server can send mail. While testing (DEBUG) the mail is printed in the `runserver` window. For real mails fill `EMAIL_*` in `.env` (Gmail needs an *App password*) and set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`. The Owner can always set a new password on the Users page.
- **PIN:** clearer screen + *Lock now* button, changing/removing a PIN asks for the current PIN, 5 wrong tries logs out. PIN = quick re-unlock after idle time; login is still username/password.
- **Receipt on WhatsApp:** receipt page has *WhatsApp (receipt image)* (phone: share sheet with the image; computer: image is saved, WhatsApp chat opens, attach it) and *WhatsApp (text)*, in Gujarati / Hindi / English. Booking page has a language chooser for all WhatsApp messages.
- **Receipt QR** is now a UPI "scan to pay the balance" QR (needs *UPI ID* in Settings; hidden when nothing is pending).
- **Calendar:** month + year drop-downs, *Today* button, `/calendar/?month=2023-05`.
- **Dashboard:** *Yearly profit* (financial year, with a year selector). API: `/api/v1/dashboard/?fy=2025`.
- **History:** refunds are logged as *Refund given* with a minus amount (old entries are corrected by migration).
- **Discount:** enter either ₹ or %. A % discount follows later rent changes.
- **Update an existing install (Windows):** extract the new zip over the old folder (your `db.sqlite3`, `.env`, `media/` are kept), then `pip install -r requirements.txt`, `python build_translations.py`, `python manage.py migrate`.

## Docker / deploy
`docker compose up --build` -> http://localhost:8000. For Render/Railway: set `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`; the Dockerfile runs migrations and gunicorn.

## Next: Stage 5 - deployment hardening (PWA install, PostgreSQL, HTTPS, performance), final README

## AHBS demo login

Admin ID: `admin` · Password: `Demo@123`.

This browser-only demo login is public and is not a security boundary. Production
uses the Django authentication system. The supplied Anand Marriage Hall logo is
shown throughout the AHBS interface.
