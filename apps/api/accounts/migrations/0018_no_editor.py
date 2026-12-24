from django.db import migrations, models


def remove(apps, schema_editor):
    """News is the right of a journalist, and the pages of an event are kept by its organizers (spec
    060). The people keep their accounts, cards and everything they wrote; only the role goes. The
    history keeps who had it, so that an admin can give them another one."""
    rows = apps.get_model("accounts", "RoleAssignment")._base_manager.filter(role="EDITOR")
    history = apps.get_model("core", "HistoryEntry").objects
    for row in rows.select_related("member"):
        history.create(
            action="role.remove",
            target_type="member",
            target_id=str(row.member_id),
            target_label=row.member.full_name,
            changes={"role": "EDITOR", "event": str(row.scope_festival_id or "")},
        )
    rows.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0017_no_wide_scorer"),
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
