from django.db import migrations, models


GONE = ("ORGANIZER", "JUDGE", "MEMBER_MANAGER")


def remove(apps, schema_editor):
    """Site admins and event admins do all of this now (spec 061). The people keep their accounts,
    cards, points and the marks they gave; only the role goes. The history keeps who had it."""
    rows = apps.get_model("accounts", "RoleAssignment")._base_manager.filter(role__in=GONE)
    history = apps.get_model("core", "HistoryEntry").objects
    for row in rows.select_related("member"):
        history.create(
            action="role.remove",
            target_type="member",
            target_id=str(row.member_id),
            target_label=row.member.full_name,
            changes={
                "role": row.role,
                "event": str(row.scope_festival_id or ""),
                "game": str(row.scope_module_id or ""),
            },
        )
    rows.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0018_no_editor"),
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
