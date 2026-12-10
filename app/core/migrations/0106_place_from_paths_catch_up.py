# The catch-up of Phase 12 chapter 6 (v1.197.0): a camera whose path file
# can place it on the case's clock and which nothing has placed takes its
# clock now, once. The files added before a path file could place anything
# (v1.188.0) had stood as not on the clock; the body cameras the name's
# minute now places join them. Nothing a person chose is touched. No schema
# change; the reverse does nothing, since a placement is a row like any
# other and stands.

from django.db import migrations, transaction


def place_from_paths(apps, schema_editor):
    # The app's own code, with the live models: this was the last migration
    # when it was written, so the tables were as the code expected. A failure
    # in one file is logged and the rest go on; the migration never fails the
    # upgrade.
    #
    # Mended in v1.263.0. A later migration (0123) gives the Recording a
    # column the live model reads, so on a database built from nothing this
    # call fails; without a savepoint that failure left the whole migration's
    # transaction broken and no database could be built at all. A database
    # with no recordings has nothing to catch up and is left alone; any other
    # runs inside a savepoint, as the later catch-ups do (0110 onward).
    if not apps.get_model("core", "Recording").objects.exists():
        return
    try:
        from core import camera_paths

        with transaction.atomic():
            camera_paths.catch_up_placements()
    except Exception:  # noqa: BLE001 - the catch-up is a courtesy, not the schema
        import logging

        logging.getLogger(__name__).exception("the path-file catch-up did not finish")


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0105_waiting_path_file"),
    ]

    operations = [
        migrations.RunPython(place_from_paths, migrations.RunPython.noop),
    ]
