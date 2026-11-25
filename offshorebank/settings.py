from pathlib import Path
import os
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-offshorebank-dev-key-change-in-production")

DEBUG = os.environ.get("DEBUG", "True") == "True"

ALLOWED_HOSTS = os.environ.get(
    "ALLOWED_HOSTS",
    "localhost 127.0.0.1 0.0.0.0 10.1.0.127 testserver .offshorefintech.com .offshorebank.us app.offshorebank.us",
).split()
ALLOWED_HOSTS = list(dict.fromkeys(ALLOWED_HOSTS + ["app.offshorebank.us", "offshorebank.us"]))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "cloudinary_storage",  # Must come before django.contrib.staticfiles
    "cloudinary",
    "core",
    "banking",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "banking.middleware.RateLimitMiddleware",
    "banking.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "offshorebank.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "banking.context_processors.dashboard_balance",
            ],
        },
    },
]

WSGI_APPLICATION = "offshorebank.wsgi.application"

# Database Configuration
# Production must use the configured PostgreSQL database (Neon). Never silently
# fall back to an ephemeral SQLite file on Render, which can make the admin
# panel appear to contain only a small subset of the real customer records.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if not DEBUG and not DATABASE_URL:
    raise ImproperlyConfigured(
        "DATABASE_URL must be configured in production. Set the Neon PostgreSQL URL in Render."
    )

DATABASES = {
    "default": dj_database_url.config(
        default=f'sqlite:///{BASE_DIR / "db.sqlite3"}' if DEBUG else None,
        conn_max_age=600,
        conn_health_checks=True,
    )
}
if not DEBUG and DATABASES["default"].get("ENGINE") != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production DATABASE_URL must point to PostgreSQL (Neon).")

# If using Neon, set DATABASE_URL environment variable
# postgresql://neondb_owner:password@host/bank?sslmode=require&channel_binding=require

AUTH_USER_MODEL = "banking.CustomUser"

# Email-based authentication is used by the website and the Django Admin login.
AUTHENTICATION_BACKENDS = ["banking.authentication.EmailBackend", "django.contrib.auth.backends.ModelBackend"]

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Cloudinary Configuration for Media Files
CLOUDINARY_STORAGE = {
    "CLOUD_NAME": os.environ.get("CLOUDINARY_CLOUD_NAME", ""),
    "API_KEY": os.environ.get("CLOUDINARY_API_KEY", ""),
    "API_SECRET": os.environ.get("CLOUDINARY_API_SECRET", ""),
}

# Use Cloudinary in production, local storage in development
USE_CLOUDINARY = os.environ.get("USE_CLOUDINARY", "False") == "True"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Django 4.2+ STORAGES configuration (replaces DEFAULT_FILE_STORAGE)
STORAGES = {
    "default": {
        "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage" 
        if USE_CLOUDINARY and CLOUDINARY_STORAGE["CLOUD_NAME"] 
        else "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

# Production settings applied when DEBUG=False (e.g. on Render)
if not DEBUG:
    if not os.environ.get("SECRET_KEY"):
        raise ImproperlyConfigured("SECRET_KEY must be set when DEBUG=False.")

    RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    if RENDER_EXTERNAL_HOSTNAME:
        ALLOWED_HOSTS = list(set(ALLOWED_HOSTS + [RENDER_EXTERNAL_HOSTNAME]))

    # Trust the Render hostname and configured custom domains.
    default_csrf_origins = [
        "https://offshorebank.onrender.com",
        "https://offshorefintech-bbyd.onrender.com",
        "https://offshorefintech.com",
        "https://www.offshorefintech.com",
        "https://offshorebank.us",
        "https://www.offshorebank.us",
    ]
    CSRF_TRUSTED_ORIGINS = [
        origin.strip().rstrip("/")
        for origin in os.environ.get("CSRF_TRUSTED_ORIGINS", " ".join(default_csrf_origins)).split()
        if origin.strip()
    ]
    CSRF_TRUSTED_ORIGINS = list(dict.fromkeys(
        CSRF_TRUSTED_ORIGINS + ["https://app.offshorebank.us", "https://offshorebank.us"]
    ))
    CSRF_FAILURE_VIEW = "banking.views.csrf_failure_view"

    # Render terminates TLS at the edge and forwards as HTTP internally.
    # This header tells Django the original request was HTTPS.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True

    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# Email Configuration - use the single official support mailbox.
SUPPORT_EMAIL = "support@offshorebank.us"
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.zoho.com")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", 587))
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() == "true"
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
# Do not allow environment overrides to change the public/company sender identity.
DEFAULT_FROM_EMAIL = f"Offshore Bank <{SUPPORT_EMAIL}>"
# Internal website alerts and contact messages always go to the support mailbox.
ADMIN_EMAIL = SUPPORT_EMAIL
SITE_URL = os.environ.get("SITE_URL", "https://offshorebank.us").rstrip("/")

# Local development may use the console backend when SMTP credentials are absent.
if DEBUG and not EMAIL_HOST_USER:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

if not DEBUG:
    missing_email_settings = [
        name
        for name, value in {
            "EMAIL_HOST_USER": EMAIL_HOST_USER,
            "EMAIL_HOST_PASSWORD": EMAIL_HOST_PASSWORD,
        }.items()
        if not value
    ]
    if missing_email_settings:
        raise ImproperlyConfigured(
            "Production email configuration is incomplete. Set: "
            + ", ".join(missing_email_settings)
        )
    if EMAIL_HOST_USER.lower() != SUPPORT_EMAIL:
        raise ImproperlyConfigured(
            "Production SMTP must authenticate as support@offshorebank.us."
        )
    if EMAIL_BACKEND != "django.core.mail.backends.smtp.EmailBackend":
        raise ImproperlyConfigured(
            "Production email must use django.core.mail.backends.smtp.EmailBackend."
        )

# Additional Security Settings
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Lax'

# Session timeout - 30 minutes of inactivity
SESSION_COOKIE_AGE = 1800
SESSION_SAVE_EVERY_REQUEST = True

# Cache configuration for rate limiting
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'offshorebank-cache',
    }
}

# Logging configuration
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'banking': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# File logging only in development (when DEBUG=True and logs directory exists)
if DEBUG:
    logs_dir = BASE_DIR / 'logs'
    if logs_dir.exists() or logs_dir.mkdir(parents=True, exist_ok=True):
        LOGGING['handlers']['file'] = {
            'level': 'WARNING',
            'class': 'logging.FileHandler',
            'filename': logs_dir / 'banking.log',
            'formatter': 'verbose',
        }
        LOGGING['loggers']['banking']['handlers'].append('file')
