"""Production settings validation and public zero-PII / draft-isolation tests (Slice 05)."""

import importlib
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.throttling import BaseThrottle

from accounts.models import MemberProfile, User
from events.models import ActivityModule, EventCategory, EventRegistration, Festival


def _import_prod_settings(monkeypatch, env_overrides: dict[str, str | None]):
    """Reload config.settings.prod under isolated environment variables."""
    for key in [
        "DJANGO_SECRET_KEY",
        "DJANGO_ALLOWED_HOSTS",
        "DJANGO_CSRF_TRUSTED_ORIGINS",
        "DJANGO_CORS_ALLOWED_ORIGINS",
        "DJANGO_DEBUG",
        "POSTGRES_SSLMODE",
    ]:
        monkeypatch.delenv(key, raising=False)
    for key, value in env_overrides.items():
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)

    sys.modules.pop("config.settings.prod", None)
    sys.modules.pop("config.settings.base", None)
    try:
        return importlib.import_module("config.settings.prod")
    finally:
        sys.modules.pop("config.settings.prod", None)
        sys.modules.pop("config.settings.base", None)


def test_prod_settings_rejects_missing_or_dev_secret_key(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _import_prod_settings(
            monkeypatch,
            {
                "DJANGO_SECRET_KEY": None,
                "DJANGO_ALLOWED_HOSTS": "community.malayonlineclasses.in",
            },
        )

    with pytest.raises(ImproperlyConfigured):
        _import_prod_settings(
            monkeypatch,
            {
                "DJANGO_SECRET_KEY": "dev-only-insecure-secret-key-change-in-prod",
                "DJANGO_ALLOWED_HOSTS": "community.malayonlineclasses.in",
            },
        )

    with pytest.raises(ImproperlyConfigured):
        _import_prod_settings(
            monkeypatch,
            {
                "DJANGO_SECRET_KEY": "too-short-secret",
                "DJANGO_ALLOWED_HOSTS": "community.malayonlineclasses.in",
            },
        )


def test_prod_settings_rejects_empty_or_wildcard_allowed_hosts(monkeypatch):
    strong_secret = "community-site-prod-secret-key-for-tests-9876543210"
    with pytest.raises(ImproperlyConfigured):
        _import_prod_settings(
            monkeypatch,
            {
                "DJANGO_SECRET_KEY": strong_secret,
                "DJANGO_ALLOWED_HOSTS": "",
            },
        )

    with pytest.raises(ImproperlyConfigured):
        _import_prod_settings(
            monkeypatch,
            {
                "DJANGO_SECRET_KEY": strong_secret,
                "DJANGO_ALLOWED_HOSTS": "*",
            },
        )


def test_prod_settings_enforces_hardened_defaults(monkeypatch):
    strong_secret = "community-site-prod-secret-key-for-tests-9876543210"
    prod = _import_prod_settings(
        monkeypatch,
        {
            "DJANGO_SECRET_KEY": strong_secret,
            "DJANGO_ALLOWED_HOSTS": "community.malayonlineclasses.in,api",
            "DJANGO_DEBUG": "true",  # Must still be forced False in prod
            "POSTGRES_SSLMODE": "require",
        },
    )

    assert prod.DEBUG is False
    assert prod.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert prod.USE_X_FORWARDED_HOST is True
    assert prod.SESSION_COOKIE_SECURE is True
    assert prod.CSRF_COOKIE_SECURE is True
    assert prod.ACCOUNT_DEFAULT_HTTP_PROTOCOL == "https"
    assert prod.X_FRAME_OPTIONS == "DENY"
    assert prod.SECURE_CONTENT_TYPE_NOSNIFF is True
    assert "https://community.malayonlineclasses.in" in prod.CSRF_TRUSTED_ORIGINS
    assert "whitenoise.middleware.WhiteNoiseMiddleware" in prod.MIDDLEWARE


def test_prod_settings_require_ssl_to_the_database(monkeypatch):
    strong_secret = "community-site-prod-secret-key-for-tests-9876543210"
    for mode in (None, "prefer", "disable"):
        with pytest.raises(ImproperlyConfigured):
            _import_prod_settings(
                monkeypatch,
                {
                    "DJANGO_SECRET_KEY": strong_secret,
                    "DJANGO_ALLOWED_HOSTS": "community.malayonlineclasses.in",
                    "POSTGRES_SSLMODE": mode,
                },
            )
    prod = _import_prod_settings(
        monkeypatch,
        {
            "DJANGO_SECRET_KEY": strong_secret,
            "DJANGO_ALLOWED_HOSTS": "community.malayonlineclasses.in",
            "POSTGRES_SSLMODE": "verify-full",
        },
    )
    assert prod.DATABASES["default"]["OPTIONS"]["sslmode"] == "verify-full"


@pytest.mark.django_db
def test_public_metadata_endpoints_exclude_drafts_and_pii():
    """Public festival & module endpoints used by SSR OG metadata never leak drafts or PII."""
    user = User.objects.create_user(email="private.member@example.com")
    profile = MemberProfile.objects.create(
        user=user,
        full_name="Aarav Sharma",
        phone="+919876543210",
        address="123 Secret Lane, Jaipur",
        date_of_birth="1995-04-12",
        directory_opt_in=False,
    )

    draft = Festival.objects.create(
        title="Secret Unpublished Festival",
        slug="secret-draft-2026",
        description="Internal draft schedule",
        is_published=False,
    )
    published = Festival.objects.create(
        title="Annual Samaj Meet 2026",
        slug="annual-samaj-meet-2026",
        description="Community sports & cultural festival",
        venue="Samaj Bhavan",
        is_published=True,
    )
    mod = ActivityModule.objects.create(
        festival=published,
        name="Singing Solo",
        slug="singing-solo",
        kind=ActivityModule.Kind.CULTURAL,
        template_type=ActivityModule.TemplateType.JUDGE_RUBRIC,
        template_config={
            "criteria": [{"key": "sur", "label": "Sur", "max_score": 10, "weight": 1}],
            "show_individual_judge_scores_publicly": False,
        },
    )
    cat = EventCategory.objects.create(
        module=mod,
        name="Open Solo",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.MANUAL,
    )
    EventRegistration.objects.create(category=cat, member=profile)

    client = APIClient()

    # Draft festival returns 404 publicly
    draft_resp = client.get(f"/api/v1/festivals/{draft.slug}/")
    assert draft_resp.status_code == 404
    assert "Secret Unpublished Festival" not in draft_resp.content.decode()

    # Published festival & module return 200 with zero PII
    pub_resp = client.get(f"/api/v1/festivals/{published.slug}/")
    assert pub_resp.status_code == 200
    mod_resp = client.get(f"/api/v1/festivals/{published.slug}/modules/{mod.slug}/")
    assert mod_resp.status_code == 200

    combined = pub_resp.content.decode() + mod_resp.content.decode()
    for pii in [
        "private.member@example.com",
        "+919876543210",
        "123 Secret Lane",
        "1995-04-12",
    ]:
        assert pii not in combined


def test_guests_behind_the_tunnel_have_their_own_request_limits() -> None:
    """The live proxy keeps each visitor's address, so guests never share one upload limit."""
    docker = Path(__file__).resolve().parents[4] / "infra" / "docker"
    caddy = (docker / "caddy-prod" / "Caddyfile").read_text(encoding="utf-8")
    assert "trusted_proxies static private_ranges" in caddy.split("\n:80 {")[0]
    assert 'DJANGO_NUM_PROXIES: "2"' in (docker / "compose.prod.yml").read_text(encoding="utf-8")

    class LiveSettings:
        NUM_PROXIES = 2

    def sender(forwarded: str) -> str:
        with patch("rest_framework.throttling.api_settings", LiveSettings):
            request = APIRequestFactory().post("/", HTTP_X_FORWARDED_FOR=forwarded)
            return BaseThrottle().get_ident(request)

    assert sender("203.0.113.5, 172.24.0.1") == "203.0.113.5"
    assert sender("198.51.100.7, 172.24.0.1") == "198.51.100.7"
    # Sending a made-up address does not get a guest around the limit.
    assert sender("9.9.9.9, 203.0.113.5, 172.24.0.1") == "203.0.113.5"


def test_a_deploy_can_change_the_settings_of_the_running_proxy() -> None:
    """A container keeps a single shared file as it was at its start, so Caddy gets the folder."""
    docker = Path(__file__).resolve().parents[4] / "infra" / "docker"
    compose = (docker / "compose.prod.yml").read_text(encoding="utf-8")
    assert "- ./caddy-prod:/etc/caddy:ro\n" in compose
    assert "Caddyfile:/etc/caddy" not in compose
    assert (docker / "caddy-prod" / "Caddyfile").is_file()
