"""Sign-in through the main site's shared account (spec 007, research R2, R5, R6).

The community site is an OpenID Connect client of ``malayonlineclasses.in`` (allauth
``openid_connect``, provider id ``moc``). This module holds what allauth doesn't: the start
address with the Google hint, the provider check, the sign-out address and the 24-hour account
check with the refresh token.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode, urlparse

import requests
from allauth.socialaccount.models import SocialAccount, SocialToken
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

log = logging.getLogger(__name__)

LANGS = ("en", "hi")
CONFIG_CACHE = "moc-oidc-config"
LANG_SESSION = "moc_lang"


def lang_of(value: str | None) -> str:
    return value if value in LANGS else "en"


def safe_next(path: str | None) -> str:
    """Only a path on this site may follow a sign-in (no open redirects)."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/me"
    parsed = urlparse(path)
    if parsed.scheme or parsed.netloc:
        return "/me"
    return path


def login_page(lang: str, error: str) -> str:
    prefix = "" if lang == "en" else f"/{lang}"
    return f"{prefix}/auth/login?{urlencode({'error': error})}"


def provider_config() -> dict[str, Any] | None:
    """The provider's discovery document, or None when sign-in can't work right now."""
    if not settings.MOC_OIDC_CLIENT_SECRET:
        return None
    cached = cache.get(CONFIG_CACHE)
    if cached:
        return dict(cached)
    try:
        response = requests.get(
            f"{settings.MOC_OIDC_ISSUER}/.well-known/openid-configuration", timeout=5
        )
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as error:
        log.warning("moc sign-in: provider not reachable (%s)", type(error).__name__)
        return None
    if str(data.get("issuer", "")).rstrip("/") != settings.MOC_OIDC_ISSUER:
        log.warning("moc sign-in: provider issuer does not match MOC_OIDC_ISSUER")
        return None
    cache.set(CONFIG_CACHE, data, 60 * 60)
    return dict(data)


def start_url(with_: str, next_: str, lang: str) -> str:
    """allauth's login address with the hint: only Google goes straight to Google (FR-003)."""
    params = {"ui_locales": lang}
    if with_ == "google":
        params["provider"] = "google"
    query = urlencode({"process": "login", "next": next_, "auth_params": urlencode(params)})
    return f"/accounts/oidc/{settings.MOC_OIDC_PROVIDER_ID}/login/?{query}"


def logout_url(lang: str) -> str:
    """The main site's sign-out question; it returns to this site's home page (FR-007)."""
    query = urlencode(
        {
            "client_id": settings.MOC_OIDC_CLIENT_ID,
            "post_logout_redirect_uri": f"{settings.SITE_URL}/",
            "ui_locales": lang,
        }
    )
    return f"{settings.MOC_OIDC_ISSUER}/identity/o/logout?{query}"


# ---- the 24-hour account check (FR-008, research R5) ----

OK, REFUSED, UNREACHABLE, SKIPPED = "ok", "refused", "unreachable", "skipped"


def _ok_key(user_id: object) -> str:
    return f"moc-account-ok:{user_id}"


def _refused_key(user_id: object) -> str:
    return f"moc-account-refused:{user_id}"


def mark_checked(user_id: object) -> None:
    """A good sign-in or check: nothing to ask for the next 24 hours."""
    cache.set(_ok_key(user_id), timezone.now().isoformat(), settings.MOC_ACCOUNT_CHECK_SECONDS)
    cache.delete(_refused_key(user_id))


def is_refused(user_id: object) -> bool:
    return bool(cache.get(_refused_key(user_id)))


def check_due(user_id: object) -> bool:
    return not cache.get(_ok_key(user_id))


def came_through_main_site(user: Any) -> bool:
    return SocialAccount.objects.filter(user=user, provider=settings.MOC_OIDC_PROVIDER_ID).exists()


def check_account(user: Any) -> str:
    """Ask the main site whether the account may still sign in, with the stored refresh token."""
    if not check_due(user.pk):
        return OK
    with transaction.atomic():
        token = (
            SocialToken.objects.select_for_update()
            .filter(account__user=user, account__provider=settings.MOC_OIDC_PROVIDER_ID)
            .order_by("-id")
            .first()
        )
        if token is None:
            # Nothing to ask with. Only a site admin made on the server may be here without the main
            # site; nobody has checked who another such account belongs to.
            if user.is_superuser or came_through_main_site(user):
                return SKIPPED
            result = REFUSED
        elif not check_due(user.pk):  # another request checked while this one waited for the lock
            return OK
        else:
            result = _refresh(token)
    if result == OK:
        mark_checked(user.pk)
    elif result == REFUSED:
        cache.set(_refused_key(user.pk), timezone.now().isoformat(), 30 * 24 * 60 * 60)
        cache.delete(_ok_key(user.pk))
    else:
        cache.set(_ok_key(user.pk), timezone.now().isoformat(), settings.MOC_ACCOUNT_RETRY_SECONDS)
    log.info("moc account check user=%s result=%s", user.pk, result)
    return result


def _refresh(token: SocialToken) -> str:
    if not token.token_secret:
        return REFUSED
    config = provider_config()
    if not config:
        return UNREACHABLE
    try:
        response = requests.post(
            config["token_endpoint"],
            data={"grant_type": "refresh_token", "refresh_token": token.token_secret},
            auth=(settings.MOC_OIDC_CLIENT_ID, settings.MOC_OIDC_CLIENT_SECRET),
            timeout=10,
        )
    except requests.RequestException:
        return UNREACHABLE
    if response.status_code in (400, 401):
        try:
            error = str(response.json().get("error", ""))
        except ValueError:
            error = ""
        return (
            REFUSED
            if error in ("invalid_grant", "invalid_client", "unauthorized_client")
            else UNREACHABLE
        )
    if response.status_code != 200:
        return UNREACHABLE
    try:
        data = response.json()
    except ValueError:
        return UNREACHABLE
    token.token = str(data.get("access_token") or token.token)
    token.token_secret = str(data.get("refresh_token") or token.token_secret)
    expires_in = data.get("expires_in")
    if isinstance(expires_in, int):
        token.expires_at = timezone.now() + timedelta(seconds=expires_in)
    token.save(update_fields=["token", "token_secret", "expires_at"])
    return OK
