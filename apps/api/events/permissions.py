"""Scoped RBAC permission helpers driven exclusively by RoleAssignment."""

from __future__ import annotations

from uuid import UUID

from django.db.models import Q

from accounts.models import MemberProfile, RoleAssignment
from accounts.role_time import acting_time
from events.models import ActivityModule, Festival, Match
from events.services.event_days import event_days


def is_global_admin(member: MemberProfile | None) -> bool:
    """Strictly true only for global (unscoped) ADMIN role."""
    if member is None:
        return False
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.ADMIN,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def is_global_admin_or_organizer(member: MemberProfile | None) -> bool:
    if member is None:
        return False
    return RoleAssignment.objects.filter(
        member=member,
        role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def _has_event_role(member: MemberProfile | None, role: str, festival_id: UUID | None) -> bool:
    return (
        member is not None
        and festival_id is not None
        and RoleAssignment.objects.filter(
            member=member, role=role, scope_festival_id=festival_id
        ).exists()
    )


def has_control(member: MemberProfile | None, role: str, festival_id: UUID | None) -> bool:
    """A volunteer's permanent control: for this event, or for every event (spec 055, story 3)."""
    return (
        member is not None
        and festival_id is not None
        and RoleAssignment.objects.filter(member=member, role=role, scope_module_id__isnull=True)
        .filter(Q(scope_festival_id=festival_id) | Q(scope_festival_id__isnull=True))
        .exists()
    )


def can_keep_stage(member: MemberProfile | None, module: ActivityModule) -> bool:
    """The order of the performances, and who is on stage now. Never marks, times or winners."""
    return can_score_module(member, module) or has_control(
        member, RoleAssignment.Role.STAGE, module.festival_id
    )


# ADR 0016: an event admin prepares, then runs the event days, then only corrects.
PREPARE, LIVE, CORRECT = "PREPARE", "LIVE", "CORRECT"


def event_admin_phase(member: MemberProfile | None, festival_id: UUID | None) -> str:
    """What this person may do as an event admin of this event now; empty when they are none."""
    if not _has_event_role(member, RoleAssignment.Role.EVENT_ADMIN, festival_id):
        return ""
    festival = Festival.objects.filter(pk=festival_id).first()
    days = event_days(festival) if festival else None
    now = acting_time()
    if days is None or now >= days.ends_at:
        return ""
    if now < days.live_from:
        return PREPARE
    return LIVE if now < days.live_until else CORRECT


def can_decide_volunteers(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """Approve volunteers and give them tasks: Organizers, and event admins until the last night."""
    return can_manage_festival(member, festival_id) or event_admin_phase(member, festival_id) in (
        PREPARE,
        LIVE,
    )


def can_move_times(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    return can_decide_volunteers(member, festival_id)


def can_run_event(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """Call a player, add a late one: only on the event days."""
    return (
        can_manage_festival(member, festival_id) or event_admin_phase(member, festival_id) == LIVE
    )


def can_manage_festival(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """True for global Admin/Organizer, or Organizer scoped to this festival."""
    if member is None:
        return False
    q = Q(
        member=member,
        role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    )
    if festival_id is not None:
        q |= Q(
            member=member,
            role__in=[RoleAssignment.Role.ADMIN, RoleAssignment.Role.ORGANIZER],
            scope_festival_id=festival_id,
            scope_module_id__isnull=True,
        )
    return RoleAssignment.objects.filter(q).exists()


def can_post_notice(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """Spec 019: Organizers, Admins and the site's Editors post live notices, and since ADR 0016
    the event admins. The same people decide about news."""
    if can_edit_event_info(member, festival_id):
        return True
    return bool(event_admin_phase(member, festival_id))


def posts_news_at_once(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """A trusted journalist: their own news waits for nobody. They decide about no other news."""
    return has_control(member, RoleAssignment.Role.TRUSTED_WRITER, festival_id)


def can_send_news(member: MemberProfile | None, festival_id: UUID) -> bool:
    """Spec 013 story 7: who may send news that then waits for an organizer. An Editor, Scorer or
    Judge of this event, or of one of its games. Being an approved volunteer is not enough."""
    if member is None:
        return False
    if can_post_notice(member, festival_id):
        return True
    if has_control(member, RoleAssignment.Role.JOURNALIST, festival_id) or posts_news_at_once(
        member, festival_id
    ):
        return True
    games = ActivityModule.objects.filter(festival_id=festival_id).values("id")
    return (
        RoleAssignment.objects.filter(
            member=member,
            role__in=[
                RoleAssignment.Role.EDITOR,
                RoleAssignment.Role.SCORER,
                RoleAssignment.Role.JUDGE,
            ],
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=festival_id)
            | Q(scope_module_id__in=games)
        )
        .exists()
    )


def can_edit_event_info(member: MemberProfile | None, festival_id: UUID | None) -> bool:
    """Spec 019: the info desk is kept by the Organizers, Admins and the site's Editors."""
    if member is None:
        return False
    if can_manage_festival(member, festival_id):
        return True
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.EDITOR,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def can_score_module(member: MemberProfile | None, module: ActivityModule) -> bool:
    """Scorers and Organizers, and event admins from the first event day until they are done."""
    return is_scorer(member, module) or event_admin_phase(member, module.festival_id) in (
        LIVE,
        CORRECT,
    )


def can_start_module(member: MemberProfile | None, module: ActivityModule) -> bool:
    """Quick control (spec 046): start, finish and say who won."""
    if can_score_module(member, module):
        return True
    return has_control(member, RoleAssignment.Role.MATCH_STARTER, module.festival_id) or (
        member is not None
        and RoleAssignment.objects.filter(
            member=member, role=RoleAssignment.Role.MATCH_STARTER, scope_module_id=module.id
        ).exists()
    )


def startable_modules(member: MemberProfile | None, festival: Festival) -> set[UUID]:
    """The games this person may start and finish in quick control, with few questions asked."""
    if member is None:
        return set()
    games = set(festival.modules.values_list("id", flat=True))
    if can_manage_festival(member, festival.id) or event_admin_phase(member, festival.id):
        return games
    roles = RoleAssignment.objects.filter(
        member=member, role__in=[RoleAssignment.Role.SCORER, RoleAssignment.Role.MATCH_STARTER]
    ).values_list("scope_festival_id", "scope_module_id")
    mine: set[UUID] = set()
    for event_id, game_id in roles:
        if game_id is not None:
            mine.add(game_id)
        elif event_id in (None, festival.id):
            return games
    return mine & games


def stage_modules(member: MemberProfile | None, festival: Festival) -> set[UUID]:
    """The games with performances, for whoever keeps the stage list."""
    if not has_control(member, RoleAssignment.Role.STAGE, festival.pk):
        return set()
    return set(
        festival.modules.filter(categories__performances__isnull=False).values_list("id", flat=True)
    )


def is_scorer(member: MemberProfile | None, module: ActivityModule) -> bool:
    """True for global Admin/Organizer, festival Organizer/Scorer, or module Scorer. Event admins
    are not: the lists of people and the papers show more than they need."""
    if member is None:
        return False
    if can_manage_festival(member, module.festival_id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role=RoleAssignment.Role.SCORER,
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=module.festival_id, scope_module_id__isnull=True)
            | Q(scope_module_id=module.id)
        )
        .exists()
    )


def can_enter_people(member: MemberProfile | None, module: ActivityModule) -> bool:
    """Spec 021: who may put people into a game's groups (staff paths, ignoring capacity)."""
    if member is None:
        return False
    if is_scorer(member, module):
        return True
    return RoleAssignment.objects.filter(
        member=member,
        role=RoleAssignment.Role.MEMBER_MANAGER,
        scope_festival_id__isnull=True,
        scope_module_id__isnull=True,
    ).exists()


def can_view_festival(member: MemberProfile | None, festival: Festival) -> bool:
    if festival.is_published:
        return True
    if member is None:
        return False
    if can_manage_festival(member, festival.id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role__in=[
                RoleAssignment.Role.SCORER,
                RoleAssignment.Role.JUDGE,
                RoleAssignment.Role.EVENT_ADMIN,
                RoleAssignment.Role.MATCH_STARTER,
                RoleAssignment.Role.MATCH_SCORER,
                RoleAssignment.Role.JOURNALIST,
                RoleAssignment.Role.STAGE,
                RoleAssignment.Role.TRUSTED_WRITER,
                RoleAssignment.Role.TRUSTED_SCORER,
            ],
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=festival.id)
            | Q(scope_module_id__in=festival.modules.values_list("id", flat=True))
        )
        .exists()
    )


def scores_item(member: MemberProfile | None, item_id: UUID | None) -> bool:
    """Spec 055: this match (or race) is the job of this person now."""
    return (
        member is not None
        and item_id is not None
        and RoleAssignment.objects.filter(
            member=member, role=RoleAssignment.Role.MATCH_SCORER, scope_item_id=item_id
        ).exists()
    )


def can_edit_match(member: MemberProfile | None, match: Match) -> bool:
    if member is None:
        return False
    festival = match.category.module.festival
    if festival.is_casual_bucket:
        if match.recorded_by_id == member.id:
            return True
        return is_global_admin_or_organizer(member)
    return can_score_module(member, match.category.module) or scores_item(member, match.pk)


def can_judge_module(member: MemberProfile | None, module: ActivityModule) -> bool:
    """True for global Admin/Organizer, festival Organizer, or scoped JUDGE role."""
    if member is None:
        return False
    if can_manage_festival(member, module.festival_id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role=RoleAssignment.Role.JUDGE,
        )
        .filter(
            Q(scope_festival_id__isnull=True, scope_module_id__isnull=True)
            | Q(scope_festival_id=module.festival_id, scope_module_id__isnull=True)
            | Q(scope_module_id=module.id)
        )
        .exists()
    )


def _has_full_festival_paperwork_access(member: MemberProfile | None, festival_id: UUID) -> bool:
    if member is None:
        return False
    if is_global_admin(member) or can_manage_festival(member, festival_id):
        return True
    return (
        RoleAssignment.objects.filter(
            member=member,
            role__in=[
                RoleAssignment.Role.MEMBER_MANAGER,
                RoleAssignment.Role.SCORER,
                RoleAssignment.Role.JUDGE,
            ],
            scope_module_id__isnull=True,
        )
        .filter(
            Q(role=RoleAssignment.Role.MEMBER_MANAGER, scope_festival_id__isnull=True)
            | Q(
                role__in=[RoleAssignment.Role.SCORER, RoleAssignment.Role.JUDGE],
                scope_festival_id__isnull=True,
            )
            | Q(
                role__in=[RoleAssignment.Role.SCORER, RoleAssignment.Role.JUDGE],
                scope_festival_id=festival_id,
            )
        )
        .exists()
    )


def get_printable_module_ids(member: MemberProfile | None, festival: Festival) -> set[UUID]:
    """Spec 030: return ActivityModule UUIDs this member may print in the festival paperwork pack.

    - Global Site Admin: unrestricted (all modules in the festival).
    - Festival Organizer & global MEMBER_MANAGER: full festival (all modules).
    - Festival-wide or global SCORER / JUDGE: full festival (all modules).
    - Module-scoped SCORER / JUDGE: assigned modules in this festival only.
    - Anonymous / plain member / others: empty set.
    """
    if member is None:
        return set()
    if _has_full_festival_paperwork_access(member, festival.id):
        return set(festival.modules.values_list("id", flat=True))
    assigned_module_ids = set(
        RoleAssignment.objects.filter(
            member=member,
            role__in=[RoleAssignment.Role.SCORER, RoleAssignment.Role.JUDGE],
            scope_module_id__isnull=False,
        ).values_list("scope_module_id", flat=True)
    )
    if not assigned_module_ids:
        return set()
    return set(festival.modules.filter(id__in=assigned_module_ids).values_list("id", flat=True))


def can_print_paperwork_module(member: MemberProfile | None, module: ActivityModule) -> bool:
    """Spec 030: True if member may include this module in a printable paperwork pack."""
    if member is None:
        return False
    if _has_full_festival_paperwork_access(member, module.festival_id):
        return True
    return is_scorer(member, module) or can_judge_module(member, module)
