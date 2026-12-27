"""Spec 053: links into WhatsApp. The channel and the group for everybody are public (ADR 0030).
A group of volunteers is private (ADR 0015), unless it is the same one (ADR 0031)."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

CHANNEL_HOSTS = {"whatsapp.com", "www.whatsapp.com"}
GROUP_HOST = "chat.whatsapp.com"
CODE = re.compile(r"^[A-Za-z0-9_-]{10,60}$")


class LinkError(ValueError):
    """`code`: channel_is_group, group_is_channel, bad_channel or bad_group."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _read(raw: str) -> tuple[str, str]:
    """("channel" | "group" | "", the clean link). Whatever follows `?` or `#` is dropped."""
    text = raw.strip()
    if "://" not in text:
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return "", ""
    if parts.scheme.lower() != "https" or port or parts.username is not None:
        return "", ""
    path = parts.path.strip("/").split("/")
    if host in CHANNEL_HOSTS and len(path) == 2 and path[0] == "channel" and CODE.match(path[1]):
        return "channel", f"https://whatsapp.com/channel/{path[1]}"
    if host == GROUP_HOST:
        if len(path) == 2 and path[0] == "invite":
            path = path[1:]
        if len(path) == 1 and CODE.match(path[0]):
            return "group", f"https://{GROUP_HOST}/{path[0]}"
    return "", ""


def channel_link(raw: str) -> str:
    if not raw.strip():
        return ""
    kind, link = _read(raw)
    if kind != "channel":
        raise LinkError("channel_is_group" if kind == "group" else "bad_channel")
    return link


def group_link(raw: str) -> str:
    if not raw.strip():
        return ""
    kind, link = _read(raw)
    if kind != "group":
        raise LinkError("group_is_channel" if kind == "channel" else "bad_group")
    return link
