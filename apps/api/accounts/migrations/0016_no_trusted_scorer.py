from django.db import migrations, models


def remove(apps, schema_editor):
    """Nobody takes a match alone any more: an admin gives every match (decision log, 154)."""
    rows = apps.get_model("accounts", "RoleAssignment")._base_manager
    rows.filter(role="TRUSTED_SCORER").delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0015_permanent_controls")]

    operations = [
        migrations.RunPython(remove, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="roleassignment",
            name="role",
            field=models.CharField(
                choices=[
                    ("ADMIN", "Admin"),
                    ("ORGANIZER", "Organizer"),
                    ("SCORER", "Scorer"),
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
