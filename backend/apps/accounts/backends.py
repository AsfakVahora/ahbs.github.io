import re

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


def normalize_mobile_login(raw: str) -> str | None:
    """Extract a 10-digit Indian mobile number from common formatted inputs (spaces, +91, 0 prefix)."""
    digits = re.sub(r"[\s\-()+]", "", (raw or "").strip())
    if not digits.isdigit():
        return None
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return digits
    return None


class MobileOrUsernameBackend(ModelBackend):
    """Login with username, 10-digit mobile number (with optional +91/0/spaces), or unique email."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        raw_ident = username or kwargs.get(User.USERNAME_FIELD)
        ident = (raw_ident or "").strip() if isinstance(raw_ident, str) else raw_ident
        if not ident or not password:
            return None

        norm_mobile = normalize_mobile_login(ident)
        q_primary = Q(username__iexact=ident)
        if norm_mobile:
            q_primary |= Q(mobile=norm_mobile) | Q(username__iexact=norm_mobile)
        elif ident.isdigit():
            q_primary |= Q(mobile=ident)

        candidates = list(User.objects.filter(q_primary).order_by("id")[:2])
        user = candidates[0] if len(candidates) == 1 else None

        if user is None and "@" in ident:
            email_matches = list(User.objects.filter(email__iexact=ident).order_by("id")[:2])
            if len(email_matches) == 1:
                user = email_matches[0]

        if user is None:
            User().set_password(password)  # constant-time-ish
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
