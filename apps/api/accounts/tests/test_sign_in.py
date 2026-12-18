"""Spec 007 US1-US3: sign in through the main site's shared account (T009, T010, T012)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
from allauth.socialaccount.models import SocialAccount
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client

from accounts.models import MemberProfile, RoleAssignment, User
from accounts.services.guests import create_guest_profile
from accounts.tests import oidc_stub
from accounts.tests.oidc_stub import Member, Stub, sign_in


@pytest.fixture(autouse=True)
def _clean(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    cache.clear()


@pytest.fixture
def stub(monkeypatch) -> Stub:
    return oidc_stub.install(monkeypatch, Stub())


def session_of(client: Client) -> dict:
    return client.get("/api/v1/auth/session/").json()


def _auth_params(location: str) -> dict[str, str]:
    query = parse_qs(urlparse(location).query)
    return {k: v[0] for k, v in parse_qs(query["auth_params"][0]).items()}


# ---- the start address (FR-003) ----


@pytest.mark.django_db
def test_google_carries_the_hint_and_the_language(stub: Stub) -> None:
    response = Client().get(
        "/api/v1/auth/start/", {"with": "google", "next": "/events", "lang": "hi"}
    )
    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/oidc/moc/login/?")
    assert _auth_params(response["Location"]) == {"ui_locales": "hi", "provider": "google"}
    assert parse_qs(urlparse(response["Location"]).query)["next"] == ["/events"]


@pytest.mark.django_db
def test_email_carries_no_provider_hint(stub: Stub) -> None:
    response = Client().get("/api/v1/auth/start/", {"with": "email"})
    assert _auth_params(response["Location"]) == {"ui_locales": "en"}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad", ["https://evil.example/", "//evil.example/x", "/\\evil", "javascript:x"]
)
def test_a_foreign_next_falls_back_to_me(stub: Stub, bad: str) -> None:
    response = Client().get("/api/v1/auth/start/", {"with": "email", "next": bad})
    assert parse_qs(urlparse(response["Location"]).query)["next"] == ["/me"]


@pytest.mark.django_db
def test_main_site_down_shows_not_available(stub: Stub) -> None:
    stub.down = True
    response = Client().get("/api/v1/auth/start/", {"with": "google", "lang": "hi"})
    assert response["Location"] == "/hi/auth/login?error=unavailable"


@pytest.mark.django_db
def test_without_a_client_secret_sign_in_is_not_available(stub: Stub, settings) -> None:
    settings.MOC_OIDC_CLIENT_SECRET = ""
    response = Client().get("/api/v1/auth/start/", {"with": "email"})
    assert response["Location"] == "/auth/login?error=unavailable"
    assert stub.calls == []


@pytest.mark.django_db
def test_the_authorize_request_goes_to_the_main_site_with_pkce(stub: Stub) -> None:
    client = Client()
    start = client.get("/api/v1/auth/start/", {"with": "google"})
    login = client.get(start["Location"])
    location = urlparse(login["Location"])
    query = {k: v[0] for k, v in parse_qs(location.query).items()}
    assert (
        f"{location.scheme}://{location.netloc}{location.path}"
        == stub.config()["authorization_endpoint"]
    )
    assert query["client_id"] == "community"
    assert query["provider"] == "google"
    assert query["code_challenge_method"] == "S256"
    assert {"openid", "email", "profile"} <= set(query["scope"].split())


# ---- a new member, a returning member (US1, US2, FR-004, FR-005) ----


@pytest.mark.django_db
def test_a_new_member_gets_a_user_a_link_and_a_private_profile(stub: Stub) -> None:
    stub.member = Member(picture="https://malayonlineclasses.in/media/avatars/a.png")
    client = Client()
    response = sign_in(client, stub, with_="google", next_="/events")
    assert response.status_code == 302 and response["Location"] == "/events"

    user = User.objects.get(email="asha@example.com")
    link = SocialAccount.objects.get(user=user)
    assert (link.provider, link.uid) == ("moc", "1001")
    profile = MemberProfile.objects.get(user=user)
    assert profile.full_name == "Asha Verma"
    assert profile.email == "asha@example.com"
    assert profile.avatar and profile.avatar.name.endswith(".png")
    # slice 01's privacy defaults (US3-1)
    assert profile.directory_opt_in is False
    assert profile.is_guest_profile is False
    assert session_of(client)["authenticated"] is True


@pytest.mark.django_db
def test_email_path_signs_in_the_same_way(stub: Stub) -> None:
    client = Client()
    sign_in(client, stub, with_="email")
    assert "provider" not in stub.last_authorize
    assert session_of(client)["authenticated"] is True


@pytest.mark.django_db
def test_returning_member_is_found_by_account_number_after_an_email_change(stub: Stub) -> None:
    sign_in(Client(), stub)
    first = User.objects.get()
    profile = first.member_profile
    profile.full_name = "Asha V. (edited here)"
    profile.save()

    stub.member = Member(email="asha.new@example.com", name="Asha Somebody Else")
    client = Client()
    sign_in(client, stub)

    assert User.objects.count() == 1
    user = User.objects.get()
    assert user.pk == first.pk
    assert user.email == "asha.new@example.com"
    user.member_profile.refresh_from_db()
    assert user.member_profile.full_name == "Asha V. (edited here)"  # edited fields are kept
    assert user.member_profile.email == "asha.new@example.com"
    assert session_of(client)["authenticated"] is True


@pytest.mark.django_db
def test_same_email_but_another_account_number_is_not_merged(stub: Stub) -> None:
    sign_in(Client(), stub)
    stub.member = Member(sub="2002")  # same email, another shared account
    sign_in(Client(), stub)
    assert SocialAccount.objects.filter(uid="2002").count() == 0  # never joined by email alone
    assert SocialAccount.objects.get(uid="1001").user.email == "asha@example.com"


@pytest.mark.django_db
def test_an_email_held_by_another_member_is_not_copied(stub: Stub) -> None:
    other = User.objects.create_user(email="taken@example.com")
    sign_in(Client(), stub)
    stub.member = Member(email="taken@example.com")
    sign_in(Client(), stub)
    assert SocialAccount.objects.get(uid="1001").user.email == "asha@example.com"
    assert User.objects.get(pk=other.pk).email == "taken@example.com"


@pytest.mark.django_db
def test_a_photo_from_elsewhere_or_not_an_image_is_skipped(stub: Stub, monkeypatch) -> None:
    stub.member = Member(picture="http://tracker.example/pixel.png")
    sign_in(Client(), stub)
    assert not User.objects.get().member_profile.avatar


@pytest.mark.django_db
def test_cancel_at_the_main_site_returns_to_the_sign_in_page(stub: Stub) -> None:
    client = Client()
    start = client.get("/api/v1/auth/start/", {"with": "email", "lang": "hi"})
    login = client.get(start["Location"])
    state = parse_qs(urlparse(login["Location"]).query)["state"][0]
    response = client.get(
        "/accounts/oidc/moc/login/callback/", {"error": "access_denied", "state": state}
    )
    assert response.status_code == 302
    assert response["Location"] == "/hi/auth/login?error=cancelled"
    assert session_of(client)["authenticated"] is False
    assert User.objects.count() == 0


@pytest.mark.django_db
def test_the_old_sign_ins_are_gone() -> None:
    client = Client()
    assert client.post("/api/v1/auth/otp/request/", {"email": "a@example.com"}).status_code == 404
    assert client.post("/api/v1/auth/otp/verify/", {}).status_code == 404
    assert client.get("/accounts/google/login/").status_code == 404


# ---- slice 01 keeps working (US3) ----


@pytest.mark.django_db
def test_a_member_from_the_main_site_claims_a_guest_profile(stub: Stub) -> None:
    guest = create_guest_profile(full_name="Rohan Junior", age_group="UNDER_12")
    client = Client()
    sign_in(client, stub)
    response = client.post(
        "/api/v1/me/claim-profile/",
        {"claim_code": guest.claim_code},
        content_type="application/json",
    )
    assert response.status_code == 200, response.content


@pytest.mark.django_db
def test_promote_admin_works_for_a_member_from_the_main_site(stub: Stub) -> None:
    sign_in(Client(), stub)
    call_command("promote_admin", "asha@example.com")
    profile = User.objects.get().member_profile
    assert RoleAssignment.objects.filter(member=profile, role=RoleAssignment.Role.ADMIN).exists()
