"""Spec 026: Member feedback notes, organizer replies, and moderation service."""

from __future__ import annotations

import uuid
from typing import Any

from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import ActivityModule, EventFeedbackNote, Festival
from events.permissions import can_manage_festival


class FeedbackError(Exception):
    """Domain error carrying a machine code, HTTP status, and safe extra details."""

    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params


def _try_parse_uuid(raw: Any) -> uuid.UUID | None:
    if raw is None:
        return None
    if isinstance(raw, uuid.UUID):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


def _validate_body(raw_body: Any) -> str:
    text = str(raw_body or "").strip()
    if len(text) < 5:
        raise FeedbackError("body_too_short", http_status=400, min_length=5)
    if len(text) > 1000:
        raise FeedbackError("body_too_long", http_status=400, max_length=1000)
    return text


def _validate_topic(raw_topic: Any) -> str:
    value = str(raw_topic or "").strip().upper()
    if value not in EventFeedbackNote.Topic.values:
        raise FeedbackError("invalid_topic", http_status=400)
    return value


def serialize_feedback_note(
    note: EventFeedbackNote,
    *,
    actor: MemberProfile | None,
    can_moderate: bool,
) -> dict[str, Any]:
    """Serialize one feedback note with strictly zero PII (author name + village_unit only)."""
    mod = note.module
    payload: dict[str, Any] = {
        "id": str(note.id),
        "module_id": str(mod.id) if mod is not None else None,
        "module_name": mod.display_name if mod is not None else "",
        "module_name_hi": mod.name_hi if mod is not None else "",
        "topic": note.topic,
        "body": note.body,
        "author_name": note.author.full_name,
        "author_village_unit": note.author.village_unit,
        "is_mine": bool(actor is not None and note.author_id == actor.id),
        "status": note.status,
        "organizer_reply": note.organizer_reply,
        "replied_by_name": note.replied_by.full_name if note.replied_by is not None else "",
        "replied_at": note.replied_at,
        "edited_at": note.edited_at,
        "created_at": note.created_at,
    }
    if can_moderate:
        payload["moderation_reason"] = note.moderation_reason
    return payload


def list_festival_feedback(
    festival: Festival,
    actor: MemberProfile | None,
    *,
    module_filter: str | None = None,
    topic: str | None = None,
    include_hidden: bool = False,
) -> dict[str, Any]:
    """List feedback notes for a festival (optionally filtered by activity module & topic)."""
    can_moderate = can_manage_festival(actor, festival.id)
    can_post = bool(actor is not None and actor.user_id is not None)

    qs = (
        EventFeedbackNote.objects.filter(festival=festival)
        .select_related("module", "author", "replied_by")
        .order_by("-created_at")
    )
    if not (include_hidden and can_moderate):
        qs = qs.filter(status=EventFeedbackNote.Status.VISIBLE)

    if module_filter and str(module_filter).strip():
        raw_mod = str(module_filter).strip()
        parsed_mod_id = _try_parse_uuid(raw_mod)
        if parsed_mod_id is not None:
            qs = qs.filter(module_id=parsed_mod_id)
        else:
            qs = qs.filter(module__slug=raw_mod)

    scoped_notes = list(qs)
    counts = {
        "total": len(scoped_notes),
        "improvement": sum(
            1 for n in scoped_notes if n.topic == EventFeedbackNote.Topic.IMPROVEMENT
        ),
        "question": sum(1 for n in scoped_notes if n.topic == EventFeedbackNote.Topic.QUESTION),
        "critique": sum(1 for n in scoped_notes if n.topic == EventFeedbackNote.Topic.CRITIQUE),
        "appreciation": sum(
            1 for n in scoped_notes if n.topic == EventFeedbackNote.Topic.APPRECIATION
        ),
    }

    if topic and str(topic).strip():
        topic_val = _validate_topic(topic)
        visible_notes = [n for n in scoped_notes if n.topic == topic_val]
    else:
        visible_notes = scoped_notes

    return {
        "counts": counts,
        "can_post": can_post,
        "can_moderate": can_moderate,
        "results": [
            serialize_feedback_note(n, actor=actor, can_moderate=can_moderate)
            for n in visible_notes
        ],
    }


def create_feedback_note(
    festival: Festival,
    actor: MemberProfile | None,
    *,
    module_id: Any = None,
    topic: str = EventFeedbackNote.Topic.IMPROVEMENT,
    body: str = "",
) -> dict[str, Any]:
    """Create a member-authored feedback note (requires authenticated member profile)."""
    if actor is None or actor.user_id is None:
        raise FeedbackError("member_required", http_status=403)
    topic_val = _validate_topic(topic)
    body_val = _validate_body(body)

    module_obj: ActivityModule | None = None
    if module_id not in (None, ""):
        parsed_mod_id = _try_parse_uuid(module_id)
        if parsed_mod_id is None:
            raise FeedbackError("module_not_found", http_status=400)
        module_obj = ActivityModule.objects.filter(pk=parsed_mod_id, festival=festival).first()
        if module_obj is None:
            raise FeedbackError("module_not_found", http_status=400)

    note = EventFeedbackNote.objects.create(
        festival=festival,
        module=module_obj,
        author=actor,
        topic=topic_val,
        body=body_val,
        status=EventFeedbackNote.Status.VISIBLE,
    )
    can_moderate = can_manage_festival(actor, festival.id)
    return serialize_feedback_note(note, actor=actor, can_moderate=can_moderate)


def update_feedback_note(
    note: EventFeedbackNote,
    actor: MemberProfile | None,
    *,
    body: Any = None,
    topic: Any = None,
) -> dict[str, Any]:
    """Update a feedback note strictly by its original author."""
    if actor is None or note.author_id != actor.id:
        raise FeedbackError("forbidden", http_status=403)
    update_fields: list[str] = []
    if body is not None:
        new_body = _validate_body(body)
        if new_body != note.body:
            note.body = new_body
            update_fields.append("body")
    if topic is not None:
        new_topic = _validate_topic(topic)
        if new_topic != note.topic:
            note.topic = new_topic
            update_fields.append("topic")
    if update_fields:
        note.edited_at = timezone.now()
        update_fields.extend(["edited_at", "updated_at"])
        note.save(update_fields=update_fields)
    can_moderate = can_manage_festival(actor, note.festival_id)
    return serialize_feedback_note(note, actor=actor, can_moderate=can_moderate)


def delete_feedback_note(note: EventFeedbackNote, actor: MemberProfile | None) -> None:
    """Delete a feedback note strictly by its original author."""
    if actor is None or note.author_id != actor.id:
        raise FeedbackError("forbidden", http_status=403)
    note.delete()


def reply_feedback_note(
    note: EventFeedbackNote,
    actor: MemberProfile | None,
    *,
    organizer_reply: str = "",
) -> dict[str, Any]:
    """Post or clear an official Organizer reply (requires can_manage_festival)."""
    if actor is None or not can_manage_festival(actor, note.festival_id):
        raise FeedbackError("forbidden", http_status=403)
    reply_text = str(organizer_reply or "").strip()
    if len(reply_text) > 1000:
        raise FeedbackError("reply_too_long", http_status=400, max_length=1000)

    if reply_text:
        note.organizer_reply = reply_text
        note.replied_by = actor
        note.replied_at = timezone.now()
    else:
        note.organizer_reply = ""
        note.replied_by = None
        note.replied_at = None

    note.save(update_fields=["organizer_reply", "replied_by", "replied_at", "updated_at"])
    record(
        actor,
        "event.feedback.replied",
        "feedback_note",
        note.pk,
        note.author.full_name,
        {"festival_id": str(note.festival_id), "cleared": not bool(reply_text)},
    )
    return serialize_feedback_note(note, actor=actor, can_moderate=True)


def moderate_feedback_note(
    note: EventFeedbackNote,
    actor: MemberProfile | None,
    *,
    new_status: str,
    reason: str = "",
) -> dict[str, Any]:
    """Hide or restore a feedback note (requires can_manage_festival) with audit log."""
    if actor is None or not can_manage_festival(actor, note.festival_id):
        raise FeedbackError("forbidden", http_status=403)
    status_val = str(new_status or "").strip().upper()
    if status_val not in EventFeedbackNote.Status.values:
        raise FeedbackError("invalid_status", http_status=400)
    reason_text = str(reason or "").strip()
    if len(reason_text) > 300:
        raise FeedbackError("reason_too_long", http_status=400, max_length=300)

    before_status = note.status
    note.status = status_val
    note.moderated_by = actor
    note.moderated_at = timezone.now()
    note.moderation_reason = reason_text
    note.save(
        update_fields=[
            "status",
            "moderated_by",
            "moderated_at",
            "moderation_reason",
            "updated_at",
        ]
    )
    record(
        actor,
        "event.feedback.moderated",
        "feedback_note",
        note.pk,
        note.author.full_name,
        {
            "festival_id": str(note.festival_id),
            "status": [before_status, status_val],
            "reason": reason_text,
        },
    )
    return serialize_feedback_note(note, actor=actor, can_moderate=True)
