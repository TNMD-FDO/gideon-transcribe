"""What a Consumer may ask for, and everything the service refuses.

A submission is refused before any work starts, with a plain message and,
where the contract names one, a reason class. Nothing is silently ignored: a
request that does not mean what its sender thought is a bug in the sender, and
dropping part of it quietly hides that bug until somebody wonders why a result
looks wrong.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from service import errors
from service.detection import TASKS, TRANSCRIBE, TRANSLATE, TRANSLATE_IF_NEEDED
from service.recognising import COHERE_LANGUAGES

# The caps the contract fixes.
MAX_VOCABULARY_TERMS = 200
MAX_CONTEXT_CHARACTERS = 500

# Whisper's own language list, which is the whole of what may be named. A
# language Whisper does not cover cannot be offered by a Consumer either, which
# is why this list is here rather than in an application: it is a fact about
# the model.
WHISPER_LANGUAGES = frozenset(
    {
        "af",
        "am",
        "ar",
        "as",
        "az",
        "ba",
        "be",
        "bg",
        "bn",
        "bo",
        "br",
        "bs",
        "ca",
        "cs",
        "cy",
        "da",
        "de",
        "el",
        "en",
        "es",
        "et",
        "eu",
        "fa",
        "fi",
        "fo",
        "fr",
        "gl",
        "gu",
        "ha",
        "haw",
        "he",
        "hi",
        "hr",
        "ht",
        "hu",
        "hy",
        "id",
        "is",
        "it",
        "ja",
        "jw",
        "ka",
        "kk",
        "km",
        "kn",
        "ko",
        "la",
        "lb",
        "ln",
        "lo",
        "lt",
        "lv",
        "mg",
        "mi",
        "mk",
        "ml",
        "mn",
        "mr",
        "ms",
        "mt",
        "my",
        "ne",
        "nl",
        "nn",
        "no",
        "oc",
        "pa",
        "pl",
        "ps",
        "pt",
        "ro",
        "ru",
        "sa",
        "sd",
        "si",
        "sk",
        "sl",
        "sn",
        "so",
        "sq",
        "sr",
        "su",
        "sv",
        "sw",
        "ta",
        "te",
        "tg",
        "th",
        "tk",
        "tl",
        "tr",
        "tt",
        "uk",
        "ur",
        "uz",
        "vi",
        "yi",
        "yo",
        "yue",
        "zh",
    }
)


FIELDS = {
    "task",
    "translate_if_mixed",
    "language",
    "model",
    "diarize",
    "speakers",
    "vocabulary",
    "context",
    "return_speaker_embeddings",
    "client_reference",
    "priority",
    "diarizer",
    "fit_words_over_whole",
    "recogniser",
    "second_reading",
    "side_levels",
}

# Which model writes the words (Phase 1 chapter 7, ADR 0025; service 0.8.0):
# Whisper in this image, Qwen3-ASR in the service's own recogniser
# container, or (ADR 0035, service 0.13.0) Cohere Transcribe in a container
# of its own.
WHISPER = "whisper"
QWEN3_ASR = "qwen3-asr"
COHERE_TRANSCRIBE = "cohere-transcribe"
RECOGNISERS = (WHISPER, QWEN3_ASR, COHERE_TRANSCRIBE)
# The two that write the speech in its own language and never English.
AS_SPOKEN = (QWEN3_ASR, COHERE_TRANSCRIBE)

# Which model tells voices apart: Nemotron 3 Diarization in the service's own
# diarizer container (Phase 5 chapter 4). Until service 0.9.0 the pyannote
# pipeline was a second choice; it was taken out with its gated model and
# its token (the app's ADR 0033). The field stays, with one value, and the
# old value is refused by name so a Consumer that sends it is told why.
NEMOTRON = "nemotron"
PYANNOTE = "pyannote"
DIARIZERS = (NEMOTRON,)

# The diarize-only task (service 0.4.0): who spoke when over the whole file
# and no words, for a Consumer that transcribed the file in pieces and needs
# one set of speakers across them. It implies diarize; the diarizer rules
# are the same as for a transcription with speakers.
DIARIZE = "diarize"


@dataclass(frozen=True)
class Submission:
    """A request that has been read and found sound."""

    task: str = TRANSCRIBE
    translate_if_mixed: bool = False
    language: str | None = None
    model: str = "large-v3"
    diarize: bool = False
    vocabulary: tuple[str, ...] = ()
    context: str = ""
    return_speaker_embeddings: bool = False
    client_reference: str | None = None
    # 0 to 100; higher runs first, equal priorities in arrival order.
    priority: int = 0
    # nemotron, the only one from service 0.9.0; meaningful with diarize.
    diarizer: str = NEMOTRON
    # The words fitted over the whole file (service 0.7.0), for a Consumer
    # re-reading a short window; refused over FIT_WHOLE_MAX_SECONDS at submit.
    fit_words_over_whole: bool = False
    # whisper or qwen3-asr (service 0.8.0); under qwen3-asr nothing that
    # asks for English, and no fitting, which is Whisper's path.
    recogniser: str = WHISPER
    # The thin pieces read again and checked (service 0.11.0), under
    # qwen3-asr only; off unless asked.
    second_reading: bool = False
    # How loud the prepared audio is, step by step, reported with the result
    # (service 0.13.0): for a Consumer that holds both Sides of a call.
    side_levels: bool = False

    def as_json(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "translate_if_mixed": self.translate_if_mixed,
            "language": self.language,
            "model": self.model,
            "diarize": self.diarize,
            # Refused whenever given (service 0.9.0); echoed as nothing, so
            # the stored request keeps the shape every result has had.
            "speakers": None,
            "vocabulary": list(self.vocabulary),
            "context": self.context,
            "return_speaker_embeddings": self.return_speaker_embeddings,
            "client_reference": self.client_reference,
            "priority": self.priority,
            "diarizer": self.diarizer,
            "fit_words_over_whole": self.fit_words_over_whole,
            "recogniser": self.recogniser,
            "second_reading": self.second_reading,
            "side_levels": self.side_levels,
        }


def _boolean(body: dict[str, Any], name: str, default: bool) -> bool:
    value = body.get(name, default)
    if not isinstance(value, bool):
        raise errors.invalid(f"{name} must be true or false")
    return value


def _vocabulary(body: dict[str, Any]) -> tuple[str, ...]:
    raw = body.get("vocabulary") or []
    if not isinstance(raw, list) or any(not isinstance(term, str) for term in raw):
        raise errors.invalid("vocabulary must be a list of words")
    if len(raw) > MAX_VOCABULARY_TERMS:
        raise errors.invalid(
            f"vocabulary holds {len(raw)} terms, and the most is {MAX_VOCABULARY_TERMS}"
        )
    return tuple(raw)


def _context(body: dict[str, Any]) -> str:
    raw = body.get("context") or ""
    if not isinstance(raw, str):
        raise errors.invalid("context must be one line of text")
    if len(raw) > MAX_CONTEXT_CHARACTERS:
        raise errors.invalid(
            f"context is {len(raw)} characters, and the most is "
            f"{MAX_CONTEXT_CHARACTERS}"
        )
    if "\n" in raw or "\r" in raw:
        raise errors.invalid("context must be one line, with no line breaks in it")
    return raw


def read(body: Any, models: tuple[str, ...]) -> Submission:
    """Read a request body, or refuse it.

    `models` is the allow-list from models.yaml. A model outside it is refused
    here rather than discovered when a job reaches the card.
    """
    if not isinstance(body, dict):
        raise errors.invalid("the request part must be a JSON object")

    unknown = sorted(set(body) - FIELDS)
    if unknown:
        raise errors.invalid(
            f"unknown field {unknown[0]!r}. The fields are: {', '.join(sorted(FIELDS))}"
        )

    task = body.get("task", TRANSCRIBE)
    if task not in (*TASKS, DIARIZE):
        raise errors.invalid(f"task must be one of: {', '.join((*TASKS, DIARIZE))}")

    language = body.get("language") or None
    if language is not None and (
        not isinstance(language, str) or language not in WHISPER_LANGUAGES
    ):
        raise errors.invalid(
            f"{language!r} is not a language this model knows. Leave language "
            "out to have it detected"
        )

    model = body.get("model") or models[0]
    if model not in models:
        raise errors.invalid(f"model must be one of: {', '.join(models)}")

    diarize = True if task == DIARIZE else _boolean(body, "diarize", False)
    embeddings = _boolean(body, "return_speaker_embeddings", False)
    if embeddings and not diarize:
        raise errors.invalid(
            "return_speaker_embeddings was asked for without diarize. There are "
            "no speakers to describe unless they are being separated"
        )
    diarizer = body.get("diarizer") or NEMOTRON
    if diarizer == PYANNOTE:
        raise errors.invalid(
            "diarizer pyannote was taken out of the service in 0.9.0. The "
            "diarizer is nemotron; leave the field out or send nemotron"
        )
    if diarizer not in DIARIZERS:
        raise errors.invalid(f"diarizer must be: {', '.join(DIARIZERS)}")
    # Nemotron takes no speaker count and returns no vectors: a Consumer that
    # asks for either has a bug, and is told so rather than humoured. A hint
    # without diarize is the older refusal, which says the nearer fault.
    if body.get("speakers") not in (None, {}, ""):
        if not diarize:
            raise errors.invalid(
                "speakers was given without diarize. A speaker-count hint only "
                "means something when speakers are being separated"
            )
        raise errors.hint_not_supported()
    if embeddings:
        raise errors.embeddings_not_supported()

    fit_whole = _boolean(body, "fit_words_over_whole", False)
    if fit_whole and task == DIARIZE:
        raise errors.invalid(
            "fit_words_over_whole was asked for with task diarize, which writes "
            "no words to fit"
        )
    recogniser = body.get("recogniser") or WHISPER
    if recogniser not in RECOGNISERS:
        raise errors.invalid(f"recogniser must be one of: {', '.join(RECOGNISERS)}")
    translate_if_mixed = _boolean(body, "translate_if_mixed", False)
    if recogniser in AS_SPOKEN:
        # Qwen3-ASR and Cohere Transcribe write the speech in its own
        # language and never English (ADR 0026 has the Consumer translate
        # afterwards), and the fitting over the whole file is Whisper's
        # path. A Consumer that asks for either with one of them has a bug,
        # and is told so rather than humoured.
        if task in (TRANSLATE, TRANSLATE_IF_NEEDED):
            raise errors.recogniser_cannot_translate(f"task {task}", recogniser)
        if translate_if_mixed:
            raise errors.recogniser_cannot_translate("translate_if_mixed", recogniser)
        if fit_whole:
            raise errors.invalid(
                f"fit_words_over_whole was asked for with recogniser {recogniser}, "
                "which times every word itself; the fitting is the whisper "
                "recogniser's"
            )
    if (
        recogniser == COHERE_TRANSCRIBE
        and language is not None
        and language not in COHERE_LANGUAGES
    ):
        # The model's card lists fourteen languages (ADR 0035). A Consumer
        # that knows the language sends any other to Whisper itself; one
        # that leaves the language out has the service decide.
        raise errors.invalid(
            f"{language!r} is not a language the cohere-transcribe recogniser "
            f"knows ({', '.join(COHERE_LANGUAGES)}). Send it with the whisper "
            "recogniser, or leave language out to have it detected"
        )
    second_reading = _boolean(body, "second_reading", False)
    if second_reading and (recogniser != QWEN3_ASR or task == DIARIZE):
        raise errors.invalid(
            "second_reading was asked for without recogniser qwen3-asr. It "
            "reads again the pieces that recogniser wrote little of; the "
            "whisper recogniser and task diarize have none"
        )
    side_levels = _boolean(body, "side_levels", False)
    if side_levels and (recogniser != COHERE_TRANSCRIBE or task == DIARIZE):
        raise errors.invalid(
            "side_levels was asked for without recogniser cohere-transcribe. "
            "The levels are reported for a call's Side that recogniser wrote; "
            "the other recognisers and task diarize report none"
        )
    reference = body.get("client_reference")
    if reference is not None and not isinstance(reference, str):
        raise errors.invalid("client_reference must be text")

    priority = body.get("priority", 0)
    if isinstance(priority, bool) or not isinstance(priority, int):
        raise errors.invalid("priority must be a whole number from 0 to 100")
    if not 0 <= priority <= 100:
        raise errors.invalid("priority must be a whole number from 0 to 100")

    return Submission(
        task=task,
        translate_if_mixed=translate_if_mixed,
        language=language,
        model=model,
        diarize=diarize,
        vocabulary=_vocabulary(body),
        context=_context(body),
        return_speaker_embeddings=embeddings,
        client_reference=reference,
        priority=priority,
        diarizer=diarizer,
        fit_words_over_whole=fit_whole,
        recogniser=recogniser,
        second_reading=second_reading,
        side_levels=side_levels,
    )
