"""django-allauth adapters ensuring MemberProfile auto-creation on Google Sign-In."""

from __future__ import annotations

from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.http import HttpRequest

from accounts.models import MemberProfile, User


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


class CommunitySocialAccountAdapter(DefaultSocialAccountAdapter):
    def save_user(self, request: HttpRequest, sociallogin: object, form: object = None) -> User:
        user: User = super().save_user(request, sociallogin, form)
        extra = getattr(getattr(sociallogin, "account", None), "extra_data", {}) or {}
        name = str(extra.get("name") or "").strip()
        ensure_member_profile_for_user(user, display_name=name)
        return user
