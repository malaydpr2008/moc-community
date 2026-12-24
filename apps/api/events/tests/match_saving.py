"""Saves a match in the tests the way the pages do: there is one way only (`sync/push`)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any


@dataclass
class Answer:
    status_code: int
    data: dict[str, Any]

    def json(self) -> dict[str, Any]:
        return self.data


def save_match(
    client: Any, match_id: Any, fields: dict[str, Any], seen: dict[str, Any] | None = None
) -> Answer:
    """200 with the match as everybody sees it, or 403 / 400 with the reason in `code`."""
    change = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "Match",
        "entity_id": str(match_id),
        "operation": "UPSERT",
        "base_version": 10_000,
        "payload": fields,
        "field_timestamps": {},
        "seen": seen or {},
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [change]}, format="json")
    assert res.status_code == 200, res.content
    result = res.json()["results"][0]
    if result["status"] == "APPLIED":
        return Answer(200, client.get(f"/api/v1/matches/{match_id}/").json())
    code = result.get("error_code") or result["detail"]
    status = 403 if result["status"] == "REJECTED_FORBIDDEN" else 400
    return Answer(status, {"code": code, "detail": result["detail"]})
