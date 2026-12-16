import ipaddress
import time
from django.conf import settings
from django.shortcuts import redirect
from django.core.cache import cache
from django.http import HttpResponse
from django.utils import translation
from django.utils.translation import gettext as _


class UserLanguageMiddleware:
    """Use the logged-in user's saved language (unless they just switched via the navbar)."""
    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated and not request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME):
            translation.activate(user.language)
            request.LANGUAGE_CODE = user.language
        return self.get_response(request)


class LoginRateLimitMiddleware:
    """Lock a client IP for a few minutes after repeated failed web logins."""
    def __init__(self, get_response): self.get_response = get_response

    @staticmethod
    def _client_ip(request) -> str:
        remote = (request.META.get("REMOTE_ADDR") or "").strip()
        trusted_proxies = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
        if trusted_proxies > 0:
            raw_xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
            if raw_xff:
                candidates = []
                for part in raw_xff.split(","):
                    token = part.strip()
                    try:
                        candidates.append(str(ipaddress.ip_address(token)))
                    except ValueError:
                        continue
                if len(candidates) >= trusted_proxies:
                    return candidates[-trusted_proxies]
        try:
            return str(ipaddress.ip_address(remote)) if remote else "unknown"
        except ValueError:
            return "unknown"

    @classmethod
    def _key(cls, request):
        return f"login-fail:{cls._client_ip(request)}"

    def __call__(self, request):
        is_login = request.path.rstrip("/") == "/accounts/login" and request.method == "POST"
        key = self._key(request) if is_login else None
        if is_login and cache.get(key, 0) >= settings.LOGIN_MAX_ATTEMPTS:
            return HttpResponse(_("Too many failed attempts. Try again in a few minutes."), status=429)
        response = self.get_response(request)
        if is_login:
            if response.status_code == 302:
                cache.delete(key)
            else:
                if not cache.add(key, 1, settings.LOGIN_LOCK_SECONDS):
                    try:
                        cache.incr(key)
                    except ValueError:
                        cache.set(key, 1, settings.LOGIN_LOCK_SECONDS)
        return response


class PinLockMiddleware:
    """If the user has set a 4-digit PIN, ask for it again after `pin_timeout_minutes` of inactivity (0 = never)."""
    EXEMPT = ("/accounts/lock/", "/accounts/logout/", "/i18n/", "/static/", "/api/", "/admin/", "/sw.js", "/manifest.webmanifest", "/offline/", "/healthz")

    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated and user.is_hall_staff and user.pin_hash and not request.path.startswith(self.EXEMPT):
            from apps.core.models import BusinessProfile
            minutes = BusinessProfile.get().pin_timeout_minutes
            now, s = time.time(), request.session
            if minutes and s.get("last_seen") and now - s["last_seen"] > minutes * 60:
                s["pin_unlocked"] = False
            if s.get("pin_unlocked") is False:
                return redirect(f"/accounts/lock/?next={request.get_full_path()}")
            s["last_seen"] = now
        return self.get_response(request)


class CapabilityMiddleware:
    """Gate browser requests. DRF additionally checks after JWT authentication."""
    def __init__(self, get_response): self.get_response=get_response
    def __call__(self, request): return self.get_response(request)
    def process_view(self, request, view_func, view_args, view_kwargs):
        from .access import request_allowed
        from django.core.exceptions import PermissionDenied
        if request.user.is_authenticated and not request.path.startswith('/api/'):
            if not request_allowed(request.user,request):raise PermissionDenied('This permission has been revoked.')
