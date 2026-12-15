"""Django settings for Hall Booking Manager."""
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from datetime import timedelta
from decouple import config, Csv
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config("SECRET_KEY", default="dev-insecure-key-change-me")
DEBUG = config("DEBUG", default=True, cast=bool)
if not DEBUG and (SECRET_KEY.startswith("dev-insecure") or len(SECRET_KEY) < 32):
    raise ImproperlyConfigured("Production needs a long random SECRET_KEY in .env (at least 32 characters).")
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())
CSRF_TRUSTED_ORIGINS = config("CSRF_TRUSTED_ORIGINS", default="", cast=Csv())

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework_simplejwt", "drf_spectacular", "django_filters",
    "apps.workspace", "apps.core", "apps.accounts", "apps.halls", "apps.bookings", "apps.payments", "apps.expenses", "apps.reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.UserLanguageMiddleware",
    "apps.accounts.middleware.LoginRateLimitMiddleware",
    "apps.accounts.middleware.PinLockMiddleware",
    "apps.accounts.middleware.CapabilityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.template.context_processors.i18n",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "apps.workspace.context.demo_login",
    ]},
}]

# --- Database: SQLite by default, PostgreSQL via DATABASE_URL ---
_db = config("DATABASE_URL", default="")
if _db:
    u = urlparse(_db)
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql", "NAME": unquote(u.path.lstrip("/")),
        "USER": unquote(u.username or ""), "PASSWORD": unquote(u.password or ""),
        "HOST": q.get("host", u.hostname or ""), "PORT": u.port or "", "CONN_MAX_AGE": 60,
        "OPTIONS": {k: q[k] for k in ("sslmode",) if k in q},
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.MobileOrUsernameBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

# --- i18n: English, Hindi, Gujarati ---
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("hi", "हिन्दी"), ("gu", "ગુજરાતી")]
LOCALE_PATHS = [BASE_DIR / "locale"]
# Django has no built-in info for Gujarati, so register it.
import django.conf.locale
django.conf.locale.LANG_INFO = dict(django.conf.locale.LANG_INFO, gu={
    "bidi": False, "code": "gu", "name": "Gujarati", "name_local": "ગુજરાતી"})
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_L10N = True
USE_TZ = True
FORMAT_MODULE_PATH = ["config.formats"]

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
BACKUP_DIR = BASE_DIR / "backups"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- DRF / JWT / Swagger ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.tokens.VersionedJWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated", "apps.accounts.permissions.CapabilityPermission"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter", "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.api.exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "30/min"},
}
SIMPLE_JWT = {"TOKEN_OBTAIN_SERIALIZER":"apps.accounts.tokens.VersionedTokenSerializer", "TOKEN_REFRESH_SERIALIZER":"apps.accounts.tokens.VersionedRefreshSerializer", "ACCESS_TOKEN_LIFETIME": timedelta(hours=1), "REFRESH_TOKEN_LIFETIME": timedelta(days=30)}
SPECTACULAR_SETTINGS = {
    "TITLE": "Hall Booking Manager API", "VERSION": "1.0.0",
    "DESCRIPTION": "REST API for the Android app. Login: POST /api/v1/auth/token/ (mobile or username + password) -> Bearer access token.",
    "ENUM_NAME_OVERRIDES": {"PaymentModeEnum": "apps.payments.models.Payment.Mode"},
}

# --- Security (production) ---
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=True, cast=bool)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]          # health checks work over plain http behind the proxy
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14

# --- Email (password reset). DEBUG: mails are printed in the runserver window. Production: set EMAIL_HOST etc. in .env ---
EMAIL_BACKEND = config("EMAIL_BACKEND", default="") or ("django.core.mail.backends.console.EmailBackend" if DEBUG
                                                       else "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER or "noreply@hallbooking.local")
PASSWORD_RESET_TIMEOUT = 60 * 60 * 3  # reset link valid for 3 hours

LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 300
TRUSTED_PROXY_COUNT = config("TRUSTED_PROXY_COUNT", default=0 if DEBUG else 1, cast=int)

_redis_url = config("REDIS_URL", default="")
_use_db_cache = config("USE_DB_CACHE", default=not DEBUG, cast=bool)
if _redis_url:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": _redis_url}}
elif _use_db_cache:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "ahbs_cache"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "ahbs-dev"}}

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"std": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "std"}},
    "root": {"handlers": ["console"], "level": config("LOG_LEVEL", default="INFO")},
}

# Development only; never expose fixed demo credentials in production.
DEMO_LOGIN_ENABLED = DEBUG and config("DEMO_LOGIN_ENABLED", default=False, cast=bool)
