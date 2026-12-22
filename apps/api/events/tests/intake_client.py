"""A test client for tests that are about something other than the required sign-up details."""

from __future__ import annotations

from typing import Any

from rest_framework.test import APIClient

DETAILS = {
    "father_or_spouse_name": "Test Father",
    "village_unit": "Test Village",
}


def with_details(data: dict[str, Any]) -> dict[str, Any]:
    """Fill what spec 032 FR-022 requires, unless the test says something about it."""
    out = {**DETAILS, **data}
    if not out.get("phone") and not out.get("submitted_by_phone"):
        # A relative's number, so that it never matches the person by phone.
        out.update(is_on_behalf=True, submitted_by_phone="9000000001")
    return out


class IntakeClient(APIClient):
    def post(self, path, data=None, format=None, **extra):  # noqa: A002, ANN001, ANN201
        if path.endswith("/intake/") and isinstance(data, dict):
            data = with_details(data)
        return super().post(path, data, format=format, **extra)
