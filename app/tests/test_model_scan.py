"""The Model scan (v1.301.0): the reader, the record, the mail and the line.

The reader runs on the host's side, in a container with no network and a
read-only view of a model folder; here it is run on made-up files. The
"hostile" ones only name a command: writing them runs nothing, and the
reader never loads a file.
"""

from __future__ import annotations

import ast
import collections
import io
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from datetime import timedelta
from io import StringIO
from pathlib import Path

import pytest
from core import mail, model_scan, pieces, status_summary
from core import model_scan_reader as reader
from core.audit import Row
from core.model_scan import ModelFile, ModelScanStatus
from core.models import User
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from tests.helpers import signed_in

APP = Path(__file__).resolve().parent.parent
HERE = APP.parent
SNAPSHOT = "hf/hub/models--maker--model/snapshots/abcdef0123456789"


class Hostile:
    def __reduce__(self):
        return (os.system, ("echo this would have run",))


class Unknown:
    pass


def torch_zip(payload: bytes) -> bytes:
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("archive/data.pkl", payload)
        archive.writestr("archive/data/0", b"\x00" * 64)
    return blob.getvalue()


PLAIN = pickle.dumps(collections.OrderedDict(weight=[1.0, 2.0]), protocol=4)
BAD = pickle.dumps({"weight": [1.0], "extra": Hostile()}, protocol=4)


def nemo(path: Path, config: str, weights: bytes, extra: dict | None = None) -> None:
    members = {
        "model_config.yaml": config.encode(),
        "model_weights.ckpt": weights,
        **(extra or {}),
    }
    with tarfile.open(path, "w") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


@pytest.fixture
def folder(tmp_path):
    """A model folder laid out as the server's is: the hub's snapshots,
    torch's checkpoints, and a program's own cache beside them."""
    snapshot = tmp_path / SNAPSHOT
    snapshot.mkdir(parents=True)
    checkpoints = tmp_path / "torch/hub/checkpoints"
    checkpoints.mkdir(parents=True)
    (snapshot / "model.safetensors").write_bytes(b"numbers" * 10)
    (snapshot / "model.bin").write_bytes(b"\x06\x00\x00\x00ct2" + b"\x00" * 32)
    (snapshot / "config.json").write_text("{}")
    nemo(
        snapshot / "voices.nemo",
        "encoder:\n  _target_: nemo.collections.asr.modules.ConvASREncoder\n",
        torch_zip(PLAIN),
    )
    (checkpoints / "timing.pth").write_bytes(torch_zip(PLAIN))
    cache = tmp_path / ".cache/compiled"
    cache.mkdir(parents=True)
    (cache / "kernel.py").write_text("print(1)\n")
    (cache / "kernel.cubin").write_bytes(b"\x00")
    return tmp_path


def by_name(document: dict) -> dict:
    return {one["path"].rsplit("/", 1)[-1]: one for one in document["files"]}


# The reader ---------------------------------------------------------------------------


def test_a_plain_folder_passes_and_only_downloads_are_read(folder):
    document = reader.scan(folder, "whisperx")
    assert document["complete"] and document["root"] == "whisperx"
    found = by_name(document)
    assert set(found) == {"model.safetensors", "model.bin", "voices.nemo", "timing.pth"}
    # Numbers-only formats are not opened: a checksum is their whole record.
    assert found["model.safetensors"]["kind"] == "numbers"
    assert found["model.bin"]["kind"] == "data"
    assert found["model.safetensors"]["verdict"] == "none"
    assert len(found["model.safetensors"]["sha256"]) == 64
    for name in ("voices.nemo", "timing.pth"):
        assert found[name]["kind"] == "weights"
        assert found[name]["verdict"] == "pass" and found[name]["names"] == []
    # Every path carries the folder's label and its place under it.
    assert found["voices.nemo"]["path"] == f"whisperx/{SNAPSHOT}/voices.nemo"
    # The programs' own caches are counted and never compared.
    assert document["beside"] == {"files": 2, "programs": 1}


def test_a_file_that_names_a_command_fails_and_says_which(folder):
    (folder / "torch/hub/checkpoints/timing.pth").write_bytes(torch_zip(BAD))
    found = by_name(reader.scan(folder, "whisperx"))
    said = found["timing.pth"]
    assert said["verdict"] == "fail"
    assert [one["name"].split(".")[-1] for one in said["names"]] == ["system"]
    assert said["names"][0]["verdict"] == "fail"


def test_an_archive_fails_on_a_command_a_built_class_or_a_program_inside(folder):
    nemo(
        folder / SNAPSHOT / "voices.nemo",
        "encoder:\n  _target_: nemo.collections.asr.modules.ConvASREncoder\n"
        "decoder:\n  _target_: subprocess.Popen\n",
        torch_zip(BAD),
        {"setup.py": b"print('x')\n"},
    )
    said = by_name(reader.scan(folder, "whisperx"))["voices.nemo"]
    assert said["verdict"] == "fail"
    names = " | ".join(one["name"] for one in said["names"])
    assert "builds subprocess.Popen" in names
    assert "a program file inside the archive" in names
    assert ".system" in names


def test_a_name_nobody_listed_is_for_a_person_to_read(folder):
    payload = pickle.dumps({"task": Unknown()}, protocol=4)
    (folder / "torch/hub/checkpoints/timing.pth").write_bytes(torch_zip(payload))
    said = by_name(reader.scan(folder, "whisperx"))["timing.pth"]
    assert said["verdict"] == "look"
    assert said["names"][0]["name"].endswith(".Unknown")


def test_the_names_a_weights_file_needs_and_pyannotes_three_pass():
    assert reader.judge("collections", "OrderedDict") == "pass"
    assert reader.judge("torch._utils", "_rebuild_tensor_v2") == "pass"
    assert reader.judge("torch", "FloatStorage") == "pass"
    assert reader.judge("pyannote.audio.core.task", "Specifications") == "pass"
    for module, name in (
        ("os", "system"),
        ("posix", "system"),
        ("subprocess", "Popen"),
        ("builtins", "eval"),
        ("socket", "socket"),
        ("torch.hub", "load"),
    ):
        assert reader.judge(module, name) == "fail", (module, name)
    assert reader.judge("somebody.elses", "Thing") == "look"


def test_an_older_file_of_several_pickles_end_to_end_is_read(folder):
    old = pickle.dumps(119547037146038801333356, protocol=2) + pickle.dumps(
        collections.OrderedDict(a=1), protocol=2
    )
    (folder / "torch/hub/checkpoints/old.pt").write_bytes(old + b"\x00" * 40)
    assert by_name(reader.scan(folder, "whisperx"))["old.pt"]["verdict"] == "pass"
    (folder / "torch/hub/checkpoints/old.pt").write_bytes(old + BAD)
    assert by_name(reader.scan(folder, "whisperx"))["old.pt"]["verdict"] == "fail"


def test_a_program_file_in_a_downloaded_folder_is_listed(folder):
    (folder / SNAPSHOT / "modeling.py").write_text("print(1)\n")
    said = by_name(reader.scan(folder, "whisperx"))["modeling.py"]
    assert said["kind"] == "program" and said["verdict"] == "look"


def test_the_hubs_recorded_checksum_is_read_from_the_link(folder):
    blobs = folder / "hf/hub/models--maker--model/blobs"
    blobs.mkdir()
    real = folder / SNAPSHOT / "model.safetensors"
    digest = reader.sha256_of(real)
    blob = blobs / digest
    real.rename(blob)
    try:
        os.symlink(os.path.join("..", "..", "blobs", digest), real)
    except (OSError, NotImplementedError):
        pytest.skip("this machine does not make links without a privilege")
    found = by_name(reader.scan(folder, "whisperx"))
    assert found["model.safetensors"]["recorded"] == digest
    assert found["model.safetensors"]["sha256"] == digest
    # The blob is read through its link, once, and never counted beside.
    assert reader.scan(folder, "whisperx")["beside"] == {"files": 2, "programs": 1}


def test_a_folder_that_is_not_there_is_said_as_that(tmp_path, capsys):
    assert reader.main(["--root", "engine", str(tmp_path / "nowhere")]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "version": 1,
        "root": "engine",
        "absent": True,
    }
    assert reader.main(["nonsense"]) == 2


def test_the_reader_needs_nothing_but_python_and_goes_in_on_standard_input(folder):
    source = (APP / "core" / "model_scan_reader.py").read_text(encoding="utf-8")
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported |= {name.name.split(".")[0] for name in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= set(sys.stdlib_module_names), imported - set(
        sys.stdlib_module_names
    )
    # It never loads: no pickle.load, no torch, no import of what it reads.
    assert "pickle.load" not in source and "import pickle\n" not in source
    done = subprocess.run(
        [sys.executable, "-", "--root", "whisperx", str(folder)],
        input=source,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["complete"] is True


# The record ---------------------------------------------------------------------------


def a_file(name="model.safetensors", sha="a" * 64, root="whisperx", **more) -> dict:
    return {
        "path": f"{root}/{SNAPSHOT}/{name}",
        "size": 2 * 1024**3,
        "sha256": sha,
        "recorded": "",
        "kind": "numbers",
        "verdict": "none",
        "names": [],
        **more,
    }


def weights(name="voices.nemo", sha="b" * 64, verdict="pass", **more) -> dict:
    return a_file(name, sha, kind="weights", verdict=verdict, **more)


def document(*files, root="whisperx", **more) -> dict:
    return {
        "version": 1,
        "root": root,
        "complete": True,
        "files": list(files),
        "beside": {"files": 12, "programs": 5},
        "unreadable": [],
        **more,
    }


@pytest.fixture
def sent(monkeypatch):
    """Every Operator message, as (about, subject, body)."""
    got = []

    def take(kind, subject, body, **details):
        got.append((details.get("about"), subject, body))
        return True

    monkeypatch.setattr(mail, "send_to_operator", take)
    return got


def scan(*files, trigger="timer", attempted=("whisperx",), **more):
    return model_scan.record(
        [document(*files, **more)], trigger=trigger, attempted=list(attempted)
    )


@pytest.mark.django_db
def test_the_first_scan_records_the_list_and_says_so_once(sent):
    said = scan(a_file(), weights())
    assert said["first"] and said["files"] == 2 and said["changes"] == []
    assert ModelFile.objects.count() == 2
    status = ModelScanStatus.the_one()
    assert status.files == 2 and status.last_complete_at is not None
    assert (status.beside_files, status.beside_programs) == (12, 5)
    rows = Row.objects.filter(event="Model scan ran")
    assert rows.count() == 1 and rows[0].outcome == "success"
    assert rows[0].details["first"] is True and rows[0].details["files"] == 2
    assert not Row.objects.filter(event="Model files changed").exists()
    [(about, subject, body)] = sent
    assert about == "model_files_first_recorded"
    assert subject == (
        "Gideon Transcribe: the model files were recorded for the first time"
    )
    assert "maker/model (pinned at abcdef012345): 2 files, 4.0 GB" in body
    assert "voices.nemo; can carry code; scan: pass" in body
    assert "12 other files sit beside the models, 5 of them programs" in body


@pytest.mark.django_db
def test_a_scan_that_finds_nothing_changed_says_nothing(sent):
    scan(a_file(), weights())
    sent.clear()
    said = scan(a_file(), weights())
    assert not said["first"] and said["changes"] == [] and sent == []
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "plain" and line["short"] == ""
    assert line["shown"] and line["headline"] == "2 files, none changed"
    assert line["when"].startswith("Last scan ") and ". Next scan " in line["when"]
    assert line["more"] == ""
    assert Row.objects.filter(event="Model scan ran").count() == 2


@pytest.mark.django_db
def test_a_change_nobody_ran_an_update_for_is_the_alarm(sent):
    scan(a_file(), weights())
    sent.clear()
    said = scan(a_file(), weights(sha="c" * 64), weights("new.nemo", "d" * 64))
    assert said["unexpected"] == 2
    [(about, subject, body)] = sent
    assert about == "model_files_changed_unasked"
    assert subject == "Gideon Transcribe: a model file changed and no update was run"
    assert "voices.nemo; changed; 2.0 GB; scan: pass" in body
    assert "checksum was " + "b" * 64 in body and "checksum now " + "c" * 64 in body
    assert "new.nemo; new; 2.0 GB; scan: pass" in body
    ran = Row.objects.filter(event="Model scan ran").latest("id")
    assert ran.outcome == "failure" and ran.reason_class == "model_files_changed"
    changed = Row.objects.get(event="Model files changed")
    assert changed.outcome == "failure" and changed.object_label == "maker/model"
    assert changed.details["update_run"] is False
    assert (changed.details["new"], changed.details["changed"]) == (1, 1)
    # The line is red for a week, though the next scan finds nothing new.
    scan(a_file(), weights(sha="c" * 64), weights("new.nemo", "d" * 64))
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "red"
    assert "2 model files changed on " in line["short"]
    assert line["short"].endswith("and no update was run")
    # The card's box says it as a sentence; the files' count moves to the
    # small line under it, and a last line says where to look.
    assert line["headline"] == line["short"]
    assert ", 3 files. Next scan " in line["when"]
    assert line["more"] == model_scan.SEE_THE_MESSAGE
    assert "The admin guide's section The Model scan" in line["more"]
    status = ModelScanStatus.the_one()
    status.unexpected_at = timezone.now() - timedelta(days=8)
    status.save()
    assert model_scan.status_for_the_panel()["colour"] == "plain"


@pytest.mark.django_db
def test_a_change_that_follows_a_download_is_a_receipt(sent):
    scan(a_file(), weights())
    sent.clear()
    said = scan(a_file(sha="e" * 64), trigger="download")
    assert said["unexpected"] == 0 and len(said["changes"]) == 2
    [(about, subject, body)] = sent
    assert about == "model_files_updated"
    assert subject == "Gideon Transcribe: the model files were updated"
    assert "model.safetensors; changed; 2.0 GB" in body
    assert "voices.nemo; gone; 2.0 GB" in body
    changed = Row.objects.get(event="Model files changed")
    assert changed.outcome == "success" and changed.details["update_run"] is True
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "plain"
    assert line["headline"] == ("1 file, 2 new or changed with an update that was run")
    assert not ModelFile.objects.filter(path__endswith="voices.nemo").exists()


@pytest.mark.django_db
def test_many_numbers_only_files_of_one_model_are_one_line(sent):
    scan(weights())
    sent.clear()
    layers = [a_file(f"layers-{n}.safetensors", f"{n:064d}") for n in range(40)]
    scan(weights(), *layers, trigger="download")
    [(_about, _subject, body)] = sent
    assert "40 files new, 80.0 GB, in a numbers-only format" in body
    assert "layers-3.safetensors" not in body
    assert Row.objects.filter(event="Model files changed").count() == 1


@pytest.mark.django_db
def test_the_tools_own_download_fetches_the_transcription_models_only(sent):
    model_scan.record(
        [document(a_file()), document(a_file(root="engine"), root="engine")],
        trigger="timer",
        attempted=["whisperx", "engine"],
    )
    sent.clear()
    said = model_scan.record(
        [
            document(a_file()),
            document(a_file(root="engine", sha="f" * 64), root="engine"),
        ],
        trigger="download",
        attempted=["whisperx", "engine"],
    )
    assert said["unexpected"] == 1
    assert [about for about, _, _ in sent] == ["model_files_changed_unasked"]


@pytest.mark.django_db
def test_the_local_engines_own_download_is_expected_for_two_days(sent):
    scan(a_file())
    sent.clear()
    call_command("record_model_scan", "expect", "--root", "engine", stdout=StringIO())
    assert ModelScanStatus.the_one().expecting_root == "engine"
    both = ["whisperx", "engine"]
    # The engine's folder was read once before, and was empty or not there.
    absent = {"version": 1, "root": "engine", "absent": True}
    model_scan.record([document(a_file()), absent], trigger="timer", attempted=both)
    call_command("record_model_scan", "expect", "--root", "engine", stdout=StringIO())
    assert sent == []
    engine = document(a_file(root="engine"), root="engine")
    said = model_scan.record(
        [document(a_file()), engine], trigger="timer", attempted=both
    )
    assert said["unexpected"] == 0
    assert [about for about, _, _ in sent] == ["model_files_updated"]
    # Past the two days, a further change in that folder is nobody's.
    status = ModelScanStatus.the_one()
    status.expecting_since = timezone.now() - timedelta(days=3)
    status.save()
    sent.clear()
    engine = document(a_file(root="engine", sha="9" * 64), root="engine")
    said = model_scan.record(
        [document(a_file()), engine], trigger="timer", attempted=both
    )
    assert said["unexpected"] == 1
    assert ModelScanStatus.the_one().expecting_root == ""
    # A folder nobody keeps models in is expected by no one.
    out = StringIO()
    call_command("record_model_scan", "expect", "--root", "elsewhere", stdout=out)
    assert "nothing" in out.getvalue()


@pytest.mark.django_db
def test_a_file_that_fails_is_mailed_after_every_scan_and_stops_nothing(sent):
    bad = weights(
        verdict="fail",
        names=[{"name": "posix.system", "where": "data.pkl", "verdict": "fail"}],
    )
    said = scan(a_file(), bad)
    assert said["failing"] == [bad["path"]] and said["first"] == 2
    assert [about for about, _, _ in sent] == [
        "model_files_first_recorded",
        "model_file_failed",
    ]
    body = sent[-1][2]
    assert sent[-1][1] == "Gideon Transcribe: a model file failed its scan"
    assert "maker/model (pinned at abcdef012345): voices.nemo" in body
    assert "it names: posix.system" in body
    assert "the scan reports and stops nothing" in body
    ran = Row.objects.get(event="Model scan ran")
    assert ran.outcome == "failure" and ran.reason_class == "model_file_failed"
    sent.clear()
    scan(a_file(), bad)
    assert [about for about, _, _ in sent] == ["model_file_failed"]
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "red" and "1 model file failed the scan" in line["short"]
    assert line["headline"] == "1 model file failed the scan"
    assert line["more"] == model_scan.SEE_THE_MESSAGE


@pytest.mark.django_db
def test_bytes_that_no_longer_match_the_downloads_checksum_fail(sent):
    said = scan(a_file(recorded="a" * 64), weights(recorded="0" * 64))
    assert said["failing"] == [weights()["path"]]
    assert "no longer match the checksum recorded when it was" in sent[-1][2]
    assert ModelFile.objects.get(path__endswith="voices.nemo").mismatch is True
    assert ModelFile.objects.get(path__endswith=".safetensors").mismatch is False


@pytest.mark.django_db
def test_a_folder_that_could_not_be_read_concludes_nothing_about_its_files(sent):
    scan(a_file(), weights())
    sent.clear()
    said = model_scan.record([], trigger="timer", attempted=["whisperx"])
    assert said["unread"] == ["whisperx"] and said["changes"] == []
    assert ModelFile.objects.count() == 2 and sent == []
    ran = Row.objects.filter(event="Model scan ran").latest("id")
    assert ran.reason_class == "model_scan_incomplete"
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "amber"
    assert "could not read the transcription models' folder" in line["short"]
    assert line["headline"].startswith("The last model scan could not read ")
    assert line["more"] == model_scan.RUN_IT_TO_SEE
    # A folder inside that would not open: what was read is kept, nothing is
    # called gone, and the scan is not a complete one.
    before = ModelScanStatus.the_one().last_complete_at
    said = scan(a_file(), unreadable=["whisperx/hf/hub/closed"])
    assert said["unread"] == ["whisperx"] and said["changes"] == []
    assert ModelFile.objects.count() == 2
    assert ModelScanStatus.the_one().last_complete_at == before


@pytest.mark.django_db
def test_a_folder_that_is_gone_takes_its_files_with_it(sent):
    scan(a_file(), weights())
    sent.clear()
    said = model_scan.record(
        [{"version": 1, "root": "whisperx", "absent": True}],
        trigger="timer",
        attempted=["whisperx"],
    )
    assert [one["what"] for one in said["changes"]] == ["gone", "gone"]
    assert said["unexpected"] == 2 and ModelFile.objects.count() == 0


@pytest.mark.django_db
def test_a_path_outside_its_own_folder_and_a_stray_folder_are_not_taken(sent):
    said = model_scan.record(
        [
            document(a_file(), a_file("other.safetensors", root="engine")),
            document(a_file(root="elsewhere"), root="elsewhere"),
        ],
        trigger="timer",
        attempted=["whisperx", "elsewhere"],
    )
    assert said["files"] == 1
    assert [one.path for one in ModelFile.objects.all()] == [a_file()["path"]]


@pytest.mark.django_db
def test_no_scan_in_three_days_is_overdue_once_a_day(sent, monkeypatch):
    monkeypatch.setenv("COMPOSE_PROFILES", "transcription")
    assert model_scan.watch() == []
    status = ModelScanStatus.the_one()
    assert status.watched_since is not None
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "plain" and line["shown"]
    assert line["headline"] == "Not scanned yet"
    assert line["when"].startswith("The first scan runs ")
    status.watched_since = timezone.now() - timedelta(days=4)
    status.save()
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "red" and "install-timers" in line["more"]
    assert line["headline"] == "Not scanned in three days"
    assert line["short"] == "the model files have never been scanned"
    assert model_scan.watch() == ["scan"]
    assert model_scan.watch() == []
    row = Row.objects.get(event="Model scan overdue")
    assert row.outcome == "failure" and row.reason_class == "model_scan_overdue"
    [(about, subject, body)] = sent
    assert about == "model_scan_overdue"
    assert subject == "Gideon Transcribe: the model scan is overdue"
    assert "The last complete Model scan was at never." in body
    assert "systemctl list-timers transcribe-model-scan.timer" in body
    # A scan that completes clears it; three days on it is overdue again.
    scan(a_file())
    assert ModelScanStatus.the_one().overdue_said_on is None
    assert model_scan.watch() == []
    status = ModelScanStatus.the_one()
    status.last_complete_at = timezone.now() - timedelta(days=4)
    status.save()
    line = model_scan.status_for_the_panel()
    assert line["colour"] == "red"
    assert "no complete model scan in three days" in line["short"]
    assert line["headline"] == "No complete model scan in three days"
    assert model_scan.watch() == ["scan"]


@pytest.mark.django_db
def test_an_installation_that_keeps_no_models_has_no_card_and_no_watch(
    sent, monkeypatch
):
    monkeypatch.setenv("COMPOSE_PROFILES", "")
    assert not model_scan.has_models()
    assert model_scan.status_for_the_panel() == {
        "colour": "plain",
        "shown": False,
        "headline": "",
        "when": "",
        "more": "",
        "short": "",
    }
    assert model_scan.watch() == [] and sent == []
    monkeypatch.setenv("COMPOSE_PROFILES", "llm")
    assert model_scan.has_models()


@pytest.mark.django_db
def test_the_hourly_watch_runs_the_scans_test_beside_the_backups(monkeypatch):
    from core import backups, tasks

    ran = []
    monkeypatch.setattr(backups, "watch", lambda: ran.append("backups"))
    monkeypatch.setattr(model_scan, "watch", lambda: ran.append("scan"))
    tasks.watch_the_backups(0)
    assert ran == ["backups", "scan"]


@pytest.mark.django_db
def test_the_command_reads_the_readers_lines_and_tells_the_terminal(sent, monkeypatch):
    def run(*files, trigger="timer"):
        lines = "chatter from a container\n" + json.dumps(document(*files)) + "\n"
        monkeypatch.setattr(sys, "stdin", StringIO(lines))
        out = StringIO()
        call_command(
            "record_model_scan",
            "record",
            "--trigger",
            trigger,
            "--attempted",
            "whisperx",
            stdout=out,
        )
        return out.getvalue().splitlines()

    assert run(a_file(), weights()) == ["OK: 2 model files recorded for the first time"]
    assert run(a_file(), weights()) == ["OK: 2 model files, none changed"]
    assert run(a_file(sha="1" * 64), weights(), trigger="download") == [
        "OK: 2 model files, 1 new, changed or gone with this update"
    ]
    said = run(a_file(sha="1" * 64), weights(verdict="look"), weights("x.pt", "2" * 64))
    assert said[0] == "FAIL: 1 changed since the last scan, and no update was run"
    assert said[1] == "NOTE: 1 for a person to read:"
    assert said[2].endswith("voices.nemo")
    said = run(a_file(sha="1" * 64), weights(verdict="fail"), weights("x.pt", "2" * 64))
    assert said[0] == "FAIL: 1 of 3 model files failed the scan:"


# The Status page ----------------------------------------------------------------------


def told(scan_line: dict) -> dict:
    rows = [
        {"name": name, "state": pieces.ON, "cost": "", "command": ""}
        for name in pieces.PIECES
    ]
    return {
        "pieces": rows,
        "service": {"up": True},
        "fast_lane": {"configured": True, "up": True},
        "assistant": {"state": "on"},
        "storage": {"colour": "plain", "free": "1 GB", "floor": "1 GB"},
        "directory": {"on": True, "reachable": True},
        "email": {"colour": "plain"},
        "backup": {"colour": "plain"},
        "model_scan": scan_line,
        "services": [],
    }


def test_a_red_scan_is_a_fault_on_the_model_files_card_and_no_other():
    """v1.302.0: the scan has a card of its own. In v1.301.0 its fault was
    the Transcription service's, whose mark then said "needs attention"
    while the service was answering."""
    plain = {"colour": "plain", "shown": True, "headline": "x", "short": ""}
    well = status_summary.of(told(plain))
    assert well["heading"] == "All is well"
    assert well["marks"]["models"] == {"word": "on", "tone": "ok"}
    said = status_summary.of(
        told({**plain, "colour": "red", "short": "1 model file failed the scan"})
    )
    assert said["heading"] == "1 thing needs attention" and said["tone"] == "danger"
    assert said["faults"] == [
        {
            "card": "models",
            "title": "Model files",
            "says": "1 model file failed the scan",
            "tone": "red",
        }
    ]
    assert said["marks"]["models"] == {"word": "needs attention", "tone": "danger"}
    assert said["marks"]["service"] == {"word": "on", "tone": "ok"}
    amber = status_summary.of(
        told({**plain, "colour": "amber", "short": "could not read a folder"})
    )
    assert amber["tone"] == "warn"
    assert amber["marks"]["models"] == {"word": "needs attention", "tone": "warn"}
    assert amber["marks"]["service"] == {"word": "on", "tone": "ok"}
    # An office that keeps no models has no card, so no mark and no fault;
    # and a page told nothing of the scan (an older worker) says nothing.
    none = status_summary.of(told(dict(model_scan.NO_CARD)))
    assert none["heading"] == "All is well" and "models" not in none["marks"]
    without = told({})
    del without["model_scan"]
    assert status_summary.of(without)["heading"] == "All is well"
    assert "models" not in status_summary.of(without)["marks"]


@pytest.mark.django_db
def test_the_status_page_is_told_the_card_and_has_a_place_for_it(sent, client):
    scan(a_file(), weights())
    admin = User.objects.create_local_admin("the-admin", "a-long-enough-password")
    signed_in(client, admin)
    lines = client.get(reverse("panel-status-lines")).json()
    assert lines["model_scan"]["colour"] == "plain" and lines["model_scan"]["shown"]
    assert lines["model_scan"]["headline"] == "2 files, none changed"
    assert lines["summary"]["marks"]["models"] == {"word": "on", "tone": "ok"}
    page = (APP / "templates" / "panel" / "status.html").read_text(encoding="utf-8")
    # A card of its own after Backup's, in the group "Set up for this
    # office", hidden until the page is told the office keeps models.
    assert '<div class="card" id="st-models" hidden>' in page
    assert page.index('id="st-backup"') < page.index('id="st-models"')
    assert page.index('id="st-models"') < page.index("For reference")
    assert '<h2>Model files</h2><span id="mark-models" class="pill" hidden>' in page
    words = " ".join(page.split())
    assert (
        "Every night the app reads each model file without loading it, and "
        "tells IT by email when one is new, changed or gone, or fails."
    ) in words
    for one in ('id="models"', 'id="models-when"', 'id="models-more"'):
        assert one in page
    # The line v1.301.0 kept at the foot of the service's card is gone.
    assert 'id="model-files"' not in page
    script = (APP / "static" / "panel-status.js").read_text(encoding="utf-8")
    assert "modelsCard.hidden = !scan.shown;" in script
    assert '"backup", "models"];' in script
    assert "state.model_scan.says" not in script


def test_the_card_was_drawn_first_and_the_specification_names_the_drawing():
    drawing = "phase-1-status-page-model-files.html"
    assert (HERE / "docs" / "spec" / "mockups" / drawing).is_file()
    spec = (HERE / "docs" / "spec" / "SPEC-PHASE-1.md").read_text(encoding="utf-8")
    assert drawing in spec
    assert "a card of its own, **Model files**" in " ".join(spec.split())


# The tool, the timer and the files ----------------------------------------------------


def tool() -> str:
    return (HERE / "transcribe").read_text(encoding="utf-8")


def test_the_scan_runs_with_no_network_and_nothing_it_can_write():
    text = tool()
    body = text.split("read_one_model_folder() {")[1].split("\n}\n")[0]
    for flag in (
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        '--user "$account"',
        "target=/models,readonly",
        "--entrypoint python3",
    ):
        assert flag in body, flag
    # The reader goes in on standard input: nothing of the checkout is
    # mounted, and a folder that is not there is never made.
    assert '< "$HERE/app/core/model_scan_reader.py"' in body
    assert "docker run --rm -i" in body and "--mount" in body
    assert not re.search(r"^\s+(-v|--volume) ", body, re.M)
    assert "bind source path does not exist" in body
    assert "model-scan) shift && cmd_model_scan" in text


def test_every_download_the_tool_makes_is_followed_by_a_scan():
    text = tool()
    # The install's bring-up, add transcription, and an upgrade that changes
    # the models; the Local engine, which fetches its own, is expected.
    assert text.count("\n  model_scan_after_a_download\n") == 1
    assert text.count("\n    model_scan_after_a_download\n") == 2
    # From v1.320.0 the upgrade fetches before it replaces anything, by the
    # new release's image and without starting its neighbours, and stops
    # there if it cannot; the scan follows once the stack is up, and only
    # when something was fetched.
    upgrade = text.split(
        "changes the models, so they are fetched now, before anything is replaced."
    )[1]
    assert "if ! compose run --rm --no-deps whisperx pull; then" in upgrade[:200]
    assert "The models could not be fetched, so the upgrade stops here." in upgrade
    fetch = upgrade.index("fetched=yes")
    assert fetch < upgrade.index("compose run --rm --no-deps app migrate --no-input")
    assert fetch < upgrade.index("compose up -d --remove-orphans")
    scan = upgrade.index(
        'if [ "$fetched" = yes ]; then\n    model_scan_after_a_download'
    )
    assert upgrade.index("compose up -d --remove-orphans") < scan
    engine = text.split("Starting the engine (the first start downloads the model)")[1]
    assert "expect_the_engine_download" in engine[:200]
    helper = text.split("model_scan_after_a_download() {")[1].split("\n}\n")[0]
    # In a subshell: a scan that does not pass never ends an upgrade.
    assert "( cmd_model_scan --after-download ) ||" in helper


def test_the_timer_is_a_unit_of_its_own_and_on_without_backups():
    units = HERE / "systemd"
    service = (units / "transcribe-model-scan.service").read_text(encoding="utf-8")
    timer = (units / "transcribe-model-scan.timer").read_text(encoding="utf-8")
    assert "ExecStart=__INSTALL_HOME__/transcribe model-scan --timer" in service
    assert "OnCalendar=*-*-* __MODEL_SCAN_TIME__:00 __TZ__" in timer
    assert "Persistent=true" in timer
    text = tool()
    install = text.split("\ninstall_timers() {")[1].split("\n}\n")[0]
    assert "transcribe-backup-drill transcribe-model-scan; do" in install
    assert "s|__MODEL_SCAN_TIME__|$scan_time|g" in install
    on = install.index("enable --now transcribe-model-scan.timer")
    assert on < install.index("if backup_on; then")
    # An upgrade cannot write a unit; the check says so until IT has.
    assert (
        "sudo ./transcribe install-timers"
        in text.split("check_the_timers() {")[1].split("\n}\n")[0]
    )
    example = (HERE / ".env.example").read_text(encoding="utf-8")
    assert "\nMODEL_SCAN_TIME=05:30\n" in example
    compose = (HERE / "compose.yaml").read_text(encoding="utf-8")
    assert 'MODEL_SCAN_TIME: "${MODEL_SCAN_TIME:-05:30}"' in compose


def test_the_five_messages_are_fixed_words_with_no_long_dash(sent):
    mail.model_files_first_recorded(["a model: 1 file"], 1, (0, 0))
    mail.model_files_updated(["x"])
    mail.model_files_changed_unasked(["x"])
    mail.model_file_failed(["x"])
    mail.model_scan_overdue(None)
    assert [about for about, _, _ in sent] == [
        "model_files_first_recorded",
        "model_files_updated",
        "model_files_changed_unasked",
        "model_file_failed",
        "model_scan_overdue",
    ]
    for _about, subject, body in sent:
        assert subject.startswith("Gideon Transcribe: ")
        assert not re.search("[\u2013\u2014]", subject + body)
    # With nothing beside the models, the first message says nothing of it.
    assert "other files sit beside" not in sent[0][2]


@pytest.mark.django_db
def test_a_folder_read_for_the_first_time_later_is_recorded_not_alarmed(sent):
    """The first night one folder would not open: when it does, its files are
    recorded as the other folder's were, and nobody is told they changed."""
    both = ["whisperx", "engine"]
    engine = document(a_file(root="engine"), root="engine")
    said = model_scan.record([engine], trigger="timer", attempted=both)
    assert said["first"] == 1 and said["unread"] == ["whisperx"]
    assert ModelScanStatus.the_one().recorded == "engine"
    sent.clear()
    said = model_scan.record(
        [document(a_file(), weights()), engine], trigger="timer", attempted=both
    )
    assert said["first"] == 2 and said["changes"] == [] and said["unexpected"] == 0
    assert [about for about, _, _ in sent] == ["model_files_first_recorded"]
    assert "2 model files" in sent[0][2] or "2 files" in sent[0][2]
    assert ModelScanStatus.the_one().recorded == "engine,whisperx"


@pytest.mark.django_db
def test_an_installation_with_no_model_files_is_sent_no_list(sent):
    absent = {"version": 1, "root": "engine", "absent": True}
    said = model_scan.record([absent], trigger="timer", attempted=["engine"])
    assert said["first"] == 0 and said["files"] == 0 and sent == []
    assert Row.objects.get(event="Model scan ran").outcome == "success"


def test_the_word_the_specification_and_the_guides_say_the_same():
    def read(name: str) -> str:
        return (HERE / name).read_text(encoding="utf-8")

    words = read("CONTEXT.md")
    assert "**Model scan**:\n" in words
    assert "_Avoid_: virus scan, malware scan, model audit" in words
    spec = read("docs/spec/SPEC-PHASE-1.md")
    assert "### The Model scan\n" in spec
    assert "- **2026-12-18, v1.301.0, at the maintainer's word**" in spec
    assert "| `MODEL_SCAN_TIME` | when the nightly Model scan runs" in spec
    assert "| Model files | From v1.302.0 a card of its own, **Model files**" in spec
    assert "- **2026-12-18, v1.302.0, at the maintainer's word**" in spec
    guide = read("docs/admin-guide.md")
    assert "## The Model scan\n" in guide
    assert "| `MODEL_SCAN_TIME` |" in read("docs/install.md")
    log = read("CHANGELOG.md")
    section = log.split("## v1.301.0, 2026-12-18\n")[1].split("\n## v1.300.0")[0]
    assert section.startswith("\n```\nModels: unchanged\nDatabase: migrates\n```\n")
    assert "sudo ./transcribe install-timers" in section
    card = log.split("## v1.302.0, 2026-12-18\n")[1].split("\n## v1.301.0")[0]
    assert card.startswith("\n```\nModels: unchanged\nDatabase: unchanged\n```\n")
    assert "**The card on the Status page.** **Model files**, beside Backup" in guide
    # Every subject a message carries is in the specification and the guide,
    # word for word, and each reason class and audit row in its appendix.
    for subject in (
        "the model files were recorded for the first time",
        "the model files were updated",
        "a model file changed and no update was run",
        "a model file failed its scan",
        "the model scan is overdue",
    ):
        assert f"Gideon Transcribe: {subject} |" in spec, subject
        assert f"| {subject} |" in guide, subject
    for reason in (
        model_scan.FILE_FAILED,
        model_scan.FILES_CHANGED,
        model_scan.SCAN_INCOMPLETE,
        model_scan.SCAN_OVERDUE,
    ):
        assert f"`{reason}`" in spec, reason
    for row in ("Model scan ran", "Model files changed", "Model scan overdue"):
        assert row in spec.split("## Appendix B. Audit rows")[1], row


# The tool's command, run with stand-ins for Docker and the app --------------------

BASH = shutil.which("bash")
needs_bash = pytest.mark.skipif(BASH is None, reason="no bash on this machine")

_STANDS_IN = r"""
set -euo pipefail
green() { printf 'green %s\n' "$1"; }
amber() { printf 'amber %s\n' "$1"; }
red() { printf 'red %s\n' "$1"; }
need_env() { :; }
transcription_is_on() { [ "${TRANSCRIPTION:-yes}" = "yes" ]; }
env_value() {
  case "$1" in
    APP_DATA_DIR) printf '%s' "$DATA" ;;
    APP_UID) printf 1001 ;;
    APP_GID) printf 1002 ;;
    RELEASE_TAG) printf 'v9.9.9' ;;
  esac
}
# Docker: `inspect` names the app's image; `run` is logged, then the reader
# it was fed is run here on the folder the mount names, or refused as Docker
# refuses a folder that is not there.
docker() {
  if [ "$1" = "inspect" ]; then echo "sha256:theappsimage"; return 0; fi
  printf '%s\n' "$*" >> "$DATA/docker.log"
  local source="" label="" previous=""
  for word in "$@"; do
    case "$word" in
      type=bind,source=*)
        source="${word#type=bind,source=}"
        source="${source%%,target=*}" ;;
    esac
    [ "$previous" = "--root" ] && label="$word"
    previous="$word"
  done
  if [ ! -d "$source" ]; then
    echo "docker: Error response from daemon: invalid mount config for" \
      "type \"bind\": bind source path does not exist: $source" >&2
    return 125
  fi
  if [ "${CLOSED:-}" = "$label" ]; then
    echo "docker: permission denied" >&2
    return 126
  fi
  "$PY" - --root "$label" "$source"
}
# The app: what it was handed is kept, and it answers as it was told to.
compose() {
  if [ "$1" = "ps" ]; then echo "container-of-the-app"; return 0; fi
  [ "${APP_UP:-yes}" = "yes" ] || return 1
  printf '%s\n' "$*" >> "$DATA/compose.log"
  cat > "$DATA/handed.jsonl"
  printf '%s\n' "$ANSWER"
}
"""

_SCAN = [
    "model_scan_folders",
    "read_one_model_folder",
    "cmd_model_scan",
    "model_scan_after_a_download",
]


def _run_the_tool(tmp_path, folder, command="cmd_model_scan", **env):
    source = tool()
    wanted = []
    for name in _SCAN:
        match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", source, re.M | re.S)
        assert match, name
        wanted.append(match.group(0))
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    service_env = tmp_path / "service.env"
    service_env.write_text(
        f"WHISPERX_UID=2001\nWHISPERX_GID=2002\nWHISPERX_MODELS_DIR={folder.as_posix()}\n",
        encoding="utf-8",
        newline="\n",
    )
    settings = {
        "DATA": data.as_posix(),
        "HERE": HERE.as_posix(),
        "SERVICE_ENV": service_env.as_posix(),
        "PY": Path(sys.executable).as_posix(),
        "ANSWER": "OK: 4 model files, none changed",
        **env,
    }
    probe = (
        "".join(f"{key}='{value}'\n" for key, value in settings.items())
        + _STANDS_IN
        + "\n".join(wanted)
        + f"\n{command}\n"
    )
    script = tmp_path / "probe.sh"
    script.write_text(probe, encoding="utf-8", newline="\n")
    done = subprocess.run(
        [BASH, script.as_posix()], capture_output=True, text=True, timeout=120
    )

    def lines(name):
        path = data / name
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    return done, lines("docker.log"), lines("compose.log"), lines("handed.jsonl")


@needs_bash
def test_the_command_reads_each_folder_and_hands_the_app_what_it_found(
    tmp_path, folder
):
    done, runs, asked, handed = _run_the_tool(tmp_path, folder)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "green 4 model files, none changed" in done.stdout
    # One container for each folder, on the image the app already runs on,
    # as the folder's own account, seeing that folder alone and no network.
    assert len(runs) == 2
    for run, account in zip(runs, ("2001:2002", "1001:1002"), strict=True):
        assert run.startswith("run --rm -i --network none --read-only --cap-drop ALL ")
        assert f"--user {account} --memory 1g --mount type=bind,source=" in run
        assert "--entrypoint python3 sha256:theappsimage - --root " in run
        assert run.count("--mount") == 1 and "target=/models,readonly" in run
    assert f"source={folder.as_posix()},target" in runs[0]
    assert runs[1].endswith("--root engine /models")
    # The app is handed one line for each folder: the first as read, the
    # second (no such folder on this server) as absent, and none was made.
    assert asked == [
        "exec -T app python manage.py record_model_scan record --trigger hand "
        "--attempted whisperx,engine"
    ]
    first, second = (json.loads(line) for line in handed)
    assert first["root"] == "whisperx" and first["complete"] is True
    assert len(first["files"]) == 4
    assert second == {"version": 1, "root": "engine", "absent": True}
    assert not (tmp_path / "data" / "models").exists()


@needs_bash
def test_the_timer_and_a_download_say_how_the_scan_was_started(tmp_path, folder):
    _, _, asked, _ = _run_the_tool(tmp_path, folder, "cmd_model_scan --timer")
    assert "--trigger timer --attempted whisperx,engine" in asked[0]
    done, _, asked, _ = _run_the_tool(tmp_path, folder, "cmd_model_scan --sideways")
    assert done.returncode == 1 and len(asked) == 1
    assert "model-scan takes no '--sideways'" in done.stdout
    # Without the Transcription piece, only the Local engine's folder is read.
    _, runs, asked, _ = _run_the_tool(
        tmp_path, folder, "cmd_model_scan --timer", TRANSCRIPTION="no"
    )
    assert asked[-1].endswith("--trigger timer --attempted engine")


@needs_bash
def test_a_scan_that_does_not_pass_says_so_and_never_ends_an_upgrade(tmp_path, folder):
    answer = (
        "FAIL: 1 of 4 model files failed the scan:\n"
        "  whisperx/torch/hub/checkpoints/timing.pth\n"
        "NOTE: 1 for a person to read:"
    )
    done, _, _, _ = _run_the_tool(tmp_path, folder, ANSWER=answer)
    assert done.returncode == 1
    assert "red 1 of 4 model files failed the scan:" in done.stdout
    assert "  whisperx/torch/hub/checkpoints/timing.pth" in done.stdout
    assert "amber 1 for a person to read:" in done.stdout
    assert "red The Model scan did not pass. The Operator address" in done.stdout
    # After a download the same answer is said, and the step goes on.
    done, _, asked, _ = _run_the_tool(
        tmp_path,
        folder,
        "model_scan_after_a_download; echo the upgrade went on",
        ANSWER=answer,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "--trigger download" in asked[-1]
    assert "amber The Model scan did not pass or could not be recorded" in done.stdout
    assert done.stdout.rstrip().endswith("the upgrade went on")


@needs_bash
def test_a_folder_docker_cannot_read_is_handed_over_as_unread(tmp_path, folder):
    done, runs, asked, handed = _run_the_tool(tmp_path, folder, CLOSED="whisperx")
    assert len(runs) == 2 and "--attempted whisperx,engine" in asked[0]
    # Nothing is handed over for the folder that would not open, so the app
    # concludes nothing about its files; Docker's words reach the terminal.
    assert [json.loads(line)["root"] for line in handed] == ["engine"]
    assert "could not be read, and this is what came back:" in done.stderr
    assert "permission denied" in done.stderr


@needs_bash
def test_an_app_that_does_not_answer_is_said_plainly(tmp_path, folder):
    done, runs, asked, _ = _run_the_tool(tmp_path, folder, APP_UP="no")
    assert done.returncode == 1 and len(runs) == 2 and asked == []
    assert "the app did not take the result, so nothing was recorded" in done.stdout
