# Lines handed back as spoken (v1.320.3; Phase 1 chapter 7, "Translation
# from the words as spoken"). Until this Release the translation run took any
# English that was not empty and not far too long. On the office's server the
# language model handed a whole window of lines back in the language spoken,
# and the run took them as English and said every line was written.
#
# From this Release a run asks again for such a line. This step is for the
# Recordings translated before it: one run is queued for every Transcript
# whose English holds a line of three words or more that is the same as its
# words as spoken. No line is changed here. The run opens those lines again
# itself, once the language model is there to ask, and the minute sweep
# starts it as it starts any run left queued without a task.
#
# No column is added or changed; only rows of the runs' table are written.

from django.db import migrations

SAME_LEAST_WORDS = 3
LIVE = ("queued", "running")


def _words(text):
    return len("".join(ch if ch.isalpha() else " " for ch in (text or "")).split())


def _handed_back(spoken, english):
    same = (english or "").strip().casefold() == (spoken or "").strip().casefold()
    return same and _words(spoken) >= SAME_LEAST_WORDS


def queue_the_runs(apps, schema_editor):
    Segment = apps.get_model("core", "Segment")
    Translation = apps.get_model("core", "Translation")
    found: dict = {}
    rows = (
        Segment.objects.exclude(english="")
        .filter(same_as_other_side=False)
        .exclude(language__istartswith="en")
        .values_list("transcript_id", "text", "english")
        .iterator()
    )
    for transcript_id, text, english in rows:
        if _handed_back(text, english):
            found[transcript_id] = found.get(transcript_id, 0) + 1
    for transcript_id, lines in found.items():
        if Translation.objects.filter(
            transcript_id=transcript_id, state__in=LIVE
        ).exists():
            continue
        Translation.objects.create(
            transcript_id=transcript_id, state="queued", how="mended", lines=lines
        )


def nothing(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0139_every_name_teaches_a_voice"),
    ]

    operations = [
        migrations.RunPython(queue_the_runs, nothing),
    ]
