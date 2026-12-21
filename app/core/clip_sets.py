"""Sets: a name the members of a Case give to some of its Clips.

Phase 13 chapter 13 (v1.308.0). A Set says which Clips a person means to use
together ("For the motion hearing"); it moves nothing. A Clip can be in
several Sets or in none, a Set belongs to one Case, and it exists while a
Clip is in it: there is nothing to tidy, because a Set whose last Clip is
taken out or deleted is not shown and is removed at the next change. Every
member of the Case sees the same Sets and changes them; nobody else does.
No audit row is written for one, as a Clip's rename writes none.
"""

from __future__ import annotations

import uuid

from django.db import models
from django.db.models.functions import Lower

# A name is a pill on a row, and the Sets of a Case are one row above the
# find box (the chapter fixes both in code, not in settings).
NAME_MOST = 40
SETS_MOST = 60

NOT_THEIRS = "Only the people this case belongs to may put clips in sets."
NO_NAME = "A set needs a name."
TOO_MANY = f"A case holds {SETS_MOST} sets at most."
GONE = "One of those clips is no longer in this case."


class ClipSet(models.Model):
    """One name in one Case, and the Clips it is on."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(
        "core.Case", on_delete=models.CASCADE, related_name="clip_sets"
    )
    name = models.CharField(max_length=NAME_MOST)
    clips = models.ManyToManyField("core.Clip", related_name="sets", blank=True)
    # Who first used the name. The Set is the Case's, so it stays when they go.
    user = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [Lower("name")]
        constraints = [
            # One name to a Case, whatever the capitals.
            models.UniqueConstraint(
                "case", Lower("name"), name="one_clip_set_name_per_case"
            )
        ]

    def __str__(self) -> str:
        return self.name


def clean_name(typed) -> str:
    """A name as it is kept: spaces evened out, 40 characters at most."""
    return " ".join(str(typed or "").split())[:NAME_MOST].strip()


def of_case(case) -> list:
    """The Case's Sets that have a Clip, by name: id, name and how many."""
    found = (
        case.clip_sets.annotate(held=models.Count("clips"))
        .filter(held__gt=0)
        .order_by(Lower("name"))
    )
    return [{"id": str(one.pk), "name": one.name, "count": one.held} for one in found]


def by_clip(case) -> dict:
    """Each Clip's id to the ids of the Sets it is in. One query."""
    out: dict = {}
    pairs = ClipSet.clips.through.objects.filter(clipset__case=case).values_list(
        "clip_id", "clipset_id"
    )
    for clip_id, set_id in pairs:
        out.setdefault(str(clip_id), []).append(str(set_id))
    return out


def standing(case) -> dict:
    """Everything a page needs to draw the Case's Sets: the Sets, and which
    each Clip is in, in the Sets' own order."""
    sets = of_case(case)
    order = {one["id"]: place for place, one in enumerate(sets)}
    clips = {
        clip_id: sorted((one for one in held if one in order), key=order.get)
        for clip_id, held in by_clip(case).items()
    }
    return {"sets": sets, "clips": {key: held for key, held in clips.items() if held}}


def names_by_clip(case) -> dict:
    """Each Clip's id to the names of its Sets, in order: what a row that
    only reads them shows (the Rail's page, the Preservation copy)."""
    told = standing(case)
    names = {one["id"]: one["name"] for one in told["sets"]}
    return {
        clip_id: [names[one] for one in held] for clip_id, held in told["clips"].items()
    }


def change(case, person, clip_ids: list, add: list, remove: list) -> str:
    """Put these Clips of the Case in the Sets named in `add` (made if new,
    matched whatever the capitals) and take them out of the Sets whose ids
    are in `remove`. Returns a plain problem, or nothing when it was done.
    Nothing is changed when there is a problem."""
    from django.db import transaction

    from core.clips import Clip

    wanted = []
    for one in clip_ids:
        try:
            wanted.append(uuid.UUID(str(one)))
        except ValueError:
            return GONE
    wanted = list(dict.fromkeys(wanted))
    clips = list(Clip.objects.filter(pk__in=wanted, recording__case=case))
    if not wanted or len(clips) != len(wanted):
        return GONE

    names = []
    for typed in add:
        name = clean_name(typed)
        if not name:
            return NO_NAME
        names.append(name)
    leaving = []
    for one in remove:
        try:
            leaving.append(uuid.UUID(str(one)))
        except ValueError:
            continue

    with transaction.atomic():
        for name in names:
            found = case.clip_sets.filter(name__iexact=name).first()
            if found is None:
                if len(of_case(case)) >= SETS_MOST:
                    transaction.set_rollback(True)
                    return TOO_MANY
                found = ClipSet.objects.create(case=case, name=name, user=person)
            found.clips.add(*clips)
        for found in case.clip_sets.filter(pk__in=leaving):
            found.clips.remove(*clips)
        tidy(case)
    return ""


def tidy(case) -> None:
    """Remove the Case's Sets that no Clip is in."""
    case.clip_sets.annotate(held=models.Count("clips")).filter(held=0).delete()
