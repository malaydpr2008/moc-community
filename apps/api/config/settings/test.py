"""Test Django settings (PostgreSQL like in production + locmem cache + locmem email)."""

import os

from .base import *  # noqa: F403

DEBUG = False

# Only PostgreSQL: another database hides faults (row locks, lengths). `just test-db` starts it.
# These names differ from those of the site, so that a test never reaches the data of the site.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "postgres",
        "USER": "moc_test",
        "PASSWORD": "test-only",
        "HOST": os.environ.get("TEST_POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("TEST_POSTGRES_PORT", "55432"),
        "OPTIONS": {"connect_timeout": 5},
        # Two runs at the same time need two names.
        "TEST": {"NAME": os.environ.get("TEST_POSTGRES_DB", "test_moc_community")},
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "moc-community-test",
    }
}

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Sign-in through the main site (spec 007): tests use the stand-in accounts/tests/oidc_stub.py,
# which answers for MOC_OIDC_ISSUER and refuses every other address (no test reaches the internet).
MOC_OIDC_CLIENT_SECRET = "test-only-client-secret"
SOCIALACCOUNT_PROVIDERS["openid_connect"]["APPS"][0]["secret"] = MOC_OIDC_CLIENT_SECRET  # noqa: F405

WEBPUSH_VAPID_PUBLIC_KEY = "test-public-key"
WEBPUSH_VAPID_PRIVATE_KEY = "test-private-key"
WEBPUSH_VAPID_SUBJECT = "https://example.test"
WEBPUSH_INLINE = True
WEBPUSH_SERVICES = (*WEBPUSH_SERVICES, "push.test", ".example.test")  # noqa: F405
