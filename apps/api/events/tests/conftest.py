"""Shared fixtures for the event tests."""

from __future__ import annotations

import pytest

from events.models import Festival


@pytest.fixture
def photo_payments(monkeypatch: pytest.MonkeyPatch) -> None:
    """New events take payment photos, for tests about specs 027 to 029.

    The real default is cash at the venue (spec 032 FR-008), where photos are refused.
    """
    field = Festival._meta.get_field("payment_mode")
    monkeypatch.setattr(field, "default", Festival.PaymentMode.PAYMENT_PHOTO)
    monkeypatch.setitem(field.__dict__, "_get_default", lambda: Festival.PaymentMode.PAYMENT_PHOTO)
