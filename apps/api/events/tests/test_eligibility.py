"""Spec 011 Part B: who can join a group (T007-T010)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from events.models import (
    ActivityModule,
    CategoryModule,
    Division,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
)
from events.services.category_modules import combine_categories
from events.services.eligibility import (
    check_mixed_doubles_warning,
    fits,
    is_coed_doubles_category,
)
from events.tests.test_templates_and_fixtures import _make_member

DAY = date(2027, 1, 2)


def _client(user) -> APIClient:  # noqa: ANN001
    c = APIClient()
    c.force_authenticate(user=user)
    return c


def _group(division: Division | None = None, **kw) -> EventCategory:  # noqa: ANN003
    fest = Festival.objects.create(
        title="Meet",
        is_published=True,
        start_date=DAY,
        who_can_join=Festival.WhoCanJoin.MEMBERS,
    )
    mod = ActivityModule.objects.create(festival=fest, name="Race")
    return EventCategory.objects.create(module=mod, name="G", division=division, **kw)


def _member(email: str, dob: date | None = None, gender: str = "") -> tuple:
    user, profile = _make_member(email, email.split("@")[0])
    profile.date_of_birth = dob
    profile.gender = gender
    profile.save()
    return user, profile


@pytest.mark.django_db
def test_ladies_35_plus_counts_age_on_the_event_day():
    """US2 independent test: a woman aged 40 joins; a man and a woman aged 30 cannot."""
    ladies = Division.objects.create(
        name="Ladies 35+", slug="ladies-35", age_min=35, gender="FEMALE"
    )
    group = _group(ladies)
    url = f"/api/v1/categories/{group.id}/registrations/"

    woman40, _ = _member("w40@samaj.test", date(1986, 6, 1), "FEMALE")
    assert _client(woman40).get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "open"
    assert _client(woman40).post(url, {}, format="json").status_code == 201

    man, _ = _member("man@samaj.test", date(1980, 1, 1), "MALE")
    res = _client(man).post(url, {}, format="json")
    assert res.status_code == 400
    assert res.json() == {"detail": "not_fit", "problems": ["gender"]}

    woman30, _ = _member("w30@samaj.test", date(1996, 1, 1), "FEMALE")
    check = _client(woman30).get(f"/api/v1/categories/{group.id}/join/").json()
    assert check["state"] == "not_fit" and check["problems"] == ["age"]

    # 35 on the event's first day (born 2 January 1992) fits; a day younger does not.
    _, on_day = _member("d1@samaj.test", date(1992, 1, 2), "FEMALE")
    _, day_late = _member("d2@samaj.test", date(1992, 1, 3), "FEMALE")
    assert fits(on_day, group).ok and not fits(day_late, group).ok


@pytest.mark.django_db
def test_age_not_known_may_join_with_a_note():
    """Acceptance 1: a member without a date of birth may join an age group."""
    u16 = Division.objects.create(name="Under 16", slug="u16x", age_max=15)
    group = _group(u16)
    user, _ = _member("nodob@samaj.test")
    check = _client(user).get(f"/api/v1/categories/{group.id}/join/").json()
    assert check["state"] == "open" and check["unknown"] == ["age"]
    assert (
        _client(user).post(f"/api/v1/categories/{group.id}/registrations/", {}).status_code == 201
    )
    again = _client(user).get(f"/api/v1/categories/{group.id}/join/").json()
    assert again["state"] == "joined" and again["can_withdraw"] is True


@pytest.mark.django_db
def test_staff_entries_only_warn():
    """Acceptance 2: staff may enter someone who does not fit; Enter many says how many."""
    u12 = Division.objects.create(name="Under 12", slug="u12x", age_max=11)
    group = _group(u12)
    org, org_profile = _make_member("org@samaj.test", "Org")
    assign_role(
        org_profile, RoleAssignment.Role.ORGANIZER, scope_festival_id=group.module.festival_id
    )
    _, adult = _member("adult@samaj.test", date(1990, 1, 1))
    _, kid = _member("kid@samaj.test", date(2018, 1, 1))
    res = _client(org).post(
        f"/api/v1/categories/{group.id}/registrations/bulk/",
        {"member_ids": [str(adult.pk), str(kid.pk)]},
        format="json",
    )
    assert res.json() == {"added": 2, "misfits": 1, "already": 0, "skipped": 0}


@pytest.mark.django_db
def test_entries_open_and_close_and_staff_only():
    group = _group()
    fest = group.module.festival
    user, _ = _member("m@samaj.test")
    c = _client(user)
    url = f"/api/v1/categories/{group.id}/registrations/"

    fest.entries_open_at = timezone.now() + timedelta(days=1)
    fest.save()
    assert c.post(url, {}).json()["detail"] == "not_yet"
    fest.entries_open_at = None
    fest.entries_close_at = timezone.now() - timedelta(hours=1)
    fest.save()
    assert c.post(url, {}).json()["detail"] == "closed"
    fest.entries_close_at = None
    fest.who_can_join = Festival.WhoCanJoin.STAFF
    fest.save()
    assert c.get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "staff_only"
    assert c.post(url, {}).status_code == 400
    assert APIClient().get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "staff_only"
    fest.who_can_join = Festival.WhoCanJoin.MEMBERS
    fest.save()
    assert APIClient().get(f"/api/v1/categories/{group.id}/join/").json()["state"] == "sign_in"

    # The close date cannot be before the open date.
    admin, _ = _make_member("a@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    res = _client(admin).patch(
        f"/api/v1/festivals/{fest.slug}/",
        {"entries_open_at": "2026-12-25T10:00:00Z", "entries_close_at": "2026-12-24T10:00:00Z"},
        format="json",
    )
    assert res.status_code == 400


@pytest.mark.django_db
def test_withdraw_before_the_draw_and_my_entries():
    group = _group()
    user, profile = _member("me@samaj.test")
    c = _client(user)
    reg = c.post(f"/api/v1/categories/{group.id}/registrations/", {}).json()
    mine = c.get("/api/v1/me/entries/").json()
    assert [e["category_id"] for e in mine] == [str(group.id)]
    assert mine[0]["can_withdraw"] is True

    # After the draw a member cannot withdraw themselves.
    other = MemberProfile.objects.create(full_name="Other")
    r2 = EventRegistration.objects.create(category=group, member=other)
    Match.objects.create(
        category=group,
        side_a_registration_id=reg["id"],
        side_b_registration=r2,
    )
    assert c.get("/api/v1/me/entries/").json()[0]["can_withdraw"] is False
    res = c.patch(f"/api/v1/registrations/{reg['id']}/", {"status": "WITHDRAWN"}, format="json")
    assert res.json()["detail"] == "draw_made"

    Match.objects.filter(category=group).delete()
    res = c.patch(f"/api/v1/registrations/{reg['id']}/", {"status": "WITHDRAWN"}, format="json")
    assert res.status_code == 200
    assert c.get("/api/v1/me/entries/").json() == []
    assert profile.event_registrations.get().status == "WITHDRAWN"


@pytest.mark.django_db
def test_old_filters_still_work_without_a_library_group():
    group = _group(age_group_filter="UNDER_16", gender_filter="FEMALE")
    _, girl = _member("g@samaj.test", date(2013, 1, 1), "FEMALE")
    _, boy = _member("b@samaj.test", date(2013, 1, 1), "MALE")
    _, old = _member("o@samaj.test", date(1990, 1, 1), "FEMALE")
    assert fits(girl, group).ok
    assert fits(boy, group).problems == ["gender"]
    assert fits(old, group).problems == ["age"]


@pytest.mark.django_db
def test_a_group_can_pick_a_library_group():
    group = _group()
    admin, _ = _make_member("a@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    women = Division.objects.get(slug="women")
    res = _client(admin).patch(
        f"/api/v1/categories/{group.id}/", {"division_id": str(women.pk)}, format="json"
    )
    assert res.status_code == 200, res.json()
    assert res.json()["division"]["gender"] == "FEMALE"
    assert res.json()["age_on"] == "2027-01-02"
    group.refresh_from_db()
    assert group.division_id == women.pk


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("age", "expected_open", "expected_u18", "expected_45", "expected_60", "expected_75"),
    [
        (12, True, True, False, False, False),
        (17, True, True, False, False, False),
        (18, True, False, False, False, False),
        (34, True, False, False, False, False),
        (44, True, False, False, False, False),
        (45, True, False, True, False, False),
        (59, True, False, True, False, False),
        (60, True, False, True, True, False),
        (74, True, False, True, True, False),
        (75, True, False, True, True, True),
        (82, True, False, True, True, True),
    ],
)
def test_starter_age_tier_eligibility_matrix(
    age: int,
    expected_open: bool,
    expected_u18: bool,
    expected_45: bool,
    expected_60: bool,
    expected_75: bool,
):
    """Spec 025 US2 / FR-005: exact age-band matrix across all 5 starter age tiers."""
    fest = Festival.objects.create(
        title="Matrix Meet",
        is_published=True,
        start_date=DAY,
        who_can_join=Festival.WhoCanJoin.MEMBERS,
    )
    mod = ActivityModule.objects.create(festival=fest, name="Shuttle")
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    tier_slugs = ["open", "under-18", "45-plus", "60-plus", "75-plus"]
    tiers = {
        slug: CategoryModule.objects.get(dimension="AGE_TIER", slug=slug) for slug in tier_slugs
    }
    created, _ = combine_categories(
        mod,
        [
            {
                "format_id": singles.id,
                "group_id": mix.id,
                "age_tier_id": tiers[slug].id,
            }
            for slug in tier_slugs
        ],
    )
    assert len(created) == 5
    cats = dict(zip(tier_slugs, created, strict=True))

    dob = date(DAY.year - age, DAY.month, DAY.day)
    _, member = _member(f"age{age}@samaj.test", dob, "MALE")

    expected = {
        "open": expected_open,
        "under-18": expected_u18,
        "45-plus": expected_45,
        "60-plus": expected_60,
        "75-plus": expected_75,
    }
    for slug, should_fit in expected.items():
        fit = fits(member, cats[slug])
        assert fit.ok is should_fit, f"age={age}, tier={slug}, fit={fit}"
        assert fit.unknown == []
        if not should_fit:
            assert fit.problems == ["age"]


@pytest.mark.django_db
def test_missing_age_and_gender_return_non_blocking_unknown():
    """Spec 025 US2: missing age/gender return unknown, never blocking problems."""
    fest = Festival.objects.create(
        title="Unknowns Meet",
        is_published=True,
        start_date=DAY,
        who_can_join=Festival.WhoCanJoin.MEMBERS,
    )
    mod = ActivityModule.objects.create(festival=fest, name="Shuttle")
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    women = CategoryModule.objects.get(dimension="GROUP", slug="women")
    u18 = CategoryModule.objects.get(dimension="AGE_TIER", slug="under-18")
    [cat], _ = combine_categories(
        mod, [{"format_id": singles.id, "group_id": women.id, "age_tier_id": u18.id}]
    )

    user, profile = _member("missing@samaj.test")
    fit = fits(profile, cat)
    assert fit.ok is True
    assert fit.problems == []
    assert set(fit.unknown) == {"age", "gender"}

    check = _client(user).get(f"/api/v1/categories/{cat.id}/join/").json()
    assert check["state"] == "open"
    assert check["problems"] == []
    assert set(check["unknown"]) == {"age", "gender"}


@pytest.mark.django_db
def test_mixed_doubles_helpers_and_gender_warning_rules():
    """Spec 025 FR-006: is_coed_doubles_category and check_mixed_doubles_warning."""
    fest = Festival.objects.create(title="Pairs Meet", is_published=True, start_date=DAY)
    mod = ActivityModule.objects.create(festival=fest, name="Shuttle")
    singles = CategoryModule.objects.get(dimension="FORMAT", slug="singles")
    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    team = CategoryModule.objects.get(dimension="FORMAT", slug="team")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    women = CategoryModule.objects.get(dimension="GROUP", slug="women")
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")
    t45 = CategoryModule.objects.get(dimension="AGE_TIER", slug="45-plus")

    created, _ = combine_categories(
        mod,
        [
            {"format_id": doubles.id, "group_id": mix.id, "age_tier_id": open_tier.id},
            {"format_id": doubles.id, "group_id": mix.id, "age_tier_id": t45.id},
            {"format_id": doubles.id, "group_id": men.id, "age_tier_id": open_tier.id},
            {"format_id": doubles.id, "group_id": women.id, "age_tier_id": open_tier.id},
            {"format_id": singles.id, "group_id": mix.id, "age_tier_id": open_tier.id},
            {"format_id": team.id, "group_id": mix.id, "age_tier_id": open_tier.id},
        ],
    )
    mixed_open, mixed_45, men_d, women_d, mix_s, mix_t = created
    female_div = Division.objects.create(name="Div Women", slug="div-women", gender="FEMALE")
    div_doubles = EventCategory.objects.create(
        module=mod,
        name="Div Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
        division=female_div,
    )
    plain_doubles = EventCategory.objects.create(
        module=mod,
        name="Plain Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
    )
    group_only_gender_doubles = EventCategory.objects.create(
        module=mod,
        name="Gendered Group Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
        gender_filter="",
    )
    group_only_gender_doubles.source_modules.set([doubles, men])
    no_group_mod_doubles = EventCategory.objects.create(
        module=mod,
        name="No Group Mod Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
    )
    no_group_mod_doubles.source_modules.set([doubles, open_tier])

    assert is_coed_doubles_category(mixed_open) is True
    assert is_coed_doubles_category(mixed_45) is True
    assert is_coed_doubles_category(men_d) is False
    assert is_coed_doubles_category(women_d) is False
    assert is_coed_doubles_category(mix_s) is False
    assert is_coed_doubles_category(mix_t) is False
    assert is_coed_doubles_category(div_doubles) is False
    assert is_coed_doubles_category(plain_doubles) is True
    assert is_coed_doubles_category(group_only_gender_doubles) is False
    assert is_coed_doubles_category(no_group_mod_doubles) is True

    _, m1 = _member("m1@samaj.test", gender="MALE")
    _, m2 = _member("m2@samaj.test", gender="MALE")
    _, f1 = _member("f1@samaj.test", gender="FEMALE")
    _, f2 = _member("f2@samaj.test", gender="FEMALE")
    _, u1 = _member("u1@samaj.test", gender="")
    _, o1 = _member("o1@samaj.test", gender="OTHER")
    _, o2 = _member("o2@samaj.test", gender="OTHER")

    assert check_mixed_doubles_warning(mixed_open, m1, m2) == {
        "code": "mixed_doubles_same_gender",
        "genders": ["MALE", "MALE"],
    }
    assert check_mixed_doubles_warning(mixed_45, f1, f2) == {
        "code": "mixed_doubles_same_gender",
        "genders": ["FEMALE", "FEMALE"],
    }
    assert check_mixed_doubles_warning(mixed_open, m1, f1) is None
    assert check_mixed_doubles_warning(mixed_open, m1, u1) is None
    assert check_mixed_doubles_warning(mixed_open, u1, f1) is None
    assert check_mixed_doubles_warning(mixed_open, o1, o2) is None
    assert check_mixed_doubles_warning(mixed_open, m1, None) is None
    assert check_mixed_doubles_warning(men_d, m1, m2) is None
    assert check_mixed_doubles_warning(women_d, f1, f2) is None


@pytest.mark.django_db
def test_mixed_doubles_warnings_in_pair_combine_and_staff_registration_create():
    """Spec 025 T019: non-blocking warnings in PairCombineView & staff doubles create."""
    fest = Festival.objects.create(title="Pairs API Meet", is_published=True, start_date=DAY)
    mod = ActivityModule.objects.create(festival=fest, name="Shuttle")
    org, org_profile = _make_member("org-pairs@samaj.test", "Org Pairs")
    assign_role(org_profile, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    client = _client(org)

    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    women = CategoryModule.objects.get(dimension="GROUP", slug="women")
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")
    [mixed_cat, men_cat, women_cat], _ = combine_categories(
        mod,
        [
            {"format_id": doubles.id, "group_id": mix.id, "age_tier_id": open_tier.id},
            {"format_id": doubles.id, "group_id": men.id, "age_tier_id": open_tier.id},
            {"format_id": doubles.id, "group_id": women.id, "age_tier_id": open_tier.id},
        ],
    )

    _, m1 = _member("pm1@samaj.test", gender="MALE")
    _, m2 = _member("pm2@samaj.test", gender="MALE")
    _, f1 = _member("pf1@samaj.test", gender="FEMALE")
    _, f2 = _member("pf2@samaj.test", gender="FEMALE")
    _, u1 = _member("pu1@samaj.test", gender="")
    _, m3 = _member("pm3@samaj.test", gender="MALE")
    _, f3 = _member("pf3@samaj.test", gender="FEMALE")
    _, m4 = _member("pm4@samaj.test", gender="MALE")

    def _combine(cat: EventCategory, a: MemberProfile, b: MemberProfile, label: str):
        ra = EventRegistration.objects.create(category=cat, member=a, needs_partner=True)
        rb = EventRegistration.objects.create(category=cat, member=b, needs_partner=True)
        return client.post(
            f"/api/v1/categories/{cat.id}/pairs/combine/",
            {"registration_a_id": str(ra.id), "registration_b_id": str(rb.id), "pair_name": label},
            format="json",
        )

    # Pair combine endpoint: same-gender warns without blocking
    r_mm = _combine(mixed_cat, m1, m2, "M1 & M2")
    assert r_mm.status_code == 201
    assert r_mm.json()["warnings"] == [
        {"code": "mixed_doubles_same_gender", "genders": ["MALE", "MALE"]}
    ]

    r_ff = _combine(mixed_cat, f1, f2, "F1 & F2")
    assert r_ff.status_code == 201
    assert r_ff.json()["warnings"] == [
        {"code": "mixed_doubles_same_gender", "genders": ["FEMALE", "FEMALE"]}
    ]

    # Opposite gender, unknown gender, and Men/Women doubles emit no warnings
    r_mf = _combine(mixed_cat, m3, f3, "M3 & F3")
    assert r_mf.status_code == 201
    assert r_mf.json()["warnings"] == []

    r_mu = _combine(mixed_cat, m4, u1, "M4 & U1")
    assert r_mu.status_code == 201
    assert r_mu.json()["warnings"] == []

    r_men = _combine(men_cat, m1, m2, "Men Pair")
    assert r_men.status_code == 201
    assert r_men.json()["warnings"] == []

    r_women = _combine(women_cat, f1, f2, "Women Pair")
    assert r_women.status_code == 201
    assert r_women.json()["warnings"] == []

    # Staff doubles registration create endpoint
    _, sm1 = _member("sm1@samaj.test", gender="MALE")
    _, sm2 = _member("sm2@samaj.test", gender="MALE")
    _, sf1 = _member("sf1@samaj.test", gender="FEMALE")
    _, sf2 = _member("sf2@samaj.test", gender="FEMALE")
    _, sm3 = _member("sm3@samaj.test", gender="MALE")
    _, sf3 = _member("sf3@samaj.test", gender="FEMALE")
    _, sm4 = _member("sm4@samaj.test", gender="MALE")
    _, su1 = _member("su1@samaj.test", gender="")

    def _staff_create(cat: EventCategory, a: MemberProfile, b: MemberProfile, label: str):
        return client.post(
            f"/api/v1/categories/{cat.id}/registrations/",
            {
                "team_name": label,
                "teammates": [{"member_id": str(a.id)}, {"member_id": str(b.id)}],
            },
            format="json",
        )

    c_mm = _staff_create(mixed_cat, sm1, sm2, "SM1 & SM2")
    assert c_mm.status_code == 201
    assert c_mm.json()["warnings"] == [
        {"code": "mixed_doubles_same_gender", "genders": ["MALE", "MALE"]}
    ]

    c_ff = _staff_create(mixed_cat, sf1, sf2, "SF1 & SF2")
    assert c_ff.status_code == 201
    assert c_ff.json()["warnings"] == [
        {"code": "mixed_doubles_same_gender", "genders": ["FEMALE", "FEMALE"]}
    ]

    c_mf = _staff_create(mixed_cat, sm3, sf3, "SM3 & SF3")
    assert c_mf.status_code == 201
    assert c_mf.json()["warnings"] == []

    c_mu = _staff_create(mixed_cat, sm4, su1, "SM4 & SU1")
    assert c_mu.status_code == 201
    assert c_mu.json()["warnings"] == []

    c_men = _staff_create(men_cat, sm1, sm2, "Staff Men Pair")
    assert c_men.status_code == 201
    assert c_men.json()["warnings"] == []

    c_women = _staff_create(women_cat, sf1, sf2, "Staff Women Pair")
    assert c_women.status_code == 201
    assert c_women.json()["warnings"] == []


@pytest.mark.django_db
def test_category_pair_create_returns_mixed_doubles_warnings():
    """Spec 025 T041 + T050: POST /pairs/ emits non-blocking warnings for co-ed Doubles."""
    fest = Festival.objects.create(title="Direct Pairs Meet", is_published=True, start_date=DAY)
    mod = ActivityModule.objects.create(festival=fest, name="Shuttle")
    org, org_profile = _make_member("org-dpairs@samaj.test", "Org Direct Pairs")
    assign_role(org_profile, RoleAssignment.Role.ORGANIZER, scope_festival_id=fest.id)
    client = _client(org)

    doubles = CategoryModule.objects.get(dimension="FORMAT", slug="doubles")
    mix = CategoryModule.objects.get(dimension="GROUP", slug="mix")
    men = CategoryModule.objects.get(dimension="GROUP", slug="men")
    open_tier = CategoryModule.objects.get(dimension="AGE_TIER", slug="open")
    [mixed_cat, men_cat], _ = combine_categories(
        mod,
        [
            {"format_id": doubles.id, "group_id": mix.id, "age_tier_id": open_tier.id},
            {"format_id": doubles.id, "group_id": men.id, "age_tier_id": open_tier.id},
        ],
    )
    plain_doubles = EventCategory.objects.create(
        module=mod,
        name="Plain Coed Doubles",
        entry_type=EventCategory.EntryType.DOUBLES,
    )

    _, m1 = _member("dm1@samaj.test", gender="MALE")
    _, m2 = _member("dm2@samaj.test", gender="MALE")
    _, f1 = _member("df1@samaj.test", gender="FEMALE")
    _, f2 = _member("df2@samaj.test", gender="FEMALE")
    _, m3 = _member("dm3@samaj.test", gender="MALE")
    _, f3 = _member("df3@samaj.test", gender="FEMALE")
    _, u1 = _member("du1@samaj.test", gender="")
    _, m4 = _member("dm4@samaj.test", gender="MALE")
    _, m5 = _member("dm5@samaj.test", gender="MALE")
    _, m6 = _member("dm6@samaj.test", gender="MALE")

    # Same-gender M+M warns non-blockingly on Mixed Doubles
    r_mm = client.post(
        f"/api/v1/categories/{mixed_cat.id}/pairs/",
        {"member_a_id": str(m1.id), "member_b_id": str(m2.id)},
        format="json",
    )
    assert r_mm.status_code == 201
    assert r_mm.json()["warnings"] == [
        {"code": "mixed_doubles_same_gender", "genders": ["MALE", "MALE"]}
    ]

    # Same-gender F+F warns on legacy plain co-ed Doubles (T050)
    r_plain = client.post(
        f"/api/v1/categories/{plain_doubles.id}/pairs/",
        {"member_a_id": str(f1.id), "member_b_id": str(f2.id)},
        format="json",
    )
    assert r_plain.status_code == 201
    assert r_plain.json()["warnings"] == [
        {"code": "mixed_doubles_same_gender", "genders": ["FEMALE", "FEMALE"]}
    ]

    # Opposite gender, unknown gender, guest partner, needs_partner, and Men Doubles -> []
    r_mf = client.post(
        f"/api/v1/categories/{mixed_cat.id}/pairs/",
        {"member_a_id": str(m3.id), "member_b_id": str(f3.id)},
        format="json",
    )
    assert r_mf.status_code == 201
    assert r_mf.json()["warnings"] == []

    r_mu = client.post(
        f"/api/v1/categories/{mixed_cat.id}/pairs/",
        {"member_a_id": str(m4.id), "member_b_id": str(u1.id)},
        format="json",
    )
    assert r_mu.status_code == 201
    assert r_mu.json()["warnings"] == []

    r_guest = client.post(
        f"/api/v1/categories/{mixed_cat.id}/pairs/",
        {"member_a_id": str(m5.id), "guest_b_name": "Walk-in Guest"},
        format="json",
    )
    assert r_guest.status_code == 201
    assert r_guest.json()["warnings"] == []

    r_looking = client.post(
        f"/api/v1/categories/{mixed_cat.id}/pairs/",
        {"member_a_id": str(m6.id), "needs_partner": True},
        format="json",
    )
    assert r_looking.status_code == 201
    assert r_looking.json()["warnings"] == []

    r_men = client.post(
        f"/api/v1/categories/{men_cat.id}/pairs/",
        {"member_a_id": str(m1.id), "member_b_id": str(m2.id)},
        format="json",
    )
    assert r_men.status_code == 201
    assert r_men.json()["warnings"] == []
