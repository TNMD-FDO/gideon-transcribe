"""The `transcribe` script itself (v1.83.0): it parses, every command in its
usage block is dispatched and every dispatched command is in the usage block,
the pieces it adds are the app's pieces, and the pure profile helpers keep
their rule: adding one profile never removes another. Bash is on the CI
runner and on the office's server; where it is not, these are skipped."""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from core import pieces

HERE = Path(__file__).resolve().parent.parent.parent
SCRIPT = HERE / "transcribe"
BASH = shutil.which("bash")

needs_bash = pytest.mark.skipif(BASH is None, reason="no bash on this machine")


def text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


@needs_bash
def test_the_script_parses():
    done = subprocess.run([BASH, "-n", str(SCRIPT)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@needs_bash
def test_the_help_prints_every_command_in_the_header():
    """v1.133.0: the help had printed the header's first 32 lines while the
    command list ran to 41, so six commands never showed."""
    done = subprocess.run(
        [BASH, str(SCRIPT), "help"], capture_output=True, text=True, cwd=HERE
    )
    shown = set(re.findall(r"^\s*\./transcribe ([a-z-]+)", done.stdout, re.M))
    listed = set(re.findall(r"^#   \./transcribe ([a-z-]+)", text(), re.M))
    assert listed - shown == set(), f"in the header, not in the help: {listed - shown}"


def test_every_usage_line_is_dispatched_and_the_other_way_round():
    usage = set(re.findall(r"^#   \./transcribe ([a-z-]+)", text(), re.M))
    dispatch = set(re.findall(r"^([a-z-]+)\) (?:shift && )?cmd_", text(), re.M))
    # `help` is the usage itself; `status` and the rest are commands.
    assert usage - dispatch == set(), (
        f"in the usage block, not dispatched: {usage - dispatch}"
    )
    # Commands an operator is not told about are allowed only when they are
    # what the timers call or a step of another command.
    quiet = {"backup-weekly", "upgrade-finish"}
    assert dispatch - usage - quiet == set(), (
        f"dispatched, not in the usage block: {dispatch - usage - quiet}"
    )


def test_the_pieces_the_script_adds_are_the_apps():
    body = text().split("cmd_add() {", 1)[1].split("\n}\n", 1)[0]
    added = re.findall(r"^    ([a-z-]+)\)", body, re.M)
    assert tuple(added) == pieces.PIECES


def test_the_service_and_the_diarizer_are_behind_the_transcription_profile():
    compose = (HERE / "whisperx-service" / "compose.yaml").read_text(encoding="utf-8")
    # The services section alone: the networks section names a `whisperx` too.
    section = compose.split("\nservices:\n", 1)[1].split("\nsecrets:\n", 1)[0]
    services = re.split(r"^  ([a-z-]+):\n", section, flags=re.M)
    # re.split gives [head, name, body, name, body, ...]
    by_name = dict(zip(services[1::2], services[2::2], strict=True))
    for name in ("whisperx", "diarizer"):
        assert 'profiles: ["transcription"]' in by_name[name], name
    assert 'profiles: ["fast"]' in by_name["whisperx-fast"]
    # The card is a default, never a demand, so the stack starts without it.
    assert "WHISPERX_GPU_UUID:?" not in compose
    assert "WHISPERX_GPU_UUID:-unset" in compose
    example = (HERE / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^COMPOSE_PROFILES=transcription$", example, re.M)


def test_the_upgrade_hands_over_to_the_new_release():
    """v1.85.1: after the checkout the upgrade execs the checked-out script's
    own second half, so a step a release adds to the upgrade runs at the
    upgrade that brings it in; a tag without the subcommand runs the steps
    from the old script as before."""
    body = text()
    upgrade = body.split("cmd_upgrade() {", 1)[1].split("\n}\n", 1)[0]
    assert 'git -C "$HERE" checkout --quiet "$tag"' in upgrade
    assert "grep -q '^upgrade-finish)' \"$HERE/transcribe\"" in upgrade
    assert 'exec "$HERE/transcribe" upgrade-finish "$tag" "$before" "$build"' in upgrade
    assert 'finish_the_upgrade "$tag" "$before" "$build"' in upgrade
    finish = body.split("finish_the_upgrade() {", 1)[1].split("\n}\n", 1)[0]
    steps = ("set_env RELEASE_TAG", "migrate_the_profiles", "compose up -d")
    for step in steps:
        assert step in finish, step
    assert "cmd_check" in finish


@needs_bash
def test_the_card_fitting_rule(tmp_path):
    """v1.84.0: the batch size by the card's memory. The Local engine's
    share was fitted here too until v1.269.0, as the share that gave it a
    fixed 20 GB; it is now sized to the card, which the tests further down
    check."""
    probe = _sourced(["fit_the_card"]) + (
        "\nfor gb in 8 16 23 24 31 32 48 96; do"
        ' printf "%s:%s\\n" "$gb" "$(fit_the_card $gb)"; done\n'
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == [
        "8:",
        "16:4",
        "23:4",
        "24:8",
        "31:8",
        "32:16",
        "48:16",
        "96:16",
    ]


@needs_bash
def test_adding_one_profile_never_removes_another(tmp_path):
    env = tmp_path / ".env"
    env.write_text("COMPOSE_PROFILES=\n", encoding="utf-8")
    # The helpers, sourced out of the script with the pieces they need:
    # env_value and set_env read and write $ENV_FILE.
    source = text()
    wanted = []
    for name in ("env_value", "set_env", "profile_on", "profile_add", "profile_remove"):
        match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", source, re.M | re.S)
        assert match, name
        wanted.append(match.group(0))
    probe = (
        "set -euo pipefail\n"
        f'ENV_FILE="{env.as_posix()}"\n'
        + "\n".join(wanted)
        + "\nprofile_add transcription\nprofile_add llm\nprofile_add transcription\n"
        "profile_remove llm\nprofile_add fast\nprofile_remove transcription\n"
        "env_value COMPOSE_PROFILES\n"
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "fast"


def test_the_scripts_budgets_are_the_apps():
    """v1.92.0: the four card budgets the install fits by are the four the
    app draws the Installation page from."""
    source = text()
    for name, value in (
        ("TRANSCRIPTION_GB", pieces.TRANSCRIPTION_GB),
        ("DIARIZER_GB", pieces.DIARIZER_GB),
        ("MODEL_GB", pieces.MODEL_GB),
        ("ENGINE_OVERHEAD_GB", pieces.ENGINE_OVERHEAD_GB),
        ("ENGINE_BEYOND_GB", f'"{pieces.ENGINE_BEYOND_GB}"'),
        ("ENGINE_GB", pieces.ENGINE_GB),
        ("ENGINE_AT_ONCE", pieces.ENGINE_AT_ONCE),
        ("FAST_LANE_GB", pieces.FAST_LANE_GB),
        ("LEAST_CARD_GB", pieces.LEAST_CARD_GB),
    ):
        assert re.search(rf"^{name}={value}$", source, re.M), name


def _sourced(names: list[str], extra: str = "") -> str:
    source = text()
    wanted = [extra] if extra else []
    for name in names:
        match = re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", source, re.M | re.S)
        assert match, name
        wanted.append(match.group(0))
    budgets = "\n".join(
        re.findall(
            r"^(?:(?:TRANSCRIPTION|DIARIZER|MODEL|ENGINE_OVERHEAD|ENGINE|FAST_LANE"
            r"|LEAST_CARD)_GB=\d+|ENGINE_BEYOND_GB=\"[\d.]+\"|ENGINE_AT_ONCE=\d+)$",
            source,
            re.M,
        )
    )
    return "set -euo pipefail\n" + budgets + "\n" + "\n".join(wanted)


@needs_bash
def test_a_fixed_answer_takes_its_first_letter_and_asks_again_on_no_match():
    """v1.92.0: one rule for every question with fixed answers."""
    probe = _sourced(["ask", "ask_choice", "ask_yes_no"]) + (
        '\nprintf "%s|" "$(ask_choice "The engine" none "local|shared|none")"'
        '\nprintf "%s|" "$(ask_choice "The certificate" own "own|self-signed")"'
        '\nask_yes_no "Go on?" yes && printf "yes|" || printf "no|"'
        '\nask_yes_no "Go on?" yes && printf "yes|" || printf "no|"'
        "\n"
    )
    # "S" is shared; "maybe" then "self" is asked again then taken; Enter is
    # the default; "N" is no.
    done = subprocess.run(
        [BASH, "-c", probe],
        input="S\nmaybe\nself\n\nN\n",
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "shared|self-signed|yes|no|"
    assert "Please answer one of: own self-signed" in done.stderr


@needs_bash
def test_the_ladder_says_where_this_server_sits():
    """v1.92.0: the row for a server with no card, a small card, a card with
    room for the engine, and a card with room for everything."""
    probe = _sourced(["fit_the_card", "this_server_line", "print_the_ladder"]) + (
        '\nfor gb in "" 12 24 72 96; do this_server_line "$gb"; echo ---; done'
        "\nprint_the_ladder 24 | head -3\n"
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    out = done.stdout
    rows = out.split("---\n")
    assert "This server: no card." in rows[0] and "an engine on the LAN" in rows[0]
    assert "a 12 GB card, under the 16 GB" in rows[1]
    assert (
        "a 24 GB card. Transcription at batch size 8, recordings up to about two hours."
        in rows[2]
    )
    assert (
        "The Local engine needs 72 GB in all" in rows[2]
        and "No room for the fast lane" in rows[2]
    )
    assert (
        "a 72 GB card. Transcription at batch size 16, the measured speed." in rows[3]
    )
    assert (
        "Room for the Local engine" in rows[3]
        and "No room left for the fast lane" in rows[3]
    )
    assert "Room for the fast lane too." in rows[4]
    assert "What a server has, and what that opens:" in rows[5]


@needs_bash
def test_the_cards_memory_is_read_to_the_nearest_gigabyte():
    """v1.92.1: a 96 GB card reports 97,887 MiB and read as 95 GB."""
    probe = _sourced(["mib_to_gb"]) + (
        "\nfor mb in 97887 98304 24576 24000 16380 8192; do"
        ' printf "%s:%s " "$mb" "$(mib_to_gb $mb)"; done\n'
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == [
        "97887:96",
        "98304:96",
        "24576:24",
        "24000:23",
        "16380:16",
        "8192:8",
    ]
    body = text()
    prerequisites = body.split("prerequisites() {", 1)[1].split("\n}\n", 1)[0]
    assert "DRIVER_FLOOR" in prerequisites and re.search(
        r"^DRIVER_FLOOR=570$", body, re.M
    )
    migrate = body.split("migrate_the_card_memory() {", 1)[1].split("\n}\n", 1)[0]
    assert '[ "$gb" != "$(env_value CARD_MEMORY_GB)" ]' in migrate


def test_every_prerequisite_failure_names_its_step():
    """v1.93.1: a stranger on a bare machine reads which step of the guide
    puts each missing thing right, and the guide's failure table has a row
    for each failure in the script's own words."""
    body = text()
    prerequisites = body.split("prerequisites() {", 1)[1].split("\n}\n", 1)[0]
    guide = (HERE / "docs" / "install.md").read_text(encoding="utf-8")
    for words in (
        "there is no docker on this server; the install guide's Step 0 installs it",
        "the docker compose plugin is not installed, or this account is not in "
        "the docker group yet; the install guide's Step 0 has both",
        "account; the install guide's Step 1 makes it",
    ):
        assert words in prerequisites, words
        assert words in guide, words
    assert "server preparation" not in prerequisites


def test_the_install_prints_the_ladder_checks_cdi_and_offers_the_rest():
    body = text()
    install = body.split("cmd_install() {", 1)[1].split("\n}\n", 1)[0]
    assert 'print_the_ladder "$(largest_card_gb)"' in install
    assert "ask_the_engine" in install and install.index(
        "ask_the_card"
    ) < install.index("ask_the_engine")
    assert 'ask_yes_no "Do the rest now, in that order?" yes' in install
    prerequisites = body.split("prerequisites() {", 1)[1].split("\n}\n", 1)[0]
    assert "nvidia-ctk cdi list" in prerequisites
    bring_up = body.split("cmd_bring_up() {", 1)[1].split("\n}\n", 1)[0]
    for step in (
        "compose pull --quiet",
        "whisperx selftest",
        "whisperx pull",
        "compose up -d",
        "create-local-admin",
        "cmd_check",
    ):
        assert step in bring_up, step
    check = body.split("cmd_check() {", 1)[1].split("\n}\n", 1)[0]
    assert "refits it" in check
    finish = body.split("finish_the_upgrade() {", 1)[1].split("\n}\n", 1)[0]
    assert "migrate_the_card_memory" in finish


@needs_bash
def test_the_os_drive_helper_judges_by_the_nearest_folder_that_exists():
    """v1.125.0: the root is the OS drive, a folder not made yet is judged by
    the nearest parent that exists, and the install's question and the
    check both call the helper."""
    source = text()
    match = re.search(r"^on_the_os_drive\(\) \{\n.*?^\}\n", source, re.M | re.S)
    assert match
    probe = (
        "set -uo pipefail\n" + match.group(0) + "\nfor p in / /no/such/folder/yet; do"
        ' if on_the_os_drive "$p"; then echo "$p:os"; else echo "$p:own"; fi; done\n'
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["/:os", "/no/such/folder/yet:os"]
    asked = source.index('ask "The app data folder')
    assert 'on_the_os_drive "$value"' in source[asked : asked + 400]
    assert 'ask_yes_no "  Use it anyway?" no' in source[asked : asked + 800]
    assert source.count("on_the_os_drive") == 4


def test_the_check_sends_one_test_message_and_never_counts_mailboxes():
    """v1.129.1: the check's Email section proves the relay with one test
    message and no more; the count of Sign-in members without a mail value
    is gone at the maintainer's word. And the backup section says it could
    not read the secrets without sudo rather than calling them empty."""
    source = text()
    mail = source.split("check_the_mail() {", 1)[1].split("\n}\n", 1)[0]
    assert "mail_check test" in mail and "mail_check count" not in mail
    assert source.count("mail_check count") == 0
    backup = source.split("check_the_backup() {", 1)[1].split("\n}\n", 1)[0]
    sudo_note = backup.index("could not read the secrets folder without sudo")
    assert sudo_note < backup.index("secrets/backup_ssh_key is empty")
    assert "sudo -n true 2>/dev/null" in backup[:sudo_note]


def test_the_directory_check_runs_inside_django():
    """v1.149.0: the check's directory section had run a bare `python -c`
    that imported the Units lines before Django loaded, and printed FAIL on
    every upgrade since v1.147.0; it runs through manage.py shell now."""
    source = text()
    after = source.split('echo "The directory"', 1)[1]
    section = after.split('echo "The WhisperX service"', 1)[0]
    assert 'python manage.py shell -v 0 -c "' in section
    assert "directory.test_connection()" in section
    assert 'python -c "' not in section


# The wider check (v1.229.0) ---------------------------------------------------

_SAYS = (
    'pass() { echo "  pass  $1"; }\n'
    'note() { echo "  note  $1"; }\n'
    'green() { echo "$1"; }\n'
    'amber() { echo "$1"; }\n'
)


def _figures() -> str:
    """The wider check's own numbers, as the script sets them."""
    found = re.findall(
        r"^(?:LEAST_CORES|LEAST_MEMORY_GB|DOCKER_GB_TO_KEEP|DATA_GB_TO_KEEP"
        r"|USUAL_PORT|ROOT_GB_TO_BUILD)=\d+$|^REACH_HOSTS=.*$|^MAP_BUILD_HOST=.*$",
        text(),
        re.M,
    )
    assert len(found) == 8, found
    return "\n".join(found) + "\n"


def test_the_install_still_stops_for_three_things_and_no_more():
    """v1.229.0: the opening checks say much more, and what stops an install
    is what stopped it before: Docker, the Compose plugin and the account."""
    body = text()
    prerequisites = body.split("prerequisites() {", 1)[1].split("\n}\n", 1)[0]
    assert prerequisites.count("ok=no") == 3
    for called in (
        "check_the_system",
        "check_the_room",
        "check_the_port",
        "check_the_reach",
    ):
        assert f"\n  {called}\n" in prerequisites, called
    for name in ("check_the_system", "check_the_room", "check_the_reach"):
        one = body.split(f"{name}() {{", 1)[1].split("\n}\n", 1)[0]
        assert "fail " not in one and "ok=no" not in one, name
    preflight = body.split("cmd_preflight() {", 1)[1].split("\n}\n", 1)[0]
    assert "if prerequisites; then" in preflight
    assert "need_env" not in preflight
    # The name is judged right after it is typed.
    facts = body.split("ask_the_address() {", 1)[1].split("\n}\n", 1)[0]
    assert (
        'set_env APP_HOSTNAME "$value"\n  say_whether_the_name_resolves "$value"'
        in facts
    )


@needs_bash
def test_the_room_where_docker_keeps_its_images_is_said_three_ways():
    probe = (
        _sourced(
            ["check_the_room"],
            _SAYS
            + _figures()
            + "ENV_FILE=/nowhere/.env\ndata_volume_present() { return 1; }\n"
            + 'largest_other_drive() { echo "$DRIVE"; }\n'
            + 'root_gb_free() { echo "$ROOM"; }\n',
        )
        + "\nROOM=150 DRIVE='900 /srv/data' check_the_room"
        + "\nROOM=60 DRIVE='' check_the_room"
        + "\nROOM=30 DRIVE='' check_the_room"
        + "\necho went-on\n"
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "pass  150 GB free where Docker keeps its images" in out
    assert (
        "note  60 GB free where Docker keeps its images; the guide asks for 100" in out
    )
    assert "note  only 30 GB free where Docker keeps its images" in out
    assert (
        "pass  a drive apart from the operating system's at /srv/data with 900" in out
    )
    assert "note  no drive apart from the operating system's was found" in out
    assert out.rstrip().endswith("went-on")


@needs_bash
def test_a_host_that_does_not_answer_is_a_note_that_says_what_it_is_for():
    probe = (
        _sourced(
            ["what_a_host_is_for", "check_the_reach"],
            _SAYS
            + _figures()
            + "ENV_FILE=/nowhere/.env\n"
            + 'answers_from_here() { [ "$1" != "$SILENT" ]; }\n',
        )
        + "\nSILENT=none check_the_reach"
        + "\nSILENT=huggingface.co check_the_reach"
        + "\necho went-on"
        + "\nSILENT=build.protomaps.com check_the_reach"
        + "\necho installed"
        # Once installed, the street map's host is the fetch command's own
        # business: ./transcribe check does not go on about it.
        + '\nENV_FILE="$BASH"; SILENT=build.protomaps.com check_the_reach\n'
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    out, later = done.stdout.split("went-on\n")
    assert (
        "pass  github.com, ghcr.io, registry-1.docker.io and huggingface.co "
        "answer from here" in out
    )
    assert "note  huggingface.co does not answer from here: the models" in out
    assert "protomaps" not in out
    # v1.232.0: the street map's host is a note of its own, before an install
    # only, and it says the map can be placed by hand without it.
    before, after = later.split("installed\n")
    assert "pass  github.com, ghcr.io" in before
    assert (
        "note  build.protomaps.com does not answer from here: the street map "
        "cannot be fetched with ./transcribe basemap fetch" in before
    )
    assert "placed by hand" in before
    assert "pass  github.com, ghcr.io" in after and "protomaps" not in after


@needs_bash
def test_the_system_line_passes_ubuntu_24_and_notes_anything_else():
    def run(ident: str, version: str) -> str:
        probe = (
            _sourced(
                ["check_the_system"],
                _SAYS
                + _figures()
                + 'os_release_value() { case "$1" in '
                + f"ID) echo {ident} ;; VERSION_ID) echo {version} ;; "
                + "*) echo 'Some System 9' ;; esac; }\n",
            )
            + "\ncheck_the_system\n"
        )
        done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        return done.stdout

    assert "pass  Ubuntu 24.04" in run("ubuntu", "24.04")
    assert "pass  Ubuntu 26.04" in run("ubuntu", "26.04")
    assert "note  this is Ubuntu 22.04" in run("ubuntu", "22.04")
    assert "note  this is Some System 9" in run("debian", "13")


@needs_bash
def test_the_image_store_check_goes_on_where_the_config_has_no_root_line():
    """v1.229.0: called plainly, as ./transcribe check calls it, a config
    with no root line (the file the package ships) or no config at all made
    the search fail under the script's strict mode and ended the script
    there, silently. And containerd 2 writes the path in single quotes."""
    probe = (
        _sourced(["check_the_containerd_root"], _SAYS)
        + "\ncheck_the_containerd_root\necho went-on\n"
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.rstrip().endswith("went-on")
    one = text().split("check_the_containerd_root() {", 1)[1].split("\n}\n", 1)[0]
    assert '| tr -d "\\"\'" |' in one and "|| true)" in one


def test_the_guide_has_a_row_for_every_note_of_the_wider_check():
    """Each row is in the guide in full, and its fixed words are the
    script's own (the figures in a line come from the script's numbers)."""
    guide = (HERE / "docs" / "install.md").read_text(encoding="utf-8")
    table = guide.split("## 6. When it fails", 1)[1].split("## 7. Upgrade", 1)[0]
    for in_the_guide, in_the_script in (
        (
            "the install guide is written for Ubuntu Server 24.04 or newer",
            "the install guide is written for Ubuntu Server 24.04 or newer",
        ),
        ("the app wants about 4 cores and 16 GB", "the app wants about"),
        (
            "an image cannot be built here with under 40 GB",
            "an image cannot be built here with under",
        ),
        ("the guide asks for 100 GB there", "the guide asks for"),
        (
            "no drive apart from the operating system's was found",
            "no drive apart from the operating system's was found",
        ),
        (
            "port 8443 is already in use on this server",
            "is already in use on this server",
        ),
        ("does not answer from here", "does not answer from here"),
        (
            "is not in DNS yet, as seen from this server.",
            "is not in DNS yet, as seen from this server.",
        ),
    ):
        assert in_the_guide in table, in_the_guide
        assert in_the_script in text(), in_the_script
    assert "`./transcribe preflight`" in guide


# The one screen (v1.230.0) ----------------------------------------------------

_SCREEN = [
    "is_unset",
    "asked_for",
    "needs_a_person",
    "mark_or_unmark",
    "card_usual_answer",
    "screen_label",
    "screen_value",
    "the_screen",
]

_SCREEN_STANDS_IN = (
    'HERE=/nowhere\nASK_PIECES=""\nASK_ALL=no\nNETWORK_PROPOSED=yes\n'
    'env_value() { case "$1" in APP_HOSTNAME) echo app.example.internal ;; '
    "HTTPS_PORT) echo 8443 ;; BIND_ADDRESS) echo 10.0.0.12 ;; "
    "ALLOWED_CLIENT_CIDRS) echo 10.0.0.0/24 ;; APP_DATA_DIR) echo /data/app ;; "
    "TZ) echo Europe/London ;; esac; }\n"
    "folder_gb_free() { echo 900; }\n"
    "certificate_is_self_signed() { return 1; }\n"
    'card_count() { echo "$CARDS"; }\n'
    'largest_card_gb() { echo "$CARD_GB"; }\n'
)


def test_a_first_install_asks_the_address_then_shows_the_screen():
    """v1.230.0: one typed answer, one screen, then the same pieces in the
    same order, each asked or taken as proposed; a reconfigure asks every
    question as it always did."""
    body = text()
    install = body.split("cmd_install() {", 1)[1].split("\n}\n", 1)[0]
    first = install.split('if [ "$reconfigure" = "yes" ]; then', 1)[1]
    again, first = first.split("  else\n", 1)
    assert "ASK_ALL=yes" in again and "ask_the_office_facts" in again
    order = [
        "ask_the_address",
        "propose_the_office_facts",
        "choose_on_the_screen",
        "write_what_the_server_decides",
        'piece certificate "The certificate" ask_the_certificate',
        'piece directory "Sign-in" cmd_directory',
        "make_the_secrets",
        'piece card "Transcription" ask_the_card',
        'piece engine "The AI assistant" ask_the_engine',
        'piece fast-lane "The fast lane" ask_the_fast_lane',
        'piece backup "Backup" ask_the_backup',
        "backup_on || install_timers",
        'piece mail "Mail" ask_the_mail',
    ]
    places = [first.index(one) for one in order]
    assert places == sorted(places)
    # Every question the reconfigure asks is still one question each.
    facts = body.split("ask_the_office_facts() {", 1)[1].split("\n}\n", 1)[0]
    for one in (
        "ask_the_address",
        "ask_the_port",
        "ask_the_lan_address",
        "ask_who_may_connect",
        "ask_the_data_folder",
        "ask_the_time_zone",
        "write_what_the_server_decides",
    ):
        assert f"\n  {one}" in facts, one


@needs_bash
def test_a_piece_taken_as_proposed_answers_with_what_is_there_and_never_a_placeholder():
    probe = _sourced(["ask", "ask_choice", "ask_yes_no"]) + (
        "\nTAKE_DEFAULTS=1"
        '\nprintf "%s|" "$(ask "The port" 8443)"'
        '\nprintf "%s|" "$(ask "The backup target" "")"'
        '\nprintf "%s|" "$(ask "The address" "<hostname>")"'
        '\nprintf "%s|" "$(ask_choice "The engine" none "local|shared|none")"'
        '\nprintf "%s|" "$(ask_choice "The certificate" nothing "own|self-signed")"'
        "\n"
    )
    # Only two answers are read: the placeholder's, and the choice whose
    # usual answer matched nothing.
    done = subprocess.run(
        [BASH, "-c", probe],
        input="typed.example.internal\nself\n",
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "8443||typed.example.internal|none|self-signed|"


@needs_bash
def test_the_screen_says_what_is_proposed_for_the_server_it_is_on():
    def screen(cards: str, gb: str, then: str = "") -> str:
        probe = (
            _sourced(_SCREEN, _SCREEN_STANDS_IN + f"CARDS={cards}\nCARD_GB={gb}\n")
            + f"\n{then}\nthe_screen\n"
        )
        done = subprocess.run(
            [BASH, "-c", probe], capture_output=True, text=True, timeout=120
        )
        assert done.returncode == 0, done.stderr
        return done.stdout

    none = screen("0", "")
    assert "Enter to go on, or a number to change a line." in none
    assert " 1  The address       app.example.internal" in none
    assert " 4  Who may connect   10.0.0.0/24  (this server's own network" in none
    assert " 5  The data folder   /data/app  (900 GB free)" in none
    assert " 7  The certificate   self-signed, made now" in none
    assert " 8  Sign-in           Local admins only" in none
    assert " 9  Transcription     not installed, no card" in none
    assert "10  The AI assistant  off, no engine" in none
    assert "The fast lane" not in none
    assert "12  Mail              none" in none and "13  " not in none

    one = screen("1", "72")
    assert " 9  Transcription     on, with this server's card  (72 GB)" in one
    assert "10  The AI assistant  the Local engine, on the same card" in one
    assert "11  The fast lane     off" in one and "13  Mail" in one

    # 24 GB carries transcription and not the engine beside it, and nor
    # does the 48 GB that held the small model (v1.269.0).
    assert "10  The AI assistant  off, no engine" in screen("1", "24")
    assert "10  The AI assistant  off, no engine" in screen("1", "48")

    small = screen("1", "12")
    assert "not installed: the card has 12 GB, under the 16 GB it needs" in small
    assert "The fast lane" not in small

    two = screen("2", "48")
    assert " 9  Transcription     asked when you go on: 2 cards here" in two

    marked = screen("0", "", "mark_or_unmark directory; mark_or_unmark backup")
    assert " 8  Sign-in           asked when you go on" in marked
    assert "11  Backup            asked when you go on" in marked
    again = screen("0", "", "mark_or_unmark directory; mark_or_unmark directory")
    assert " 8  Sign-in           Local admins only" in again


@needs_bash
def test_a_piece_is_asked_when_marked_and_otherwise_says_one_line():
    probe = (
        _sourced(
            ["asked_for", "needs_a_person", "piece"],
            'ASK_PIECES=""\nASK_ALL=no\n'
            "card_count() { echo 0; }\n"
            'green() { printf "%s\\n" "$1"; }\n'
            'amber() { printf "\\033[33m%s\\033[0m\\n" "$1"; }\n'
            'state_words() { echo "as it stands"; }\n'
            'a_piece() { echo "A long explanation."; amber "A warning."; '
            'echo "mode:${TAKE_DEFAULTS:-asked}"; }\n'
            'a_failing_piece() { echo "What went wrong."; return 3; }\n',
        )
        + '\npiece backup "Backup" a_piece'
        + '\nASK_PIECES=" backup"\npiece backup "Backup" a_piece'
        + '\nASK_PIECES=""\nASK_ALL=yes\npiece backup "Backup" a_piece'
        + '\nASK_ALL=no\npiece mail "Mail" a_failing_piece || echo "stopped:$?"\n'
    )
    done = subprocess.run(
        [BASH, "-c", probe], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", one) for one in done.stdout.splitlines()]
    assert lines == [
        # Taken as proposed: the warning and one line, no explanation.
        "A warning.",
        "  set   Backup: as it stands",
        # Marked on the screen: its own words, in full, and it is asked.
        "A long explanation.",
        "A warning.",
        "mode:asked",
        # A reconfigure asks everything.
        "A long explanation.",
        "A warning.",
        "mode:asked",
        # A piece that fails says everything it said, and the failure stands.
        "What went wrong.",
        "stopped:3",
    ]


@needs_bash
def test_who_may_connect_is_proposed_as_the_servers_own_network():
    probe = (
        _sourced(
            ["own_network_of"],
            "ip() { "
            'echo "10.0.0.0/24 dev eth0 proto kernel scope link src 10.0.0.12 x"; '
            'echo "172.17.0.0/16 dev docker0 scope link src 172.17.0.1"; }\n',
        )
        + '\nprintf "%s|" "$(own_network_of 10.0.0.12)"'
        + '\nprintf "%s|" "$(own_network_of 10.0.0.1)"'
        + '\nprintf "%s|" "$(own_network_of 172.17.0.1)"\n'
    )
    done = subprocess.run(
        [BASH, "-c", probe], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "10.0.0.0/24||172.17.0.0/16|"


@needs_bash
def test_the_free_space_of_a_value_that_is_no_path_does_not_spin():
    """Found by a trial install on a Windows shell, where a path came back
    as a drive letter with no folder above it: the climb to the nearest
    folder that exists has to end."""
    probe = (
        _sourced(["folder_gb_free"])
        + '\ndirname() { echo "$1"; }\n'
        + "folder_gb_free no-such-thing-anywhere; echo ended\n"
    )
    done = subprocess.run(
        [BASH, "-c", probe], capture_output=True, text=True, timeout=30
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "ended"


# The street map with one command (v1.232.0) -----------------------------------

_STATES = [
    "AL",
    "AK",
    "AZ",
    "AR",
    "CA",
    "CO",
    "CT",
    "DE",
    "FL",
    "GA",
    "HI",
    "ID",
    "IL",
    "IN",
    "IA",
    "KS",
    "KY",
    "LA",
    "ME",
    "MD",
    "MA",
    "MI",
    "MN",
    "MS",
    "MO",
    "MT",
    "NE",
    "NV",
    "NH",
    "NJ",
    "NM",
    "NY",
    "NC",
    "ND",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VT",
    "VA",
    "WA",
    "WV",
    "WI",
    "WY",
]
_TERRITORIES = ["PR", "VI", "GU", "MP", "AS"]

_MAP = [
    "map_areas",
    "area_line",
    "area_name",
    "areas_in_words",
    "areas_named",
    "area_boxes",
    "region_of",
    "newest_build",
    "build_in_words",
    "map_note_value",
    "write_the_map_note",
    "size_said",
    "whole_gb",
    "keep_sudo_awake",
    "map_tool",
    "choose_the_areas",
    "basemap_fetch",
    "cmd_basemap",
    "ask",
    "ask_choice",
    "ask_yes_no",
]


def _map_figures() -> str:
    found = re.findall(
        r"^(?:MAP_TOOL_IMAGE|MAP_BUILD_HOST|MAP_MARGIN|MAP_SPARE_GB|WHOLE_COUNTRY_GB"
        r"|LOWER_48_BOX|AREAS_APART|DATA_GB_TO_KEEP)=.*$",
        text(),
        re.M,
    )
    assert len(found) == 8, found
    return "\n".join(found) + "\n"


def _areas() -> dict[str, dict]:
    table = text().split("cat <<'AREAS'\n", 1)[1].split("\nAREAS\n", 1)[0]
    found = {}
    for line in table.splitlines():
        code, name, boxes, other = line.split("|")
        found[code] = {
            "name": name,
            "boxes": [tuple(float(v) for v in box.split(",")) for box in boxes.split()],
            "other": [one for one in other.split(";") if one],
        }
    return found


def test_the_areas_are_the_fifty_states_the_district_and_the_five_territories():
    """Offices across the whole country use the app, the territories among
    them: none can be dropped from the table by accident, and every one that
    does not adjoin the others is cut by its own rectangle."""
    areas = _areas()
    assert sorted(areas) == sorted([*_STATES, "DC", *_TERRITORIES])
    for code, area in areas.items():
        for west, south, east, north in area["boxes"]:
            assert -180 <= west < east <= 180 and -90 < south < north < 90, code
    figures = _map_figures()
    low = re.search(r'^LOWER_48_BOX="(.*)"$', figures, re.M).group(1)
    west, south, east, north = (float(v) for v in low.split(","))
    apart = re.search(r'^AREAS_APART="(.*)"$', figures, re.M).group(1).split()
    assert sorted(apart) == sorted(["AK", "HI", *_TERRITORIES])
    for code, area in areas.items():
        if code in apart:
            continue
        ((w, s, e, n),) = area["boxes"]
        assert west <= w and south <= s and e <= east and n <= north, code
    # Alaska's last islands lie past the date line, and no rectangle crosses it.
    assert sorted(box[0] for box in areas["AK"]["boxes"])[0] == -180.0
    assert sorted(box[2] for box in areas["AK"]["boxes"])[-1] == 180.0


@needs_bash
def test_an_area_is_named_by_code_or_by_name_and_a_stranger_is_refused():
    def named(typed: str) -> tuple[int, str]:
        probe = _sourced(_MAP[:5], _map_figures()) + f"\nareas_named '{typed}'\n"
        done = subprocess.run(
            [BASH, "-c", probe], capture_output=True, text=True, timeout=60
        )
        return done.returncode, done.stdout

    assert named("co pr gu") == (0, "CO PR GU")
    assert named("New York, guam") == (0, "NY GU")
    assert named("Puerto Rico") == (0, "PR")
    assert named("the virgin islands; CNMI, d.c.") == (0, "VI MP DC")
    assert named("co CO Colorado") == (0, "CO")
    # The whole country takes the place of anything named beside it.
    assert named("CO, US") == (0, "US")
    assert named("PT") == (1, "PT")
    # Two words that are not one name need a comma between them.
    assert named("New York Guam") == (1, "New York")

    probe = _sourced(_MAP[:5], _map_figures()) + (
        "\nareas_in_words CO PR GU; echo"
        "\nareas_in_words DC VI; echo"
        "\nareas_in_words MP; echo"
        "\nareas_in_words US; echo\n"
    )
    done = subprocess.run(
        [BASH, "-c", probe], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [
        "Colorado, Puerto Rico and Guam",
        "the District of Columbia and the US Virgin Islands",
        "the Northern Mariana Islands",
        "the whole United States and its territories",
    ]


@needs_bash
def test_the_whole_country_takes_in_every_state_and_every_territory():
    probe = _sourced(_MAP[:7], _map_figures()) + "\narea_boxes US | region_of\n"
    done = subprocess.run(
        [BASH, "-c", probe], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr
    region = json.loads(done.stdout)
    assert region["type"] == "FeatureCollection"
    boxes = []
    for feature in region["features"]:
        assert feature["geometry"]["type"] == "Polygon"
        (ring,) = feature["geometry"]["coordinates"]
        assert len(ring) == 5 and ring[0] == ring[-1]
        lons = [point[0] for point in ring]
        lats = [point[1] for point in ring]
        assert min(lons) >= -180 and max(lons) <= 180
        boxes.append((min(lons), min(lats), max(lons), max(lats)))
    # The lower 48 as one rectangle, Alaska's two, Hawaii and the five territories.
    assert len(boxes) == 9

    def held(lon: float, lat: float) -> bool:
        return any(w <= lon <= e and s <= lat <= n for w, s, e, n in boxes)

    places = {
        "San Juan, Puerto Rico": (-66.11, 18.47),
        "Charlotte Amalie, US Virgin Islands": (-64.93, 18.34),
        "Hagatna, Guam": (144.75, 13.47),
        "Saipan, Northern Mariana Islands": (145.75, 15.19),
        "Pago Pago, American Samoa": (-170.70, -14.28),
        "Honolulu, Hawaii": (-157.86, 21.31),
        "Anchorage, Alaska": (-149.90, 61.22),
        "Attu, Alaska, past the date line": (172.90, 52.90),
        "Key West, Florida": (-81.78, 24.56),
        "Seattle, Washington": (-122.33, 47.61),
        "Eastport, Maine": (-66.98, 44.91),
        "San Diego, California": (-117.16, 32.72),
    }
    for place, (lon, lat) in places.items():
        assert held(lon, lat), place
    assert not held(2.35, 48.86), "Paris"
    # Each rectangle is widened by the margin, so a path that crosses a
    # state line or the border still has its streets.
    one = _sourced(_MAP[:7], _map_figures()) + "\narea_boxes CO | region_of\n"
    done = subprocess.run([BASH, "-c", one], capture_output=True, text=True, timeout=60)
    (ring,) = json.loads(done.stdout)["features"][0]["geometry"]["coordinates"]
    assert ring[0] == [-109.17, 41.11] and ring[2] == [-101.94, 36.89]


_MAP_STANDS_IN = r"""
APP_USER=nobody
FAILURES=0
green() { printf '%s\n' "$1"; }
amber() { printf '%s\n' "$1"; }
red() { printf '%s\n' "$1"; }
pass() { echo "  pass  $1"; }
note() { echo "  note  $1"; }
need_env() { :; }
env_value() {
  case "$1" in
    APP_DATA_DIR) printf '%s' "$DATA" ;;
    APP_UID) printf 1001 ;;
    *) printf 1002 ;;
  esac
}
make_the_data_folders() { mkdir -p "$DATA/maps"; }
folder_gb_free() { echo "$FREE"; }
answers_from_here() { [ "${REACH:-yes}" = "yes" ]; }
# sudo, with or without its "never prompt" flag.
sudo() {
  if [ "$1" = "-n" ]; then shift; fi
  "$@"
}
chown() { :; }
install() { cp "${@: -2:1}" "${@: -1}"; }
# Today's build is not there yet; yesterday's is.
build_answers() { [ "$1" = "$(date -u -d '1 days ago' +%Y%m%d)" ]; }
# The tool: a dry run says a size; a fetch writes a map file, or fails.
docker() {
  echo "docker $*" >>"$DATA/docker.log"
  local host=""
  while [ $# -gt 0 ]; do
    case "$1" in -v) host="${2%:/work}" ;; esac
    case "$1" in
      --dry-run)
        echo "extract.go:612: Extract transferred 81 MB (overfetch 0.05)" \
          "for an archive size of ${SIZE:-78 MB}"
        return 0
        ;;
    esac
    shift
  done
  [ -s "$host/.region.geojson" ] || { echo "no region file"; return 9; }
  case "${FETCH:-whole}" in
    whole) printf 'PMTiles-new' >"$host/.basemap.fetching.pmtiles" ;;
    cut) printf '\0\0\0\0\0\0\0half' >"$host/.basemap.fetching.pmtiles" ;;
    drop) printf 'half' >"$host/.basemap.fetching.pmtiles"; return 1 ;;
  esac
}
"""


def _fetch(tmp_path, command: str, typed: str = "\n", **env: str):
    data = tmp_path / "data"
    (data / "maps").mkdir(parents=True, exist_ok=True)
    settings = "".join(f"{key}='{value}'\n" for key, value in env.items())
    probe = (
        _sourced(
            _MAP,
            _map_figures()
            + f"DATA='{data.as_posix()}'\nFREE=900\n"
            + settings
            + _MAP_STANDS_IN,
        )
        + f"\n{command}\n"
    )
    # Run from a file, not from the command line: a script this long, with
    # this many quotes, does not survive a Windows command line whole.
    script = tmp_path / "probe.sh"
    script.write_text(probe, encoding="utf-8", newline="\n")
    done = subprocess.run(
        [BASH, script.as_posix()],
        input=typed,
        capture_output=True,
        text=True,
        timeout=120,
    )
    log = data / "docker.log"
    calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return done, data / "maps", calls


@needs_bash
def test_a_fetch_sizes_first_then_puts_the_map_in_place_with_its_note(tmp_path):
    done, maps, calls = _fetch(tmp_path, "basemap_fetch PR gu")
    assert done.returncode == 0, done.stdout + done.stderr
    out = done.stdout
    assert "pass  this server can reach build.protomaps.com" in out
    assert "pass  the newest build is " in out
    assert "now   no street map is in place" in out
    assert "Puerto Rico and Guam: 78 MB" in out
    assert "The street map is in place: Puerto Rico and Guam, " in out
    assert (maps / "basemap.pmtiles").read_bytes() == b"PMTiles-new"
    note = json.loads((maps / "basemap.json").read_text(encoding="utf-8"))
    yesterday = dt.datetime.now(dt.UTC).date() - dt.timedelta(days=1)
    assert note == {
        "areas": "PR GU",
        "words": "Puerto Rico and Guam",
        "build": yesterday.isoformat(),
    }
    # Nothing is left beside the map but its note.
    assert sorted(p.name for p in maps.iterdir()) == ["basemap.json", "basemap.pmtiles"]
    # Two runs of the pinned tool, as the app's account, seeing only the
    # map folder: the size first, then the fetch.
    assert len(calls) == 2 and "--dry-run" in calls[0] and "--dry-run" not in calls[1]
    for call in calls:
        assert re.search(
            r" protomaps/go-pmtiles:v[\d.]+@sha256:[0-9a-f]{64} extract ", call
        )
        assert "--user 1001:1002" in call and f"-v {maps.as_posix()}:/work" in call
        assert f"https://build.protomaps.com/{yesterday:%Y%m%d}.pmtiles" in call
        assert "--region=/work/.region.geojson" in call


@needs_bash
def test_a_fetch_that_fails_leaves_what_was_in_place(tmp_path):
    maps = tmp_path / "data" / "maps"
    maps.mkdir(parents=True)
    held = '{\n  "areas": "CO",\n  "words": "Colorado",\n  "build": "2026-11-01"\n}\n'

    def before():
        (maps / "basemap.pmtiles").write_bytes(b"PMTiles-old")
        (maps / "basemap.json").write_text(held, encoding="utf-8")

    def unchanged() -> bool:
        return (
            (maps / "basemap.pmtiles").read_bytes() == b"PMTiles-old"
            and (maps / "basemap.json").read_text(encoding="utf-8") == held
            and sorted(p.name for p in maps.iterdir())
            == ["basemap.json", "basemap.pmtiles"]
        )

    # The line drops in the middle of the fetch.
    before()
    done, _, _ = _fetch(tmp_path, "basemap_fetch US", FETCH="drop")
    assert done.returncode == 1 and "stop  the fetch ended early" in done.stdout
    assert "now   Colorado, the build of 1 November 2026" in done.stdout
    assert unchanged()
    # The tool ends cleanly on a file that does not begin as a map file does.
    done, _, _ = _fetch(tmp_path, "basemap_fetch US", FETCH="cut")
    assert done.returncode == 1 and "is not a whole map file" in done.stdout
    assert unchanged()
    # Not enough room: said before a byte of map is fetched.
    (tmp_path / "data" / "docker.log").unlink()
    done, _, calls = _fetch(tmp_path, "basemap_fetch US", FREE="22", SIZE="20 GB")
    assert done.returncode == 1
    assert "stop  the map folder has 22 GB free, and this needs 20 GB with 5 GB" in (
        done.stdout
    )
    assert len(calls) == 1 and "--dry-run" in calls[0] and unchanged()
    # Room for the map, but it would take the app under what it keeps free:
    # said, and the usual answer is then no.
    done, _, _ = _fetch(tmp_path, "basemap_fetch PR", FREE="150")
    assert done.returncode == 0 and "pauses uploads when it cannot" in done.stdout
    assert "Nothing was changed." in done.stdout and unchanged()
    # No route to the builds: nothing is run at all.
    (tmp_path / "data" / "docker.log").unlink()
    done, _, calls = _fetch(tmp_path, "basemap_fetch PR", REACH="no")
    assert done.returncode == 1
    assert "stop  this server cannot reach build.protomaps.com" in done.stdout
    assert "place it by hand" in done.stdout and calls == [] and unchanged()
    # A name that is no state or territory: nothing is looked at.
    done, _, calls = _fetch(tmp_path, "basemap_fetch PT")
    assert done.returncode == 1 and "no state or territory called: PT" in done.stdout
    assert calls == [] and unchanged()


@needs_bash
def test_the_menu_offers_the_whole_country_first_and_remembers_what_is_held(tmp_path):
    # A first fetch: Enter takes the whole country, territories named.
    done, maps, _ = _fetch(tmp_path, "basemap_fetch", typed="\n\n")
    assert done.returncode == 0, done.stdout + done.stderr
    menu = done.stderr
    assert "  1  The whole United States and its territories, about 20 GB" in menu
    for name in (
        "Puerto Rico",
        "the US Virgin",
        "Guam",
        "the Northern Mariana Islands",
        "American Samoa",
    ):
        assert name in menu, name
    assert "  2  Only the states and territories you name" in menu
    assert "  3  Not now" in menu
    note = json.loads((maps / "basemap.json").read_text(encoding="utf-8"))
    assert note["areas"] == "US"
    assert note["words"] == "the whole United States and its territories"
    # Run again: the same again is the first line and the usual answer.
    done, _, _ = _fetch(tmp_path, "basemap_fetch", typed="\n\n")
    assert (
        "  1  The same again, from the newest build: the whole United States"
        in done.stderr
    )
    assert (
        "now   the whole United States and its territories, the build of" in done.stdout
    )
    assert "  3  Not now" in done.stderr and "  4  " not in done.stderr
    # Naming: a stranger is said and asked again; names and codes both do.
    done, _, _ = _fetch(tmp_path, "basemap_fetch", typed="2\nPT\nColorado, pr\n\n")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "There is no state or territory called: PT." in done.stderr
    note = json.loads((maps / "basemap.json").read_text(encoding="utf-8"))
    assert note["areas"] == "CO PR" and note["words"] == "Colorado and Puerto Rico"
    # Not now changes nothing, and a small drive is offered names first.
    done, _, calls = _fetch(tmp_path, "basemap_fetch", typed="4\n")
    assert done.returncode == 0 and "Nothing was changed." in done.stdout
    (maps / "basemap.pmtiles").unlink()
    (maps / "basemap.json").unlink()
    done, _, _ = _fetch(tmp_path, "basemap_fetch", typed="\n\n", FREE="210")
    assert "[2]" in done.stderr and "Nothing was changed." in done.stdout


@needs_bash
def test_a_fetch_closed_at_a_question_leaves_nothing_half_done(tmp_path):
    """v1.233.0, found on the office's own server: a fetch closed at "Fetch
    N?" left its small region file beside the map until the next fetch."""
    maps = tmp_path / "data" / "maps"
    maps.mkdir(parents=True)
    (maps / "basemap.pmtiles").write_bytes(b"PMTiles-old")
    # The session ends while the question waits.
    closed = "ask_yes_no() { kill -TERM $$; sleep 1; }\nbasemap_fetch PR"
    done, _, calls = _fetch(tmp_path, closed)
    assert done.returncode == 130, done.stdout + done.stderr
    assert len(calls) == 1 and "--dry-run" in calls[0]
    assert [p.name for p in maps.iterdir()] == ["basemap.pmtiles"]
    assert (maps / "basemap.pmtiles").read_bytes() == b"PMTiles-old"
    # And sudo is kept awake for the length of the fetch, so the last steps
    # do not stop at a password prompt after half an hour of downloading.
    body = text().split("\nbasemap_fetch() {", 1)[1].split("\n}\n", 1)[0]
    assert body.index("keep_sudo_awake") < body.index("map_tool ")
    assert "trap " in body and "EXIT" in body and "INT TERM HUP" in body
    keeper = text().split("\nkeep_sudo_awake() {", 1)[1].split("\n}\n", 1)[0]
    assert "sudo -n true" in keeper and "SUDO_KEEPER=$!" in keeper


@needs_bash
def test_a_map_placed_by_hand_or_removed_takes_the_fetchs_note_with_it(tmp_path):
    done, maps, _ = _fetch(tmp_path, "basemap_fetch GU")
    assert done.returncode == 0 and (maps / "basemap.json").exists()
    mine = tmp_path / "mine.pmtiles"
    mine.write_bytes(b"PMTiles-by-hand")
    done, _, _ = _fetch(tmp_path, f"cmd_basemap '{mine.as_posix()}'")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (maps / "basemap.pmtiles").read_bytes() == b"PMTiles-by-hand"
    assert not (maps / "basemap.json").exists()
    # A fetch after it says a file placed by hand is there.
    done, _, _ = _fetch(tmp_path, "basemap_fetch", typed="3\n")
    assert "now   a street map placed by hand (" in done.stdout
    done, _, _ = _fetch(tmp_path, "basemap_fetch GU")
    assert (maps / "basemap.json").exists()
    done, _, _ = _fetch(tmp_path, "cmd_basemap remove")
    assert done.returncode == 0 and list(maps.iterdir()) == []
    # No argument says the three ways.
    done, _, _ = _fetch(tmp_path, "cmd_basemap")
    assert done.returncode == 1 and "./transcribe basemap fetch" in done.stdout


def test_the_street_map_is_never_fetched_unasked_and_its_tool_is_pinned():
    body = text()
    assert re.search(
        r'^MAP_TOOL_IMAGE="protomaps/go-pmtiles:v[\d.]+@sha256:[0-9a-f]{64}"$',
        body,
        re.M,
    )
    # One place runs the tool, and one place asks the build host anything
    # beyond whether it answers: the command an Admin types.
    assert body.count('"$MAP_TOOL_IMAGE"') == 1
    callers = [
        name
        for name in re.findall(r"^([a-z_]+)\(\) \{$", body, re.M)
        if "map_tool " in body.split(f"\n{name}() {{", 1)[1].split("\n}\n", 1)[0]
    ]
    assert callers == ["basemap_fetch"]
    # The reach check names the host before an install only, as a note.
    reach = body.split("check_the_reach() {", 1)[1].split("\n}\n", 1)[0]
    assert 'if [ ! -f "$ENV_FILE" ] && ! answers_from_here "$MAP_BUILD_HOST"' in reach
    # The install does not fetch it; the bring-up names the command.
    install = body.split("\ncmd_install() {", 1)[1].split("\n}\n", 1)[0]
    assert "basemap" not in install
    bring_up = body.split("\ncmd_bring_up() {", 1)[1].split("\n}\n", 1)[0]
    assert "when you want it: ./transcribe basemap fetch" in bring_up
    # The new file takes the old one's place only after it is known whole.
    fetch = body.split("\nbasemap_fetch() {", 1)[1].split("\n}\n", 1)[0]
    assert fetch.index("--dry-run") < fetch.index("ask_yes_no")
    assert fetch.index('!= "PMTiles" ]') < fetch.index(
        'sudo mv -f "$fetching" "$target"'
    )


def _local_off(panel: str) -> subprocess.CompletedProcess:
    """`engine local off` with the server's side stood in for: what the
    panel answers is `panel`, and every change it would make is echoed."""
    probe = (
        _sourced(
            ["where_the_panel_points", "say_the_card_is_free", "cmd_engine_local_off"],
            _SAYS
            + f"panel_get() {{ {panel}; }}\n"
            + 'panel_set() { echo "SET $1=[$2]"; }\n'
            + 'stop_the_local_engine() { echo "STOPPED"; }\n'
            + 'env_value() { echo "GPU-made-up"; }\n'
            + 'card_free_gb() { echo "57"; }\n'
            + 'nvidia-smi() { echo "1"; }\n',
        )
        + "\ncmd_engine_local_off\necho went-on\n"
    )
    return subprocess.run([BASH, "-c", probe], capture_output=True, text=True)


@needs_bash
def test_local_off_leaves_the_assistant_alone_when_it_points_elsewhere():
    """v1.268.6 (ADR 0031): an office that moved to another engine and left
    its own model running stops the model, and nothing else. Before this the
    command cleared the panel and turned the assistant off whatever it
    pointed at."""
    done = _local_off('echo "http://office-engine:8000/v1"')
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "STOPPED" in out
    assert "SET " not in out
    assert "The Panel points at another engine (http://office-engine:8000/v1)" in out
    assert "assistant was left as it is" in out
    assert "Card 1 has 57 GB free now." in out
    assert out.rstrip().endswith("went-on")


@needs_bash
@pytest.mark.parametrize(
    "address", ["", "http://vllm:8000/v1", "http://vllm/v1", "http://vllm"]
)
def test_local_off_leaves_no_engine_when_the_panel_points_at_the_local_one(address):
    done = _local_off(f'echo "{address}"')
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "STOPPED" in out
    assert "SET engine_address=[]" in out
    assert "SET engine_model=[]" in out
    assert "SET assistant_available=[off]" in out
    assert "The AI assistant is off and points at no engine" in out
    assert "left as it is" not in out


@needs_bash
def test_local_off_changes_nothing_in_a_panel_it_could_not_read():
    """The app not answering is not the same as an empty setting: the model
    is stopped, the panel is left alone, and the command says so."""
    done = _local_off("return 1")
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "STOPPED" in out
    assert "SET " not in out
    assert "the Panel could not be read and was left as it is" in out
    assert out.rstrip().endswith("went-on")


@needs_bash
def test_an_engine_whose_name_only_starts_like_the_local_one_is_elsewhere():
    done = _local_off('echo "http://vllm-office:8000/v1"')
    assert done.returncode == 0, done.stderr
    assert "SET " not in done.stdout
    assert "another engine (http://vllm-office:8000/v1)" in done.stdout


@needs_bash
def test_the_panel_reader_tells_an_empty_setting_from_no_answer():
    """The reader finds the app's one line among the container's chatter,
    and fails when there is none, so "the app did not answer" is never
    taken for "the address is empty"."""
    probe = (
        _sourced(["panel_get", "where_the_panel_points"])
        + """
compose() { printf 'chatter\\nvalue=http://office-engine:8000/v1\\r\\nmore\\n'; }
printf '%s|' "$(panel_get engine_address)" "$(where_the_panel_points)"
compose() { printf 'chatter\\nvalue=\\n'; }
printf '%s|' "$(panel_get engine_address)" "$(where_the_panel_points)"
compose() { printf 'chatter only\\n'; }
panel_get engine_address || printf 'no-line|'
printf '%s|' "$(where_the_panel_points)"
compose() { return 1; }
panel_get engine_address || printf 'no-answer|'
printf '%s|' "$(where_the_panel_points)"
"""
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split("|")[:-1] == [
        "http://office-engine:8000/v1",
        "elsewhere http://office-engine:8000/v1",
        "",
        "here",
        "no-line",
        "unknown",
        "no-answer",
        "unknown",
    ]


def test_the_panel_is_read_through_a_command_that_writes_nothing():
    source = text()
    reader = re.search(r"^panel_get\(\) \{\n.*?^\}\n", source, re.M | re.S).group(0)
    assert 'show_setting --skip-checks "$1"' in reader
    assert "set_setting" not in reader
    # The shared-engine step says what stopping the Local engine freed.
    shared = source[
        source.index("cmd_engine() {") : source.index("cmd_engine_local_on() {")
    ]
    assert shared.index("stop_the_local_engine") < shared.index("say_the_card_is_free")


# The Local engine sized to the card (v1.269.0, ADR 0031) ---------------------------

# A card as the driver lists it: name, MiB in all, MiB in use, UUID.
_C72 = "NVIDIA RTX PRO 5000 Blackwell, 73415, 300, GPU-aaa"
_C96 = "NVIDIA RTX PRO 6000 Blackwell, 97887, 500, GPU-aaa"
_C48 = "NVIDIA RTX A6000, 49140, 0, GPU-aaa"
_SUMS = [
    "local_engine_places",
    "the_place_proposed",
    "room_in_words",
    "say_the_sum",
    "say_the_cards",
]


def _run_file(probe: str, typed: str | None = None):
    """A stand-in script run from a file rather than on the command line: a
    long one, or one with a backslash before a quote, does not survive a
    Windows command line whole."""
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "probe.sh"
        script.write_text(probe, encoding="utf-8", newline="\n")
        return subprocess.run(
            [BASH, script.as_posix()],
            input=typed,
            capture_output=True,
            text=True,
            timeout=120,
        )


def _places(listing: str, fast: str = "no", then: str = "") -> list[str]:
    probe = _sourced(_SUMS) + (
        f"\nprintf '%s\\n' \"{listing}\" | local_engine_places GPU-aaa {fast}{then}\n"
    )
    done = _run_file(probe)
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


@needs_bash
def test_the_local_engine_is_sized_to_the_card():
    """Beside transcription the engine is given what transcription and the
    diarizer do not need; the least card for everything is 72 GB."""
    # number|UUID|card GB|beside or alone|engine GB|share|working room|free now
    assert _places(_C72) == ["1|GPU-aaa|72|beside|48|0.64|15|71"]
    # The 48 GB card that held the small model does not hold the full one.
    assert _places(_C48) == []
    # A card large enough keeps the fast lane's 8 GB, on or not.
    assert _places(_C96) == ["1|GPU-aaa|96|beside|64|0.65|31|95"]
    assert _places(_C96, "yes") == ["1|GPU-aaa|96|beside|64|0.65|31|95"]
    # On the least card the fast lane and the model do not both fit.
    assert _places(_C72, "yes") == []


@needs_bash
def test_a_second_card_may_hold_the_model_to_itself():
    """The model is never split across cards; a card that is not the
    transcription card holds it alone, at 0.92, when nothing else is on it."""
    free72 = "NVIDIA RTX PRO 5000 Blackwell, 73415, 3, GPU-bbb"
    both = _places(f"{_C96}\n{free72}")
    assert both == [
        "1|GPU-aaa|96|beside|64|0.65|31|95",
        "2|GPU-bbb|72|alone|68|0.92|35|72",
    ]
    # Proposed: the place with the most working room.
    assert _places(f"{_C96}\n{free72}", then=" | the_place_proposed") == [both[1]]
    # A second card of 48 GB holds it alone, with less room than beside
    # transcription on a 96 GB card, so the larger room is proposed.
    free48 = "NVIDIA RTX A6000, 49140, 0, GPU-bbb"
    assert _places(f"{_C96}\n{free48}") == [
        both[0],
        "2|GPU-bbb|48|alone|46|0.92|13|48",
    ]
    assert _places(f"{_C96}\n{free48}", then=" | the_place_proposed") == [both[0]]
    # With a 72 GB transcription card and a 48 GB second card, both fit.
    assert len(_places(f"{_C72}\n{free48}")) == 2
    # A card somebody else is using is not ours to take, whatever its size.
    busy = "NVIDIA RTX PRO 6000 Blackwell, 97887, 92000, GPU-zzz"
    assert _places(f"{busy}\n{_C96}") == ["2|GPU-aaa|96|beside|64|0.65|31|95"]
    # Too small for the model alone.
    assert _places("NVIDIA RTX 5090, 32607, 0, GPU-bbb") == []


@needs_bash
def test_the_scripts_sum_is_the_apps():
    """The same card, the same answer, in the script and on the Panel."""
    from core import local_engine

    listing = "\\n".join(f"X, {gb * 1024}, 0, GPU-aaa" for gb in range(40, 131))
    cut = "cut -d'|' -f3,5,6,7"
    probe = _sourced(_SUMS) + (
        f"\nprintf '{listing}\\n' | local_engine_places GPU-aaa no | {cut}\n"
        f"printf '{listing}\\n' | local_engine_places GPU-aaa yes | {cut}\n"
        'for room in 6 10 14 30 32 54; do echo "$room=$(room_in_words $room)"; done\n'
    )
    done = _run_file(probe)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    sums = [one for one in lines if "|" in one]

    def summed(gb: int, fast: bool) -> str:
        share = pieces.engine_share_beside(gb, fast_lane_on=fast)
        holds, room = pieces.engine_sum(gb, share)
        return f"{gb}|{holds}|{share:.2f}|{room}"

    wanted = [
        summed(gb, fast)
        for fast in (False, True)
        for gb in range(40, 131)
        if pieces.engine_gb_beside(gb, fast_lane_on=fast)
    ]
    assert sums == wanted and len(wanted) > 100
    words = [one.split("=") for one in lines if "=" in one]
    assert [(int(room), said) for room, said in words] == [
        (room, local_engine.room_in_words(room)) for room in (6, 10, 14, 30, 32, 54)
    ]
    # Background work at once is no longer worked out from the room
    # (v1.269.1): the load test found the four lanes are the limit.
    assert "background_at_once_for" not in text()


@needs_bash
def test_the_install_shows_the_sum_before_it_asks():
    probe = _sourced(_SUMS) + (
        '\nsay_the_sum "1|GPU-aaa|72|beside|48|0.64|15|71"; echo ---\n'
        'say_the_sum "1|GPU-aaa|96|beside|64|0.65|31|95"; echo ---\n'
        'say_the_sum "2|GPU-bbb|72|alone|68|0.92|35|72"; echo ---\n'
        f'printf \'%s\\n\' "{_C96}" "NVIDIA RTX A6000, 49140, 0, GPU-bbb"'
        ' "NVIDIA RTX PRO 6000 Blackwell, 97887, 92000, GPU-zzz"'
        " | say_the_cards GPU-aaa\n"
    )
    done = _run_file(probe)
    assert done.returncode == 0, done.stderr
    one, big, alone, cards = (
        [" ".join(line.split()) for line in part.strip().splitlines()]
        for part in done.stdout.split("---\n")
    )
    assert one == [
        "How card 1 would be shared:",
        "Transcription and speakers 24 GB",
        "The assistant's model 31 GB",
        "The engine's own overhead 2 GB",
        "The assistant's working room 15 GB",
        "about 8 one-hour recordings being read at once, or one of six hours",
    ]
    # 24 + 31 + 2 + 15 is the whole 72 GB card: nothing is left over.
    assert big[-1] == "The fast lane, on or kept free 8 GB"
    assert "The assistant's working room 31 GB" in big
    assert alone[0] == "Card 2, to itself:" and alone[-1] == (
        "Transcription keeps its own card."
    )
    assert "Transcription and speakers 24 GB" not in alone
    assert cards == [
        "1 NVIDIA RTX PRO 6000 Blackwell 96 GB transcription",
        "2 NVIDIA RTX A6000 48 GB free",
        "3 NVIDIA RTX PRO 6000 Blackwell 96 GB 90 GB in use now",
    ]


_ENGINE_QUESTION = _SUMS + [
    "ask",
    "ask_choice",
    "say_what_the_model_needs",
    "ask_the_engine",
]
_ENGINE_STANDS_IN = """
LOCAL_MODEL_NAME="Qwen3.8-27B"
transcription_is_on() { true; }
fast_lane_is_on() { false; }
service_env_value() { echo GPU-aaa; }
the_cards() { printf '%s\\n' "$CARDS"; }
plan_the_local_engine() { echo "PLANNED $*"; }
cmd_engine() { echo "SHARED"; }
"""


def _engine_question(cards: str, typed: str):
    probe = (
        _sourced(_ENGINE_QUESTION, _ENGINE_STANDS_IN + f'CARDS="{cards}"\n')
        + "\nask_the_engine\n"
    )
    return _run_file(probe, typed)


@needs_bash
def test_the_install_asks_whether_the_office_runs_on_its_own():
    """One plain question: local, shared or none (ADR 0031)."""
    done = _engine_question(_C72, "\n")
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "Does this office run Gideon Transcribe on its own?" in out
    for word in ("  local   ", "  shared  ", "  none    "):
        assert word in out, word
    assert "The model is downloaded once, 31 GB." in out
    assert "  1  NVIDIA RTX PRO 5000 Blackwell  72 GB  transcription" in out
    assert "How card 1 would be shared:" in out
    assert 'Room for "local": yes.' in out
    # Enter takes what is proposed, and the sum was already shown.
    assert "PLANNED shown" in out
    assert "The engine (local/shared/none)" in done.stderr
    # The office that already runs an engine says so.
    assert "SHARED" in _engine_question(_C72, "shared\n").stdout


@needs_bash
def test_a_card_too_small_is_told_so_and_is_not_offered_local():
    done = _engine_question(_C48, "local\n\n")
    assert done.returncode == 0, done.stderr
    assert 'Room for "local": no.' in done.stdout
    assert "The model needs a card of 72 GB beside transcription" in done.stdout
    assert "48 GB to itself" in done.stdout
    assert "PLANNED" not in done.stdout
    assert "The engine (shared/none)" in done.stderr
    assert "Please answer one of: shared none" in done.stderr
    assert "No engine. The AI assistant is off" in done.stdout


@needs_bash
def test_a_card_that_cannot_be_read_does_not_end_the_install():
    """The ledger's v0.3.141 line 2, kept through the new question: under
    set -e a read that fails must not end the install without a word."""
    cannot_read = _ENGINE_STANDS_IN.replace(
        "the_cards() { printf '%s\\n' \"$CARDS\"; }", "the_cards() { return 9; }"
    ).replace(
        "service_env_value() { echo GPU-aaa; }", "service_env_value() { return 9; }"
    )
    assert "return 9" in cannot_read and cannot_read.count("return 9") == 2
    probe = _sourced(_ENGINE_QUESTION, cannot_read) + "\nask_the_engine\necho WENT-ON\n"
    done = _run_file(probe, "\n")
    assert done.returncode == 0, done.stderr
    assert 'Room for "local": no.' in done.stdout
    assert "The engine (shared/none)" in done.stderr
    assert "WENT-ON" in done.stdout
    # And a plan that cannot be made, after "local" was offered and taken,
    # says so and lets the install go on.
    no_plan = _ENGINE_STANDS_IN.replace(
        'plan_the_local_engine() { echo "PLANNED $*"; }',
        "plan_the_local_engine() { echo CANNOT; return 1; }",
    )
    assert "CANNOT" in no_plan
    probe = (
        _sourced(_ENGINE_QUESTION, no_plan + f'CARDS="{_C72}"\n')
        + "\nask_the_engine\necho WENT-ON\n"
    )
    done = _run_file(probe, "local\n")
    assert done.returncode == 0, done.stderr
    assert "CANNOT" in done.stdout and "No engine for now." in done.stdout
    assert "WENT-ON" in done.stdout


@needs_bash
def test_with_two_places_the_person_picks_the_card_by_its_number():
    two = "1|GPU-aaa|96|beside|64|0.65|31|95\n2|GPU-bbb|72|alone|68|0.92|35|72"
    probe = _sourced(_SUMS + ["ask", "choose_the_place"]) + (
        f'\nPLACES="{two}"\nprintf "%s" "$(choose_the_place "$PLACES")"\n'
    )
    done = _run_file(probe, "9\n1\n")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "1|GPU-aaa|96|beside|64|0.65|31|95"
    assert "can have a card to itself" in done.stderr
    assert "Card 2, to itself:" in done.stderr
    assert "How card 1 would be shared:" in done.stderr
    assert "[2]" in done.stderr and "Please answer one of: 1 2" in done.stderr
    # Taken as proposed, nobody is asked and nothing is said.
    quiet = _run_file(probe.replace("\nPLACES=", "\nTAKE_DEFAULTS=1\nPLACES="), "")
    assert quiet.returncode == 0, quiet.stderr
    assert quiet.stdout == "2|GPU-bbb|72|alone|68|0.92|35|72" and quiet.stderr == ""


@needs_bash
def test_the_plan_is_written_where_compose_and_the_panel_read_it(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "LLM_LOCAL_MODEL=Qwen/Qwen3.5-4B\nLLM_LOCAL_GPU_FRACTION=0.21\n",
        encoding="utf-8",
    )
    stands_in = (
        f'ENV_FILE="{env.as_posix()}"\n'
        'LOCAL_MODEL_DEFAULT="Qwen/Qwen3.8-27B-FP8"\nLOCAL_SMALL_MODEL="Qwen/Qwen3.5-4B"\n'
        'LOCAL_MODEL_REVISION="abc123"\nLOCAL_HOST_MEMORY="40G"\n'
        "turn_the_local_engine_profile_on() { echo PROFILE; }\n"
        "card_memory_gb() { echo 72; }\n"
    )
    probe = _sourced(
        _SUMS
        + [
            "env_value",
            "set_env",
            "the_model_to_propose",
            "write_the_local_engine",
            "local_engine_holds_gb",
        ],
        stands_in,
    ) + (
        # The small model every .env named before is not what is proposed.
        '\necho "proposed=$(the_model_to_propose)"\n'
        'write_the_local_engine "2|GPU-bbb|72|alone|68|0.92|35|72"\n'
        'echo "proposed=$(the_model_to_propose)"\n'
        'write_the_local_engine "1|GPU-aaa|72|beside|48|0.64|15|71"\n'
        'echo "holds=$(local_engine_holds_gb)"\n'
        "set_env LLM_LOCAL_MODEL some/other-model\n"
        'echo "proposed=$(the_model_to_propose)"\n'
    )
    done = _run_file(probe)
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == [
        "proposed=Qwen/Qwen3.8-27B-FP8",
        "PROFILE",
        "proposed=Qwen/Qwen3.8-27B-FP8",
        "PROFILE",
        "holds=48",
        "proposed=some/other-model",
    ]
    written = dict(
        line.split("=", 1) for line in env.read_text(encoding="utf-8").splitlines()
    )
    assert written == {
        "LLM_LOCAL_MODEL": "some/other-model",
        "LLM_LOCAL_GPU_FRACTION": "0.64",
        "LLM_LOCAL_GPU_UUID": "GPU-aaa",
        "LLM_LOCAL_REVISION": "abc123",
        "LLM_LOCAL_HOST_MEMORY": "40G",
        "LLM_LOCAL_CARD": "1",
        "LLM_LOCAL_CARD_GB": "72",
        "LLM_LOCAL_CARD_ALONE": "no",
        "BACKGROUND_AT_ONCE": "4",
    }


def test_the_install_and_the_command_share_one_plan():
    """`engine local on` and the install size the model by the same code,
    and the engine's closing words carry the command that stops it."""
    source = text()
    on = source[source.index("cmd_engine_local_on() {") :]
    on = on[: on.index("\n}\n")]
    assert "plan_the_local_engine || return 1" in on
    assert 'panel_set engine_address "http://vllm:8000/v1"' in on
    asked = source[source.index("ask_the_engine() {") :]
    asked = asked[: asked.index("\n}\n")]
    assert "plan_the_local_engine shown \\\n" in asked
    said = source[source.index("say_the_local_engine_is_set() {") :]
    said = said[: said.index("\n}\n")]
    assert "./transcribe engine local off" in said and './transcribe engine"' in said
    assert "The first start downloads the model ($MODEL_GB GB)" in said
    # The fast lane's room counts what the engine really holds.
    lane = source[source.index("ask_the_fast_lane() {") :]
    lane = lane[: lane.index("\n}\n")]
    assert "local_engine_holds_gb" in lane


@needs_bash
def test_no_hugging_face_token_is_asked_for_and_its_file_is_kept(tmp_path):
    """v1.272.0 (ADR 0032): the token opened pyannote's gate alone, and the
    app no longer uses pyannote. The file must still exist, because a Compose
    secret whose file is missing stops the whole stack."""
    source = text()
    assert "ask_the_hugging_face_token" not in source
    assert "The Hugging Face token" not in source
    # Asked for nowhere: made empty where transcription is set up, and at
    # every upgrade for an office that gave no token before.
    setup = source[source.index("configure_transcription() {") :]
    setup = setup[: setup.index("\n}\n")]
    assert "keep_the_hugging_face_file" in setup
    upgrade = source[source.index("  migrate_the_card_memory\n") :]
    assert "keep_the_hugging_face_file" in upgrade[:400]

    # The folder is there by then: the install makes it with the first secrets.
    (tmp_path / "secrets").mkdir()
    folder = (tmp_path / "secrets").as_posix()
    probe = (
        _sourced(
            ["secret_exists", "write_secret", "keep_the_hugging_face_file"],
            f'SERVICE_SECRETS="{folder}"\nown_the_secrets() {{ :; }}',
        )
        + "\nkeep_the_hugging_face_file"
        + '\nprintf "made:%s|" "$(wc -c < "$SERVICE_SECRETS/hf_token" | tr -d " ")"'
        + '\nprintf "%s" "kept-by-the-office" > "$SERVICE_SECRETS/hf_token"'
        + "\nkeep_the_hugging_face_file"
        + '\nprintf "then:%s|" "$(cat "$SERVICE_SECRETS/hf_token")"'
        + "\n"
    )
    done = subprocess.run([BASH, "-c", probe], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    # Empty when there was none; a stored one is left exactly as it was; and
    # nothing is said either way.
    assert done.stdout == "made:0|then:kept-by-the-office|"
    assert done.stderr == ""
