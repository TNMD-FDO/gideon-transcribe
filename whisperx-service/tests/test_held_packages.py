"""The service image's indirect packages are held at a version (v1.268.2).

Until then only the nineteen direct pins were written down, and everything
they pull in arrived as whatever pip resolved on the day the layer was built.
One of those is certifi, the list of certificate authorities the model pull
trusts when it speaks to huggingface.co, and the image was found holding a
list with authorities whose keys had been stolen
(docs/research/dependabot-2026-12-11.md).
"""

from __future__ import annotations

import fnmatch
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
    assert "COPY requirements.txt requirements-held.txt /tmp/" in dockerfile
    assert (
        "pip install --no-cache-dir -c /tmp/requirements-held.txt "
        "-r /tmp/requirements.txt"
    ) in dockerfile
    assert "pip install --no-cache-dir -r /tmp/requirements.txt" not in dockerfile


def test_the_held_file_reaches_the_build():
    # The build context is this folder; a file its ignore list names never
    # arrives, and the COPY above would fail on the server, not here.
    ignored = (HERE / ".dockerignore").read_text(encoding="utf-8").splitlines()
    patterns = [line.strip() for line in ignored if line.strip()]
    assert not [
        one for one in patterns if fnmatch.fnmatch("requirements-held.txt", one)
    ]


def test_every_held_line_is_one_exact_version():
    held = _pins("requirements-held.txt")
    assert len(held) > 100
    for line in held:
        assert re.fullmatch(r"[A-Za-z0-9._-]+==[A-Za-z0-9.!+_-]+", line), line
    names = [_name(line) for line in held]
    assert len(names) == len(set(names))


def test_no_package_is_pinned_in_two_places():
    direct = {_name(line) for line in _pins("requirements.txt")}
    direct |= {_name(line) for line in _pins("requirements-torch.txt")}
    held = {_name(line) for line in _pins("requirements-held.txt")}
    assert not direct & held
    # pip and setuptools come with the virtual environment, not from a list.
    assert not {"pip", "setuptools", "wheel"} & held


def test_the_certificate_list_is_past_the_stolen_keys():
    held = dict(line.split("==", 1) for line in _pins("requirements-held.txt"))
    year, month, day = (int(part) for part in held["certifi"].split(".")[:3])
    assert (year, month, day) >= (2026, 10, 18)


# The pattern GitHub's dependency scanner uses to decide that a .txt file is a
# list of packages in its own right (dependabot-core, the Python grapher's
# REQUIREMENTS_TXT_REGEX, read 2026-12-13).
SCANNED_BY_NAME = re.compile(r"(?:[-._]|^|/)requirements[^\s]*\.txt$", re.IGNORECASE)

FOLDERS = (HERE, HERE / "recogniser", HERE / "diarizer")


def test_the_scanner_reads_every_held_file_by_its_name():
    # Until v1.268.5 the three held files were named constraints.txt and the
    # scanner was pointed at them by a "-c" line in requirements.txt. By
    # 2026-12-13 it no longer followed that line and saw 3, 12 and 10 packages
    # where the images hold 160, 135 and 85. A name it reads by itself does
    # not depend on that line (docs/research/dependabot-2026-12-13.md).
    for folder in FOLDERS:
        held = folder / "requirements-held.txt"
        assert held.is_file(), folder.name
        assert SCANNED_BY_NAME.search(held.as_posix())
        assert "constraint" not in held.name
        assert not (folder / "constraints.txt").exists(), folder.name
        assert not SCANNED_BY_NAME.search((folder / "constraints.txt").as_posix())


def test_an_install_by_hand_is_held_too():
    # pip is given the held file on its command line in each Dockerfile; the
    # line inside requirements.txt holds an install made from the file alone.
    for folder in FOLDERS:
        lines = (folder / "requirements.txt").read_text(encoding="utf-8").splitlines()
        named = [line.strip() for line in lines if line.strip().startswith("-c")]
        assert named == ["-c requirements-held.txt"], folder.name


def test_no_build_names_the_old_file():
    for folder in FOLDERS:
        for name in ("Dockerfile", "requirements.txt"):
            text = (folder / name).read_text(encoding="utf-8")
            assert "/tmp/constraints.txt" not in text, f"{folder.name}/{name}"
            assert "-c constraints.txt" not in text, f"{folder.name}/{name}"


def test_the_recogniser_installs_under_its_held_versions_too():
    dockerfile = (HERE / "recogniser" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY requirements.txt requirements-held.txt /tmp/" in dockerfile
    assert "-c /tmp/requirements-held.txt -r /tmp/requirements.txt" in dockerfile


def test_the_diarizer_installs_under_its_held_versions_too():
    dockerfile = (HERE / "diarizer" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY requirements-held.txt requirements.txt /tmp/" in dockerfile
    assert "-c /tmp/requirements-held.txt" in dockerfile
