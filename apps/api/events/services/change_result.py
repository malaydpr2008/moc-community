"""Spec 063: a site admin puts any result right, also when later matches have begun (ADR 0025).

When the winner changes, the right entry has to stand in the later matches too. If one of them has
begun, only a person knows what really happened: the right side played and only the name was wrong,
or the match has to be played again. Everything is saved in one step, or nothing is.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import (
    BracketTemplate,
    ControlAction,
    EventRegistration,
    Festival,
    Match,
    MatchLineup,
    MatchStep,
    ScheduleBlock,
)
from events.permissions import can_manage_festival
from events.services import match_steps, other_results, push
from events.services.brackets import closed_by_itself, matches_after, needs_winner, nobody_came
from events.services.control import (
    MATCH_FIELDS,
    SIDES,
    Watch,
    _label,
    _payload_with_winner,
    _save,
)
from events.services.control_board import MATCH_RELATED, forget
from events.services.draws import groups_progress, who_goes_on
from events.services.final_score import problem
from events.services.templates import validate_and_normalize_score_payload
from events.services.winners import category_podium_snapshot, save_quick_podium

FINISHED = (Match.Status.COMPLETED, Match.Status.WALKOVER)
BEGUN = (Match.Status.IN_PROGRESS, *FINISHED)
SIDE = {"A": SIDES[0], "B": SIDES[1]}
# What a person says about later matches that have begun.
NAME, AGAIN = "NAME", "AGAIN"
Entry = EventRegistration | None


class ChangeError(Exception):
    def __init__(self, code: str, http_status: int = 409, **more: Any) -> None:
        super().__init__(code)
        self.code, self.http_status, self.more = code, http_status, more


class _OnlyALook(Exception):
    """Takes everything back after a preview."""


def _is_bye(match: Match) -> bool:
    return bool((match.score_payload or {}).get("bye"))


def _names_players(match: Match) -> bool:
    """Its card or its lineup says which players took part. Another side has other players."""
    innings = (match.score_payload or {}).get("innings") or []
    if any(isinstance(i, dict) and any(isinstance(v, list) for v in i.values()) for i in innings):
        return True
    return match.lineups.exists()


def _look(match: Match) -> dict[str, Any]:
    return {
        "id": match.pk,
        "round_label": match.round_label,
        "round_label_hi": match.round_label_hi,
        "side_a": match.side_a_name,
        "side_b": match.side_b_name,
        "status": match.status,
        "winner": match.winner_side,
        "score": str((match.score_payload or {}).get("summary") or ""),
    }


def _token(matches: Iterable[Match]) -> str:
    text = ",".join(f"{m.pk}:{m.version}" for m in sorted(matches, key=lambda m: str(m.pk)))
    return hashlib.sha256(text.encode()).hexdigest()[:32]


class _Change:
    def __init__(self, match: Match, actor: MemberProfile, data: dict[str, Any]) -> None:
        self.actor, self.data, self.at = actor, data, timezone.now()
        self.watch = Watch()
        # One object for each match, so that two steps never overwrite each other.
        rows = (
            Match.objects.select_for_update(of=("self",))
            .filter(category_id=match.category_id)
            .select_related(*MATCH_RELATED)
            .order_by("pk")
        )
        self.all: dict[UUID, Match] = {m.pk: m for m in rows}
        self.match = self.all[match.pk]
        self.seen = _token(self.all.values())
        self.before = {pk: _look(m) for pk, m in self.all.items()}
        self.moved: set[UUID] = set()  # Another side stands there now.
        self.again: set[UUID] = set()  # Its result is gone.
        self.renamed = False

    # ---- The match itself

    def set_result(self) -> tuple[Entry, Entry]:
        """Save the right result. Returns the winner of before and the winner of now."""
        match, module = self.match, self.match.category.module
        winner, typed = str(self.data.get("winner") or ""), self.data.get("score") or None
        words = str(self.data.get("words") or "").strip()[:120]
        if not (match.side_a_registration_id and match.side_b_registration_id):
            raise ChangeError("sides_unknown")
        if not winner and needs_winner(match):
            raise ChangeError("who_goes_on")
        same = winner == match.winner_side and match.is_draw == (not winner)
        if same and not typed:
            raise ChangeError("nothing_new")
        self.watch.add(match, *MATCH_FIELDS)
        old_winner = match.winner_registration
        if typed:
            try:
                score, found, _ = validate_and_normalize_score_payload(
                    template_type=module.template_type,
                    template_config=module.template_config,
                    score_payload={
                        k: v for k, v in typed.items() if k not in ("result_later", "bye", "quick")
                    },
                    side_a_name=match.side_a_name,
                    side_b_name=match.side_b_name,
                    is_knockout=False,
                    status=Match.Status.COMPLETED,
                )
            except ValidationError as exc:
                raise ChangeError(exc.messages[0], 400) from exc
            if code := problem(module.template_type, module.template_config, score, None):
                raise ChangeError(code)
            if found != winner:
                raise ChangeError("score_other_winner")
            match.score_payload, match.status = score, Match.Status.COMPLETED
        else:
            # The old points say that the other side won. The history keeps them.
            name = match.side_a_name if winner == "A" else match.side_b_name
            if nobody_came(match):
                match.status = Match.Status.COMPLETED
            match.score_payload = {}
            match.score_payload = _payload_with_winner(
                match, words or (f"{name} won" if winner else "Draw"), bool(words)
            )
            if not winner:
                match.status = Match.Status.COMPLETED
        match.winner_side, match.is_draw = winner, not winner
        match.winner_registration = getattr(match, SIDE[winner]) if winner else None
        match.ended_at = match.ended_at or self.at
        self.save(match, *MATCH_FIELDS)
        return old_winner, match.winner_registration

    def save(self, match: Match, *fields: str) -> None:
        match._push_quiet = True  # type: ignore[attr-defined]
        match._keeps_points = True  # type: ignore[attr-defined]
        _save(match, fields, self.at)

    # ---- The later matches

    def after(self, match: Match) -> list[Match]:
        return [self.all[m.pk] for m in matches_after(match)]

    def later(self, first: Iterable[Match]) -> list[Match]:
        found: dict[UUID, Match] = {}
        waiting = list(first)
        while waiting:
            match = waiting.pop(0)
            if match.pk not in found:
                found[match.pk] = match
                waiting += self.after(match)
        return list(found.values())

    def places(self, old: Entry, new: Entry) -> list[tuple[Match, str, Entry]]:
        """Which entry belongs into which place of the next round now."""
        match = self.match
        if match.stage == "GROUP":
            draw = match.draw
            if draw is None or draw.kind != BracketTemplate.Kind.GROUPS_KNOCKOUT:
                return []
            progress = groups_progress(draw)
            if not (progress["groups_done"] and progress["knockout_filled"]):
                return []
            return [
                (self.all[m.pk], side, entry)
                for m, a, b in who_goes_on(draw)
                for side, entry in (("A", a), ("B", b))
                if side == "A" or not _is_bye(m)
            ]
        if old == new or match.next_match_slot not in SIDE:
            return []
        loser = match.side_b_registration if match.winner_side == "A" else match.side_a_registration
        return [
            (m, match.next_match_slot, loser if m.stage == "THIRD" else new)
            for m in self.after(match)
        ]

    def put(self, match: Match, side: str, entry: Entry) -> None:
        """Another side stands in this place. A match that was played with the wrong one has no
        result any more, and neither has what came from it."""
        field = SIDE[side]
        if getattr(match, f"{field}_id") == (entry.pk if entry else None):
            return
        self.watch.add(match, *SIDES, *MATCH_FIELDS)
        MatchLineup.objects.filter(match=match, side=side).delete()
        setattr(match, field, entry)
        self.moved.add(match.pk)
        if closed_by_itself(match):
            # It was closed because nobody came to one side. Somebody does now, or it is open again
            # who comes to the other one.
            alone = (
                entry is not None
                and getattr(match, f"{SIDE['B' if side == 'A' else 'A']}_id") is None
            )
            match.winner_registration = entry if alone else None
            match.winner_side = side if alone else ""
            if not alone:
                match.status, match.score_payload = Match.Status.SCHEDULED, {}
                match.ended_at = None
            self.save(match, field, *MATCH_FIELDS)
            for following in self.after(match):
                loser = following.stage == "THIRD"
                self.put(following, match.next_match_slot, None if loser or not alone else entry)
        elif _is_bye(match):
            match.winner_registration = entry
            self.save(match, field, "winner_registration")
            for following in self.after(match):
                self.put(following, match.next_match_slot, entry)
        elif match.status in BEGUN:
            self.again.add(match.pk)
            match.status, match.score_payload = Match.Status.SCHEDULED, {}
            match.winner_side, match.winner_registration, match.is_draw = "", None, False
            match.started_at = match.ended_at = match.aside_at = None
            match.ready_at = match.soon_at = None
            self.save(match, field, *MATCH_FIELDS)
            other_results.settle(match)
            for block in ScheduleBlock.objects.filter(match=match).exclude(
                state=ScheduleBlock.State.QUEUED
            ):
                block.state = ScheduleBlock.State.QUEUED
                block.actual_started_at = block.actual_ended_at = None
                _save(block, ("state", "actual_started_at", "actual_ended_at"), self.at)
            if match.next_match_slot in SIDE:
                for following in self.after(match):
                    self.put(following, match.next_match_slot, None)
        else:
            self.save(match, field)

    def rename(self, swap: dict[UUID, EventRegistration], matches: list[Match]) -> None:
        """Only the names were wrong: the scores stay, and the entries change places."""
        for match in matches:
            fields: list[str] = []
            old_names = match.side_a_name, match.side_b_name
            self.watch.add(match, *SIDES, *MATCH_FIELDS)
            for field in (*SIDES, "winner_registration"):
                entry = swap.get(getattr(match, f"{field}_id"))
                if entry is not None:
                    setattr(match, field, entry)
                    fields.append(field)
                    if field in SIDES:
                        side = "AB"[SIDES.index(field)]
                        MatchLineup.objects.filter(match=match, side=side).delete()
            if not fields:
                continue
            new_names = match.side_a_name, match.side_b_name
            match.score_payload = _in_new_words(match.score_payload, old_names, new_names)
            self.save(match, *fields, "score_payload")
            self.moved.add(match.pk)

    def carry_on(self, old: Entry, new: Entry) -> None:
        places = self.places(old, new)
        wrong = [
            (m, side, entry)
            for m, side, entry in places
            if getattr(m, f"{SIDE[side]}_id") != (entry.pk if entry else None)
        ]
        if not wrong:
            return
        if self.data.get("later") == NAME:
            matches = self.later(m for m, _, _ in wrong)
            if any(m.status in BEGUN and _names_players(m) for m in matches):
                raise ChangeError("card_names_players")
            swap: dict[UUID, EventRegistration] = {}
            for match, side, entry in wrong:
                there = getattr(match, f"{SIDE[side]}_id")
                if there is not None and entry is not None:
                    swap[there] = entry
            self.rename(swap, matches)
            self.posted_names(swap)
            self.renamed = True
            return
        for match, side, entry in wrong:
            self.put(match, side, entry)
        if self.again and self.data.get("later") != AGAIN and self.data.get("save"):
            raise ChangeError("say_what_happened")

    def posted_names(self, swap: dict[UUID, EventRegistration]) -> None:
        """Places that somebody typed for this group."""
        category = self.match.category
        shot = category_podium_snapshot(category)
        rows = [
            {
                **row,
                "registration_id": str(swap[UUID(row["registration_id"])].pk)
                if UUID(row["registration_id"]) in swap
                else row["registration_id"],
            }
            for row in shot["podium_places"]
        ]
        if rows and rows != shot["podium_places"]:
            save_quick_podium(category, rows, publish=shot["winners_published"], actor=self.actor)

    def posted_places(self, old: Entry, new: Entry) -> None:
        """The winners of the group follow the matches. Typed places do not, so they go when a match
        is played again, and change with the names when this match alone was wrong."""
        category = self.match.category
        if self.again:
            if category.winners_published:
                self.watch.add(category, "winners_published")
                category.winners_published = False
                _save(category, ("winners_published",), self.at)
        elif not self.renamed and needs_winner(self.match) and old and new and old != new:
            self.posted_names({old.pk: new, new.pk: old})

    def run(self) -> None:
        old, new = self.set_result()
        self.carry_on(old, new)
        self.posted_places(old, new)

    # ---- What it says about it

    def later_rows(self) -> list[dict[str, Any]]:
        rows = []
        for pk in self.moved:
            before, now = self.before[pk], _look(self.all[pk])
            rows.append({**before, "after": now, "again": pk in self.again})
        order = {pk: (m.round_number, m.bracket_position or 0) for pk, m in self.all.items()}
        return sorted(rows, key=lambda r: order[r["id"]])


def _in_new_words(payload: Any, old: tuple[str, str], new: tuple[str, str]) -> dict[str, Any]:
    """The words of a result name who won."""
    out = dict(payload or {})
    for key in ("summary", "result_text"):
        text = out.get(key)
        if isinstance(text, str):
            for i, name in enumerate(old):
                text = text.replace(name, f"\0{i}\0") if name else text
            for i, name in enumerate(new):
                text = text.replace(f"\0{i}\0", name)
            out[key] = text
    return out


def _may_rename(match: Match, actor: MemberProfile, data: dict[str, Any]) -> bool:
    try:
        with transaction.atomic():
            _Change(match, actor, {**data, "later": NAME, "save": False}).run()
            raise _OnlyALook
    except ChangeError:
        return False
    except _OnlyALook:
        return True


def change(
    festival: Festival, match_id: UUID, actor: MemberProfile, data: dict[str, Any]
) -> dict[str, Any]:
    """`data`: winner, score, words, note, later, seen, id, save. Without `save` nothing is kept.
    Everybody reads the `words` of a result. The `note` says why, and only admins read it."""
    if not can_manage_festival(actor, festival.pk):
        raise ChangeError("forbidden", 403)
    match = Match.objects.filter(pk=match_id, category__module__festival=festival).first()
    if match is None:
        raise ChangeError("not_found", 404)
    answer: dict[str, Any] = {}
    try:
        with transaction.atomic():
            # The same order as every tap of Control: first the event, then its matches.
            Festival.objects.select_for_update(no_key=True).get(pk=festival.pk)
            done = ControlAction.objects.filter(pk=data["id"]).first() if data.get("id") else None
            if done is not None:
                if done.match_id != match.pk or done.made_by_id != actor.pk:
                    raise ChangeError("bad_action", 400)
                return {
                    "saved": True,
                    "seen": "",
                    "asks": False,
                    "may_rename": False,
                    "later": [],
                }
            run = _Change(match, actor, data)
            if run.match.status not in FINISHED or _is_bye(run.match):
                raise ChangeError("not_over")
            if data.get("save") and data.get("seen") != run.seen:
                raise ChangeError("changed_since")
            before = match_steps.look(run.match)
            run.run()
            answer = {
                "saved": bool(data.get("save")),
                "seen": run.seen,
                "asks": bool(run.again),
                "may_rename": False,
                "later": run.later_rows(),
            }
            if not data.get("save"):
                raise _OnlyALook
            _write_down(festival, run, before)
    except _OnlyALook:
        if answer["asks"]:
            answer["may_rename"] = _may_rename(match, actor, data)
        return answer
    forget(festival.pk)
    return answer


def _write_down(festival: Festival, run: _Change, before: dict[str, Any]) -> None:
    match, actor, at = run.match, run.actor, run.at
    note = str(run.data.get("note") or "").strip()[:120]
    other_results.settle(match)
    match_steps.changed(match, actor, before, note, at)
    for pk in run.moved:
        if pk in run.again:
            match_steps.add(run.all[pk], MatchStep.Kind.REOPEN, actor, at, match_steps.AGAIN)
        elif run.data.get("later") == NAME and run.before[pk]["status"] in BEGUN:
            match_steps.add(run.all[pk], MatchStep.Kind.CORRECT, actor, at, match_steps.NAMES)
    action = ControlAction(
        pk=run.data.get("id"),
        festival=festival,
        kind=ControlAction.Kind.CHANGE,
        match=match,
        data={"winner": match.winner_side, "note": note, "later": str(run.data.get("later") or "")},
        changes=run.watch.changes(),
        made_by=actor,
        made_at=at,
    )
    action.label = _label(action)
    action.save(force_insert=True)
    record(
        actor,
        "match.result_changed",
        "match",
        match.pk,
        action.label,
        {
            "winner": [before["winner_side"], match.winner_side],
            "score": [
                str(before["score_payload"].get("summary") or ""),
                str(match.score_payload.get("summary") or ""),
            ],
            "reason": note,
            "names_changed": len(run.moved - run.again),
            "played_again": len(run.again),
        },
    )
    # One alert about the right result, and none for each match that was touched.
    push.notify_match(match.pk, "result", key=f"result:{match.pk}:{action.pk}")
