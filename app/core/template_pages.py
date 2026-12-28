"""The Templates page of the Panel: the AI assistant's editable instructions.

Ground rules, Chat and Speaker suggestions are prompt templates, plain text
with Reset to default and a version that rises by one on every save. Summary
templates have a name, a one-line description, the instruction text, Enabled
and Default; exactly one Default exists among the Enabled; the built-in
Standard summary is editable and resettable but never deleted. All of it
applies at once, outside the tray, and each act writes an audit row naming
the template and its new version or flag, never the text.

From v1.281.0 each template is folded to one line on the page, with an
"edited" mark when its wording is no longer the shipped one, and a save comes
back to the page with that template open and in view.
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core import assistant, audit, cases, prompts, settings_store
from core.assistant import PromptTemplate, SummaryTemplate
from core.panel import admins_only, furniture

PAGE = "panel-templates"


def _row(request, event: str, **details) -> None:
    audit.write(
        audit.Category.ADMIN,
        event,
        actor=request.user,
        request=request,
        object_type="template",
        **details,
    )


def _types_offered(template=None) -> list[dict]:
    """The Recording types a template may be for: the setting's list, plus any
    the template still names that the list no longer has, marked so."""
    listed = cases.recording_types()
    held = list(getattr(template, "recording_types", None) or [])
    rows = [{"name": one, "ticked": one in held, "gone": False} for one in listed]
    for one in held:
        if one not in listed:
            rows.append({"name": one, "ticked": True, "gone": True})
    return rows


def _types_from(request) -> list[str]:
    """The ticked types, as the setting names them, plus any the page could
    only show greyed (a type no longer listed keeps its place)."""
    listed = cases.recording_types()
    wanted = [one.strip() for one in request.POST.getlist("types") if one.strip()]
    kept = [one for one in listed if one in wanted]
    kept += [one for one in wanted if one not in listed]
    return kept[:40]


# The three lists of starter questions. The incident chat's joined in
# v1.315.0: it had shipped with two questions that no page could edit.
STARTERS = ("chat_starters", "case_chat_starters", "incident_chat_starters")

# "Offer on the New recording page for" (v1.295.0): the two ticks on every
# Summary template, by what a person records there.
OFFERED_NAMES = {"meeting": "a meeting", "dictation": "a dictation"}


def _offered(row: SummaryTemplate | None = None) -> list[dict]:
    ticked = set(row.offered_for or []) if row is not None else set()
    return [
        {"key": key, "name": OFFERED_NAMES[key], "ticked": key in ticked}
        for key in assistant.OFFERED_FOR
    ]


def _offered_line(row: SummaryTemplate) -> str:
    """What the Offered pill says when pointed at; empty when not offered."""
    names = [
        OFFERED_NAMES[key]
        for key in assistant.OFFERED_FOR
        if key in (row.offered_for or [])
    ]
    if not names:
        return ""
    return "Offered on the New recording page for " + " and ".join(names)


def _offered_from(request: HttpRequest) -> list[str]:
    asked = set(request.POST.getlist("offered"))
    return [key for key in assistant.OFFERED_FOR if key in asked]


def _same_words(one: str, other: str) -> bool:
    """Whether two wordings are the same to a reader: a browser sends a box's
    line ends its own way and a save trims the ends, and neither is an edit."""
    return one.replace("\r\n", "\n").strip() == other.replace("\r\n", "\n").strip()


def _back_to(anchor: str = "") -> HttpResponse:
    """Back to the page, at the template just acted on: the page's script
    opens the fold the address names (v1.281.0)."""
    return redirect(reverse(PAGE) + (f"#{anchor}" if anchor else ""))


@admins_only
def templates(request: HttpRequest) -> HttpResponse:
    SummaryTemplate.shipped()
    # Each template with where it sits on the page and whether its wording is
    # still the shipped one (v1.281.0): the line it folds to and the "On this
    # page" list both say "edited" when it is not.
    prompt_rows = []
    for key in PromptTemplate.DEFAULTS:
        row = PromptTemplate.named(key)
        prompt_rows.append(
            {
                "row": row,
                "anchor": f"tpl-{key}",
                "edited": not _same_words(row.text, row.default_text),
            }
        )
    starter_rows = [
        {
            "known": settings_store.definition(key),
            "anchor": f"tpl-{key}",
            "edited": not settings_store.is_at_default(key),
            "text": settings_store.get(key) or "",
            # Reset to default only where a list ships with questions.
            "resettable": bool(settings_store.definition(key).default),
        }
        for key in STARTERS
    ]
    summary_rows = [
        {
            "row": one,
            "types": _types_offered(one),
            "offered": _offered(one),
            "offered_line": _offered_line(one),
            "anchor": f"tpl-{one.pk}",
            "edited": one.built_in
            and bool(one.shipped_text)
            and not _same_words(one.text, one.shipped_text),
        }
        for one in SummaryTemplate.objects.all()
    ]
    return render(
        request,
        "panel/templates.html",
        {
            **furniture(request, PAGE),
            "here": PAGE,
            "prompt_templates": prompt_rows,
            "summary_templates": summary_rows,
            "types_for_new": _types_offered(),
            "offered_for_new": _offered(),
            "folder_management": cases.folder_management_on(),
            "standard_text": prompts.STANDARD_SUMMARY,
            # The starter questions, three lists, edited here like the templates.
            "starters": starter_rows,
        },
    )


@admins_only
@require_POST
def starter_questions(request: HttpRequest, key: str) -> HttpResponse:
    """One list of starter questions saved, at once, with the ordinary Setting row."""
    if key not in STARTERS:
        return _back_to()
    known = settings_store.definition(key)
    was = settings_store.shown(key)
    if request.POST.get("action") == "reset" and known.default:
        # The list as it ships (v1.315.0), for the one that ships with any.
        text = known.default
    else:
        text = "\n".join(
            line.strip()
            for line in request.POST.get("text", "").splitlines()
            if line.strip()
        )
    settings_store.set_to(key, text)
    audit.write(
        audit.Category.ADMIN,
        "Setting changed",
        actor=request.user,
        request=request,
        object_type="setting",
        object_id=key,
        object_label=known.name,
        was=was,
        now=settings_store.shown(key),
        note="from the Templates page",
    )
    return _back_to(f"tpl-{key}")


@admins_only
@require_POST
def prompt_template(request: HttpRequest, key: str) -> HttpResponse:
    if key not in PromptTemplate.DEFAULTS:
        return _back_to()
    row = PromptTemplate.named(key)
    if request.POST.get("action") == "reset":
        row.reset()
        _row(
            request,
            "template reset",
            object_id=key,
            object_label=row.name,
            version=row.version,
        )
    else:
        text = request.POST.get("text", "").strip()
        if text and text != row.text:
            row.save_text(text)
            _row(
                request,
                "template saved",
                object_id=key,
                object_label=row.name,
                version=row.version,
            )
    return _back_to(f"tpl-{key}")


@admins_only
@require_POST
def add_summary_template(request: HttpRequest) -> HttpResponse:
    name = request.POST.get("name", "").strip()[:80]
    text = request.POST.get("text", "").strip()
    if name and text:
        row = SummaryTemplate.objects.create(
            name=name,
            description=request.POST.get("description", "").strip()[:200],
            text=text,
            recording_types=_types_from(request),
            offered_for=_offered_from(request),
        )
        _row(
            request,
            "summary template added",
            object_id=row.pk,
            object_label=row.name,
            version=1,
            types=row.recording_types,
            offered=row.offered_for,
        )
        return _back_to(f"tpl-{row.pk}")
    return _back_to("tpl-add")


@admins_only
@require_POST
def summary_template(request: HttpRequest, template_id) -> HttpResponse:
    row = get_object_or_404(SummaryTemplate, pk=template_id)
    action = request.POST.get("action", "save")
    if action == "delete" and not row.built_in:
        name = row.name
        was_default = row.is_default
        row.delete()
        _row(
            request,
            "summary template deleted",
            object_id=template_id,
            object_label=name,
        )
        if was_default:
            SummaryTemplate.the_default()
        return _back_to("part-summary")
    elif action == "default":
        row.make_default()
        _row(
            request,
            "summary template made default",
            object_id=row.pk,
            object_label=row.name,
        )
    elif action == "enable":
        row.enabled = True
        row.save(update_fields=["enabled"])
        _row(
            request, "summary template enabled", object_id=row.pk, object_label=row.name
        )
    elif action == "disable":
        if row.is_default:
            # The Default must stay among the Enabled; the built-in one takes over.
            row.is_default = False
        row.enabled = False
        row.save(update_fields=["enabled", "is_default"])
        SummaryTemplate.the_default()
        _row(
            request,
            "summary template disabled",
            object_id=row.pk,
            object_label=row.name,
        )
    elif action == "reset" and row.built_in and row.shipped_text:
        row.reset()
        _row(
            request,
            "summary template reset",
            object_id=row.pk,
            object_label=row.name,
            version=row.version,
        )
    else:
        name = request.POST.get("name", "").strip()[:80]
        description = request.POST.get("description", "").strip()[:200]
        text = request.POST.get("text", "").strip()
        changed = False
        # A built-in template's name is the office's to change too
        # (v1.295.0): it is what people read on the New recording page.
        if name and name != row.name:
            row.name = name
            changed = True
        if description != row.description:
            row.description = description
            changed = True
        types = _types_from(request)
        if types != list(row.recording_types or []):
            row.recording_types = types
            changed = True
        offered = _offered_from(request)
        if offered != list(row.offered_for or []):
            row.offered_for = offered
            changed = True
        if changed:
            row.save(
                update_fields=["name", "description", "recording_types", "offered_for"]
            )
        if text and text != row.text:
            row.save_text(text)
            changed = True
        if changed:
            _row(
                request,
                "summary template saved",
                object_id=row.pk,
                object_label=row.name,
                version=row.version,
                types=row.recording_types,
                offered=row.offered_for,
            )
    return _back_to(f"tpl-{row.pk}")
