"""Owner / Manager screens: settings, halls, users, backup & restore, notifications."""
import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from apps.accounts.decorators import manager_required, owner_required, staff_required
from apps.accounts.models import User
from apps.bookings.whatsapp import DEFAULTS, KEYS
from apps.halls.models import Hall
from . import backup
from .forms import HallForm, ProfileForm, UserForm
from .models import BusinessProfile, WhatsAppTemplate
from .notifications import get_notifications

LANGS = ("gu", "hi", "en")
WA_TITLES = {"booking_confirmation": _("Booking confirmation"), "payment_received": _("Payment received"),
             "payment_reminder": _("Payment reminder"), "event_reminder": _("Event reminder")}
PLACEHOLDERS = "{name} {hall} {date} {slot} {total} {paid} {balance} {amount} {receipt} {business}"


# ---------------- settings ----------------
@owner_required
def settings_page(request):
    profile = BusinessProfile.get()
    form = ProfileForm(instance=profile)
    if request.method == "POST":
        if request.POST.get("section") == "whatsapp":
            for key in KEYS:
                for lang in LANGS:
                    body = request.POST.get(f"wa_{key}_{lang}", "").strip()[:1000]
                    if not body or body == DEFAULTS[key][lang]:
                        WhatsAppTemplate.objects.filter(key=key, language=lang).delete()   # back to built-in text
                    else:
                        WhatsAppTemplate.objects.update_or_create(key=key, language=lang, defaults={"body": body})
            messages.success(request, _("WhatsApp messages saved."))
            return redirect("settings")
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, _("Settings saved."))
            return redirect("settings")
    custom = {(t.key, t.language): t.body for t in WhatsAppTemplate.objects.all()}
    wa = [{"key": k, "title": WA_TITLES[k], "langs": [{"lang": l, "body": custom.get((k, l), DEFAULTS[k][l])} for l in LANGS]} for k in KEYS]
    return render(request, "manage/settings.html", {"form": form, "wa": wa, "placeholders": PLACEHOLDERS, "profile": profile})


# ---------------- halls ----------------
@manager_required
def hall_list(request):
    return render(request, "manage/hall_list.html", {"halls": Hall.objects.all()})


def _hall_form(request, instance=None):
    form = HallForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Hall saved."))
        return redirect("hall_list")
    return render(request, "manage/form.html", {"form": form, "heading": _("Hall"), "back": "hall_list", "multipart": True})


@manager_required
def hall_create(request):
    return _hall_form(request)


@manager_required
def hall_edit(request, pk):
    return _hall_form(request, get_object_or_404(Hall, pk=pk))


# ---------------- users ----------------
@owner_required
def user_list(request):
    return render(request, "manage/user_list.html", {"users": User.objects.order_by("id")})


def _user_form(request, instance=None):
    form = UserForm(request.POST or None, instance=instance, editing_self=bool(instance and instance.pk == request.user.pk))
    if request.method == "POST" and form.is_valid():
        changed=bool(instance and any(k in form.changed_data for k in ['role','is_active','password']))
        saved=form.save()
        from apps.workspace.security import audit, invalidate_sessions
        audit(request.user,'Staff profile updated',saved.username)
        if changed:invalidate_sessions(saved)
        messages.success(request, _("User saved."))
        return redirect("user_list")
    return render(request, "manage/form.html", {"form": form, "heading": _("User"), "back": "user_list"})


@owner_required
def user_create(request):
    return _user_form(request)


@owner_required
def user_edit(request, pk):
    return _user_form(request, get_object_or_404(User, pk=pk))


# ---------------- backup & restore ----------------
@owner_required
def backup_page(request):
    files = sorted(backup.settings.BACKUP_DIR.glob("*.json"), reverse=True)[:5] if backup.settings.BACKUP_DIR.exists() else []
    return render(request, "manage/backup.html", {"files": [f.name for f in files]})


@owner_required
def backup_download(request):
    resp = HttpResponse(backup.backup_bytes(), content_type="application/json; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="hallbooking-backup-{timezone.localtime().strftime("%Y%m%d-%H%M")}.json"'
    return resp


@owner_required
@require_POST
def backup_restore(request):
    f = request.FILES.get("file")
    if not f:
        messages.error(request, _("Choose a backup file first."))
        return redirect("backup")
    if request.POST.get("confirm", "").strip().upper() != "RESTORE":
        messages.error(request, _("Type RESTORE to confirm."))
        return redirect("backup")
    try:
        data = backup.parse_and_validate(f.read(backup.MAX_BYTES + 1))
        safety = backup.save_backup_file("pre-restore")    # automatic copy of the current data
        counts = backup.restore_backup(data)
    except backup.BackupError as e:
        messages.error(request, _("Restore failed - nothing was changed.") + f" ({e})")
        return redirect("backup")
    messages.success(request, _("Backup restored.") + f" ({sum(counts.values())} records)")
    return redirect("backup")


# ---------------- notifications ----------------
@login_required
@staff_required
def notifications_page(request):
    items = get_notifications(request.user)
    booking_requests = [i for i in items if i["type"] == "booking_request"]
    reminders = [i for i in items if i["type"] != "booking_request"]
    return render(
        request,
        "manage/notifications.html",
        {
            "items": items,
            "booking_requests": booking_requests,
            "reminders": reminders,
        },
    )


@login_required
@staff_required
def notifications_count(request):
    return JsonResponse({"count": len(get_notifications(request.user))})
