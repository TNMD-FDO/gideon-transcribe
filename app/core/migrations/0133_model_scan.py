# The Model scan (v1.301.0): one row for the last scan, and one for each
# downloaded model file as the last scan found it. Two new tables and nothing
# else; no existing row is touched.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0132_kinds_offered"),
    ]

    operations = [
        migrations.CreateModel(
            name="ModelFile",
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
                ("path", models.CharField(max_length=700, unique=True)),
                ("root", models.CharField(db_index=True, max_length=20)),
                ("size", models.BigIntegerField(default=0)),
                ("sha256", models.CharField(blank=True, default="", max_length=64)),
                ("kind", models.CharField(blank=True, default="", max_length=20)),
                ("verdict", models.CharField(blank=True, default="", max_length=10)),
                ("names", models.JSONField(blank=True, default=list)),
                ("mismatch", models.BooleanField(default=False)),
                ("first_seen_at", models.DateTimeField()),
                ("changed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "ordering": ["path"],
            },
        ),
        migrations.CreateModel(
            name="ModelScanStatus",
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
                ("last_scan_at", models.DateTimeField(blank=True, null=True)),
                ("last_complete_at", models.DateTimeField(blank=True, null=True)),
                (
                    "last_trigger",
                    models.CharField(blank=True, default="", max_length=20),
                ),
                ("files", models.IntegerField(default=0)),
                ("failing", models.IntegerField(default=0)),
                ("to_read", models.IntegerField(default=0)),
                ("last_changes", models.IntegerField(default=0)),
                ("last_changes_expected", models.BooleanField(default=True)),
                ("unexpected_at", models.DateTimeField(blank=True, null=True)),
                ("unexpected_files", models.IntegerField(default=0)),
                ("unread", models.CharField(blank=True, default="", max_length=80)),
                (
                    "recorded",
                    models.CharField(blank=True, default="", max_length=80),
                ),
                ("beside_files", models.IntegerField(default=0)),
                ("beside_programs", models.IntegerField(default=0)),
                (
                    "expecting_root",
                    models.CharField(blank=True, default="", max_length=20),
                ),
                ("expecting_since", models.DateTimeField(blank=True, null=True)),
                ("overdue_said_on", models.DateField(blank=True, null=True)),
                ("watched_since", models.DateTimeField(blank=True, null=True)),
            ],
        ),
    ]
