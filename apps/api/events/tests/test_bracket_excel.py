"""Spec 024 (Wave 2): bracket/draw Excel export, template, validated import & RBAC tests."""

from __future__ import annotations

import io
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    BracketTemplate,
    Draw,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    Team,
    TeamMember,
)
from events.services import draws

pytestmark = pytest.mark.django_db
User = get_user_model()

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _user_client(
    email: str,
    name: str,
    role: str | None = None,
    scope_festival_id=None,
) -> tuple[APIClient, MemberProfile]:
    user = User.objects.create_user(email=email, password="pw")
    profile, _ = MemberProfile.objects.get_or_create(user=user, defaults={"full_name": name})
    if role:
        RoleAssignment.objects.create(
            member=profile,
            role=role,
            scope_festival_id=scope_festival_id,
        )
    client = APIClient()
    client.force_authenticate(user=user)
    return client, profile


def _xlsx_upload(rows: list[list], *, sheet_name: str = "Bracket", filename: str = "draw.xlsx"):
    book = Workbook()
    sheet = book.active
    sheet.title = sheet_name
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return SimpleUploadedFile(filename, out.getvalue(), content_type=XLSX_MIME)


def _setup_bracket_event():
    fest = Festival.objects.create(
        title="Bracket Fest",
        slug="bracket-fest",
        start_date=date(2027, 2, 10),
        is_published=True,
    )
    long_mod_name = "Championship Activity With Very Long Title"
    mod = ActivityModule.objects.create(
        festival=fest,
        name=long_mod_name,
        template_type=ActivityModule.TemplateType.SETS_POINTS,
        live_status=ActivityModule.LiveStatus.LIVE,
    )
    cat_ko = EventCategory.objects.create(
        module=mod,
        name="Knockout Open Division",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.KNOCKOUT,
    )
    cat_dbl = EventCategory.objects.create(
        module=mod,
        name="Pairs Knockout Division",
        entry_type=EventCategory.EntryType.DOUBLES,
        format=EventCategory.Format.KNOCKOUT,
    )
    cat_league = EventCategory.objects.create(
        module=mod,
        name="League Round Division",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.ROUND_ROBIN,
    )
    cat_groups = EventCategory.objects.create(
        module=mod,
        name="Groups Plus Knockout Division",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.GROUPS_KNOCKOUT,
    )
    return fest, mod, cat_ko, cat_dbl, cat_league, cat_groups


def _make_secret_member(name: str, idx: int) -> MemberProfile:
    return MemberProfile.objects.create(
        full_name=name,
        father_or_spouse_name=f"Secret Father {idx}",
        village_unit=f"Unit {idx}",
        district=f"Secret District {idx}",
        phone=f"+91987650010{idx}",
        email=f"secret{idx}@example.com",
        address=f"{idx} Hidden Lane",
        date_of_birth=date(1990, 1, 10 + (idx % 15)),
        approx_age=36,
    )


def test_bracket_export_single_multi_sheet_draft_locked_and_zero_pii():
    fest, _, cat_ko, _, cat_league, _ = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "brk-org@samaj.test",
        "Bracket Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    scorer_client, _ = _user_client(
        "brk-sc@samaj.test",
        "Scorer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    member_client, _ = _user_client(
        "brk-mem@samaj.test",
        "Member",
        RoleAssignment.Role.MEMBER,
    )

    members = [_make_secret_member(f"Player {i}", i) for i in range(1, 5)]
    for m in members:
        EventRegistration.objects.create(category=cat_ko, member=m, registered_by=org_profile)
        EventRegistration.objects.create(category=cat_league, member=m, registered_by=org_profile)

    # Draft draw export for Knockout
    ko_tpl = BracketTemplate.objects.filter(kind=BracketTemplate.Kind.KNOCKOUT).first()
    assert ko_tpl is not None
    ko_draw = draws.start_draw(cat_ko, ko_tpl, org_profile)
    ko_draw = draws.fill_draw(ko_draw, "lots", org_profile)
    assert ko_draw.state == Draw.State.DRAFT

    single_url = f"/api/v1/categories/{cat_ko.id}/draw/export.xlsx"
    multi_url = f"/api/v1/festivals/{fest.slug}/exports/brackets.xlsx"

    assert APIClient().get(single_url).status_code in (401, 403)
    assert APIClient().get(multi_url).status_code in (401, 403)
    assert member_client.get(single_url).status_code == 403
    assert member_client.get(multi_url).status_code == 403
    # Contract §3.2: SCORER satisfies can_enter_people so bracket export (zero PII) is allowed.
    assert scorer_client.get(multi_url).status_code == 200

    draft_res = org_client.get(single_url)
    assert draft_res.status_code == 200
    assert draft_res["Content-Type"] == XLSX_MIME
    draft_book = load_workbook(io.BytesIO(draft_res.content))
    draft_sheet = draft_book.active
    assert len(draft_sheet.title) <= 31
    draft_rows = list(draft_sheet.iter_rows(values_only=True))
    assert list(draft_rows[0]) == [
        "Round",
        "Round #",
        "Match #",
        "Stage",
        "Group",
        "Side A",
        "Side B",
        "Status",
        "Winner",
        "Score Summary",
    ]
    assert len(draft_rows) == 3  # header + 2 draft Round 1 matches
    draft_flat = "\n".join(str(c or "") for r in draft_rows for c in r)
    assert "Player 1" in draft_flat
    assert "Draft" in draft_flat
    for secret in ("Secret Father 1", "Secret District 1", "9876500101", "secret1@example.com"):
        assert secret not in draft_flat

    # Lock draw -> export includes Match rows + winner/score summary with zero PII
    ko_draw = draws.lock_draw(ko_draw, org_profile)
    first_match = Match.objects.filter(category=cat_ko, round_number=1).order_by("id").first()
    assert first_match is not None
    first_match.status = Match.Status.COMPLETED
    first_match.winner_registration = first_match.side_a_registration
    first_match.score_payload = {"sets": [{"a": 11, "b": 5}, {"a": 11, "b": 7}]}
    first_match.save()

    multi_res = org_client.get(multi_url)
    assert multi_res.status_code == 200
    multi_book = load_workbook(io.BytesIO(multi_res.content))
    assert len(multi_book.sheetnames) == 4
    # Every sheet name sanitized <= 31 chars and unique
    assert all(len(name) <= 31 for name in multi_book.sheetnames)
    assert len({name.lower() for name in multi_book.sheetnames}) == 4

    all_cells = "\n".join(
        str(c or "")
        for name in multi_book.sheetnames
        for row in multi_book[name].iter_rows(values_only=True)
        for c in row
    )
    assert "11-5, 11-7" in all_cells
    for secret in (
        "Secret Father 1",
        "Secret District 1",
        "9876500101",
        "secret1@example.com",
        "1 Hidden Lane",
        "1990-01-11",
    ):
        assert secret not in all_cells


def test_draw_template_and_knockout_import_devanagari_doubles_bye_and_errors():
    fest, _, cat_ko, cat_dbl, _, _ = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "imp-org@samaj.test",
        "Import Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    member_client, _ = _user_client("imp-mem@samaj.test", "Member", RoleAssignment.Role.MEMBER)

    # 3 solo players (triggers power-of-2 auto-pad warning when 2 matches -> 4 slots,
    # and we test 3 matches -> padded to 8 slots below).
    p_hi = MemberProfile.objects.create(full_name="आरव शर्मा", village_unit="इकाई १")
    p_en1 = MemberProfile.objects.create(full_name="Meera Patel", village_unit="Unit Two")
    p_en2 = MemberProfile.objects.create(full_name="Vikram Joshi", village_unit="Unit Three")
    p_extra = MemberProfile.objects.create(full_name="Unplaced Player", village_unit="Unit Four")
    for m in (p_hi, p_en1, p_en2, p_extra):
        EventRegistration.objects.create(category=cat_ko, member=m, registered_by=org_profile)

    # Template includes Bracket + Digitized Entries sheets
    tpl_url = f"/api/v1/categories/{cat_ko.id}/draw/template.xlsx"
    assert member_client.get(tpl_url).status_code == 403
    tpl_res = org_client.get(tpl_url)
    assert tpl_res.status_code == 200
    tpl_book = load_workbook(io.BytesIO(tpl_res.content))
    assert "Bracket" in tpl_book.sheetnames
    assert "Digitized Entries" in tpl_book.sheetnames
    ref_flat = "\n".join(
        str(c or "") for r in tpl_book["Digitized Entries"].iter_rows(values_only=True) for c in r
    )
    assert "आरव शर्मा" in ref_flat
    assert "Meera Patel" in ref_flat

    # Upload Knockout sheet with Devanagari name, BYE, 3 matches (auto-pads to 8),
    # and 1 unplaced registered player warning.
    preview_url = f"/api/v1/categories/{cat_ko.id}/draw/import/preview/"
    commit_url = f"/api/v1/categories/{cat_ko.id}/draw/import/commit/"

    ko_file = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Round 1", 1, 1, "KNOCKOUT", "", "आरव शर्मा", "Meera Patel"],
            ["Round 1", 1, 2, "KNOCKOUT", "", "Vikram Joshi", "BYE"],
            ["Round 1", 1, 3, "KNOCKOUT", "", "", "BYE"],
        ]
    )
    assert member_client.post(preview_url, {"file": ko_file}, format="multipart").status_code == 403
    ko_file.seek(0)
    prev = org_client.post(preview_url, {"file": ko_file}, format="multipart")
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert pdata["kind"] == "KNOCKOUT"
    assert pdata["can_commit"] is True
    assert pdata["places"] == 8
    assert pdata["errors"] == []
    warning_codes = {w["code"] for w in pdata["warnings"]}
    assert "padded_to_power_of_two" in warning_codes
    assert "unplaced_registered_entries" in warning_codes
    unplaced_w = next(w for w in pdata["warnings"] if w["code"] == "unplaced_registered_entries")
    assert "Unplaced Player" in unplaced_w["names"]

    # Commit valid Knockout draw with lock_draw=false
    ko_file.seek(0)
    com = org_client.post(commit_url, {"file": ko_file, "lock_draw": "false"}, format="multipart")
    assert com.status_code == 200, com.content
    draw = Draw.objects.get(category=cat_ko)
    assert draw.state == Draw.State.DRAFT
    assert draw.places == 8
    assert draw.fills[-1]["how"] == "excel_import"
    assert HistoryEntry.objects.filter(actor=org_profile, action="draw.imported").exists()

    # Unknown name + duplicate entry errors block commit
    bad_file = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Round 1", 1, 1, "KNOCKOUT", "", "आरव शर्मा", "Unknown Typo"],
            ["Round 1", 1, 2, "KNOCKOUT", "", "आरव शर्मा", "BYE"],
        ]
    )
    bad_prev = org_client.post(preview_url, {"file": bad_file}, format="multipart")
    assert bad_prev.status_code == 200
    bp = bad_prev.json()
    assert bp["can_commit"] is False
    err_codes = {e["code"] for e in bp["errors"]}
    assert "unknown_entry" in err_codes
    assert "duplicate_entry" in err_codes

    bad_file.seek(0)
    bad_commit = org_client.post(commit_url, {"file": bad_file}, format="multipart")
    assert bad_commit.status_code == 400
    assert bad_commit.json()["code"] == "invalid_bracket_sheet"

    # Doubles pair import + unpaired player rejected
    dm1 = MemberProfile.objects.create(full_name="Asha")
    dm2 = MemberProfile.objects.create(full_name="Kavita")
    dm3 = MemberProfile.objects.create(full_name="Ramesh")
    dm4 = MemberProfile.objects.create(full_name="Suresh")
    t1 = Team.objects.create(category=cat_dbl, name="Asha & Kavita")
    TeamMember.objects.create(team=t1, member=dm1)
    TeamMember.objects.create(team=t1, member=dm2)
    EventRegistration.objects.create(category=cat_dbl, team=t1, registered_by=org_profile)
    t2 = Team.objects.create(category=cat_dbl, name="Ramesh & Suresh")
    TeamMember.objects.create(team=t2, member=dm3)
    TeamMember.objects.create(team=t2, member=dm4)
    EventRegistration.objects.create(category=cat_dbl, team=t2, registered_by=org_profile)

    waiting_solo = MemberProfile.objects.create(full_name="Solo Waiting")
    EventRegistration.objects.create(
        category=cat_dbl, member=waiting_solo, needs_partner=True, registered_by=org_profile
    )

    dbl_bad = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Side A", "Side B"],
            ["Round 1", 1, 1, "Asha & Kavita", "Solo Waiting"],
        ]
    )
    dbl_prev = org_client.post(
        f"/api/v1/categories/{cat_dbl.id}/draw/import/preview/",
        {"file": dbl_bad},
        format="multipart",
    )
    assert dbl_prev.status_code == 200
    assert any(e["code"] == "unpaired_entry" for e in dbl_prev.json()["errors"])

    dbl_ok = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Side A", "Side B"],
            ["Round 1", 1, 1, "Asha & Kavita", "Ramesh & Suresh"],
        ]
    )
    dbl_com = org_client.post(
        f"/api/v1/categories/{cat_dbl.id}/draw/import/commit/",
        {"file": dbl_ok, "lock_draw": "true"},
        format="multipart",
    )
    assert dbl_com.status_code == 200, dbl_com.content
    dbl_draw = Draw.objects.get(category=cat_dbl)
    assert dbl_draw.state == Draw.State.LOCKED

    # Locked bracket rejects subsequent import commit with 409 draw_locked
    dbl_ok.seek(0)
    locked_res = org_client.post(
        f"/api/v1/categories/{cat_dbl.id}/draw/import/commit/",
        {"file": dbl_ok},
        format="multipart",
    )
    assert locked_res.status_code == 409
    assert locked_res.json()["code"] == "draw_locked"


def test_league_and_groups_knockout_import_round_trip():
    fest, _, _, _, cat_league, cat_groups = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "lg-org@samaj.test",
        "League Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )

    names = ["Alpha One", "Beta Two", "Gamma Three", "Delta Four"]
    for n in names:
        m = MemberProfile.objects.create(full_name=n)
        EventRegistration.objects.create(category=cat_league, member=m, registered_by=org_profile)
        EventRegistration.objects.create(category=cat_groups, member=m, registered_by=org_profile)

    # LEAGUE single-entry sheet
    league_file = _xlsx_upload(
        [
            ["Entry"],
            ["Alpha One"],
            ["Beta Two"],
            ["Gamma Three"],
            ["Delta Four"],
        ]
    )
    lg_com = org_client.post(
        f"/api/v1/categories/{cat_league.id}/draw/import/commit/",
        {"file": league_file},
        format="multipart",
    )
    assert lg_com.status_code == 200, lg_com.content
    lg_draw = Draw.objects.get(category=cat_league)
    assert lg_draw.kind == BracketTemplate.Kind.LEAGUE
    assert lg_draw.places == 4
    assert len(lg_draw.slots) == 4

    # GROUPS_KNOCKOUT sheet with Group A & Group B
    gk_file = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Group A", 1, 1, "GROUP", "A", "Alpha One", ""],
            ["Group A", 1, 2, "GROUP", "A", "Beta Two", ""],
            ["Group B", 1, 1, "GROUP", "B", "Gamma Three", ""],
            ["Group B", 1, 2, "GROUP", "B", "Delta Four", ""],
        ]
    )
    gk_prev = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/preview/",
        {"file": gk_file},
        format="multipart",
    )
    assert gk_prev.status_code == 200, gk_prev.content
    assert gk_prev.json()["can_commit"] is True
    assert gk_prev.json()["places"] == 4

    gk_file.seek(0)
    gk_com = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/commit/",
        {"file": gk_file},
        format="multipart",
    )
    assert gk_com.status_code == 200, gk_com.content
    gk_draw = Draw.objects.get(category=cat_groups)
    assert gk_draw.kind == BracketTemplate.Kind.GROUPS_KNOCKOUT
    assert gk_draw.places == 4
    gm = draws.group_members(gk_draw)
    assert len(gm["A"]) == 2
    assert len(gm["B"]) == 2

    # Exported GROUPS_KNOCKOUT draft re-imports cleanly
    exp = org_client.get(f"/api/v1/categories/{cat_groups.id}/draw/export.xlsx")
    assert exp.status_code == 200
    re_upload = SimpleUploadedFile("roundtrip.xlsx", exp.content, content_type=XLSX_MIME)
    rt_prev = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/preview/",
        {"file": re_upload},
        format="multipart",
    )
    assert rt_prev.status_code == 200
    assert rt_prev.json()["can_commit"] is True


def test_t054_non_power_of_two_knockout_pads_with_byes_and_locks():
    fest, _, cat_ko, _, _, _ = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t054-org@samaj.test",
        "KO Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    for i in range(1, 7):
        m = MemberProfile.objects.create(full_name=f"Seed Player {i}")
        EventRegistration.objects.create(category=cat_ko, member=m, registered_by=org_profile)

    ko_6 = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Round 1", 1, 1, "KNOCKOUT", "", "Seed Player 1", "Seed Player 2"],
            ["Round 1", 1, 2, "KNOCKOUT", "", "Seed Player 3", "Seed Player 4"],
            ["Round 1", 1, 3, "KNOCKOUT", "", "Seed Player 5", "Seed Player 6"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/preview/",
        {"file": ko_6},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    assert prev.json()["can_commit"] is True
    assert prev.json()["places"] == 8
    assert any(w["code"] == "padded_to_power_of_two" for w in prev.json()["warnings"])

    ko_6.seek(0)
    com = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/commit/",
        {"file": ko_6, "lock_draw": "true"},
        format="multipart",
    )
    assert com.status_code == 200, com.content
    draw = Draw.objects.get(category=cat_ko)
    assert draw.state == Draw.State.LOCKED
    assert draw.places == 8
    assert None not in draw.slots
    assert draw.slots.count(draws.BYE) == 2
    for i in range(0, len(draw.slots), 2):
        assert not (draw.slots[i] == draws.BYE and draw.slots[i + 1] == draws.BYE)


def test_t055_group_prefixes_invalid_groups_and_three_group_crossover():
    fest, _, _, _, _, cat_groups = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t055-org@samaj.test",
        "Groups Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    for i in range(1, 7):
        m = MemberProfile.objects.create(full_name=f"Pool Player {i}")
        EventRegistration.objects.create(category=cat_groups, member=m, registered_by=org_profile)

    # Empty & unknown group labels rejected with invalid_group
    bad_groups = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Group A", 1, 1, "GROUP", "", "Pool Player 1", ""],
            ["Pool X", 1, 2, "GROUP", "Pool 12", "Pool Player 2", ""],
            ["Unknown", 1, 3, "GROUP", "Alpha", "Pool Player 3", ""],
        ]
    )
    bad_prev = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/preview/",
        {"file": bad_groups},
        format="multipart",
    )
    assert bad_prev.status_code == 200
    assert bad_prev.json()["can_commit"] is False
    bad_errors = bad_prev.json()["errors"]
    assert len([e for e in bad_errors if e["code"] == "invalid_group"]) == 3

    # "Group A", "Pool B", "group c" parsed cleanly & 3-group crossover aligned
    three_groups = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Group A", 1, 1, "GROUP", "Group A", "Pool Player 1", ""],
            ["Group A", 1, 2, "GROUP", "Group A", "Pool Player 2", ""],
            ["Pool B", 1, 1, "GROUP", "Pool B", "Pool Player 3", ""],
            ["Pool B", 1, 2, "GROUP", "Pool B", "Pool Player 4", ""],
            ["Group C", 1, 1, "GROUP", "group c", "Pool Player 5", ""],
            ["Group C", 1, 2, "GROUP", "group c", "Pool Player 6", ""],
        ]
    )
    prev = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/preview/",
        {"file": three_groups},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    assert prev.json()["can_commit"] is True
    assert {p["group"] for p in prev.json()["pairings"]} == {"A", "B", "C"}

    three_groups.seek(0)
    com = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/commit/",
        {"file": three_groups},
        format="multipart",
    )
    assert com.status_code == 200, com.content
    draw = Draw.objects.get(category=cat_groups)
    assert draw.structure["groups"] == 3
    crossover = draw.structure["crossover"]
    assert len(crossover) == 4  # 3 groups * 2 advance = 6 -> padded to 8 slots -> 4 KO pairs
    flat_codes = [c for pair in crossover for c in pair]
    assert flat_codes.count(draws.BYE) == 2
    assert {"A1", "B1", "C1", "A2", "B2", "C2"} <= set(flat_codes)


def test_t064_formula_injection_neutralized_across_all_exports():
    fest, _, cat_ko, _, _, _ = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t064-org@samaj.test",
        "Formula Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    tricky_names = ["=1+1", "+SUM(1,2)", "-5+2", "@cmd"]
    members = [
        MemberProfile.objects.create(
            full_name=name,
            village_unit="=2+2",
            father_or_spouse_name="+3+3",
            district="@evil",
        )
        for name in tricky_names
    ]
    for m in members:
        EventRegistration.objects.create(category=cat_ko, member=m, registered_by=org_profile)

    ko_tpl = BracketTemplate.objects.filter(kind=BracketTemplate.Kind.KNOCKOUT).first()
    assert ko_tpl is not None
    ko_draw = draws.start_draw(cat_ko, ko_tpl, org_profile)
    draws.fill_draw(ko_draw, "lots", org_profile)

    export_urls = [
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=public",
        f"/api/v1/festivals/{fest.slug}/exports/registrations.xlsx?mode=staff",
        f"/api/v1/categories/{cat_ko.id}/draw/export.xlsx",
        f"/api/v1/festivals/{fest.slug}/exports/brackets.xlsx",
        f"/api/v1/categories/{cat_ko.id}/draw/template.xlsx",
    ]
    for url in export_urls:
        res = org_client.get(url)
        assert res.status_code == 200, (url, res.content)
        book = load_workbook(io.BytesIO(res.content), data_only=False)
        for name in book.sheetnames:
            for row in book[name].iter_rows():
                for cell in row:
                    assert cell.data_type != "f", (url, name, cell.coordinate, cell.value)
                    if isinstance(cell.value, str) and cell.value in {
                        "=1+1",
                        "+SUM(1,2)",
                        "-5+2",
                        "@cmd",
                        "=2+2",
                        "+3+3",
                        "@evil",
                    }:
                        pytest.fail(f"Unescaped formula string in {url} {name}!{cell.coordinate}")


def test_t066_duplicate_detection_on_draft_rows_and_league_round_trip():
    fest, _, _, _, cat_league, cat_groups = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t066-org@samaj.test",
        "Dup Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    for n in ("L1 Player", "L2 Player", "L3 Player"):
        m = MemberProfile.objects.create(full_name=n)
        EventRegistration.objects.create(category=cat_league, member=m, registered_by=org_profile)
        EventRegistration.objects.create(category=cat_groups, member=m, registered_by=org_profile)

    # Duplicate on LEAGUE draft rows even when "Side B" header column exists
    lg_dup = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B", "Status"],
            ["League", 1, 1, "LEAGUE", "", "L1 Player", "", "Draft"],
            ["League", 1, 2, "LEAGUE", "", "L1 Player", "L2 Player", "Draft"],
        ]
    )
    lg_dup_prev = org_client.post(
        f"/api/v1/categories/{cat_league.id}/draw/import/preview/",
        {"file": lg_dup},
        format="multipart",
    )
    assert lg_dup_prev.status_code == 200
    assert lg_dup_prev.json()["can_commit"] is False
    assert any(e["code"] == "duplicate_entry" for e in lg_dup_prev.json()["errors"])

    # Duplicate on GROUPS_KNOCKOUT draft rows even when "Side B" header column exists
    gk_dup = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B", "Status"],
            ["Group A", 1, 1, "GROUP", "A", "L1 Player", "L2 Player", "Draft"],
            ["Group A", 1, 2, "GROUP", "A", "L1 Player", "L3 Player", "Draft"],
        ]
    )
    gk_dup_prev = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/preview/",
        {"file": gk_dup},
        format="multipart",
    )
    assert gk_dup_prev.status_code == 200
    assert gk_dup_prev.json()["can_commit"] is False
    assert any(e["code"] == "duplicate_entry" for e in gk_dup_prev.json()["errors"])

    # Valid LEAGUE import -> export -> re-import round-trip
    lg_ok = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B", "Status"],
            ["League", 1, 1, "LEAGUE", "", "L1 Player", "", "Draft"],
            ["League", 1, 2, "LEAGUE", "", "L2 Player", "", "Draft"],
            ["League", 1, 3, "LEAGUE", "", "L3 Player", "", "Draft"],
        ]
    )
    lg_com = org_client.post(
        f"/api/v1/categories/{cat_league.id}/draw/import/commit/",
        {"file": lg_ok},
        format="multipart",
    )
    assert lg_com.status_code == 200, lg_com.content
    exp = org_client.get(f"/api/v1/categories/{cat_league.id}/draw/export.xlsx")
    assert exp.status_code == 200
    rt_file = SimpleUploadedFile("league-rt.xlsx", exp.content, content_type=XLSX_MIME)
    rt_prev = org_client.post(
        f"/api/v1/categories/{cat_league.id}/draw/import/preview/",
        {"file": rt_file},
        format="multipart",
    )
    assert rt_prev.status_code == 200, rt_prev.content
    assert rt_prev.json()["can_commit"] is True
    assert rt_prev.json()["places"] == 3
    rt_file.seek(0)
    rt_com = org_client.post(
        f"/api/v1/categories/{cat_league.id}/draw/import/commit/",
        {"file": rt_file},
        format="multipart",
    )
    assert rt_com.status_code == 200, rt_com.content


def test_t081_scoped_scorer_casual_guard_team_village_and_sheet_title_quotes():
    from events.services.excel_io import _sanitize_sheet_title

    fest, mod, _, cat_dbl, _, _ = _setup_bracket_event()
    other_mod = ActivityModule.objects.create(
        festival=fest,
        name="Other Activity",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    org_client, org_profile = _user_client(
        "t081-org@samaj.test",
        "Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    # Module-scoped SCORER must be excluded from festival-wide bracket export
    mod_scorer_user = User.objects.create_user(email="t081-modsc@samaj.test", password="pw")
    mod_scorer, _ = MemberProfile.objects.get_or_create(
        user=mod_scorer_user, defaults={"full_name": "Mod Scorer"}
    )
    RoleAssignment.objects.create(
        member=mod_scorer,
        role=RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
        scope_module_id=other_mod.id,
    )
    mod_scorer_client = APIClient()
    mod_scorer_client.force_authenticate(user=mod_scorer_user)
    assert (
        mod_scorer_client.get(f"/api/v1/festivals/{fest.slug}/exports/brackets.xlsx").status_code
        == 403
    )

    # Festival-wide SCORER (scope_module_id=None) is allowed
    fest_scorer_client, _ = _user_client(
        "t081-fsc@samaj.test",
        "Fest Scorer",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    assert (
        fest_scorer_client.get(f"/api/v1/festivals/{fest.slug}/exports/brackets.xlsx").status_code
        == 200
    )

    # Casual bucket category bracket endpoints return 404
    casual_fest = Festival.objects.create(
        title="Casual Bucket", slug="t081-casual", is_casual_bucket=True, is_published=True
    )
    casual_mod = ActivityModule.objects.create(
        festival=casual_fest,
        name="Casual Game",
        template_type=ActivityModule.TemplateType.SETS_POINTS,
    )
    casual_cat = EventCategory.objects.create(module=casual_mod, name="Open")
    dummy_file = _xlsx_upload([["Side A"], ["Anyone"]])
    assert org_client.get(f"/api/v1/categories/{casual_cat.id}/draw/export.xlsx").status_code == 404
    assert (
        org_client.get(f"/api/v1/categories/{casual_cat.id}/draw/template.xlsx").status_code == 404
    )
    assert (
        org_client.post(
            f"/api/v1/categories/{casual_cat.id}/draw/import/preview/",
            {"file": dummy_file},
            format="multipart",
        ).status_code
        == 404
    )
    dummy_file.seek(0)
    assert (
        org_client.post(
            f"/api/v1/categories/{casual_cat.id}/draw/import/commit/",
            {"file": dummy_file},
            format="multipart",
        ).status_code
        == 404
    )

    # Team Village / Unit populated in Digitized Entries sheet of draw template
    p1 = MemberProfile.objects.create(full_name="Teammate A", village_unit="North Village")
    p2 = MemberProfile.objects.create(full_name="Teammate B", village_unit="South Village")
    team = Team.objects.create(category=cat_dbl, name="Village Pair")
    TeamMember.objects.create(team=team, member=p1)
    TeamMember.objects.create(team=team, member=p2)
    EventRegistration.objects.create(category=cat_dbl, team=team, registered_by=org_profile)
    tpl_res = org_client.get(f"/api/v1/categories/{cat_dbl.id}/draw/template.xlsx")
    assert tpl_res.status_code == 200
    ref_rows = list(
        load_workbook(io.BytesIO(tpl_res.content))["Digitized Entries"].iter_rows(values_only=True)
    )
    pair_row = next(r for r in ref_rows[1:] if r[0] == "Village Pair")
    assert pair_row[1] == "North Village, South Village"

    # Leading/trailing single quotes stripped in _sanitize_sheet_title (incl. truncation & suffix)
    used: set[str] = set()
    t1 = _sanitize_sheet_title("'Quoted Sheet'", used)
    assert t1 == "Quoted Sheet"
    assert not t1.startswith("'") and not t1.endswith("'")
    t2 = _sanitize_sheet_title("'" + "A" * 30 + "'Extra", used)
    assert len(t2) <= 31 and not t2.startswith("'") and not t2.endswith("'")
    t3 = _sanitize_sheet_title("'" + "A" * 30 + "'Extra", used)
    assert t3 != t2
    assert len(t3) <= 31 and not t3.startswith("'") and not t3.endswith("'")
    assert mod.festival_id == fest.id


def test_t090_three_group_crossover_no_same_group_clash_and_bye_advance():
    from events.services.excel_io import _aligned_crossover

    # Verify crossover repair directly for non-power-of-2 group counts.
    for groups, advance in ((3, 2), (5, 2), (6, 2)):
        crossover = _aligned_crossover(groups, advance)
        assert crossover
        for code_a, code_b in crossover:
            assert not (code_a == draws.BYE and code_b == draws.BYE)
            if code_a != draws.BYE and code_b != draws.BYE:
                assert code_a[:1] != code_b[:1], (groups, advance, crossover)

    fest, _, _, _, _, cat_groups = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t090-org@samaj.test",
        "T090 Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    for i in range(1, 7):
        m = MemberProfile.objects.create(full_name=f"Cross Player {i}")
        EventRegistration.objects.create(category=cat_groups, member=m, registered_by=org_profile)

    three_groups = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Group A", 1, 1, "GROUP", "Group A", "Cross Player 1", ""],
            ["Group A", 1, 2, "GROUP", "Group A", "Cross Player 2", ""],
            ["Group B", 1, 1, "GROUP", "Group B", "Cross Player 3", ""],
            ["Group B", 1, 2, "GROUP", "Group B", "Cross Player 4", ""],
            ["Group C", 1, 1, "GROUP", "Group C", "Cross Player 5", ""],
            ["Group C", 1, 2, "GROUP", "Group C", "Cross Player 6", ""],
        ]
    )
    com = org_client.post(
        f"/api/v1/categories/{cat_groups.id}/draw/import/commit/",
        {"file": three_groups, "lock_draw": "true"},
        format="multipart",
    )
    assert com.status_code == 200, com.content
    draw = Draw.objects.get(category=cat_groups)
    assert draw.state == Draw.State.LOCKED

    crossover = draw.structure["crossover"]
    assert len(crossover) == 4
    for code_a, code_b in crossover:
        assert not (code_a == draws.BYE and code_b == draws.BYE)
        if code_a != draws.BYE and code_b != draws.BYE:
            assert code_a[:1] != code_b[:1], crossover

    ko_r1 = list(
        Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1).order_by(
            "bracket_position"
        )
    )
    assert len(ko_r1) == 4
    bye_r1 = [m for m in ko_r1 if m.side_b_label == draws.BYE]
    assert len(bye_r1) == 2
    for m in bye_r1:
        assert m.side_a_label != draws.BYE
        assert m.status == Match.Status.COMPLETED
        assert m.winner_side == Match.Side.A
        assert m.score_payload == {"bye": True, "summary": "BYE"}

    # Complete all group matches and advance without ValueError on BYE codes.
    group_matches = Match.objects.filter(draw=draw, stage="GROUP")
    assert group_matches.count() == 3
    for gm in group_matches:
        gm.status = Match.Status.COMPLETED
        gm.winner_side = Match.Side.A
        gm.winner_registration = gm.side_a_registration
        gm.score_payload = {"sets": [{"a": 11, "b": 4}, {"a": 11, "b": 6}]}
        gm.save()

    draws.advance_groups(draw, org_profile)

    ko_r1_after = list(
        Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=1).order_by(
            "bracket_position"
        )
    )
    for m in ko_r1_after:
        assert m.side_a_registration is not None
        if m.side_b_label == draws.BYE:
            assert m.side_b_registration is None
            assert m.status == Match.Status.COMPLETED
            assert m.winner_registration_id == m.side_a_registration_id
        else:
            assert m.side_b_registration is not None
            assert m.status == Match.Status.SCHEDULED

    ko_r2 = list(
        Match.objects.filter(draw=draw, stage="KNOCKOUT", round_number=2).order_by(
            "bracket_position"
        )
    )
    assert len(ko_r2) == 2
    assert any(
        m.side_a_registration is not None or m.side_b_registration is not None for m in ko_r2
    )

    # _lock_groups explicitly rejects a double-BYE crossover pair.
    bad_cat = EventCategory.objects.create(
        module=cat_groups.module,
        name="Double Bye Groups",
        entry_type=EventCategory.EntryType.SOLO,
        format=EventCategory.Format.GROUPS_KNOCKOUT,
    )
    bad_regs = []
    for i in range(1, 7):
        m = MemberProfile.objects.create(full_name=f"Bad Bye {i}")
        bad_regs.append(
            EventRegistration.objects.create(category=bad_cat, member=m, registered_by=org_profile)
        )
    gk_tpl = BracketTemplate.objects.filter(kind=BracketTemplate.Kind.GROUPS_KNOCKOUT).first()
    assert gk_tpl is not None
    bad_draw = draws.start_draw(bad_cat, gk_tpl, org_profile)
    bad_draw.structure = {
        "groups": 2,
        "advance": 2,
        "sizes": [3, 3],
        "crossover": [["A1", "B2"], [draws.BYE, draws.BYE]],
    }
    bad_draw.slots = [str(r.pk) for r in bad_regs]
    bad_draw.save()
    with pytest.raises(draws.DrawError) as exc_info:
        draws.lock_draw(bad_draw, org_profile)
    assert exc_info.value.code == "two_byes"


def test_t098_knockout_padding_with_preexisting_byes_blocks_two_byes():
    fest, _, cat_ko, _, _, _ = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t098-org@samaj.test",
        "T098 Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    for i in range(1, 5):
        m = MemberProfile.objects.create(full_name=f"Bye Pad {i}")
        EventRegistration.objects.create(category=cat_ko, member=m, registered_by=org_profile)

    # 3 matches with pre-existing BYEs -> 6 slots, places=8, 0 splittable full pairs.
    all_byes = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Round 1", 1, 1, "KNOCKOUT", "", "Bye Pad 1", "BYE"],
            ["Round 1", 1, 2, "KNOCKOUT", "", "Bye Pad 2", "BYE"],
            ["Round 1", 1, 3, "KNOCKOUT", "", "Bye Pad 3", "BYE"],
        ]
    )
    prev = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/preview/",
        {"file": all_byes},
        format="multipart",
    )
    assert prev.status_code == 200, prev.content
    pdata = prev.json()
    assert pdata["can_commit"] is False
    assert pdata["places"] == 8
    assert any(e["code"] == "two_byes" for e in pdata["errors"])
    assert not any(w["code"] == "padded_to_power_of_two" for w in pdata["warnings"])

    all_byes.seek(0)
    com = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/commit/",
        {"file": all_byes, "lock_draw": "true"},
        format="multipart",
    )
    assert com.status_code == 400
    assert com.json()["code"] == "invalid_bracket_sheet"
    assert any(e["code"] == "two_byes" for e in com.json()["errors"])
    assert not Draw.objects.filter(category=cat_ko).exists()

    # Mixed case with 1 full pair + 2 BYE pairs splits the full pair cleanly and locks.
    mixed = _xlsx_upload(
        [
            ["Round", "Round #", "Match #", "Stage", "Group", "Side A", "Side B"],
            ["Round 1", 1, 1, "KNOCKOUT", "", "Bye Pad 1", "Bye Pad 2"],
            ["Round 1", 1, 2, "KNOCKOUT", "", "Bye Pad 3", "BYE"],
            ["Round 1", 1, 3, "KNOCKOUT", "", "Bye Pad 4", "BYE"],
        ]
    )
    m_prev = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/preview/",
        {"file": mixed},
        format="multipart",
    )
    assert m_prev.status_code == 200, m_prev.content
    assert m_prev.json()["can_commit"] is True
    assert any(w["code"] == "padded_to_power_of_two" for w in m_prev.json()["warnings"])

    mixed.seek(0)
    m_com = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/commit/",
        {"file": mixed, "lock_draw": "true"},
        format="multipart",
    )
    assert m_com.status_code == 200, m_com.content
    draw = Draw.objects.get(category=cat_ko)
    assert draw.state == Draw.State.LOCKED
    assert draw.places == 8
    assert None not in draw.slots
    assert draw.slots.count(draws.BYE) == 4


def test_t105_formula_prefixed_names_round_trip_and_newline_neutralized():
    from accounts.services.member_import import _FORMULA_PREFIXES, _key, _strip_excel_quote
    from events.services.excel_io import _safe_excel_cell

    assert "\n" in _FORMULA_PREFIXES
    assert _safe_excel_cell("\n=SUM(1,1)") == "'\n=SUM(1,1)"
    assert _strip_excel_quote("'\n=SUM(1,1)") == "\n=SUM(1,1)"
    assert _strip_excel_quote("'O'Brien") == "'O'Brien"
    assert _key("'=FormulaOne") == _key("=FormulaOne")
    assert _key("'\nNewlineFour") == _key("\nNewlineFour")

    fest, _, cat_ko, _, _, _ = _setup_bracket_event()
    org_client, org_profile = _user_client(
        "t105-org@samaj.test",
        "T105 Org",
        RoleAssignment.Role.ORGANIZER,
        scope_festival_id=fest.id,
    )
    tricky_names = ["=FormulaOne", "+PlusTwo", "-MinusThree", "\nNewlineFour"]
    for name in tricky_names:
        m = MemberProfile.objects.create(full_name=name, village_unit="\n=2+2")
        EventRegistration.objects.create(category=cat_ko, member=m, registered_by=org_profile)

    ko_tpl = BracketTemplate.objects.filter(kind=BracketTemplate.Kind.KNOCKOUT).first()
    assert ko_tpl is not None
    ko_draw = draws.start_draw(cat_ko, ko_tpl, org_profile)
    draws.fill_draw(ko_draw, "lots", org_profile)

    exp = org_client.get(f"/api/v1/categories/{cat_ko.id}/draw/export.xlsx")
    assert exp.status_code == 200
    book = load_workbook(io.BytesIO(exp.content), data_only=False)
    for row in book.active.iter_rows():
        for cell in row:
            assert cell.data_type != "f", (cell.coordinate, cell.value)
            if isinstance(cell.value, str) and cell.value in tricky_names:
                pytest.fail(f"Formula-prefixed name left unescaped at {cell.coordinate}")

    # Re-importing the exported workbook succeeds without unknown_entry errors.
    rt_file = SimpleUploadedFile("formula-rt.xlsx", exp.content, content_type=XLSX_MIME)
    rt_prev = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/preview/",
        {"file": rt_file},
        format="multipart",
    )
    assert rt_prev.status_code == 200, rt_prev.content
    assert rt_prev.json()["can_commit"] is True, rt_prev.json()["errors"]
    assert not any(e["code"] == "unknown_entry" for e in rt_prev.json()["errors"])

    rt_file.seek(0)
    rt_com = org_client.post(
        f"/api/v1/categories/{cat_ko.id}/draw/import/commit/",
        {"file": rt_file},
        format="multipart",
    )
    assert rt_com.status_code == 200, rt_com.content
