# Why a Translation run left lines out (Phase 1 chapter 7, v1.256.0). One
# column on the run holds a count for each reason its missing lines were last
# left out of the engine's answers, so the pages can say why in plain words.
# Nothing is rewritten: it starts empty, and the runs already made keep their
# count of missing lines without a reason.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0119_comparison_carried"),
    ]

    operations = [
        migrations.AddField(
            model_name="translation",
            name="left_why",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
