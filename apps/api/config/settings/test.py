"""Test Django settings (fast isolated sqlite + locmem cache + locmem email)."""

from .base import *  # noqa: F403

DEBUG = False

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "moc-community-test",
    }
}

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
