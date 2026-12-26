"""Spec 010: phones typed the way people write them become +<country><number>."""

from __future__ import annotations

import re

from django.conf import settings

from accounts.models import E164_REGEX
from core.names import cut_private


def normalize_phone(raw: object, country_code: str | None = None) -> str | None:
    """`98765 43210`, `09876543210`, `919876543210`, `+91 98765-43210` → `+919876543210`.

    Returns "" for an empty value and None for a number that cannot be right.
    """
    text = str(raw or "").strip()
    if text.endswith(".0"):  # a number cell read from Excel
        text = text[:-2]
    if not text:
        return ""
    if re.fullmatch(r"\d(?:\.\d+)?[eE]\+?\d+", text):
        return None  # 9.19825E+11: a spreadsheet left digits out
    cc = country_code or getattr(settings, "COMMUNITY_PHONE_COUNTRY_CODE", "91")
    plus = text.startswith("+")
    digits = re.sub(r"\D", "", text)
    if text.startswith("00"):
        plus, digits = True, digits[2:]
    if not plus:
        if len(digits) == 11 and digits.startswith("0"):
            digits = cc + digits[1:]
        elif len(digits) == 10:
            digits = cc + digits
        elif not (digits.startswith(cc) and len(digits) == len(cc) + 10):
            return None
    phone = f"+{digits}"
    return phone if E164_REGEX.match(phone) and len(digits) >= 10 else None


def first_phone(raw: object) -> str | None:
    """As `normalize_phone`, for the cell of a list: of `98250 00001 / 98250 00002` the first."""
    whole = normalize_phone(raw)
    if whole is not None:
        return whole
    for part in re.split(r"[,/;&|\n]+|\bor\b|\band\b", str(raw)):
        phone = normalize_phone(part)
        if phone:
            return phone
    beside = cut_private(raw)[1].get("phone")  # "Mob. 98250 00001 (father)"
    return normalize_phone(beside) if beside else None
