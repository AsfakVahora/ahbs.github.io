import time
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from apps.bookings.models import Customer
from .decorators import customer_required, staff_required
from .forms import CustomerProfileForm, CustomerRegisterForm, LoginForm
from .models import User

MAX_PIN_TRIES = 5


class RoleBasedLoginView(auth_views.LoginView):
    """Send customer logins to the customer portal and staff logins to the admin dashboard."""
    authentication_form = LoginForm

    def get_default_redirect_url(self):
        if self.request.user.is_authenticated and self.request.user.is_customer:
            return reverse("customer_portal")
        return super().get_default_redirect_url()


def customer_register(request):
    """Public registration creating strictly User.Role.CUSTOMER accounts."""
    nxt = request.POST.get("next") or request.GET.get("next") or ""
    if nxt and not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = ""
    if request.user.is_authenticated:
        return redirect(nxt or ("customer_portal" if request.user.is_customer else "dashboard"))

    form = CustomerRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        existing_cust = Customer.objects.filter(mobile=cd["mobile"], user__isnull=False).first()
        if existing_cust is not None:
            form.add_error("mobile", _("This mobile number is already linked to an existing customer account."))
        else:
            try:
                lang = translation.get_language() or "en"
                if lang not in ("en", "hi", "gu"):
                    lang = "en"
                with transaction.atomic():
                    new_user = User.objects.create_user(
                        username=cd["mobile"],
                        password=cd["password"],
                        first_name=cd["full_name"],
                        mobile=cd["mobile"],
                        email=cd["email"],
                        role=User.Role.CUSTOMER,
                        is_staff=False,
                        language=lang,
                    )
                    walkin = Customer.objects.filter(mobile=cd["mobile"], user__isnull=True).first()
                    if walkin is not None:
                        walkin.user = new_user
                        walkin.name = cd["full_name"]
                        walkin.email = cd["email"]
                        walkin.save(update_fields=["user", "name", "email", "updated_at"])
                    else:
                        Customer.objects.create(
                            user=new_user,
                            name=cd["full_name"],
                            mobile=cd["mobile"],
                            email=cd["email"],
                            language=lang,
                        )
            except IntegrityError:
                form.add_error(None, _("Unable to complete registration. Please check your details and try again."))
            else:
                login(request, new_user, backend="apps.accounts.backends.MobileOrUsernameBackend")
                messages.success(request, _("Welcome to AHBS! Your customer account is ready."))
                return redirect(nxt or "customer_portal")

    return render(request, "registration/register.html", {"form": form, "next": nxt})


@login_required
@customer_required
def customer_profile(request):
    """View and edit the authenticated customer's profile."""
    customer = Customer.objects.filter(user=request.user).first()
    form = CustomerProfileForm(request.POST or None, user=request.user, customer=customer)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Your profile has been updated."))
        return redirect("customer_profile")
    return render(request, "customer/profile.html", {"form": form, "customer": customer})


@login_required
@staff_required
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
@staff_required
@require_POST
def lock_now(request):
    """'Lock now' button in the menu: the next click needs the PIN."""
    if request.user.pin_hash:
        request.session["pin_unlocked"] = False
        return redirect("/accounts/lock/?next=/")
    messages.error(request, _("Set a PIN first."))
    return redirect("set_pin")


@login_required
@staff_required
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
@staff_required
@require_POST
def remove_pin(request):
    if request.user.pin_hash and request.user.check_pin(request.POST.get("current_pin", "")):
        request.user.pin_hash = ""
        request.user.save(update_fields=["pin_hash"])
        messages.success(request, _("PIN removed."))
        return redirect("dashboard")
    messages.error(request, _("Current PIN is wrong."))
    return redirect("set_pin")
