# Default Dictation preferences (Phase 3, v1.265.0): one row for each person
# who has saved what their New recording page starts with. A new table and
# nothing else: nobody has a row until they save one.

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0124_send_by_itself"),
    ]

    operations = [
        migrations.CreateModel(
            name="DictationPreferences",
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
                ("style", models.CharField(blank=True, default="", max_length=20)),
                ("memo", models.BooleanField(default=False)),
                ("updated", models.DateTimeField(default=django.utils.timezone.now)),
                (
                    "send_to",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="dictation_preferences",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
    ]
