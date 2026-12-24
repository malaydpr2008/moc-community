"""Did somebody change the same thing while this person was typing? (ADR 0022)

A save says which values the person saw (`seen`). The server compares these with what it has now. It
never looks at the clock of the phone, and a change to something else does not count.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.db import models

from sync_engine.handlers import InvalidSyncPayloadError

CHANGED_MEANWHILE = "changed_meanwhile"


@dataclass
class Comparison:
    """`fields` may be saved. With `refused` nothing is saved, and `current` is what counts now."""

    fields: dict[str, Any]
    refused: bool = False
    current: dict[str, Any] = field(default_factory=dict)


def lock_row(instance: models.Model) -> None:
    """Two saves of one row go one after the other, so that the second sees the first."""
    rows = type(instance)._base_manager.select_for_update(no_key=True)
    list(rows.filter(pk=instance.pk).values_list("pk"))


def _blank(value: Any) -> bool:
    return value is None or value is False or value in ("", [], {})


def _same(one: Any, other: Any) -> bool:
    return one == other or (_blank(one) and _blank(other))


def _clean(handler: Any, values: dict[str, Any]) -> dict[str, Any]:
    """Written the way the server writes them. A value that is not valid is compared as it is."""
    out: dict[str, Any] = {}
    for name, value in values.items():
        try:
            out.update(handler.validate_fields({name: value}))
        except (InvalidSyncPayloadError, TypeError, ValueError):
            out[name] = value
    return out


def _groups(handler: Any, names: Iterable[str]) -> list[list[str]]:
    """Fields that only make sense together, like a score and its winner, are judged together."""
    left = list(names)
    groups = []
    for together in getattr(handler, "together", ()):
        if found := [n for n in left if n in together]:
            groups.append(found)
            left = [n for n in left if n not in together]
    return groups + [[n] for n in left]


def compare(
    handler: Any, instance: models.Model, incoming: dict[str, Any], seen: dict[str, Any]
) -> Comparison:
    """What of `incoming` may be saved, if the person saw `seen`.

    A value the person did not touch is left out when the server has a newer one. If they changed
    the same thing as somebody else, the whole save is refused.
    """
    snapshot = handler.snapshot(instance)
    names = list(incoming)
    raw = {n: snapshot[n] if n in snapshot else getattr(instance, n, None) for n in names}
    now = _clean(handler, raw)
    sent = dict(incoming)
    saw = _clean(handler, {n: seen[n] for n in names if n in seen})
    if hasattr(handler, "as_kept") and any(not _same(now[n], v) for n, v in saw.items()):
        now, sent, saw = (handler.as_kept(instance, values) for values in (now, sent, saw))
    builds_on = getattr(handler, "builds_on", lambda name, old, new: False)

    fields = dict(incoming)
    refused = touched = stale = False
    for group in _groups(handler, names):
        known = [n for n in group if n in saw]
        changed = any(not _same(sent[n], saw[n]) for n in known)
        newer = any(
            not _same(now[n], saw[n])
            and not _same(now[n], sent[n])
            and not builds_on(n, now[n], sent[n])
            for n in known
        )
        touched = touched or changed or len(known) < len(group)
        if not newer:
            continue
        stale = True
        refused = refused or changed
        for n in group:
            fields.pop(n)
    if refused or (stale and not touched):
        shown = {n for n in names} | {
            n for g in getattr(handler, "together", ()) if g & set(names) for n in g
        }
        current = {n: snapshot[n] if n in snapshot else getattr(instance, n) for n in shown}
        return Comparison({}, refused=True, current=current)
    return Comparison(fields)
