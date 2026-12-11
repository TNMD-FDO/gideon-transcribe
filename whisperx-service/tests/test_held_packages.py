"""The service image's indirect packages are held at a version (v1.268.2).

Until then only the nineteen direct pins were written down, and everything
they pull in arrived as whatever pip resolved on the day the layer was built.
One of those is certifi, the list of certificate authorities the model pull
trusts when it speaks to huggingface.co, and the image was found holding a
list with authorities whose keys had been stolen
(docs/research/dependabot-2026-12-11.md).
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def _name(line: str) -> str:
    name = re.split(r"[=<>!~\[ ]", line, maxsplit=1)[0]
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(filename: str) -> list[str]:
    lines = (HERE / filename).read_text(encoding="utf-8").splitlines()
    return [
        line.strip()
        for line in lines
        if line.strip() and not line.strip().startswith(("#", "-"))
    ]


def test_the_image_installs_under_the_held_versions():
    dockerfile = (HERE / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY requirements.txt constraints.txt /tmp/" in dockerfile
    assert (
        "pip install --no-cache-dir -c /tmp/constraints.txt -r /tmp/requirements.txt"
        in dockerfile
    )
    assert "pip install --no-cache-dir -r /tmp/requirements.txt" not in dockerfile


def test_the_held_file_reaches_the_build():
    # The build context is this folder; a file its ignore list names never
    # arrives, and the COPY above would fail on the server, not here.
    ignored = (HERE / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "constraints.txt" not in [line.strip() for line in ignored]


def test_every_held_line_is_one_exact_version():
    held = _pins("constraints.txt")
    assert len(held) > 100
    for line in held:
        assert re.fullmatch(r"[A-Za-z0-9._-]+==[A-Za-z0-9.!+_-]+", line), line
    names = [_name(line) for line in held]
    assert len(names) == len(set(names))


def test_no_package_is_pinned_in_two_places():
    direct = {_name(line) for line in _pins("requirements.txt")}
    direct |= {_name(line) for line in _pins("requirements-torch.txt")}
    held = {_name(line) for line in _pins("constraints.txt")}
    assert not direct & held
    # pip and setuptools come with the virtual environment, not from a list.
    assert not {"pip", "setuptools", "wheel"} & held


def test_the_certificate_list_is_past_the_stolen_keys():
    held = dict(line.split("==", 1) for line in _pins("constraints.txt"))
    year, month, day = (int(part) for part in held["certifi"].split(".")[:3])
    assert (year, month, day) >= (2026, 10, 18)


def test_the_scanner_is_shown_every_held_file():
    # GitHub's dependency scanner reads a constraints file only when a
    # requirements file names it (v1.268.3). The diarizer's always did; the
    # other two were named on pip's command line alone, so the scanner saw
    # nineteen and eleven packages where the images hold 135 and 85.
    for folder in (HERE, HERE / "recogniser", HERE / "diarizer"):
        lines = (folder / "requirements.txt").read_text(encoding="utf-8").splitlines()
        assert "-c constraints.txt" in [line.strip() for line in lines], folder.name
        assert (folder / "constraints.txt").is_file()


def test_the_recogniser_installs_under_its_held_versions_too():
    dockerfile = (HERE / "recogniser" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY requirements.txt constraints.txt /tmp/" in dockerfile
    assert "-c /tmp/constraints.txt -r /tmp/requirements.txt" in dockerfile
