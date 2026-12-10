# Folders under Recorded here, and Recorded here's own keep period (Phase 3,
# v1.266.0). A new table of Folders (a person's own names for groups of
# their recordings), a column on the Recording and on the preferences for
# the Folder chosen, and one step of data: the new setting "Recorded here:
# kept for" starts at whatever the office's Retention period is now, so
# nothing is deleted sooner or later because of the upgrade. An office that
# never moved the Retention period needs no row: both start at 30 days.

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def start_at_the_retention_period(apps, schema_editor):
    Setting = apps.get_model("core", "Setting")
    stored = Setting.objects.filter(key="retention_days").first()
    if stored is None or stored.value is None:
        return
    if Setting.objects.filter(key="recorded_here_days").exists():
        return
    Setting.objects.create(key="recorded_here_days", value=stored.value, text="")


def nothing(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0125_dictation_preferences"),
    ]

    operations = [
        migrations.CreateModel(
            name="RecordingFolder",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=40)),
                ("created", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="recording_folders",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["name", "pk"],
            },
        ),
        migrations.AddField(
            model_name="recording",
            name="sort_folder",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="recordings",
                to="core.recordingfolder",
            ),
        ),
        migrations.AddField(
            model_name="dictationpreferences",
            name="folder",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="core.recordingfolder",
            ),
        ),
        migrations.RunPython(start_at_the_retention_period, nothing),
    ]
