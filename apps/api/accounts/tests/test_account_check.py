"""Spec 007 US4: sign-out and the 24-hour account check (T013, T015; FR-007 to FR-009, SC-004)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
from allauth.socialaccount.models import SocialToken
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client

from accounts import oidc
from accounts.models import RoleAssignment, User
from accounts.services.roles import assign_role
from accounts.tests import oidc_stub
from accounts.tests.oidc_stub import Stub, sign_in


@pytest.fixture(autouse=True)
def _clean(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    cache.clear()


@pytest.fixture
def stub(monkeypatch) -> Stub:
    return oidc_stub.install(monkeypatch, Stub())


def signed_in(stub: Stub) -> Client:
    client = Client()
    sign_in(client, stub)
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is True
    return client


def make_due() -> None:
    cache.delete(oidc._ok_key(User.objects.get().pk))


def refresh_calls(stub: Stub) -> int:
    return sum(1 for c in stub.calls if c == "POST /identity/o/api/token")


@pytest.mark.django_db
def test_sign_in_stores_the_refresh_token(stub: Stub) -> None:
    signed_in(stub)
    token = SocialToken.objects.get()
    assert token.token == "access-1"
    assert token.token_secret == "refresh-1"


@pytest.mark.django_db
def test_no_check_within_24_hours(stub: Stub) -> None:
    client = signed_in(stub)
    before = refresh_calls(stub)
    for _ in range(3):
        assert client.get("/api/v1/auth/session/").json()["authenticated"] is True
    assert refresh_calls(stub) == before


@pytest.mark.django_db
def test_due_check_ok_keeps_the_session_and_rotates_the_token(stub: Stub) -> None:
    client = signed_in(stub)
    make_due()
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is True
    assert SocialToken.objects.get().token_secret == "refresh-2"
    before = refresh_calls(stub)
    client.get("/api/v1/auth/session/")
    assert refresh_calls(stub) == before  # checked: quiet for another 24 hours


@pytest.mark.django_db
def test_blocked_or_deleted_on_the_main_site_ends_the_session(stub: Stub) -> None:
    client = signed_in(stub)
    make_due()
    stub.refresh = "refused"
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is False
    # also the member's other sessions, without asking again
    other = Client()
    other.force_login(User.objects.get())
    calls = refresh_calls(stub)
    assert other.get("/api/v1/auth/session/").json()["authenticated"] is False
    assert refresh_calls(stub) == calls


@pytest.mark.django_db
def test_the_admin_pages_of_django_ask_as_well(stub: Stub) -> None:
    client = signed_in(stub)
    assign_role(User.objects.get().member_profile, RoleAssignment.Role.ADMIN)
    assert client.get("/admin/").status_code == 200
    make_due()
    stub.refresh = "refused"
    answer = client.get("/admin/")
    assert (answer.status_code, answer["Location"].split("?")[0]) == (302, "/admin/login/")


@pytest.mark.django_db
@pytest.mark.parametrize("problem", ["unreachable", "error"])
def test_a_network_problem_never_ends_the_session(stub: Stub, problem: str) -> None:
    client = signed_in(stub)
    make_due()
    stub.refresh = problem
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is True
    calls = refresh_calls(stub)
    client.get("/api/v1/auth/session/")
    assert refresh_calls(stub) == calls  # tried again after 15 minutes, not on every request


@pytest.mark.django_db
def test_the_main_site_down_never_ends_the_session(stub: Stub) -> None:
    client = signed_in(stub)
    make_due()
    cache.delete(oidc.CONFIG_CACHE)
    stub.down = True
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is True


@pytest.mark.django_db
def test_a_site_admin_made_on_the_server_is_not_checked(stub: Stub) -> None:
    call_command("promote_admin", "operator@example.com")
    client = Client()
    client.force_login(User.objects.get())
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is True
    assert stub.calls == []


@pytest.mark.django_db
def test_nobody_else_is_here_without_the_main_site(stub: Stub) -> None:
    """Nobody has checked who such an account belongs to, so its sessions end, also older ones."""
    user = User.objects.create_user(
        email="somebody@example.com", password="a-password-of-their-own"
    )
    client = Client()
    client.force_login(user)
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is False
    assert client.get("/api/v1/me/").status_code == 403
    assert User.objects.filter(pk=user.pk).exists()  # Nothing is deleted.
    assert stub.calls == []


@pytest.mark.django_db
def test_an_account_of_the_main_site_without_a_stored_token_stays(stub: Stub) -> None:
    client = signed_in(stub)
    make_due()
    SocialToken.objects.all().delete()
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is True


@pytest.mark.django_db
def test_a_new_sign_in_after_a_refusal_is_allowed_again(stub: Stub) -> None:
    client = signed_in(stub)
    make_due()
    stub.refresh = "refused"
    client.get("/api/v1/auth/session/")
    stub.refresh = "ok"  # unblocked on the main site
    again = Client()
    sign_in(again, stub)
    assert again.get("/api/v1/auth/session/").json()["authenticated"] is True


@pytest.mark.django_db
def test_sign_out_ends_the_session_and_hands_over_to_the_main_site(stub: Stub, settings) -> None:
    client = signed_in(stub)
    response = client.post("/api/v1/auth/logout/")
    assert response.status_code == 200
    target = urlparse(response.json()["redirect"])
    assert f"{target.scheme}://{target.netloc}{target.path}" == (
        f"{settings.MOC_OIDC_ISSUER}/identity/o/logout"
    )
    query = {k: v[0] for k, v in parse_qs(target.query).items()}
    assert query["client_id"] == "community"
    assert query["post_logout_redirect_uri"] == f"{settings.SITE_URL}/"
    assert client.get("/api/v1/auth/session/").json()["authenticated"] is False
