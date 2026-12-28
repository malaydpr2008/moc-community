"""Spec 030: Batched, zero-PII printable paperwork pack service."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from django.db.models import Prefetch

from accounts.models import MemberProfile
from accounts.services.person_numbers import person_number
from events.models import (
    ActivityModule,
    CategoryPodium,
    DirectPodiumHeat,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
    TeamMember,
)
from events.permissions import can_print_paperwork
from events.services.paper_schedule import paper_schedule
from events.services.winners import podiums

VALID_DOC_TYPES = (
    "all",
    "brackets",
    "scorecards",
    "heats",
    "stage_queue",
    "innings",
    "set_points",
    "team_sheets",
    "schedule",
    "winners",
)

PAPERWORK_DOC_TYPE_CHOICES = [
    ("all", "All"),
    ("brackets", "Brackets"),
    ("scorecards", "Scorecards"),
    ("heats", "Mass-Start Heats"),
    ("stage_queue", "Stage list"),
    ("innings", "Innings game sheets"),
    ("set_points", "Point-by-point set sheets"),
    ("team_sheets", "Team sheets"),
    ("schedule", "Day schedule"),
    ("winners", "Winners sheet"),
]

MATCH_TEMPLATE_TYPES = frozenset(
    {
        ActivityModule.TemplateType.SETS_POINTS,
        ActivityModule.TemplateType.WIN_DRAW_LOSS,
        ActivityModule.TemplateType.CRICKET_INNINGS,
        ActivityModule.TemplateType.GENERIC_SCORE,
    }
)

BRACKET_FORMATS = frozenset(
    {
        EventCategory.Format.KNOCKOUT,
        EventCategory.Format.ROUND_ROBIN,
        EventCategory.Format.GROUPS_KNOCKOUT,
    }
)

ACTIVE_REGISTRATION_STATUSES = (
    EventRegistration.Status.REGISTERED,
    EventRegistration.Status.CHECKED_IN,
)


class PaperworkError(Exception):
    """Domain error raised when building a printable paperwork pack."""

    def __init__(self, code: str, detail: str, *, http_status: int = 400) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.http_status = http_status

    def to_payload(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail}


def _team_player(tm: TeamMember, captain_id: Any) -> dict[str, Any]:
    m = tm.member
    return {
        "name": m.full_name if m is not None else tm.guest_name,
        "name_hi": (m.full_name_hi or "") if m is not None else "",
        "village": (m.village_unit or "") if m is not None else "",
        "village_hi": (m.village_unit_hi or "") if m is not None else "",
        "role_label": tm.role_label or "",
        "person_number": person_number(m),
        "is_captain": tm.member_id is not None and tm.member_id == captain_id,
    }


def _reg_identity(reg: EventRegistration | None) -> dict[str, Any]:
    """Extract strictly competition-safe identity fields from an EventRegistration."""
    if reg is None:
        return {
            "display_name": "",
            "display_name_hi": "",
            "village_unit": "",
            "village_unit_hi": "",
            "seed_number": None,
            "team_member_names": [],
        }

    if reg.team is not None:
        members = list(reg.team.members.all())
        team_member_names = [
            (tm.member.full_name if tm.member is not None else tm.guest_name).strip()
            for tm in members
            if (tm.member is not None and tm.member.full_name.strip()) or tm.guest_name.strip()
        ]
        village_unit = ""
        village_unit_hi = ""
        for tm in members:
            if tm.member is not None and (tm.member.village_unit or tm.member.village_unit_hi):
                village_unit = tm.member.village_unit or ""
                village_unit_hi = tm.member.village_unit_hi or ""
                break
        return {
            "display_name": reg.team.name,
            "display_name_hi": reg.team.name_hi or "",
            "village_unit": village_unit,
            "village_unit_hi": village_unit_hi,
            "seed_number": reg.seed_number,
            "team_member_names": team_member_names,
            # Spec 031: the squad for team sheets: names, village and team role only.
            "team_players": [
                _team_player(tm, reg.team.captain_member_id)
                for tm in members
                if (tm.member is not None and tm.member.full_name.strip()) or tm.guest_name.strip()
            ],
        }

    if reg.member is not None:
        return {
            "person_number": person_number(reg.member),
            "display_name": reg.member.full_name,
            "display_name_hi": reg.member.full_name_hi or "",
            "village_unit": reg.member.village_unit or "",
            "village_unit_hi": reg.member.village_unit_hi or "",
            "seed_number": reg.seed_number,
            "team_member_names": [],
        }

    return {
        "display_name": "TBD",
        "display_name_hi": "",
        "village_unit": "",
        "village_unit_hi": "",
        "seed_number": reg.seed_number,
        "team_member_names": [],
    }


def _match_side_fields(
    reg: EventRegistration | None,
    fallback_label: str,
    *,
    is_bye_slot: bool = False,
) -> dict[str, Any]:
    if reg is not None:
        ident = _reg_identity(reg)
        return {
            "name": ident["display_name"],
            "name_hi": ident["display_name_hi"],
            "village": ident["village_unit"],
            "village_hi": ident["village_unit_hi"],
            "seed": ident["seed_number"],
        }
    if is_bye_slot:
        return {
            "name": "BYE",
            "name_hi": "",
            "village": "",
            "village_hi": "",
            "seed": None,
        }
    return {
        "name": fallback_label,
        "name_hi": "",
        "village": "",
        "village_hi": "",
        "seed": None,
    }


def sides_from(matches: Sequence[Match]) -> dict[UUID, dict[str, int]]:
    """For each match of one group, in the order of its numbers: the match that decides who comes to
    side A or B. It is the winner of that match, and for the third place the loser."""
    number = {match.pk: n for n, match in enumerate(matches, start=1)}
    known = {match.pk: match for match in matches}
    third = next((match for match in matches if match.stage == "THIRD"), None)
    found: dict[UUID, dict[str, int]] = {}
    for match in matches:
        later = known.get(match.next_match_id) if match.next_match_id else None
        if later is None or match.next_match_slot not in ("A", "B"):
            continue
        found.setdefault(later.pk, {})[match.next_match_slot] = number[match.pk]
        if third is not None and later.next_match_id is None:
            found.setdefault(third.pk, {})[match.next_match_slot] = number[match.pk]
    return found


def _result(match: Match) -> dict[str, str]:
    """Who won and with which score, for a draw that is printed again during the event."""
    if match.status not in (Match.Status.COMPLETED, Match.Status.WALKOVER):
        return {"winner_side": "", "score": ""}
    score = str((match.score_payload or {}).get("summary") or "").strip()
    return {"winner_side": match.winner_side, "score": score}


def _match_overs(module: ActivityModule, match: Match) -> int | None:
    """Overs per side for an innings game's sheet: the match's reduced overs, else the game's."""
    if module.template_type != ActivityModule.TemplateType.CRICKET_INNINGS:
        return None
    for raw in (
        (match.score_payload or {}).get("reduced_overs"),
        (module.template_config or {}).get("overs_per_side"),
    ):
        try:
            if raw not in (None, "") and int(raw) > 0:
                return int(raw)
        except (TypeError, ValueError):
            continue
    return None


def _category_matches_doc_type(
    module: ActivityModule,
    category: EventCategory,
    doc_type: str,
    *,
    has_matches: bool,
    has_heats: bool,
    has_podium: bool,
    has_performances: bool,
) -> bool:
    if doc_type == "all":
        return True
    if doc_type == "brackets":
        return (
            has_matches
            or category.format in BRACKET_FORMATS
            or (
                module.kind == ActivityModule.Kind.GAME
                and module.template_type in MATCH_TEMPLATE_TYPES
                and category.format != EventCategory.Format.DIRECT_PODIUM
            )
        )
    if doc_type == "scorecards":
        return module.template_type in MATCH_TEMPLATE_TYPES
    if doc_type == "innings":
        # Spec 031: fixtures, team sheets, innings scoresheets and squad forms.
        return module.template_type == ActivityModule.TemplateType.CRICKET_INNINGS
    if doc_type == "set_points":
        return module.template_type == ActivityModule.TemplateType.SETS_POINTS
    if doc_type == "team_sheets":
        # Innings games have their own team sheet with a batting order.
        return (
            category.entry_type == EventCategory.EntryType.TEAM
            and module.template_type != ActivityModule.TemplateType.CRICKET_INNINGS
        )
    if doc_type == "winners":
        return True
    if doc_type == "heats":
        return category.format == EventCategory.Format.DIRECT_PODIUM or has_heats or has_podium
    if doc_type == "stage_queue":
        return category.is_stage or has_performances
    return False


def _winner_rows(
    places: list[dict[str, Any]], regs: list[EventRegistration]
) -> list[dict[str, Any]]:
    """The places for the winners sheet, with the village beside the name."""
    known = {str(r.id): r for r in regs}
    rows = []
    for place in places:
        reg = known.get(place["registration_id"])
        ident = _reg_identity(reg) if reg is not None else {}
        rows.append(
            {
                "rank": place["rank"],
                "registration_id": place["registration_id"],
                "display_name": ident.get("display_name") or place["name"],
                "display_name_hi": ident.get("display_name_hi") or place["name_hi"],
                "village_unit": ident.get("village_unit", ""),
                "village_unit_hi": ident.get("village_unit_hi", ""),
                "result_note": place["result_note"],
            }
        )
    return rows


def build_festival_paperwork_pack(
    festival: Festival,
    actor: MemberProfile | None,
    *,
    doc_type: str = "all",
    module_ids: Sequence[UUID] | None = None,
    category_ids: Sequence[UUID] | None = None,
    blank_count: int = 0,
) -> dict[str, Any]:
    """Build a strictly zero-PII, RBAC-scoped, batched printable paperwork pack."""
    normalized_doc_type = (doc_type or "all").strip().lower()
    if normalized_doc_type not in VALID_DOC_TYPES:
        raise PaperworkError(
            "invalid_doc_type",
            f"doc_type must be one of: {', '.join(VALID_DOC_TYPES)}.",
            http_status=400,
        )
    if not (0 <= blank_count <= 50):
        raise PaperworkError(
            "invalid_blank_count",
            "blank_count must be between 0 and 50.",
            http_status=400,
        )

    if not can_print_paperwork(actor):
        raise PaperworkError(
            "paperwork_forbidden",
            "You do not have permission to print paperwork for this festival.",
            http_status=403,
        )

    all_module_ids = set(festival.modules.values_list("id", flat=True))
    requested_module_ids = set(module_ids or ())
    if requested_module_ids:
        if requested_module_ids - all_module_ids:
            raise PaperworkError(
                "module_not_found",
                "One or more requested activities do not belong to this festival.",
                http_status=404,
            )
        target_module_ids = requested_module_ids
    else:
        target_module_ids = all_module_ids

    requested_category_ids = set(category_ids or ())
    if requested_category_ids:
        category_module_map = dict(
            EventCategory.objects.filter(
                module__festival=festival, id__in=requested_category_ids
            ).values_list("id", "module_id")
        )
        missing_categories = requested_category_ids - set(category_module_map.keys())
        if missing_categories:
            raise PaperworkError(
                "category_not_found",
                "One or more requested categories do not belong to this festival.",
                http_status=404,
            )
        if requested_module_ids:
            category_module_set = set(category_module_map.values())
            target_module_ids = target_module_ids & category_module_set
        else:
            target_module_ids = set(category_module_map.values())

    team_member_prefetch = Prefetch(
        "team__members",
        queryset=TeamMember.objects.select_related("member").order_by("id"),
    )
    registrations_prefetch = Prefetch(
        "registrations",
        queryset=EventRegistration.objects.filter(status__in=ACTIVE_REGISTRATION_STATUSES)
        .select_related("member", "team")
        .prefetch_related(team_member_prefetch)
        .order_by("seed_number", "created_at"),
        to_attr="paperwork_registrations",
    )
    matches_prefetch = Prefetch(
        "matches",
        queryset=Match.objects.select_related(
            "side_a_registration__member",
            "side_a_registration__team",
            "side_b_registration__member",
            "side_b_registration__team",
        )
        .prefetch_related(
            Prefetch(
                "side_a_registration__team__members",
                queryset=TeamMember.objects.select_related("member").order_by("id"),
            ),
            Prefetch(
                "side_b_registration__team__members",
                queryset=TeamMember.objects.select_related("member").order_by("id"),
            ),
        )
        .order_by("round_number", "bracket_position", "created_at"),
        to_attr="paperwork_matches",
    )
    heats_prefetch = Prefetch(
        "podium_heats",
        queryset=DirectPodiumHeat.objects.order_by("round_number", "heat_number", "created_at"),
        to_attr="paperwork_heats",
    )
    podium_prefetch = Prefetch(
        "manual_podium",
        queryset=CategoryPodium.objects.select_related(
            "registration__member",
            "registration__team",
        )
        .prefetch_related(
            Prefetch(
                "registration__team__members",
                queryset=TeamMember.objects.select_related("member").order_by("id"),
            ),
        )
        .order_by("rank", "created_at"),
        to_attr="paperwork_podium",
    )
    performances_prefetch = Prefetch(
        "performances",
        queryset=PerformanceEntry.objects.select_related(
            "registration__member",
            "registration__team",
        )
        .prefetch_related(
            Prefetch(
                "registration__team__members",
                queryset=TeamMember.objects.select_related("member").order_by("id"),
            ),
        )
        .order_by("order_number", "created_at"),
        to_attr="paperwork_performances",
    )

    categories_qs = EventCategory.objects.select_related("draw").order_by("created_at", "name")
    if requested_category_ids:
        categories_qs = categories_qs.filter(id__in=requested_category_ids)
    categories_qs = categories_qs.prefetch_related(
        registrations_prefetch,
        matches_prefetch,
        heats_prefetch,
        podium_prefetch,
        performances_prefetch,
    )

    modules_qs = (
        ActivityModule.objects.filter(festival=festival, id__in=target_module_ids)
        .prefetch_related(Prefetch("categories", queryset=categories_qs, to_attr="paperwork_cats"))
        .order_by("display_order", "name")
    )

    include_matches = normalized_doc_type in (
        "all",
        "brackets",
        "scorecards",
        "innings",
        "set_points",
    )
    include_heats_and_podium = normalized_doc_type in ("all", "heats")
    include_performances = normalized_doc_type in ("all", "stage_queue")

    modules = list(modules_qs)
    # The database is asked for the winners of all groups together: an event has a hundred of them.
    winners: dict[UUID, list[dict[str, Any]]] = {}
    if normalized_doc_type in ("all", "winners"):
        winners = podiums(c for module in modules for c in getattr(module, "paperwork_cats", []))

    modules_payload: list[dict[str, Any]] = []
    for module in modules:
        cats_payload: list[dict[str, Any]] = []
        for cat in getattr(module, "paperwork_cats", []):
            regs = getattr(cat, "paperwork_registrations", [])
            matches = getattr(cat, "paperwork_matches", [])
            heats = getattr(cat, "paperwork_heats", [])
            podium_rows = getattr(cat, "paperwork_podium", [])
            performances = getattr(cat, "paperwork_performances", [])

            if (
                not cat.registration_open
                and cat.id not in requested_category_ids
                and not (regs or matches or heats or podium_rows or performances)
            ):
                continue  # A hidden group nobody joined needs no paper.

            if not _category_matches_doc_type(
                module,
                cat,
                normalized_doc_type,
                has_matches=bool(matches),
                has_heats=bool(heats),
                has_podium=bool(podium_rows),
                has_performances=bool(performances),
            ):
                continue

            try:
                draw_obj: Draw | None = cat.draw
            except Draw.DoesNotExist:
                draw_obj = None
            draw_state = draw_obj.state if draw_obj is not None else ""

            participants_payload = []
            for serial_no, reg in enumerate(regs, start=1):
                ident = _reg_identity(reg)
                participants_payload.append(
                    {
                        "serial_no": serial_no,
                        "registration_id": reg.id,
                        "person_number": ident.get("person_number", ""),
                        "display_name": ident["display_name"],
                        "display_name_hi": ident["display_name_hi"],
                        "village_unit": ident["village_unit"],
                        "village_unit_hi": ident["village_unit_hi"],
                        "seed_number": ident["seed_number"],
                        "team_member_names": ident["team_member_names"],
                        "team_players": ident.get("team_players", []),
                        "performance_title": reg.performance_title or "",
                    }
                )

            matches_payload = []
            if include_matches:
                comes = sides_from(matches)
                for match_number, match in enumerate(matches, start=1):
                    is_bye = bool((match.score_payload or {}).get("bye"))
                    side_a = _match_side_fields(
                        match.side_a_registration,
                        match.side_a_label,
                        is_bye_slot=False,
                    )
                    side_b = _match_side_fields(
                        match.side_b_registration,
                        match.side_b_label,
                        is_bye_slot=is_bye,
                    )
                    matches_payload.append(
                        {
                            "match_number": match_number,
                            "round_number": match.round_number,
                            "round_label": match.round_label or "",
                            "round_label_hi": match.round_label_hi or "",
                            "stage": match.stage or "",
                            "group_label": match.group_label or "",
                            "bracket_position": match.bracket_position,
                            "court_or_table": match.court_or_table or "",
                            "scheduled_at": match.scheduled_at,
                            "side_a_name": side_a["name"],
                            "side_a_name_hi": side_a["name_hi"],
                            "side_a_village": side_a["village"],
                            "side_a_village_hi": side_a["village_hi"],
                            "side_a_seed": side_a["seed"],
                            "side_b_name": side_b["name"],
                            "side_b_name_hi": side_b["name_hi"],
                            "side_b_village": side_b["village"],
                            "side_b_village_hi": side_b["village_hi"],
                            "side_b_seed": side_b["seed"],
                            "side_a_from": comes.get(match.pk, {}).get("A"),
                            "side_b_from": comes.get(match.pk, {}).get("B"),
                            "is_bye": is_bye,
                            "status": match.status,
                            **_result(match),
                            "side_a_registration_id": match.side_a_registration_id,
                            "side_b_registration_id": match.side_b_registration_id,
                            "overs": _match_overs(module, match),
                        }
                    )

            heats_payload = []
            podium_payload = []
            if include_heats_and_podium:
                for heat in heats:
                    heats_payload.append(
                        {
                            "id": heat.id,
                            "round_number": heat.round_number,
                            "heat_number": heat.heat_number,
                            "label": heat.label or "",
                            "is_final": heat.is_final,
                            "status": heat.status,
                            "participant_registration_ids": [
                                str(rid) for rid in (heat.participant_registration_ids or [])
                            ],
                            "qualifier_registration_ids": [
                                str(rid) for rid in (heat.qualifier_registration_ids or [])
                            ],
                        }
                    )
                for row in podium_rows:
                    ident = _reg_identity(row.registration)
                    podium_payload.append(
                        {
                            "rank": row.rank,
                            "registration_id": row.registration_id,
                            "display_name": ident["display_name"],
                            "display_name_hi": ident["display_name_hi"],
                            "village_unit": ident["village_unit"],
                            "village_unit_hi": ident["village_unit_hi"],
                            "result_note": row.result_note or "",
                        }
                    )

            performances_payload = []
            if include_performances:
                for perf in performances:
                    ident = _reg_identity(perf.registration)
                    performances_payload.append(
                        {
                            "id": perf.id,
                            "order_number": perf.order_number,
                            "registration_id": perf.registration_id,
                            "display_name": ident["display_name"],
                            "display_name_hi": ident["display_name_hi"],
                            "village_unit": ident["village_unit"],
                            "village_unit_hi": ident["village_unit_hi"],
                            "title_or_topic": perf.title_or_topic or "",
                            "status": perf.status,
                        }
                    )

            cats_payload.append(
                {
                    "id": cat.id,
                    "name": cat.name or "",
                    "name_hi": cat.name_hi or "",
                    "entry_type": cat.entry_type,
                    "format": cat.format,
                    "draw_state": draw_state,
                    "playing": cat.playing,
                    "squad_max": cat.squad_max,
                    "participants": participants_payload,
                    "matches": matches_payload,
                    "heats": heats_payload,
                    "podium": podium_payload,
                    "performances": performances_payload,
                    "winners": _winner_rows(winners.get(cat.id, []), regs),
                }
            )

        if not cats_payload and normalized_doc_type != "all":
            continue

        modules_payload.append(
            {
                "id": module.id,
                "slug": module.slug,
                "name": module.name or "",
                "name_hi": module.name_hi or "",
                "kind": module.kind,
                "template_type": module.template_type,
                "template_config": module.template_config or {},
                "categories": cats_payload,
            }
        )

    schedule = []
    if normalized_doc_type in ("all", "schedule"):
        schedule = paper_schedule(
            festival,
            module_ids=target_module_ids,
            category_ids=requested_category_ids,
            whole_event=not requested_module_ids and not requested_category_ids,
        )

    return {
        "festival": {
            "id": festival.id,
            "slug": festival.slug,
            "title": festival.title or "",
            "title_hi": festival.title_hi or "",
            "start_date": festival.start_date,
            "end_date": festival.end_date,
            "venue": festival.venue or "",
            "venue_hi": festival.venue_hi or "",
        },
        "generated_at": datetime.now(UTC),
        "doc_type": normalized_doc_type,
        "blank_count": blank_count,
        "modules": modules_payload,
        "schedule": schedule,
    }
