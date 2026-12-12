from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class MobileOrUsernameBackend(ModelBackend):
    """Login with username OR 10-digit mobile number."""
    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        username = username or kwargs.get(User.USERNAME_FIELD)
        if not username or not password:
            return None
        try:
            user = User.objects.get(Q(username__iexact=username) | Q(mobile=username))
        except (User.DoesNotExist, User.MultipleObjectsReturned):
            User().set_password(password)  # constant-time-ish
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
