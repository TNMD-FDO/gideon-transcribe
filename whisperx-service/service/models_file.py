"""models.yaml: the allow-list, the pins, and what is in the model folder."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MODELS_FILE = Path(__file__).resolve().parent.parent / "models.yaml"


@dataclass(frozen=True)
class Model:
    name: str
    repository: str
    revision: str | None
    licence: str
    default: bool = False
    # The one file to fetch, for a repository that carries more than its
    # weights (the voices model's sample WAVs are not wanted).
    file: str = ""


class Models:
    """What may be asked for, and whether it is already on the server."""

    def __init__(
        self,
        models: list[Model],
        diarizer: Model | None = None,
        voices: Model | None = None,
        recogniser: dict[str, Model] | None = None,
        cohere: Model | None = None,
    ) -> None:
        self.models = models
        # Nemotron 3 Diarization, served by the diarizer container (Phase 5
        # chapter 4); None for a models file from before it.
        self.diarizer = diarizer
        # TitaNet-large, the voices, in the same container (ADR 0021).
        self.voices = voices
        # Qwen3-ASR and its forced aligner, served by the recogniser container
        # (ADR 0025): "asr" and "aligner"; empty for a file from before it.
        self.recogniser = recogniser or {}
        # Cohere Transcribe 2.0, served by a container of its own (ADR
        # 0035); None for a models file from before it.
        self.cohere = cohere

    @classmethod
    def load(cls, path: Path = MODELS_FILE) -> Models:
        import yaml

        raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
        models = [
            Model(
                name=name,
                repository=model["repository"],
                revision=model.get("revision"),
                licence=model.get("licence", ""),
                default=bool(model.get("default")),
            )
            for name, model in raw["asr"].items()
        ]
        diarizer = None
        if raw.get("diarizer"):
            diarizer = Model(
                name="diarizer",
                repository=raw["diarizer"]["repository"],
                revision=raw["diarizer"].get("revision"),
                licence=raw["diarizer"].get("licence", ""),
            )
        voices = None
        if raw.get("voices"):
            voices = Model(
                name="voices",
                repository=raw["voices"]["repository"],
                revision=raw["voices"].get("revision"),
                licence=raw["voices"].get("licence", ""),
                file=raw["voices"].get("file", ""),
            )
        recogniser = {
            name: Model(
                name=name,
                repository=model["repository"],
                revision=model.get("revision"),
                licence=model.get("licence", ""),
            )
            for name, model in (raw.get("recogniser") or {}).items()
        }
        cohere = None
        if raw.get("cohere"):
            cohere = Model(
                name="cohere",
                repository=raw["cohere"]["repository"],
                revision=raw["cohere"].get("revision"),
                licence=raw["cohere"].get("licence", ""),
            )
        return cls(models, diarizer, voices, recogniser, cohere)

    @property
    def names(self) -> tuple[str, ...]:
        """The allow-list, with the default first."""
        ordered = sorted(self.models, key=lambda model: not model.default)
        return tuple(model.name for model in ordered)

    def named(self, name: str) -> Model | None:
        for model in self.models:
            if model.name == name:
                return model
        return None

    def snapshot(self, model: Model) -> Path | None:
        """Where the pinned revision of a model actually sits on disk.

        The hub can only resolve a model by name when it has a note of which
        commit a branch points at, and a download of one exact revision writes
        no such note. Handing the loader the folder itself keeps the service
        offline and makes the pin bind at run time as well as at pull time.
        """
        home = os.environ.get("HF_HOME")
        if not home or not model.revision:
            return None
        folder = (
            Path(home)
            / "hub"
            / ("models--" + model.repository.replace("/", "--"))
            / "snapshots"
            / model.revision
        )
        return folder if folder.is_dir() else None

    def is_cached(self, model: Model) -> bool:
        """Whether the model's files are in the model folder already.

        The hub keeps a folder per repository, named after it, so its presence
        with a snapshot inside is what "cached" means here.
        """
        home = os.environ.get("HF_HOME")
        if not home:
            return False
        folder = Path(home) / "hub" / ("models--" + model.repository.replace("/", "--"))
        snapshots = folder / "snapshots"
        return snapshots.is_dir() and any(snapshots.iterdir())
