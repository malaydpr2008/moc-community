"""Tests for Email 6-digit OTP login, expiry, throttling, auto-profile, and logout."""

from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmailOTPCode, MemberProfile
from accounts.services.otp import request_email_otp


@pytest.mark.django_db
def test_email_otp_full_login_and_auto_profile_creation() -> None:
    cache.clear()
    client = APIClient()

    res_req = client.post(
        "/api/v1/auth/otp/request/", {"email": "member@example.com"}, format="json"
    )
    assert res_req.status_code == 200
    assert len(mail.outbox) == 1
    body = mail.outbox[0].body
    code = [tok for tok in body.split() if tok.isdigit() and len(tok) == 6][0]

    res_verify = client.post(
        "/api/v1/auth/otp/verify/",
        {"email": "member@example.com", "code": code},
        format="json",
    )
    assert res_verify.status_code == 200
    payload = res_verify.json()
    assert payload["authenticated"] is True
    assert payload["has_workspace_access"] is False
    assert payload["profile"]["email"] == "member@example.com"
    assert payload["profile"]["directory_opt_in"] is False

    # Reusing the same single-use code must fail
    res_reuse = client.post(
        "/api/v1/auth/otp/verify/",
        {"email": "member@example.com", "code": code},
        format="json",
    )
    assert res_reuse.status_code == 400

    # Logout terminates session
    res_logout = client.post("/api/v1/auth/logout/")
    assert res_logout.status_code == 204
    res_session = client.get("/api/v1/auth/session/")
    assert res_session.json()["authenticated"] is False


@pytest.mark.django_db
def test_email_otp_resend_throttle_and_expiry() -> None:
    cache.clear()
    client = APIClient()

    assert (
        client.post(
            "/api/v1/auth/otp/request/", {"email": "rate@example.com"}, format="json"
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/otp/request/", {"email": "rate@example.com"}, format="json"
        ).status_code
        == 429
    )

    # Expire code manually and verify rejection
    cache.clear()
    code = request_email_otp("expired@example.com")
    otp = EmailOTPCode.objects.filter(email="expired@example.com").first()
    assert otp is not None
    otp.expires_at = timezone.now() - timedelta(minutes=1)
    otp.save(update_fields=["expires_at"])

    res = client.post(
        "/api/v1/auth/otp/verify/",
        {"email": "expired@example.com", "code": code},
        format="json",
    )
    assert res.status_code == 400
    assert MemberProfile.objects.filter(email="expired@example.com").count() == 0
