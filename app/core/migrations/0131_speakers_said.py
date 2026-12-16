# What people have said about the app's labels (v1.286.0; Phase 5 chapter 3,
# "Manage speakers, line by line"). One column on a Transcript: the Speakers
# somebody heard and could not place, and whom a label is not. Empty on every
# Transcript there is today; nothing is filled in for the past.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0130_segment_checked"),
    ]

    operations = [
        migrations.AddField(
            model_name="transcript",
            name="speakers_said",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
