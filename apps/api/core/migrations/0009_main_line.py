"""The main line is "Media and Broadcasting"; simulation and management move into the purpose."""

from django.db import migrations, models

# The first texts of 0004 and 0005 and the ones that take their place.
TEXTS = {
    "platform_line_en": (
        "Digital Event Simulation & Management Platform",
        "Media and Broadcasting",
    ),
    "platform_line_hi": (
        "डिजिटल इवेंट सिमुलेशन एवं प्रबंधन मंच",
        "मीडिया एवं प्रसारण",
    ),
    "purpose_en": (
        "This is a digital simulation and management platform for our community events. We keep the entries, draws, schedules, scores and results in one place, so that every event runs smoothly. The platform does not decide anything about an event. That is up to the event organizer.",  # noqa: E501
        "We show our community events to everybody: news, photos, live scores and results. This is also a digital simulation and management platform for these events. We keep the entries, draws, schedules, scores and results in one place, so that every event runs smoothly. The platform does not decide anything about an event. That is up to the event organizer.",  # noqa: E501
    ),
    "purpose_hi": (
        "यह हमारे सामुदायिक आयोजनों का डिजिटल सिमुलेशन एवं प्रबंधन मंच है। हम प्रविष्टियाँ, ड्रॉ, समय-सारणी, स्कोर और परिणाम एक ही जगह रखते हैं, ताकि हर आयोजन सुचारु रूप से चले। यह मंच आयोजन से जुड़ा कोई निर्णय नहीं करता। वे निर्णय आयोजक करते हैं।",  # noqa: E501
        "हम अपने सामुदायिक आयोजन सब तक पहुँचाते हैं: समाचार, फ़ोटो, लाइव स्कोर और परिणाम। यह इन आयोजनों का डिजिटल सिमुलेशन एवं प्रबंधन मंच भी है। हम प्रविष्टियाँ, ड्रॉ, समय-सारणी, स्कोर और परिणाम एक ही जगह रखते हैं, ताकि हर आयोजन सुचारु रूप से चले। यह मंच आयोजन से जुड़ा कोई निर्णय नहीं करता। वे निर्णय आयोजक करते हैं।",  # noqa: E501
    ),
}


def forward(apps, schema_editor):  # noqa: ANN001, ANN201
    """Only the first texts change. What an admin wrote stays."""
    sites = apps.get_model("core", "SiteSettings").objects
    for field, (old, new) in TEXTS.items():
        sites.filter(**{field: old}).update(**{field: new})


class Migration(migrations.Migration):
    dependencies = [("core", "0008_coverage_always")]

    operations = [
        migrations.AlterField(
            model_name="sitesettings",
            name="platform_line_en",
            field=models.CharField(blank=True, default=TEXTS["platform_line_en"][1], max_length=120),
        ),
        migrations.AlterField(
            model_name="sitesettings",
            name="platform_line_hi",
            field=models.CharField(blank=True, default=TEXTS["platform_line_hi"][1], max_length=120),
        ),
        migrations.AlterField(
            model_name="sitesettings",
            name="purpose_en",
            field=models.TextField(blank=True, default=TEXTS["purpose_en"][1]),
        ),
        migrations.AlterField(
            model_name="sitesettings",
            name="purpose_hi",
            field=models.TextField(blank=True, default=TEXTS["purpose_hi"][1]),
        ),
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
