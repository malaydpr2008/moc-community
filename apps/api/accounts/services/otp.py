"""Passwordless 6-digit Email OTP service (10-min TTL, single-use, throttled)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from accounts.adapters import ensure_member_profile_for_user
from accounts.models import EmailOTPCode, MemberProfile, User

OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60


class OTPThrottleError(Exception):
    pass


class OTPInvalidError(Exception):
    pass


def _hash_code(email: str, code: str) -> str:
    raw = f"{email.strip().lower()}:{code}:{settings.SECRET_KEY}".encode()
    return hashlib.sha256(raw).hexdigest()


def _throttle_key(email: str) -> str:
    return f"moc_community:otp_throttle:{email.strip().lower()}"


@transaction.atomic
def request_email_otp(email: str) -> str:
    normalized = email.strip().lower()
    if cache.get(_throttle_key(normalized)):
        raise OTPThrottleError("Please wait 60 seconds before requesting another code.")

    # Invalidate any prior unused codes for this email
    EmailOTPCode.objects.filter(email=normalized, is_used=False).update(is_used=True)

    code = f"{secrets.randbelow(1_000_000):06d}"
    EmailOTPCode.objects.create(
        email=normalized,
        code_hash=_hash_code(normalized, code),
        expires_at=timezone.now() + timedelta(minutes=OTP_TTL_MINUTES),
    )

    cache.set(_throttle_key(normalized), "1", timeout=OTP_RESEND_COOLDOWN_SECONDS)

    send_mail(
        subject="Your Panch Bhattmewara Samaj sign-in code",
        message=(
            f"Your 6-digit Panch Bhattmewara Samaj sign-in code is: {code}\n\n"
            f"This code expires in {OTP_TTL_MINUTES} minutes and can only be used once."
        ),
        from_email=getattr(
            settings, "DEFAULT_FROM_EMAIL", "no-reply@community.malayonlineclasses.in"
        ),
        recipient_list=[normalized],
        fail_silently=False,
    )
    return code


@transaction.atomic
def verify_email_otp(email: str, code: str) -> tuple[User, MemberProfile]:
    normalized = email.strip().lower()
    cleaned_code = code.strip()
    otp = (
        EmailOTPCode.objects.select_for_update()
        .filter(email=normalized, is_used=False)
        .order_by("-created_at")
        .first()
    )

    if otp is None:
        raise OTPInvalidError("Invalid or expired verification code.")

    if timezone.now() > otp.expires_at:
        otp.is_used = True
        otp.save(update_fields=["is_used"])
        raise OTPInvalidError("Verification code has expired. Please request a new code.")

    if otp.attempts >= OTP_MAX_ATTEMPTS:
        otp.is_used = True
        otp.save(update_fields=["is_used"])
        raise OTPInvalidError("Too many failed attempts. Please request a new code.")

    expected = _hash_code(normalized, cleaned_code)
    if not secrets.compare_digest(otp.code_hash, expected):
        otp.attempts += 1
        if otp.attempts >= OTP_MAX_ATTEMPTS:
            otp.is_used = True
        otp.save(update_fields=["attempts", "is_used"])
        raise OTPInvalidError("Invalid verification code.")

    otp.is_used = True
    otp.save(update_fields=["is_used"])

    user, _ = User.objects.get_or_create(email=normalized)
    profile = ensure_member_profile_for_user(user)
    return user, profile
