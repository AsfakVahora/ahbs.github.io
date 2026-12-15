# REST API (for the Android app)

* Base URL: `https://YOUR-DOMAIN/api/v1/` - interactive docs at `/api/docs/`, machine-readable schema in `docs/openapi.yaml`
  (import it into Postman / Insomnia, or generate a Kotlin / Dart client with OpenAPI Generator).
* Format: JSON. Money = decimal strings in rupees (e.g. "25000.50"). Dates = `YYYY-MM-DD`. Pagination: `?page=2` -> `{count,next,previous,results}` (20 per page).
* Errors always look like: `{"error": {"code": 400, "message": "...", "details": {...}}}`.
* Rate limit: anonymous requests 30 / minute.

## 1. Login (JWT)
```
POST /api/v1/auth/token/        {"username": "9876543210", "password": "..."}      # mobile number OR username
-> {"access": "<1 hour>", "refresh": "<30 days>"}
POST /api/v1/auth/token/refresh/ {"refresh": "..."}  -> {"access": "..."}
GET  /api/v1/auth/me/            Authorization: Bearer <access>   -> {id, username, role, language, ...}
```
Send `Authorization: Bearer <access>` on every call. When you get `401`, refresh the token once, then ask the user to log in again.
`role` is `owner`, `manager` or `staff` - hide screens the role cannot use (the server enforces it anyway with `403`).

## 2. Permissions
| Area | Owner | Manager | Staff |
|---|---|---|---|
| Bookings, payments, calendar, customers | all | all | read, create, edit (no delete / cancel) |
| Halls | all | all | read |
| Expenses, reports | all | all | no access (403) |
| Dashboard | + money figures | + money figures | today / next 7 days only |
| Users | all | no access | no access |

## 3. Typical calls
```
GET  /dashboard/                           today, next 7 days, month income/expenses/profit, pending, yearly profit (?fy=2025)
GET  /calendar/?month=2026-12              halls (with colours) + bookings overlapping that month
GET  /bookings/?search=ramesh&status=confirmed&start_date__gte=2026-12-01
POST /bookings/                            create (see below) - double booking returns 400
PATCH /bookings/{id}/                      edit;  DELETE /bookings/{id}/  (Owner/Manager) = soft delete
POST /payments/                            {"booking": 12, "amount": "5000", "mode": "upi", "kind": "payment"|"refund", "date": "2026-12-02"}
GET  /payments/{id}/receipt/?lang=gu       receipt PDF (gu / hi / en)
GET  /bookings/{id}/whatsapp/?type=payment_reminder&lang=hi   -> {"url": "https://wa.me/91...", "message": "..."}  (open `url` with an Intent)
GET  /notifications/                       events in 3 days + balances due
GET  /reports/summary/?from=2026-04-01&to=2027-03-31&hall=1  (Owner/Manager)
```
Create a booking:
```json
POST /api/v1/bookings/
{"customer_name": "Ramesh Patel", "customer_mobile": "9876543210", "customer_language": "gu",
 "hall": 1, "event_type": "wedding", "start_date": "2026-12-20", "end_date": "2026-12-21", "slot": "full",
 "guests": 400, "total_rent": "150000", "discount_percent": "10", "advance": "25000", "advance_mode": "upi",
 "groom_name": "...", "bride_name": "...", "status": "confirmed", "notes": ""}
```
`discount` (rupees) or `discount_percent` - use one. The response has `paid`, `balance`, `payment_status` (`paid|partial|pending`) and the payments list.
Enums: `slot` = morning/evening/full, `event_type` = wedding/engagement/reception/birthday/other, `status` = tentative/confirmed/completed/cancelled,
`mode` = cash/upi/bank/cheque, `customer_language` = gu/hi/en.

## 4. Offline in the app
The server is the single source of truth. Recommended: cache the last dashboard / calendar response locally for read-only viewing,
and queue nothing else - payments and bookings should be created online so double-booking checks and receipt numbers stay correct.

## 5. All endpoints
| Method | Path (under `/api/v1`) |
|---|---|
| `GET` | `/auth/me/` |
| `POST` | `/auth/token/` |
| `POST` | `/auth/token/refresh/` |
| `GET` | `/bookings/` |
| `POST` | `/bookings/` |
| `GET` | `/bookings/{id}/` |
| `PUT` | `/bookings/{id}/` |
| `PATCH` | `/bookings/{id}/` |
| `DELETE` | `/bookings/{id}/` |
| `GET` | `/bookings/{id}/whatsapp/` |
| `GET` | `/calendar/` |
| `GET` | `/customers/` |
| `GET` | `/customers/{id}/` |
| `GET` | `/dashboard/` |
| `GET` | `/expense-categories/` |
| `POST` | `/expense-categories/` |
| `GET` | `/expense-categories/{id}/` |
| `PUT` | `/expense-categories/{id}/` |
| `PATCH` | `/expense-categories/{id}/` |
| `DELETE` | `/expense-categories/{id}/` |
| `GET` | `/expenses/` |
| `POST` | `/expenses/` |
| `GET` | `/expenses/{id}/` |
| `PUT` | `/expenses/{id}/` |
| `PATCH` | `/expenses/{id}/` |
| `DELETE` | `/expenses/{id}/` |
| `GET` | `/halls/` |
| `POST` | `/halls/` |
| `GET` | `/halls/{id}/` |
| `PUT` | `/halls/{id}/` |
| `PATCH` | `/halls/{id}/` |
| `DELETE` | `/halls/{id}/` |
| `GET` | `/notifications/` |
| `GET` | `/payments/` |
| `POST` | `/payments/` |
| `GET` | `/payments/{id}/` |
| `DELETE` | `/payments/{id}/` |
| `GET` | `/payments/{id}/receipt/` |
| `GET` | `/reports/summary/` |
| `GET` | `/users/` |
| `POST` | `/users/` |
| `GET` | `/users/{id}/` |
| `PUT` | `/users/{id}/` |
| `PATCH` | `/users/{id}/` |
| `DELETE` | `/users/{id}/` |