# Every name teaches a voice (v1.318.0; Phase 5 chapter 2; ADR 0021 noted
# 2026-12-28). Two places to keep what the voice step now hears on every
# Recording in a Case, whatever its type:
#
# - on the Transcript, one vector per Speaker label where no run of the
#   Speaker check keeps them, and the stamp that says the whole recording
#   was listened to;
# - on the Case, how far the Catch-up has come, as counts.
#
# Both start empty, so nothing is moved. An empty stamp is what makes the
# Catch-up begin by itself after this upgrade: every Recording in a Case
# reads as not yet listened to, and is listened to once, behind the app's
# own work.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0138_one_vision_switch"),
    ]

    operations = [
        migrations.AddField(
            model_name="transcript",
            name="kept_voices",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="case",
            name="voice_catch_up",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
