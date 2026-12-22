"""Spec 031 FR-005: team players known only by name get a guest card (spec 010), so they can
be picked for a playing XI, pay and later claim the card with "It's Me". Pairs keep the name:
their payment path makes the card when it is needed."""

import secrets
from datetime import UTC, datetime

from django.db import migrations

ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def forwards(apps, schema_editor):  # noqa: ANN001, ANN201
    MemberProfile = apps.get_model("accounts", "MemberProfile")  # noqa: N806
    TeamMember = apps.get_model("events", "TeamMember")  # noqa: N806
    EventRegistration = apps.get_model("events", "EventRegistration")  # noqa: N806
    places = TeamMember.objects.filter(
        member__isnull=True, team__category__entry_type__in=("TEAM", "GROUP")
    ).exclude(guest_name="")
    now_iso = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    touched = set()
    for place in places:
        for _ in range(25):
            code = "MOC-" + "".join(secrets.choice(ALPHABET) for _ in range(4))
            if not MemberProfile.objects.filter(claim_code=code).exists():
                break
        else:
            raise RuntimeError("Unable to generate a unique Guest claim code.")
        place.member = MemberProfile.objects.create(
            user=None,
            full_name=place.guest_name.strip()[:150],
            directory_opt_in=False,
            is_guest_profile=True,
            claim_code=code,
            version=1,
            field_updated_at={"full_name": now_iso},
        )
        place.guest_name = ""
        place.save(update_fields=["member", "guest_name"])
        touched.add(place.team_id)
    # Phones keep a copy of each entry: make them fetch it again.
    for reg in EventRegistration.objects.filter(team_id__in=touched):
        reg.version += 1
        reg.save(update_fields=["version", "updated_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_bilingual_participant_fields"),
        ("events", "0032_per_team_fee"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
