from django.conf import settings

def demo_login(request):
    return {"demo_login_enabled": bool(settings.DEBUG and settings.DEMO_LOGIN_ENABLED)}
