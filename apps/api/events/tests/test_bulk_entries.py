"""Spec 021: enter many people into games at once (tick list and the import's Entries column)."""

from __future__ import annotations

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from events.models import ActivityModule, EventCategory, EventRegistration, Festival, Match
from events.services.draws import quick_draw
from events.tests.test_site_layout import _days


def _event():  # noqa: ANN202
    fest = Festival.objects.create(title="Meet", is_published=True, start_date=_days(3))
    carrom = ActivityModule.objects.create(festival=fest, name="Carrom", name_hi="कैरम")
    open_ = EventCategory.objects.create(module=carrom, name="Open", name_hi="ओपन")
    u16 = EventCategory.objects.create(module=carrom, name="Under 16", name_hi="16 से कम")
    chess = ActivityModule.objects.create(festival=fest, name="Chess", name_hi="शतरंज")
    chess_all = EventCategory.objects.create(module=chess, name="All")
    cricket = ActivityModule.objects.create(festival=fest, name="Cricket")
    teams = EventCategory.objects.create(module=cricket, name="Teams", entry_type="TEAM")
    return fest, {"open": open_, "u16": u16, "chess": chess_all, "teams": teams}


def _cards(n: int) -> list[MemberProfile]:
    return [
        MemberProfile.objects.create(
            full_name=f"P{i}", phone=f"+91900000{i:04d}", is_guest_profile=True
        )
        for i in range(n)
    ]


@pytest.mark.django_db
def test_tick_list_enters_many_and_skips_repeats():
    fest, groups = _event()
    org, org_profile = _person("org@samaj.test", "Org")
    assign_role(org_profile, RoleAssignment.Role.ADMIN)
    cards = _cards(12)
    gone = MemberProfile.objects.create(full_name="Gone", deleted_at=timezone.now())
    url = f"/api/v1/categories/{groups['open'].id}/registrations/bulk/"

    res = org.post(url, {"member_ids": [str(c.pk) for c in cards[:3]]}, format="json")
    assert res.json() == {"added": 3, "misfits": 0, "already": 0, "skipped": 0}
    ids = [str(c.pk) for c in cards] + [str(gone.pk)]
    res = org.post(url, {"member_ids": ids}, format="json")
    assert res.json() == {"added": 9, "misfits": 0, "already": 3, "skipped": 1}
    assert groups["open"].registrations.count() == 12

    team_url = f"/api/v1/categories/{groups['teams'].id}/registrations/bulk/"
    assert org.post(team_url, {"member_ids": ids[:1]}, format="json").status_code == 400

    # Rights: event Organizer, Participant manager yes; journalist and plain members no.
    manager, _ = _person("mm@samaj.test", "MM", RoleAssignment.Role.ADMIN)
    assert (
        manager.post(
            f"/api/v1/categories/{groups['u16'].id}/registrations/bulk/",
            {"member_ids": ids[:2]},
            format="json",
        ).json()["added"]
        == 2
    )
    writer, _ = _person("ed@samaj.test", "Writer", RoleAssignment.Role.JOURNALIST)
    assert writer.post(url, {"member_ids": ids[:1]}, format="json").status_code == 403
    other_org, other = _person("org2@samaj.test", "Org2")
    other_fest = Festival.objects.create(title="Other", is_published=True)
    assign_role(other, RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=other_fest.id)
    assert other_org.post(url, {"member_ids": ids[:1]}, format="json").status_code == 403


def _xlsx(rows: list[list]) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _import(client, content: bytes, slug: str | None, mode: str = "preview"):  # noqa: ANN001, ANN202
    data = {"file": SimpleUploadedFile("entries.xlsx", content), "mode": mode}
    if slug:
        data["festival"] = slug
    return client.post("/api/v1/admin/members/import/", data, format="multipart").json()


@pytest.mark.django_db
def test_import_entries_in_english_and_hindi_with_problems_and_repeats():
    fest, groups = _event()
    manager, _ = _person("mm@samaj.test", "MM", RoleAssignment.Role.ADMIN)
    existing = MemberProfile.objects.create(
        full_name="Old", phone="+919876500009", is_guest_profile=True
    )
    EventRegistration.objects.create(category=groups["chess"], member=existing)
    content = _xlsx(
        [
            ["Name", "Phone", "Entries"],
            ["Asha", "9876500001", "Carrom - Open; Chess"],
            ["Bina", "9876500002", "कैरम – 16 से कम, carrom/open"],
            ["Old", "9876500009", "Chess; Badminton - Open; Cricket - Teams"],
            ["", "9876500003", "Carrom - Open"],
        ]
    )
    data = _import(manager, content, fest.slug)
    rows = {r["row"]: r for r in data["rows"]}
    assert [e["status"] for e in rows[2]["entries"]] == ["new", "new"]
    assert rows[2]["entries"][0]["game"] == "Carrom"
    assert [e["status"] for e in rows[3]["entries"]] == ["new", "new"]
    assert [e["status"] for e in rows[4]["entries"]] == ["already", "not_found", "team_group"]
    assert data["counts"]["entries_new"] == 4  # the problem row's entry is not counted
    assert data["columns"]["matched"] == ["full_name", "phone", "entries"]

    data = _import(manager, content, fest.slug, mode="import")
    asha = MemberProfile.objects.get(full_name="Asha")
    assert set(asha.event_registrations.values_list("category__name", flat=True)) == {"Open", "All"}
    bina = MemberProfile.objects.get(full_name="Bina")
    assert set(bina.event_registrations.values_list("category__name", flat=True)) == {
        "Under 16",
        "Open",
    }
    assert existing.event_registrations.count() == 1

    again = _import(manager, content, fest.slug)
    assert again["counts"]["entries_new"] == 0

    # Without an event the column is reported, not used.
    plain = _import(manager, content, None)
    assert plain["rows"][0]["entries"][0]["status"] == "no_event"


@pytest.mark.django_db
def test_entries_need_rights_for_that_event_and_sample_lists_names():
    fest, _ = _event()
    org, org_profile = _person("org@samaj.test", "Org")
    assign_role(org_profile, RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=fest.id)
    content = _xlsx([["Name", "Entries"], ["Asha", "Carrom - Open"]])
    assert "rows" not in _import(org, content, fest.slug)
    assert not MemberProfile.objects.filter(full_name="Asha").exists()

    manager, _ = _person("mm@samaj.test", "MM", RoleAssignment.Role.ADMIN)
    res = manager.get(f"/api/v1/admin/members/import/sample/?event={fest.slug}")
    book = load_workbook(io.BytesIO(res.content))
    assert book.sheetnames == ["Members", "Entry names"]
    headers = [c.value for c in book["Members"][1]]
    assert "Entries / प्रविष्टियाँ" in headers
    assert "Village/unit / गाँव / इकाई" in headers
    names = [(r[0].value, r[1].value) for r in book["Entry names"].iter_rows(min_row=2)]
    assert ("Carrom - Open", "कैरम - ओपन") in names
    assert ("Chess - All", None) in names or ("Chess - All", "") in names
    assert all("Cricket" not in (n or "") for n, _ in names)  # team groups are entered as teams
    # The example is nobody. With a name in its row, its entries are read.
    assert _import(manager, res.content, fest.slug)["rows"] == []
    book["Members"].cell(2, headers.index("Name / नाम") + 1).value = "Asha One"
    filled = io.BytesIO()
    book.save(filled)
    data = _import(manager, filled.getvalue(), fest.slug)
    assert data["counts"]["new"] == 1
    assert data["counts"]["entries_new"] == 2


@pytest.mark.django_db
def test_spare_game_with_only_a_drawn_bracket_can_be_deleted():
    fest, groups = _event()
    org, org_profile = _person("org@samaj.test", "Org")
    assign_role(org_profile, RoleAssignment.Role.ADMIN)
    a, b = _cards(2)
    ra = EventRegistration.objects.create(category=groups["open"], member=a)
    rb = EventRegistration.objects.create(category=groups["open"], member=b)
    match = Match.objects.create(
        category=groups["open"], side_a_registration=ra, side_b_registration=rb
    )
    carrom = groups["open"].module

    match.status = Match.Status.IN_PROGRESS
    match.save()
    res = org.delete(f"/api/v1/modules/{carrom.id}/")
    assert res.status_code == 409
    assert res.json()["code"] == "played"

    match.status = Match.Status.SCHEDULED
    match.save()
    assert org.delete(f"/api/v1/modules/{carrom.id}/").status_code == 204
    assert not ActivityModule.objects.filter(pk=carrom.id).exists()
    assert not EventRegistration.objects.filter(pk=ra.pk).exists()


@pytest.mark.django_db
def test_a_bye_is_no_played_match_when_a_game_is_taken_out():
    fest, groups = _event()
    org, boss = _person("org@samaj.test", "Org")
    assign_role(boss, RoleAssignment.Role.ADMIN)
    for card in _cards(3):
        EventRegistration.objects.create(category=groups["open"], member=card)
    quick_draw(groups["open"], boss)
    bye = Match.objects.get(score_payload__has_key="bye")
    assert bye.status == Match.Status.COMPLETED
    url = f"/api/v1/modules/{groups['open'].module_id}/"

    played = Match.objects.exclude(pk=bye.pk).filter(side_b_registration__isnull=False).first()
    played.status = Match.Status.COMPLETED
    played.save()
    assert org.delete(url).json()["code"] == "played"
    played.status = Match.Status.SCHEDULED
    played.save()
    assert org.delete(url).status_code == 204
    assert not Match.objects.exists()


@pytest.mark.django_db
def test_hand_added_match_can_be_deleted_until_it_starts():
    fest, groups = _event()
    org, org_profile = _person("org@samaj.test", "Org")
    assign_role(org_profile, RoleAssignment.Role.ADMIN)
    a, b = _cards(2)
    ra = EventRegistration.objects.create(category=groups["open"], member=a)
    rb = EventRegistration.objects.create(category=groups["open"], member=b)
    extra = [
        Match.objects.create(
            category=groups["open"], side_a_registration=ra, side_b_registration=rb
        )
        for _ in range(3)
    ]
    writer, _ = _person("ed@samaj.test", "Writer", RoleAssignment.Role.JOURNALIST)
    assert writer.delete(f"/api/v1/matches/{extra[0].id}/").status_code == 403
    assert org.delete(f"/api/v1/matches/{extra[0].id}/").status_code == 204

    extra[1].status = Match.Status.COMPLETED
    extra[1].save()
    assert org.delete(f"/api/v1/matches/{extra[1].id}/").json()["code"] == "played"

    final = Match.objects.create(category=groups["open"])
    extra[2].next_match = final
    extra[2].save()
    assert org.delete(f"/api/v1/matches/{extra[2].id}/").json()["code"] == "bracket"
    assert org.delete(f"/api/v1/matches/{final.id}/").json()["code"] == "bracket"
    assert Match.objects.filter(category=groups["open"]).count() == 3
