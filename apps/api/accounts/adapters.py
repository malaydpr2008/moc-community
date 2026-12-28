"""allauth adapter for sign-in through the main site (spec 007, research R3, R4).

The link to the shared account is allauth's ``SocialAccount(provider="moc", uid=<sub>)``: a
returning member is found by that number only, never by email. The Member Profile is made once,
with slice 01's privacy defaults, and only its empty fields are filled from the shared account.
"""

from __future__ import annotations

import io
import logging
from typing import Any, NoReturn
from urllib.parse import urlparse

import requests
from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.utils import filter_users_by_email
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthProcess
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.http import HttpRequest, HttpResponseRedirect

from accounts import oidc
from accounts.models import MemberProfile, User

log = logging.getLogger(__name__)

MAX_PHOTO_BYTES = 2 * 1024 * 1024
PHOTO_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def ensure_member_profile_for_user(user: User, display_name: str = "") -> MemberProfile:
    profile = getattr(user, "member_profile", None)
    if profile is not None:
        return profile
    fallback_name = display_name.strip() or user.email.split("@")[0].replace(".", " ").title()
    return MemberProfile.objects.create(
        user=user,
        full_name=fallback_name[:150],
        email=user.email,
        directory_opt_in=False,
        is_guest_profile=False,
    )


def claims_of(extra_data: dict[str, Any] | None) -> dict[str, Any]:
    data = extra_data or {}
    picked = data.get("userinfo") or data.get("id_token") or data
    return picked if isinstance(picked, dict) else {}


def _verified_email(claims: dict[str, Any]) -> str:
    email = str(claims.get("email") or "").strip().lower()
    verified = claims.get("email_verified") in (True, "true", "True")
    return email if email and verified else ""


def copy_email(user: User, claims: dict[str, Any]) -> None:
    """The shared account's email is a copy, updated at each sign-in (FR-004)."""
    email = _verified_email(claims)
    if not email or email == user.email:
        return
    if get_user_model().objects.filter(email=email).exclude(pk=user.pk).exists():
        log.warning("moc sign-in: email of user=%s is held by another community user", user.pk)
        return
    old = user.email
    user.email = email
    user.save(update_fields=["email"])
    profile = getattr(user, "member_profile", None)
    if profile is not None and profile.email in ("", old):
        profile.email = email
        profile.save(update_fields=["email", "updated_at"])


def _photo(url: str) -> ContentFile | None:
    """The shared account's photo, copied once (spec Clarifications 2026-12-19); None if unsure."""
    parsed = urlparse(url)
    issuer = urlparse(settings.MOC_OIDC_ISSUER)
    if parsed.scheme != "https" and parsed.netloc != issuer.netloc:
        return None
    try:
        response = requests.get(url, timeout=5, stream=True)
        response.raise_for_status()
        content = response.raw.read(MAX_PHOTO_BYTES + 1, decode_content=True)
    except (requests.RequestException, OSError, ValueError):
        return None
    if not content or len(content) > MAX_PHOTO_BYTES:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(content)) as image:
            image.verify()
            extension = PHOTO_FORMATS.get(str(image.format))
    except Exception:  # noqa: BLE001 - anything Pillow can't read is not a photo
        return None
    if not extension:
        return None
    return ContentFile(content, name=f"shared.{extension}")


def fill_profile(user: User, claims: dict[str, Any]) -> MemberProfile:
    """Make the profile on the first visit; later fill only what is still empty (edge cases)."""
    name = str(claims.get("name") or "").strip()
    profile = ensure_member_profile_for_user(user, display_name=name)
    changed: list[str] = []
    if not profile.email and user.email:
        profile.email = user.email
        changed.append("email")
    if not profile.avatar and claims.get("picture"):
        photo = _photo(str(claims["picture"]))
        if photo is not None:
            profile.avatar.save(f"{profile.pk}-{photo.name}", photo, save=False)
            changed.append("avatar")
    if changed:
        profile.save(update_fields=[*changed, "updated_at"])
    return profile


def _sign_in_page(request: HttpRequest, reason: str) -> HttpResponseRedirect:
    lang = oidc.lang_of(request.session.get(oidc.LANG_SESSION))
    return HttpResponseRedirect(oidc.login_page(lang, reason))


def _stop(request: HttpRequest, reason: str) -> NoReturn:
    """Back to our own sign-in page, which says why."""
    log.info("moc sign-in: stopped (%s)", reason)
    raise ImmediateHttpResponse(_sign_in_page(request, reason))


class CommunityAccountAdapter(DefaultAccountAdapter):
    """The library's own accounts are not used: a person comes only through the main site."""

    def is_open_for_signup(self, request: HttpRequest) -> bool:
        return False

    def respond_user_inactive(self, request: HttpRequest, user: Any) -> HttpResponseRedirect:
        return _sign_in_page(request, "ask_staff")


class CommunitySocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request: HttpRequest, sociallogin: Any) -> bool:
        return True

    def save_user(self, request: HttpRequest, sociallogin: Any, form: object = None) -> User:
        user: User = super().save_user(request, sociallogin, form)
        fill_profile(user, claims_of(sociallogin.account.extra_data))
        oidc.mark_checked(user.pk)
        return user

    def pre_social_login(self, request: HttpRequest, sociallogin: Any) -> None:
        if sociallogin.state.get("process") != AuthProcess.LOGIN:
            _stop(request, "failed")  # A second account is never tied to a person here.
        claims = claims_of(sociallogin.account.extra_data)
        if not sociallogin.is_existing:
            # The library would now ask for another address, which nobody has checked.
            email = _verified_email(claims)
            if not email:
                _stop(request, "no_email")
            if filter_users_by_email(email):
                _stop(request, "ask_staff")
            return
        copy_email(sociallogin.user, claims)
        fill_profile(sociallogin.user, claims)
        oidc.mark_checked(sociallogin.user.pk)

    def on_authentication_error(
        self,
        request: HttpRequest,
        provider: Any,
        error: str | None = None,
        exception: Exception | None = None,
        extra_context: dict[str, Any] | None = None,
    ) -> None:
        reason = "cancelled" if error == "cancelled" else "failed"
        log.info("moc sign-in: %s (%s)", reason, type(exception).__name__ if exception else error)
        raise ImmediateHttpResponse(_sign_in_page(request, reason))
