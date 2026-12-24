"""Spec 012 Part D: Admins copy and change templates (T017)."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import BracketTemplate, Match
from events.services import draws as svc
from events.services.bracket_templates import make_crossover
from events.tests.test_draws import KNOCKOUT, _group, _starter, _win

URL = "/api/v1/bracket-templates/"


def test_crossover_keeps_group_mates_apart():
    assert make_crossover(2, 2) == [["A1", "B2"], ["B1", "A2"]]
    assert make_crossover(2, 1) == [["A1", "B1"]]
    for groups, advance in ((4, 2), (2, 4), (8, 2), (4, 4), (8, 1)):
        pairs = make_crossover(groups, advance)
        assert len(pairs) == groups * advance // 2
        flat = [code for pair in pairs for code in pair]
        assert len(set(flat)) == len(flat)
        assert all(a[0] != b[0] for a, b in pairs)


@pytest.mark.django_db
def test_only_admins_and_starters_are_only_copyable():
    org, _ = _person("org@samaj.test", "Org", RoleAssignment.Role.JOURNALIST)
    assert APIClient().get(URL).status_code == 403
    assert org.get(URL).status_code == 403
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    rows = admin.get(URL).json()
    assert len(rows) == 5 and all(r["is_starter"] for r in rows)
    starter = _starter(KNOCKOUT)
    res = admin.patch(f"{URL}{starter.id}/", {"name": "Mine"}, format="json")
    assert res.status_code == 409 and res.json()["code"] == "starter"
    assert admin.delete(f"{URL}{starter.id}/").status_code == 409


@pytest.mark.django_db
def test_renamed_final_shows_in_both_languages_and_running_draws_keep_theirs():
    """US4 independent test: copy, rename the final, use it."""
    admin, admin_profile = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    copy = admin.post(URL, {"copy_from": str(_starter(KNOCKOUT).id)}, format="json").json()
    assert copy["name"] == f"Copy of {KNOCKOUT}" and not copy["is_starter"]
    names = [{"en": "Grand Final", "hi": "ग्रैंड फ़ाइनल"}, {"en": "Semi-final", "hi": "सेमीफ़ाइनल"}]
    res = admin.patch(
        f"{URL}{copy['id']}/",
        {"name": "Knockout 8", "places": 8, "round_names": names},
        format="json",
    )
    assert res.status_code == 200, res.json()
    data = res.json()
    assert data["places"] == 8 and data["min_entries"] == 5 and data["max_entries"] == 8

    _, group, regs = _group(8)
    template = BracketTemplate.objects.get(pk=copy["id"])
    draw = svc.start_draw(group, template, admin_profile)
    svc.fill_draw(draw, "seeding", admin_profile)
    svc.lock_draw(draw, admin_profile)
    final = Match.objects.get(draw=draw, round_number=3)
    assert (final.round_label, final.round_label_hi) == ("Grand Final", "ग्रैंड फ़ाइनल")
    public = APIClient().get(f"/api/v1/categories/{group.id}/").json()
    assert any(m["round_label_hi"] == "ग्रैंड फ़ाइनल" for m in public["matches"])

    # Changing the template later does not change the running draw (it kept a copy).
    admin.patch(
        f"{URL}{copy['id']}/", {"round_names": [{"en": "Big one", "hi": ""}]}, format="json"
    )
    draw.refresh_from_db()
    assert draw.structure["round_names"][0]["en"] == "Grand Final"

    # In use: deleting hides it; it is no longer offered for a new draw.
    res = admin.delete(f"{URL}{copy['id']}/")
    assert res.status_code == 200 and res.json()["active"] is False
    fresh = admin.post(URL, {"copy_from": str(_starter(KNOCKOUT).id)}, format="json").json()
    assert admin.delete(f"{URL}{fresh['id']}/").status_code == 204
    assert not BracketTemplate.objects.filter(pk=fresh["id"]).exists()
    _ = regs, _win, MemberProfile


@pytest.mark.django_db
def test_shape_checks_and_groups_copy():
    admin, _ = _person("admin@samaj.test", "Admin", RoleAssignment.Role.ADMIN)
    groups = _starter("2 groups, then semi-finals and final")
    copy = admin.post(URL, {"copy_from": str(groups.id)}, format="json").json()
    url = f"{URL}{copy['id']}/"
    res = admin.patch(url, {"groups": 4, "advance": 2, "third_place": True}, format="json").json()
    assert res["crossover"] == make_crossover(4, 2) and res["min_entries"] == 12
    assert res["third_place"] is True
    assert admin.patch(url, {"groups": 3}, format="json").json()["code"] == "bad_groups"
    assert admin.patch(url, {"name": "  "}, format="json").json()["code"] == "name_needed"
    knock = admin.post(URL, {"copy_from": str(_starter(KNOCKOUT).id)}, format="json").json()
    bad = admin.patch(f"{URL}{knock['id']}/", {"places": 6}, format="json")
    assert bad.status_code == 400 and bad.json()["code"] == "bad_places"
    hidden = admin.patch(f"{URL}{knock['id']}/", {"active": False}, format="json").json()
    assert hidden["active"] is False
    offered = {t.pk for t in BracketTemplate.objects.filter(active=True)}
    assert knock["id"] not in {str(x) for x in offered}
