"""The 24-hour account check (spec 007 FR-008, research R5).

For a signed-in member's request to the API or to the admin pages of Django, at most once a day, ask
the main site (with the stored refresh token) whether the account may still sign in. A clear refusal
(blocked, deleted) ends the session here; a network problem never does (offline first): the check is
tried again 15 minutes later.
"""

from __future__ import annotations

from collections.abc import Callable

from django.contrib.auth import logout
from django.http import HttpRequest, HttpResponse

from accounts import oidc

CHECKED_PREFIXES = ("/api/", "/admin/")
SKIP_PREFIXES = ("/api/v1/health/",)


class AccountCheckMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and request.path.startswith(CHECKED_PREFIXES)
            and not request.path.startswith(SKIP_PREFIXES)
        ):
            if oidc.is_refused(user.pk) or oidc.check_account(user) == oidc.REFUSED:
                logout(request)
        return self.get_response(request)
