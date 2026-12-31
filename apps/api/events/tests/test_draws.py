"""Spec 012 Part A: bracket templates, the draw, lock / unlock, swaps, 3rd place."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    BracketTemplate,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services import draws as svc
from events.services.brackets import advance_knockout_winner
from events.services.winners import category_podium

BYE = svc.BYE


def _group(n: int, template_type: str = "SETS_POINTS"):  # noqa: ANN202
    fest = Festival.objects.create(title="Meet", is_published=True)
    game = ActivityModule.objects.create(festival=fest, name="Carrom", template_type=template_type)
    group = EventCategory.objects.create(module=game, name="Open", format="KNOCKOUT")
    regs = [
        EventRegistration.objects.create(
            category=group,
            member=MemberProfile.objects.create(full_name=f"P{i:02d}", is_guest_profile=True),
            seed_number=i + 1 if i < 4 else None,
        )
        for i in range(n)
    ]
    return fest, group, regs


def _starter(name: str) -> BracketTemplate:
    return BracketTemplate.objects.get(is_starter=True, name=name)


KNOCKOUT = "Knockout"
THIRD = "Knockout with 3rd place match"
LEAGUE = "League (everyone plays everyone)"


def _win(match: Match, side: str = "A") -> None:
    match.refresh_from_db()
    match.status = Match.Status.COMPLETED
    match.winner_side = side
    match.winner_registration = (
        match.side_a_registration if side == "A" else match.side_b_registration
    )
    match.save()
    advance_knockout_winner(match)


@pytest.mark.django_db
def test_every_starter_knockout_makes_a_correct_bracket_for_2_to_64_entries():
    """SC-002."""
    _, group, regs = _group(64)
    actor = MemberProfile.objects.create(full_name="Org")
    for name in (KNOCKOUT, THIRD):
        template = _starter(name)
        low = template.structure["min_entries"]
        for n in range(2, 65):
            EventRegistration.objects.filter(category=group).update(status="WITHDRAWN")
            EventRegistration.objects.filter(pk__in=[r.pk for r in regs[:n]]).update(
                status="REGISTERED"
            )
            draw = Draw.objects.filter(category=group).first()
            if draw and draw.state == Draw.State.LOCKED:
                svc.unlock_draw(draw, actor)
            if n < low:
                with pytest.raises(svc.DrawError):
                    svc.start_draw(group, template, actor)
                continue
            draw = svc.fill_draw(svc.start_draw(group, template, actor), "seeding", actor)
            svc.lock_draw(draw, actor)
            places = 2 ** (n - 1).bit_length() if n > 1 else 2
            assert draw.places == places, (name, n)
            matches = list(Match.objects.filter(category=group))
            third = [m for m in matches if m.stage == "THIRD"]
            assert len(third) == (1 if name == THIRD else 0), (name, n)
            assert len(matches) == places - 1 + len(third), (name, n)
            first = [m for m in matches if m.round_number == 1 and m.stage == "KNOCKOUT"]
            seen = [r for m in first for r in (m.side_a_registration_id, m.side_b_registration_id)]
            assert sorted(str(r) for r in seen if r) == sorted(str(r.pk) for r in regs[:n])
            assert all(m.side_a_registration_id for m in first), "two BYEs met"
            byes = [m for m in first if (m.score_payload or {}).get("bye")]
            assert len(byes) == places - n
            for bye in byes:  # BYE winners are already in round 2
                nxt = Match.objects.get(pk=bye.next_match_id)
                slot = (
                    nxt.side_a_registration_id
                    if bye.next_match_slot == "A"
                    else nxt.side_b_registration_id
                )
                assert slot == bye.side_a_registration_id
            final = next(m for m in matches if m.next_match_id is None and m.stage == "KNOCKOUT")
            assert (final.round_label, final.round_label_hi) == ("Final", "फ़ाइनल")
            if n >= 4:  # top two seeds can only meet in the final
                assert (
                    draw.slots.index(str(regs[0].pk))
                    < places // 2
                    <= draw.slots.index(str(regs[1].pk))
                )


@pytest.mark.django_db
def test_league_template_makes_everyone_play_everyone():
    _, group, regs = _group(7)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.fill_draw(svc.start_draw(group, _starter(LEAGUE), actor), "lots", actor)
    svc.lock_draw(draw, actor)
    matches = Match.objects.filter(category=group)
    assert matches.count() == 21
    pairs = {frozenset((m.side_a_registration_id, m.side_b_registration_id)) for m in matches}
    assert len(pairs) == 21
    group.refresh_from_db()
    assert group.format == "ROUND_ROBIN"


@pytest.mark.django_db
def test_hand_placements_stay_when_lots_fill_the_rest_and_the_order_is_saved():
    _, group, regs = _group(13)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.start_draw(group, _starter(KNOCKOUT), actor)
    fit = svc.template_fit(_starter(KNOCKOUT), 13)
    assert (fit["places"], fit["byes"], fit["matches"]) == (16, 3, 15)
    slots = [None] * 16
    slots[0], slots[5], slots[10], slots[15] = (str(r.pk) for r in regs[9:13])
    svc.save_slots(draw, slots, draw.version)
    draw = svc.fill_draw(draw, "lots", actor)
    assert [draw.slots[i] for i in (0, 5, 10, 15)] == [str(r.pk) for r in regs[9:13]]
    assert draw.slots.count(BYE) == 3 and None not in draw.slots
    assert draw.fills[-1]["how"] == "lots" and draw.fills[-1]["by"] == "Org"
    assert len(draw.fills[-1]["order"]) == 9
    svc.lock_draw(draw, actor)
    first = Match.objects.get(category=group, round_number=1, bracket_position=1)
    assert first.side_a_registration_id == regs[9].pk


def _lock_by_hand(group, template, slots, actor):  # noqa: ANN001, ANN202
    draw = svc.start_draw(group, template, actor)
    draw.places, draw.slots = len(slots), [None] * len(slots)
    draw.save()
    return svc.lock_draw(svc.save_slots(draw, slots, draw.version), actor)


@pytest.mark.django_db
def test_two_byes_may_meet_and_the_next_side_goes_on():
    _, group, regs = _group(5)
    actor = MemberProfile.objects.create(full_name="Org")
    a, b, c, d, e = (str(r.pk) for r in regs)
    # a-b meet an empty match, e meets one with a BYE behind them; c-d play each other.
    slots = [a, b, BYE, BYE, BYE, BYE, e, BYE, c, d, BYE, BYE, BYE, BYE, BYE, BYE]
    draw = _lock_by_hand(group, _starter(KNOCKOUT), slots, actor)

    def at(round_number: int, position: int) -> Match:
        return Match.objects.get(
            category=group, round_number=round_number, bracket_position=position
        )

    empty = at(1, 2)
    assert (empty.side_a_name, empty.side_b_name, empty.winner_side) == ("BYE", "BYE", "")
    assert at(2, 2).winner_registration_id == regs[4].pk
    real = Match.objects.filter(category=group).exclude(score_payload__has_key="bye")
    assert {(m.round_number, m.bracket_position) for m in real} == {(1, 1), (1, 5), (3, 1), (4, 1)}
    assert not svc.begun(Match.objects.filter(category=group)).exists()

    _win(at(1, 1), "B")
    semi = at(3, 1)
    assert (semi.side_a_registration_id, semi.side_b_registration_id) == (regs[1].pk, regs[4].pk)
    _win(at(1, 5))  # Two rounds with nobody: straight to the final.
    _win(semi)
    final = at(4, 1)
    assert (final.side_a_registration_id, final.side_b_registration_id) == (regs[1].pk, regs[2].pk)
    _win(final)
    assert [p["rank"] for p in category_podium(group)][:2] == [1, 2]
    assert draw.state == Draw.State.LOCKED


@pytest.mark.django_db
def test_sixteen_teams_on_32_places_with_one_empty_match():
    """As it was reported: one full match, one of two BYEs, the others with one BYE."""
    _, group, regs = _group(16)
    actor = MemberProfile.objects.create(full_name="Org")
    ids = [str(r.pk) for r in regs]
    pairs = [[ids[0], ids[1]], *([x, BYE] for x in ids[2:])]
    pairs.insert(10, [BYE, BYE])
    _lock_by_hand(group, _starter(THIRD), [s for pair in pairs for s in pair], actor)
    matches = Match.objects.filter(category=group)
    while True:
        todo = (
            matches.filter(status="SCHEDULED")
            .exclude(side_a_registration=None)
            .exclude(side_b_registration=None)
            .first()
        )
        if todo is None:
            break
        _win(todo)
    assert not matches.filter(status="SCHEDULED").exists()
    # 15 to find the winner among 16, and the one for 3rd place.
    assert matches.exclude(score_payload__has_key="bye").count() == 16
    assert [p["rank"] for p in category_podium(group)] == [1, 2, 3]


@pytest.mark.django_db
def test_no_third_place_match_when_somebody_is_in_the_final_without_a_match():
    _, group, regs = _group(4)
    actor = MemberProfile.objects.create(full_name="Org")
    a, b, c, d = (str(r.pk) for r in regs)
    _lock_by_hand(group, _starter(THIRD), [a, b, c, BYE, d, BYE, BYE, BYE], actor)
    assert not Match.objects.filter(category=group, stage="THIRD").exists()


@pytest.mark.django_db
def test_lock_checks_and_unlock_only_before_play():
    _, group, regs = _group(4)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.start_draw(group, _starter(KNOCKOUT), actor)
    with pytest.raises(svc.DrawError) as err:
        svc.lock_draw(draw, actor)
    assert err.value.code == "empty_slots"
    with pytest.raises(svc.DrawError) as err:
        svc.save_slots(draw, [str(regs[0].pk), str(regs[0].pk), None, None], draw.version)
    assert err.value.code == "placed_twice"
    svc.save_slots(draw, [BYE, BYE, str(regs[0].pk), str(regs[1].pk)], draw.version)
    with pytest.raises(svc.DrawError) as err:
        svc.lock_draw(draw, actor)
    assert err.value.code == "empty_half"
    assert not Match.objects.filter(category=group).exists()
    with pytest.raises(svc.DrawError) as err:
        svc.save_slots(draw, [None] * 4, 1)
    assert err.value.code == "stale"

    svc.save_slots(draw, [None] * 4, draw.version)
    svc.lock_draw(svc.fill_draw(draw, "seeding", actor), actor)
    assert HistoryEntry.objects.filter(action="draw.lock").count() == 1
    svc.unlock_draw(draw, actor)
    assert not Match.objects.filter(category=group).exists()
    svc.lock_draw(draw, actor)
    _win(Match.objects.filter(category=group, round_number=1).first())
    with pytest.raises(svc.DrawError) as err:
        svc.unlock_draw(draw, actor)
    assert err.value.code == "started"


@pytest.mark.django_db
def test_swap_after_lock_only_between_unplayed_matches_and_recorded():
    _, group, regs = _group(8)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.fill_draw(svc.start_draw(group, _starter(KNOCKOUT), actor), "seeding", actor)
    svc.lock_draw(draw, actor)
    before = list(draw.slots)
    svc.swap_locked(draw, 0, 7, actor)
    assert draw.slots[0] == before[7] and draw.slots[7] == before[0]
    m1 = Match.objects.get(category=group, round_number=1, bracket_position=1)
    m4 = Match.objects.get(category=group, round_number=1, bracket_position=4)
    assert str(m1.side_a_registration_id) == before[7]
    assert str(m4.side_b_registration_id) == before[0]
    assert HistoryEntry.objects.filter(action="draw.swap").exists()
    _win(m1)
    with pytest.raises(svc.DrawError) as err:
        svc.swap_locked(draw, 0, 2, actor)
    assert err.value.code == "swap_started"
    svc.swap_locked(draw, 2, 4, actor)  # two other unplayed matches still swap


@pytest.mark.django_db
def test_third_place_match_gets_semi_losers_and_gives_third_place():
    _, group, regs = _group(4)
    actor = MemberProfile.objects.create(full_name="Org")
    draw = svc.fill_draw(svc.start_draw(group, _starter(THIRD), actor), "seeding", actor)
    svc.lock_draw(draw, actor)
    semis = list(Match.objects.filter(category=group, round_number=1).order_by("bracket_position"))
    third = Match.objects.get(category=group, stage="THIRD")
    assert (third.round_label, third.round_label_hi) == ("3rd place match", "तीसरे स्थान का मुकाबला")
    _win(semis[0], "A")
    _win(semis[1], "B")
    third.refresh_from_db()
    assert third.side_a_registration_id == semis[0].side_b_registration_id
    assert third.side_b_registration_id == semis[1].side_a_registration_id
    final = Match.objects.get(category=group, round_number=2, stage="KNOCKOUT")
    _win(final, "A")
    _win(third, "B")
    places = category_podium(group)
    assert [p["rank"] for p in places] == [1, 2, 3]
    third.refresh_from_db()
    assert places[2]["registration_id"] == str(third.side_b_registration_id)


@pytest.mark.django_db
def test_api_rights_draft_is_private_quick_and_judged_activities():
    fest, group, regs = _group(6)
    org, org_profile = _person("org@samaj.test", "Org")
    assign_role(org_profile, RoleAssignment.Role.ADMIN)
    base = f"/api/v1/categories/{group.id}/draw/"

    assert APIClient().get(base).status_code == 403
    writer, _ = _person("ed@samaj.test", "Writer", RoleAssignment.Role.JOURNALIST)
    assert writer.get(base).status_code == 403

    listing = org.get(base + "templates/").json()
    assert listing["entries"] == 6 and listing["bracket"] is True
    by_name = {t["name"]: t for t in listing["templates"]}
    assert by_name[KNOCKOUT]["fits"] and by_name[KNOCKOUT]["byes"] == 2
    assert by_name["4 groups, then quarter-finals"]["reason"] == "too_few"

    state = org.post(base, {"template_id": str(_starter(KNOCKOUT).id)}, format="json").json()
    assert state["draw"]["state"] == "DRAFT" and len(state["draw"]["slots"]) == 8
    assert len(state["entries"]) == 6
    # The draft is not public: no matches exist yet.
    assert not Match.objects.filter(category=group).exists()
    slots = [str(regs[0].pk)] + [None] * 7
    saved = org.patch(base, {"slots": slots, "version": state["draw"]["version"]}, format="json")
    assert saved.json()["draw"]["slots"][0] == str(regs[0].pk)
    stale = org.patch(base, {"slots": slots, "version": 1}, format="json")
    assert stale.status_code == 409 and stale.json()["code"] == "stale"
    assert org.post(base + "fill/", {"how": "lots"}, format="json").status_code == 200
    locked = org.post(base + "lock/").json()
    assert locked["draw"]["state"] == "LOCKED" and locked["has_matches"]
    assert locked["draw"]["locked_by_name"] == "Org"
    assert (
        org.post(base, {"template_id": str(_starter(LEAGUE).id)}, format="json").status_code == 409
    )

    quick = org.post(base + "quick/").json()  # unlocks (nothing started), refills, locks
    assert quick["draw"]["state"] == "LOCKED" and quick["draw"]["template_name"] == KNOCKOUT
    assert Match.objects.filter(category=group).count() == 7

    _, judged, _ = _group(5, template_type="JUDGE_RUBRIC")
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    url = f"/api/v1/categories/{judged.id}/draw/"
    assert admin.get(url + "templates/").json()["bracket"] is False
    res = admin.post(url, {"template_id": str(_starter(KNOCKOUT).id)}, format="json")
    assert res.json()["code"] == "no_bracket"
