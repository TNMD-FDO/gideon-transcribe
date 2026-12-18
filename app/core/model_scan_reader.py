"""The Model scan's reader: what a model file would do when loaded, read
without loading it.

Standard library only, and no import from the app: `./transcribe model-scan`
feeds this file to a bare `python3` in a throwaway container that has no
network, a read-only view of one model folder and nothing else. It never
unpickles, imports or runs anything from a model file. It reads the bytes and
lists what the file asks for.

    python3 - --root whisperx /models < model_scan_reader.py

It prints one line of JSON: the folder's label, every downloaded model file
with its size, its SHA-256 and its verdict, and a count of the other files
that sit beside the models.

**Which files.** A downloaded file is one under a `snapshots` folder (the
Hugging Face cache) or a `checkpoints` folder (torch's). Those are read. The
caches the programs write for themselves beside the models (compiled kernels
and the like) are counted and never compared: they change whenever a program
starts on a new version.

**The verdicts**, for a file in a format that can carry code (`.nemo`,
`.pth`, `.pt`, `.ckpt`, `.bin`, `.pkl`):

- `pass`: it names only what a plain file of weights needs;
- `look`: it names something this reader does not know, for a person to read;
- `fail`: it names something that can run commands, open files or reach the
  network, or it holds a program file or a link.

A file in a numbers-only format (`.safetensors`, `.gguf`, CTranslate2's
`model.bin`) is not opened: it cannot carry code, and its checksum is its
whole record. A file whose bytes no longer match the checksum the Hugging
Face cache recorded at download says so in `recorded`.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import pickletools
import re
import stat
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

VERSION = 1

CODE_CAPABLE = {".nemo", ".pth", ".pt", ".ckpt", ".bin", ".pkl", ".pickle"}
NUMBERS_ONLY = {".safetensors", ".gguf"}
PROGRAMS = {".py", ".pyc", ".so", ".sh", ".exe", ".dll", ".js"}
DOWNLOADED = {"snapshots", "checkpoints"}
# The cache's own stores: a snapshot's files are links into `blobs`, and are
# read through the link.
NOT_COUNTED = {"blobs", ".locks"}

PASS = "pass"
LOOK = "look"
FAIL = "fail"
NONE = "none"

# How many names a file's record carries at most, and how long each may be.
MOST_NAMES = 20
LONGEST_NAME = 200

# What a plain file of weights needs in order to be rebuilt, and nothing more.
EXPECTED_EXACT = {
    ("collections", "OrderedDict"),
    ("collections", "defaultdict"),
    ("builtins", "set"),
    ("builtins", "frozenset"),
    ("builtins", "dict"),
    ("builtins", "list"),
    ("builtins", "tuple"),
    ("builtins", "int"),
    ("builtins", "float"),
    ("builtins", "bool"),
    ("builtins", "str"),
    ("builtins", "bytes"),
    ("builtins", "slice"),
    ("builtins", "complex"),
    ("__builtin__", "set"),
    ("__builtin__", "long"),
    ("_codecs", "encode"),
    ("torch", "Tensor"),
    ("torch", "Size"),
    ("torch", "device"),
    ("torch", "dtype"),
    ("torch._tensor", "_rebuild_from_type_v2"),
    ("torch.nn.parameter", "Parameter"),
    ("numpy", "ndarray"),
    ("numpy", "dtype"),
    ("numpy.core.multiarray", "_reconstruct"),
    ("numpy.core.multiarray", "scalar"),
    ("numpy._core.multiarray", "_reconstruct"),
    ("numpy._core.multiarray", "scalar"),
    # pyannote's checkpoints carry three small data classes of its own
    # library, which says what kind of task the weights were trained for.
    ("pyannote.audio.core.task", "Problem"),
    ("pyannote.audio.core.task", "Resolution"),
    ("pyannote.audio.core.task", "Specifications"),
}
EXPECTED_PATTERNS = [
    re.compile(r"^torch\._utils\._rebuild_\w+$"),
    re.compile(r"^torch\.\w+Storage$"),
    re.compile(r"^torch\.storage\.\w+Storage$"),
    re.compile(r"^torch\.serialization\._get_layout$"),
]

# Names that have no business in a file of weights.
DANGEROUS_MODULES = {
    "os",
    "posix",
    "nt",
    "subprocess",
    "sys",
    "shutil",
    "socket",
    "pty",
    "importlib",
    "runpy",
    "ctypes",
    "multiprocessing",
    "threading",
    "signal",
    "webbrowser",
    "urllib",
    "http",
    "requests",
    "httpx",
    "ftplib",
    "smtplib",
    "pickle",
    "_pickle",
    "marshal",
    "shelve",
    "code",
    "codeop",
    "pdb",
    "timeit",
    "trace",
    "tempfile",
    "pathlib",
    "glob",
    "io",
    "zipfile",
    "tarfile",
    "pip",
    "setuptools",
    "distutils",
    "asyncio",
    "torch.hub",
    "torch.jit",
    "torch.serialization",
    "operator",
    "functools",
    "types",
}
DANGEROUS_BUILTINS = {
    "eval",
    "exec",
    "compile",
    "open",
    "getattr",
    "setattr",
    "delattr",
    "__import__",
    "globals",
    "locals",
    "vars",
    "input",
    "breakpoint",
    "apply",
    "execfile",
    "file",
    "memoryview",
    "bytearray",
}

STRING_OPS = {
    "SHORT_BINUNICODE",
    "BINUNICODE",
    "BINUNICODE8",
    "UNICODE",
    "STRING",
    "BINSTRING",
    "SHORT_BINSTRING",
}
GET_OPS = {"BINGET", "LONG_BINGET", "GET"}
PUT_OPS = {"BINPUT", "LONG_BINPUT", "PUT"}

# NeMo builds its model from the classes its own configuration names.
TARGET_LINE = re.compile(r"^\s*_target_\s*:\s*['\"]?([\w.]+)['\"]?\s*$", re.MULTILINE)
EXPECTED_TARGETS = (
    "nemo.",
    "torch.",
    "omegaconf.",
    "pytorch_lightning.",
    "lightning.",
)
HEX_64 = re.compile(r"^[0-9a-f]{64}$")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def recorded_checksum(path: Path) -> str:
    """The checksum the Hugging Face cache recorded at download: a large
    file's blob is named for its SHA-256, and the snapshot's file is a link to
    it. Nothing for a file that is not such a link."""
    try:
        if not path.is_symlink():
            return ""
        name = os.path.basename(os.readlink(path))
    except OSError:
        return ""
    return name if HEX_64.match(name) else ""


def judge(module: str, attr: str) -> str:
    """One name a file asks for: expected, unfamiliar or dangerous."""
    full = f"{module}.{attr}"
    if (module, attr) in EXPECTED_EXACT or any(
        p.match(full) for p in EXPECTED_PATTERNS
    ):
        return PASS
    top = module.split(".")[0]
    if module in DANGEROUS_MODULES or top in DANGEROUS_MODULES:
        return FAIL
    if module in ("builtins", "__builtin__") and attr in DANGEROUS_BUILTINS:
        return FAIL
    return LOOK


def names_in_pickle(stream, size: int) -> tuple[set[tuple[str, str]], bool]:
    """Every (module, name) a pickle stream would import, read from its
    opcodes alone, and whether any pickle could be read at all.

    A stream may hold several pickles end to end (torch's older format does),
    so it is walked until the bytes stop making sense: what follows the
    pickles there is the raw numbers."""
    found: set[tuple[str, str]] = set()
    pickles = 0
    while stream.tell() < size and pickles < 16:
        start = stream.tell()
        memo: dict[int, object] = {}
        recent: list[object] = []
        memo_next = 0
        try:
            for op, arg, _pos in pickletools.genops(stream):
                name = op.name
                if name in ("GLOBAL", "INST"):
                    module, _, attr = str(arg).partition(" ")
                    found.add((module, attr))
                    recent.append(None)
                elif name == "STACK_GLOBAL":
                    last = recent[-2:]
                    if len(last) == 2 and all(isinstance(v, str) for v in last):
                        found.add((str(last[0]), str(last[1])))
                    else:
                        # The name was built some other way than from two
                        # plain strings: for a person to read.
                        found.add(("?", "?"))
                    recent.append(None)
                elif name in STRING_OPS:
                    recent.append(str(arg))
                elif name == "MEMOIZE":
                    memo[memo_next] = recent[-1] if recent else None
                    memo_next += 1
                elif name in PUT_OPS:
                    memo[int(arg)] = recent[-1] if recent else None
                elif name in GET_OPS:
                    recent.append(memo.get(int(arg)))
                else:
                    recent.append(None)
                if len(recent) > 8:
                    del recent[:-8]
        except Exception:  # noqa: BLE001 - past the pickles, into raw numbers
            break
        pickles += 1
        if stream.tell() == start:
            break
    return found, pickles > 0


class Finding:
    """What one file was found to ask for."""

    def __init__(self) -> None:
        self.names: list[dict] = []

    def add(self, what: str, where: str, verdict: str) -> None:
        if verdict == PASS:
            return
        self.names.append(
            {
                "name": what[:LONGEST_NAME],
                "where": where[:LONGEST_NAME],
                "verdict": verdict,
            }
        )

    def verdict(self) -> str:
        if any(one["verdict"] == FAIL for one in self.names):
            return FAIL
        if self.names:
            return LOOK
        return PASS


def read_stream(label: str, stream, size: int, finding: Finding) -> None:
    """One blob: a torch zip, or a bare pickle stream."""
    if zipfile.is_zipfile(stream):
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            members = archive.namelist()
            for member in members:
                if PurePosixPath(member).suffix.lower() in PROGRAMS:
                    finding.add(f"a program file inside: {member}", label, FAIL)
            pickles = [m for m in members if m.endswith((".pkl", ".pickle"))]
            if not pickles:
                finding.add("a zip with no pickle inside", label, LOOK)
            for member in pickles:
                with archive.open(member) as inner:
                    data = inner.read()
                names, any_read = names_in_pickle(io.BytesIO(data), len(data))
                if not any_read:
                    finding.add(
                        "could not be read as a pickle", f"{label}/{member}", LOOK
                    )
                for module, attr in sorted(names):
                    finding.add(
                        f"{module}.{attr}", f"{label}/{member}", judge(module, attr)
                    )
        return
    stream.seek(0)
    names, any_read = names_in_pickle(stream, size)
    if not any_read:
        finding.add("could not be read as a pickle", label, LOOK)
    for module, attr in sorted(names):
        finding.add(f"{module}.{attr}", label, judge(module, attr))


def read_archive(path: Path, finding: Finding) -> None:
    """A NeMo archive: a tar of a configuration and a file of weights."""
    with tarfile.open(path, mode="r:*") as archive:
        for member in archive.getmembers():
            if member.issym() or member.islnk():
                finding.add("a link inside the archive", member.name, FAIL)
                continue
            if not member.isfile():
                continue
            suffix = PurePosixPath(member.name).suffix.lower()
            if suffix in PROGRAMS:
                finding.add("a program file inside the archive", member.name, FAIL)
                continue
            handle = archive.extractfile(member)
            if handle is None:
                continue
            if suffix in (".yaml", ".yml"):
                text = handle.read().decode("utf-8", errors="replace")
                if "!!python" in text:
                    finding.add(
                        "a !!python tag in the configuration", member.name, FAIL
                    )
                for target in sorted(set(TARGET_LINE.findall(text))):
                    module, _, attr = target.rpartition(".")
                    verdict = judge(module, attr)
                    if verdict != FAIL:
                        verdict = PASS if target.startswith(EXPECTED_TARGETS) else LOOK
                    finding.add(f"builds {target}", member.name, verdict)
            elif suffix in CODE_CAPABLE:
                read_stream(member.name, handle, member.size, finding)


def looks_like_pickle(path: Path) -> bool:
    with path.open("rb") as handle:
        head = handle.read(2)
    return len(head) == 2 and head[0] == 0x80 and head[1] in (2, 3, 4, 5)


def read_file(path: Path, shown: str) -> dict:
    """One downloaded model file's record."""
    record = {
        "path": shown,
        "size": 0,
        "sha256": "",
        "recorded": recorded_checksum(path),
        "kind": "numbers",
        "verdict": NONE,
        "names": [],
    }
    suffix = path.suffix.lower()
    try:
        record["size"] = path.stat().st_size
        record["sha256"] = sha256_of(path)
        if suffix in PROGRAMS:
            record["kind"] = "program"
            record["verdict"] = LOOK
            return record
        if suffix in NUMBERS_ONLY:
            return record
        finding = Finding()
        if tarfile.is_tarfile(path):
            record["kind"] = "weights"
            read_archive(path, finding)
        elif (
            suffix == ".bin"
            and not zipfile.is_zipfile(path)
            and not looks_like_pickle(path)
        ):
            # A plain data file such as CTranslate2's: nothing to open.
            record["kind"] = "data"
            return record
        else:
            record["kind"] = "weights"
            with path.open("rb") as handle:
                read_stream(path.name, handle, record["size"], finding)
        record["verdict"] = finding.verdict()
        record["names"] = finding.names[:MOST_NAMES]
    except Exception as error:  # noqa: BLE001 - one bad file never ends the scan
        record["kind"] = "weights" if suffix in CODE_CAPABLE else record["kind"]
        record["verdict"] = LOOK
        record["names"] = [
            {
                "name": f"could not be read ({type(error).__name__})",
                "where": path.name,
                "verdict": LOOK,
            }
        ]
    return record


def scan(root: Path, label: str) -> dict:
    """Every downloaded model file under `root`, and a count of the rest."""
    files: list[dict] = []
    unreadable: list[str] = []
    beside = {"files": 0, "programs": 0}
    seen: set[str] = set()

    def said(error: OSError) -> None:
        unreadable.append(_shown(root, Path(error.filename or root), label))

    for folder, folders, names in os.walk(root, onerror=said):
        here = Path(folder)
        parts = set(here.relative_to(root).parts)
        folders[:] = sorted(one for one in folders if one not in NOT_COUNTED)
        downloaded = bool(parts & DOWNLOADED)
        for name in sorted(names):
            path = here / name
            suffix = path.suffix.lower()
            if not downloaded:
                beside["files"] += 1
                try:
                    runs = bool(
                        path.stat().st_mode
                        & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                    )
                except OSError:
                    runs = False
                if suffix in PROGRAMS or runs:
                    beside["programs"] += 1
                continue
            if suffix not in CODE_CAPABLE | NUMBERS_ONLY | PROGRAMS:
                continue
            try:
                real = str(path.resolve())
            except OSError:
                real = str(path)
            shown = _shown(root, path, label)
            if real in seen:
                continue
            seen.add(real)
            files.append(read_file(path, shown))
    return {
        "version": VERSION,
        "root": label,
        "complete": True,
        "files": files,
        "beside": beside,
        "unreadable": unreadable[:MOST_NAMES],
    }


def _shown(root: Path, path: Path, label: str) -> str:
    try:
        inner = path.relative_to(root).as_posix()
    except ValueError:
        inner = path.name
    return f"{label}/{inner}" if inner != "." else label


def main(arguments: list[str]) -> int:
    if len(arguments) != 3 or arguments[0] != "--root":
        sys.stderr.write("usage: model_scan_reader.py --root LABEL FOLDER\n")
        return 2
    label, folder = arguments[1], Path(arguments[2])
    if not folder.is_dir():
        sys.stdout.write(
            json.dumps({"version": VERSION, "root": label, "absent": True}) + "\n"
        )
        return 0
    sys.stdout.write(json.dumps(scan(folder, label)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
