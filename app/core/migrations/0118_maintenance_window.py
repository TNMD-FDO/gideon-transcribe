# Maintenance windows (Phase 13 chapter 6, v1.251.0): one row for each window
# an Admin schedules, with who scheduled it and how it ended. A new table and
# nothing else; no existing row is touched.

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0117_comparison_by_claim"),
    ]

    operations = [
        migrations.CreateModel(
            name="MaintenanceWindow",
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
                ("starts", models.DateTimeField()),
                ("ends", models.DateTimeField(db_index=True)),
                (
                    "message",
                    models.CharField(blank=True, default="", max_length=200),
                ),
                (
                    "scheduled_by_name",
                    models.CharField(blank=True, default="", max_length=150),
                ),
                (
                    "scheduled_at",
                    models.DateTimeField(default=django.utils.timezone.now),
                ),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                (
                    "cancelled_by_name",
                    models.CharField(blank=True, default="", max_length=150),
                ),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "closed_by_name",
                    models.CharField(blank=True, default="", max_length=150),
                ),
                (
                    "scheduled_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["starts"],
            },
        ),
    ]
