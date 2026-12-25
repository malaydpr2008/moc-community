from django.db import migrations


def begin(apps, schema_editor):
    """Event admins prepare from the moment they are chosen (spec 071). Their rights still end, and
    a stop still holds."""
    apps.get_model("accounts", "RoleAssignment")._base_manager.filter(
        role="EVENT_ADMIN", starts_at__isnull=False
    ).update(starts_at=None)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0020_no_starter_no_stage_list")]

    operations = [migrations.RunPython(begin, migrations.RunPython.noop)]
