"""Full JSON backup and restore.

* The backup holds halls, customers, bookings (also soft-deleted), payments, expenses, settings and users.
* Uploaded files (logo, bill photos) are NOT inside the JSON - copy the `media/` folder separately.
* Restore replaces all business data in one transaction (all-or-nothing). Existing users are kept untouched
  (so you can never lock yourself out); users that only exist in the file are re-created without admin-site rights.
"""
import datetime as dt
import json
from django.conf import settings
from django.core import serializers
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils import timezone
from apps.accounts.models import User
from apps.bookings.models import BlockedDate, Booking, BookingLog, Customer
from apps.core.models import BusinessProfile, Notification, WhatsAppTemplate
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall, HallImage
from apps.payments.models import Payment

from apps.workspace.models import SocialAccount, SocialPost, AdminAudit

FORMAT, VERSION = "hall_booking_backup", 1
MAX_BYTES = 25 * 1024 * 1024

# dump / load order (parents first)
ORDER = [(BusinessProfile, BusinessProfile.objects), (WhatsAppTemplate, WhatsAppTemplate.objects),
         (Hall, Hall.objects), (HallImage, HallImage.objects),
         (ExpenseCategory, ExpenseCategory.objects), (Customer, Customer.objects),
         (BlockedDate, BlockedDate.objects), (Booking, Booking.all_objects),
         (BookingLog, BookingLog.objects), (Payment, Payment.objects), (Expense, Expense.objects),
         (Notification, Notification.objects),
         (SocialAccount, SocialAccount.objects), (SocialPost, SocialPost.objects), (AdminAudit, AdminAudit.objects)]
LABELS = {m._meta.label_lower for m, _ in ORDER}
USER_FKS = {
    "workspace.socialpost": ["created_by", "approved_by"],
    "workspace.adminaudit": ["actor"],
    "payments.payment": ["created_by"],
    "expenses.expense": ["created_by"],
    "bookings.bookinglog": ["user"],
    "bookings.customer": ["user"],
    "bookings.booking": ["reviewed_by"],
    "bookings.blockeddate": ["created_by"],
    "core.notification": ["recipient_user"],
}
USER_FIELDS = ["username", "first_name", "last_name", "email", "mobile", "role", "email_verified", "language", "is_active", "password", "pin_hash", "access_rules"]


class BackupError(Exception):
    pass


def make_backup() -> dict:
    users = list(User.objects.all())
    uname = {u.pk: u.username for u in users}
    records = []
    for model, mgr in ORDER:
        for rec in json.loads(serializers.serialize("json", mgr.all().order_by("pk"))):
            for f in USER_FKS.get(rec["model"], []):
                if rec["fields"].get(f) is not None:
                    rec["fields"][f] = uname.get(rec["fields"][f])
            records.append(rec)
    return {"format": FORMAT, "version": VERSION, "created_at": timezone.now().isoformat(),
            "users": [{f: getattr(u, f) for f in USER_FIELDS} for u in users], "records": records}


def backup_bytes() -> bytes:
    return json.dumps(make_backup(), ensure_ascii=False, indent=1).encode("utf-8")


def save_backup_file(prefix="hallbooking") -> str:
    d = settings.BACKUP_DIR
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{prefix}-{timezone.localtime().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_bytes(backup_bytes())
    return str(path)


def parse_and_validate(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise BackupError("File is too large.")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise BackupError("This is not a valid backup file (not JSON).")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise BackupError("This file is not a Hall Booking backup.")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise BackupError("Backup was made by a newer version of the app.")
    if not isinstance(data.get("records"), list) or not isinstance(data.get("users", []), list):
        raise BackupError("Backup file is damaged (records missing).")
    for r in data["records"]:
        if not (isinstance(r, dict) and r.get("model") in LABELS and isinstance(r.get("fields"), dict) and "pk" in r):
            raise BackupError("Backup file is damaged (unknown record).")
    for u in data.get("users", []):
        if not (isinstance(u, dict) and isinstance(u.get("username"), str) and u["username"]):
            raise BackupError("Backup file is damaged (users).")
    return data


def _ensure_legacy_booking_codes(recs: list[dict]) -> None:
    """Assign unique AHBS-YYYY-XXXX codes to legacy bookings missing booking_code, preserving existing codes."""
    booking_recs = [r for r in recs if r.get("model") == "bookings.booking"]
    if not booking_recs:
        return
    used_codes = set()
    year_max: dict[int, int] = {}
    for r in booking_recs:
        code = (r["fields"].get("booking_code") or "").strip()
        if code:
            used_codes.add(code)
            parts = code.split("-")
            if len(parts) == 3 and parts[0] == "AHBS" and parts[1].isdigit() and parts[2].isdigit():
                y, seq = int(parts[1]), int(parts[2])
                if seq > year_max.get(y, 0):
                    year_max[y] = seq

    fallback_year = timezone.localdate().year
    for r in booking_recs:
        code = (r["fields"].get("booking_code") or "").strip()
        if code:
            continue
        raw_start = str(r["fields"].get("start_date") or "")
        year = int(raw_start[:4]) if len(raw_start) >= 4 and raw_start[:4].isdigit() else fallback_year
        seq = year_max.get(year, 0) + 1
        candidate = f"AHBS-{year}-{seq:04d}"
        while candidate in used_codes:
            seq += 1
            candidate = f"AHBS-{year}-{seq:04d}"
        year_max[year] = seq
        used_codes.add(candidate)
        r["fields"]["booking_code"] = candidate


@transaction.atomic
def restore_backup(data: dict) -> dict:
    """Replace business data with the backup. Raises BackupError (nothing changes) on any problem."""
    name_to_pk = {u.username: u.pk for u in User.objects.all()}
    for u in data.get("users", []):
        if u["username"] not in name_to_pk:
            defaults = {
                "access_rules": {},
                "email_verified": False,
                "mobile": None,
                "is_active": True,
            }
            new = User(**{f: u.get(f, defaults.get(f, "")) for f in USER_FIELDS if f != "password"})
            new.password = u.get("password") or ""
            if not new.password:
                new.set_unusable_password()
            new.is_staff = new.is_superuser = False
            try:
                new.save()
            except Exception as e:
                raise BackupError(f"Could not restore user {u['username']}: {e}")
            name_to_pk[new.username] = new.pk

    # wipe (children first)
    Notification.objects.all().delete()
    SocialPost.objects.all().delete()
    SocialAccount.objects.all().delete()
    AdminAudit.objects.all().delete()
    Payment.objects.all().delete()
    BookingLog.objects.all().delete()
    Booking.all_objects.all().delete()
    BlockedDate.objects.all().delete()
    Customer.objects.all().delete()
    Expense.objects.all().delete()
    ExpenseCategory.objects.all().delete()
    HallImage.objects.all().delete()
    Hall.objects.all().delete()
    WhatsAppTemplate.objects.all().delete()
    BusinessProfile.objects.all().delete()

    recs = data["records"]
    for r in recs:
        for f in USER_FKS.get(r["model"], []):
            r["fields"][f] = name_to_pk.get(r["fields"].get(f))
    _ensure_legacy_booking_codes(recs)
    counts = {}
    try:
        for obj in serializers.deserialize("json", json.dumps(recs)):
            obj.save()  # raw save: skips custom save() so receipt numbers / validations are kept as backed up
            counts[obj.object._meta.label_lower] = counts.get(obj.object._meta.label_lower, 0) + 1
    except Exception as e:
        raise BackupError(f"Backup could not be loaded: {e}")
    sql = connection.ops.sequence_reset_sql(no_style(), [m for m, _ in ORDER])  # PostgreSQL id counters
    with connection.cursor() as c:
        for stmt in sql:
            c.execute(stmt)
    return counts
