"""A stand-in for the main site's sign-in provider (spec 007 FR-011, research R8).

It replaces every HTTP call (allauth's and ours go through ``requests.Session.request``) with
answers for the issuer's discovery, keys, token, userinfo and photo addresses. Any other address
fails the test, so no test reaches the internet, the main site or Google.
"""

from __future__ import annotations

import base64
import io
import json
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlparse

import jwt
import requests
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.test import Client
from PIL import Image
from urllib3.response import HTTPResponse

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KID = "stub-key"


def _b64(number: int) -> str:
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def png_bytes() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 80, 40)).save(out, format="PNG")
    return out.getvalue()


@dataclass
class Member:
    sub: str = "1001"
    email: str = "asha@example.com"
    name: str = "Asha Verma"
    email_verified: bool = True
    picture: str | None = None
    locale: str = "en"

    def claims(self) -> dict[str, Any]:
        data: dict[str, Any] = {"sub": self.sub, "name": self.name, "locale": self.locale}
        if self.email_verified:
            data["email"] = self.email
            data["email_verified"] = True
        if self.picture:
            data["picture"] = self.picture
        return data


@dataclass
class Stub:
    member: Member = field(default_factory=Member)
    down: bool = False  # the main site can't be reached
    refresh: str = "ok"  # ok | refused | unreachable | error
    calls: list[str] = field(default_factory=list)
    nonce: str = ""
    refresh_tokens: int = 0
    last_authorize: dict[str, str] = field(default_factory=dict)

    @property
    def issuer(self) -> str:
        return str(settings.MOC_OIDC_ISSUER)

    def config(self) -> dict[str, Any]:
        base = self.issuer
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/identity/o/authorize",
            "token_endpoint": f"{base}/identity/o/api/token",
            "userinfo_endpoint": f"{base}/identity/o/api/userinfo",
            "jwks_uri": f"{base}/.well-known/jwks.json",
            "end_session_endpoint": f"{base}/identity/o/logout",
        }

    def _id_token(self) -> str:
        now = int(time.time())
        claims = {
            **self.member.claims(),
            "iss": self.issuer,
            "aud": settings.MOC_OIDC_CLIENT_ID,
            "iat": now,
            "exp": now + 300,
            "nonce": self.nonce,
        }
        return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": KID})

    def _tokens(self) -> dict[str, Any]:
        self.refresh_tokens += 1
        return {
            "access_token": f"access-{self.refresh_tokens}",
            "refresh_token": f"refresh-{self.refresh_tokens}",
            "token_type": "Bearer",
            "expires_in": 3600,
            "id_token": self._id_token(),
        }

    def answer(self, method: str, url: str, data: Any) -> tuple[int, Any, str]:
        """(status, body, content type) for one call."""
        path = urlparse(url).path
        self.calls.append(f"{method} {path}")
        if self.down:
            raise requests.ConnectionError("stand-in: the main site is down")
        cfg = self.config()
        if url == f"{self.issuer}/.well-known/openid-configuration":
            return 200, cfg, "application/json"
        if url == cfg["jwks_uri"]:
            public = KEY.public_key().public_numbers()
            key = {"kty": "RSA", "kid": KID, "use": "sig", "alg": "RS256"}
            key.update(n=_b64(public.n), e=_b64(public.e))
            return 200, {"keys": [key]}, "application/json"
        if url == cfg["token_endpoint"] and method == "POST":
            form = data if isinstance(data, dict) else parse_qs(str(data or ""))
            grant = form.get("grant_type")
            grant = grant[0] if isinstance(grant, list) else grant
            if grant == "refresh_token":
                if self.refresh == "refused":
                    return 400, {"error": "invalid_grant"}, "application/json"
                if self.refresh == "unreachable":
                    raise requests.ConnectionError("stand-in: no answer")
                if self.refresh == "error":
                    return 502, {}, "application/json"
            return 200, self._tokens(), "application/json"
        if url == cfg["userinfo_endpoint"]:
            return 200, self.member.claims(), "application/json"
        if self.member.picture and url == self.member.picture:
            return 200, png_bytes(), "image/png"
        raise AssertionError(f"stand-in: unexpected call {method} {url}")


def install(monkeypatch: Any, stub: Stub) -> Stub:
    def fake_request(
        self: requests.Session, method: str, url: str, **kwargs: Any
    ) -> requests.Response:
        status, body, content_type = stub.answer(method.upper(), url, kwargs.get("data"))
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        response = requests.Response()
        response.status_code = status
        response.url = url
        response.headers["Content-Type"] = content_type
        response.raw = HTTPResponse(body=io.BytesIO(raw), preload_content=False)
        response._content = raw if not kwargs.get("stream") else False  # type: ignore[assignment]
        return response

    monkeypatch.setattr(requests.Session, "request", fake_request)
    return stub


def sign_in(client: Client, stub: Stub, with_: str = "email", next_: str = "/me", lang: str = "en"):
    """Drive the real views: start → allauth → (main site) → callback; returns the last response."""
    start = client.get("/api/v1/auth/start/", {"with": with_, "next": next_, "lang": lang})
    assert start.status_code == 302, start
    login = client.get(start["Location"])
    assert login.status_code == 302, login
    authorize = urlparse(login["Location"])
    query = {k: v[0] for k, v in parse_qs(authorize.query).items()}
    stub.nonce = query.get("nonce", "")
    stub.last_authorize = query
    return client.get(
        f"/accounts/oidc/{settings.MOC_OIDC_PROVIDER_ID}/login/callback/",
        {"code": "stub-code", "state": query["state"]},
    )
