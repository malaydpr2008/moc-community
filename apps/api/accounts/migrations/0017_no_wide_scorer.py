from django.db import migrations, models


def remove(apps, schema_editor):
    """Scoring is a right for one match, given by an admin (ADR 0021). The people keep their
    accounts, cards and everything they scored; only the wide right goes. The history keeps who had
    it, so that an admin can make somebody an organizer instead."""
    rows = apps.get_model("accounts", "RoleAssignment")._base_manager.filter(role="SCORER")
    history = apps.get_model("core", "HistoryEntry").objects
    for row in rows.select_related("member"):
        history.create(
            action="role.remove",
            target_type="member",
            target_id=str(row.member_id),
            target_label=row.member.full_name,
            changes={"role": "SCORER", "event": str(row.scope_festival_id or "")},
        )
    rows.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0016_no_trusted_scorer"),
        ("core", "0006_whatsapp_channel"),
    ]

    operations = [
        migrations.RunPython(remove, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="roleassignment",
            name="role",
            field=models.CharField(
                choices=[
                    ("ADMIN", "Admin"),
                    ("ORGANIZER", "Organizer"),
                    ("JUDGE", "Judge"),
                    ("EDITOR", "Editor"),
                    ("MEMBER_MANAGER", "Member manager"),
                    ("TEAM_MANAGER", "Team manager"),
                    ("EVENT_ADMIN", "Event admin"),
                    ("MATCH_STARTER", "Match starter"),
                    ("MATCH_SCORER", "Scorer of one match"),
                    ("JOURNALIST", "Journalist"),
                    ("STAGE", "Stage list"),
                    ("TRUSTED_WRITER", "Trusted journalist"),
                    ("MEMBER", "Member"),
                ],
                max_length=16,
            ),
        ),
    ]
