"""Hardened production Django settings for community.malayonlineclasses.in."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403

DEBUG = False

_DEV_SECRET_PLACEHOLDER = "dev-only-insecure-secret-key-change-in-prod"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY or SECRET_KEY == _DEV_SECRET_PLACEHOLDER or len(SECRET_KEY) < 32:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a strong random value (>= 32 chars) in production."
    )

_raw_hosts = os.environ.get("DJANGO_ALLOWED_HOSTS", "").strip()
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured(
        "DJANGO_ALLOWED_HOSTS must be explicitly set without wildcards in production."
    )

# The database is reached over the network: never without SSL in production (spec 008, FR-005)
_SSL_MODES = {"require", "verify-ca", "verify-full"}
if DATABASES["default"]["OPTIONS"].get("sslmode") not in _SSL_MODES:  # noqa: F405
    raise ImproperlyConfigured(
        "POSTGRES_SSLMODE must be require, verify-ca or verify-full in production."
    )

# Trust forwarded HTTPS headers from the upstream Cloudflare Tunnel / host reverse proxy
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"

# Secure cookies & browser security headers
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"

_default_origin = "https://community.malayonlineclasses.in"
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", _default_origin).split(",")
    if origin.strip()
]
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CORS_ALLOWED_ORIGINS", _default_origin).split(",")
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True

# WhiteNoise compressed static files for Django Admin / DRF assets
MIDDLEWARE = list(MIDDLEWARE)  # noqa: F405
_sec_idx = MIDDLEWARE.index("django.middleware.security.SecurityMiddleware")
if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.insert(_sec_idx + 1, "whitenoise.middleware.WhiteNoiseMiddleware")

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# Production logging to stdout/stderr for Docker log drivers
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO"),
    },
}
