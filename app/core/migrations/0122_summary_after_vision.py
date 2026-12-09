# A summary that follows an Admin's Enrich now (Phase 9 chapter 5, v1.261.0).
# One column on the Summary says an Admin's Enrich now took it along, so it is
# written as soon as its video's vision ends and not in the night's turn.
# Nothing is rewritten: it starts False, and the summaries already waiting
# for tonight stay the night's.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0121_proposals_wait_again"),
    ]

    operations = [
        migrations.AddField(
            model_name="summary",
            name="after_vision",
            field=models.BooleanField(default=False),
        ),
    ]
