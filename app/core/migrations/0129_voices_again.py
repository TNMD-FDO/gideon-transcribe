# Listen again (v1.283.0; Phase 5 chapter 2, "The voice listens again after a
# correction"). One column on a Transcript: the Speakers whose lines a person
# moved and whom the voice step is to read again, and what the last listening
# did, as names and counts. Never a vector. Empty on every Transcript there
# is today; nothing is filled in for the past.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0128_segment_doubt"),
    ]

    operations = [
        migrations.AddField(
            model_name="transcript",
            name="voices_again",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
