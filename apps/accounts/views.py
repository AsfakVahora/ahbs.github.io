import time
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

MAX_PIN_TRIES = 5


@login_required
def lock_screen(request):
    """4-digit PIN screen. Too many wrong tries log the user out."""
    nxt = request.GET.get("next", "/")
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/"
    if not request.user.pin_hash:
        return redirect(nxt)
    if request.method == "POST":
        if request.user.check_pin(request.POST.get("pin", "")):
            request.session["pin_unlocked"] = True
            request.session["last_seen"] = time.time()
            request.session["pin_fails"] = 0
            return redirect(nxt)
        fails = request.session.get("pin_fails", 0) + 1
        request.session["pin_fails"] = fails
        if fails >= MAX_PIN_TRIES:
            logout(request)
            messages.error(request, _("Too many wrong PINs. Please login again."))
            return redirect("login")
        messages.error(request, _("Incorrect PIN."))
    return render(request, "registration/lock.html")


@login_required
@require_POST
def lock_now(request):
    """'Lock now' button in the menu: the next click needs the PIN."""
    if request.user.pin_hash:
        request.session["pin_unlocked"] = False
        return redirect("/accounts/lock/?next=/")
    messages.error(request, _("Set a PIN first."))
    return redirect("set_pin")


@login_required
def set_pin(request):
    """Set / change the quick-unlock PIN. Changing an existing PIN needs the current PIN."""
    if request.method == "POST":
        if request.user.pin_hash and not request.user.check_pin(request.POST.get("current_pin", "")):
            messages.error(request, _("Current PIN is wrong."))
        else:
            try:
                request.user.set_pin(request.POST.get("pin", ""))
                request.session["pin_unlocked"] = True
                messages.success(request, _("PIN saved."))
                return redirect("dashboard")
            except ValueError:
                messages.error(request, _("PIN must be exactly 4 digits."))
    return render(request, "registration/set_pin.html")


@login_required
@require_POST
def remove_pin(request):
    if request.user.pin_hash and request.user.check_pin(request.POST.get("current_pin", "")):
        request.user.pin_hash = ""
        request.user.save(update_fields=["pin_hash"])
        messages.success(request, _("PIN removed."))
        return redirect("dashboard")
    messages.error(request, _("Current PIN is wrong."))
    return redirect("set_pin")
