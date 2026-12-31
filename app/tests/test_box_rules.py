"""Transcribe's half of the shared box's rules (v1.137.0): the directions in
the box ledger's v0.3.135 and v0.3.141 entries, each pinned where the code
or the guide carries it."""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

import pytest
from core.models import User
from django.core.management import call_command

HERE = Path(__file__).resolve().parent.parent.parent
SCRIPT = (HERE / "transcribe").read_text(encoding="utf-8")
COMPOSE = (HERE / "compose.yaml").read_text(encoding="utf-8")
EXAMPLE = (HERE / ".env.example").read_text(encoding="utf-8")
GUIDE = (HERE / "docs" / "install.md").read_text(encoding="utf-8")


def between(source: str, start: str, end: str = "\n}\n") -> str:
    return source.split(start, 1)[1].split(end, 1)[0]


def test_step_zero_follows_the_shared_recipe():
    # v0.3.135 line 1: no runtime configure, no Docker restart, the toolkit from
    # the CUDA repository, containerd's root on the Docker volume first.
    assert "sudo nvidia-ctk runtime configure" not in GUIDE
    assert "systemctl restart docker" not in GUIDE
    assert "libnvidia-container" not in GUIDE
    assert "cuda-keyring_1.1-1_all.deb" in GUIDE
    assert 'root = "/var/lib/docker/containerd"' in GUIDE
    assert "check_the_containerd_root" in between(SCRIPT, "cmd_check() {")
    assert "check_the_containerd_root" in between(SCRIPT, "prerequisites() {")


def test_the_data_folder_refuses_the_os_drive_beside_a_data_volume():
    # v0.3.135 line 2.
    # The question is its own function from v1.230.0, asked at a reconfigure
    # and from the first install's screen; the rule is where the question is.
    asked = between(SCRIPT, "ask_the_data_folder() {")
    assert (
        "data_volume_present" in asked and 'ask_yes_no "  Use it anyway?" no' in asked
    )
    assert "ask_the_data_folder" in between(SCRIPT, "ask_the_office_facts() {")
    # And what a first install proposes obeys it: never a folder on the
    # operating system's drive, and a folder under /data where there is one.
    proposed = between(SCRIPT, "propose_the_office_facts() {")
    assert '! on_the_os_drive "$data"' in proposed
    assert (
        'elif data_volume_present; then\n      set_env APP_DATA_DIR "/data/transcribe"'
        in proposed
    )
    assert "mountpoint -q /data" in between(SCRIPT, "data_volume_present() {")
    check = between(SCRIPT, "cmd_check() {")
    assert "move it under /data" in check


def test_the_stack_starts_without_the_engine_network():
    # v0.3.135 line 3.
    wrapper = between(SCRIPT, "compose() {")
    assert "overlay_without_its_network" in wrapper
    assert "COMPOSE_FILE=compose.yaml docker compose" in wrapper
    assert "rejoins it" in between(SCRIPT, "cmd_check() {")
    assert "starts the stack without it" in GUIDE


def test_the_images_build_and_prune_through_our_own_builder():
    # v0.3.135 line 4.
    assert 'BUILDER="transcribe"' in SCRIPT
    assert "moby/buildkit:v0.34.0@sha256:" in SCRIPT
    assert "BUILD_CACHE_WORDS" not in SCRIPT
    assert SCRIPT.count('build --builder "$BUILDER"') >= 3
    assert "compose build ||" not in SCRIPT


def test_the_build_cache_is_kept_up_to_a_ceiling():
    # v1.137.2: the newest records stay between upgrades; `--reserved-space`
    # is a floor, not a ceiling, and `prune -a` on our builder emptied it.
    tidy = between(SCRIPT, "tidy_the_images() {")
    assert (
        'docker buildx prune -f --builder "$BUILDER" --max-used-space "${ceiling}gb"'
        in tidy
    )
    assert 'docker buildx prune -a -f --builder "$BUILDER"' not in SCRIPT
    assert not re.search(r"^\s*docker .*--reserved-space", SCRIPT, re.M)
    assert 'ceiling="$(env_value BUILD_CACHE_GB)"' in tidy
    assert "BUILD_CACHE_GB_DEFAULT=60" in SCRIPT
    assert "\nBUILD_CACHE_GB=60\n" in EXAMPLE
    assert "| `BUILD_CACHE_GB` |" in GUIDE


def test_the_old_records_are_pruned_once_by_our_own_strings():
    # v1.137.2: the records left on the daemon's builder before v1.137.0 go
    # once, by strings from our Dockerfiles, and the filter never runs again.
    assert "prune_the_old_records" in between(SCRIPT, "tidy_the_images() {")
    once = between(SCRIPT, "prune_the_old_records() {")
    assert 'OLD_CACHE_PRUNE_ROUND="2"' in SCRIPT
    assert (
        '[ "$(env_value OLD_CACHE_PRUNED)" = "$OLD_CACHE_PRUNE_ROUND" ] && return 0'
        in once
    )
    assert 'set_env OLD_CACHE_PRUNED "$OLD_CACHE_PRUNE_ROUND"' in once
    # Twice: a record goes only once nothing later points to it (v1.137.3).
    assert once.count("docker buildx prune -a -f --builder default --filter") == 2
    assert "docker buildx prune -a -f --builder default --filter" in once
    assert '--filter "description~=\\"$OLD_CACHE_STRINGS\\""' in once
    assert "\nOLD_CACHE_PRUNED=\n" in EXAMPLE
    strings = between(SCRIPT, 'OLD_CACHE_STRINGS="', '"\n').split("|")
    ours = "".join(
        (HERE / path).read_text(encoding="utf-8")
        for path in (
            "app/Dockerfile",
            "whisperx-service/Dockerfile",
            "whisperx-service/diarizer/Dockerfile",
        )
    )
    # Three are from the diarizer's install line before v1.135.0.
    gone_from_the_files = {"nemo-toolkit", "download.pytorch.org", "Cython packaging"}
    assert len(strings) == 24
    # The two links v1.137.2's list left out, which held the chains in place.
    assert "/tmp/requirements" in strings and "libsndfile1" in strings
    for one in strings:
        assert one in gone_from_the_files or one in ours, one


def test_the_check_reads_the_timers_for_the_zone():
    # v1.137.2: the upgrade runs without sudo and never rewrites the units.
    assert "check_the_timers" in between(SCRIPT, "cmd_check() {")
    check = between(SCRIPT, "check_the_timers() {")
    assert "./transcribe install-timers" in check and '*" $zone")' in check
    assert "install_timers" not in between(SCRIPT, "finish_the_upgrade() {")


def test_the_card_is_checked_for_room_and_for_its_cdi_name():
    # v0.3.135 line 5.
    assert "memory.free" in between(SCRIPT, "card_free_gb() {")
    configure = between(SCRIPT, "configure_transcription() {")
    assert "card_free_gb" in configure and "card_in_the_cdi_spec" in configure
    assert "the CDI spec does not name" in between(SCRIPT, "cmd_check() {")


@pytest.mark.parametrize(
    "unit", ["transcribe-backup", "transcribe-backup-weekly", "transcribe-backup-drill"]
)
def test_every_timer_states_the_zone(unit):
    # v0.3.135 line 6.
    timer = (HERE / "systemd" / f"{unit}.timer").read_text(encoding="utf-8")
    line = next(one for one in timer.splitlines() if one.startswith("OnCalendar="))
    assert line.endswith(" __TZ__")
    assert "s|__TZ__|$zone|g" in between(SCRIPT, "install_timers() {")


def test_caddy_binds_the_lan_address_and_never_every_interface():
    # v0.3.135 line 7.
    published = next(one for one in COMPOSE.splitlines() if ':443"' in one)
    assert "0.0.0.0" not in published and "${BIND_ADDRESS:?" in published
    assert COMPOSE.count("${BIND_ADDRESS:?") == 2
    assert "\nBIND_ADDRESS=\n" in EXAMPLE
    asked = between(SCRIPT, "ask_the_lan_address() {")
    assert "hostname -I" in asked and '""|0.0.0.0|::)' in asked
    assert "ask_the_lan_address" in between(SCRIPT, "ask_the_office_facts() {")
    # What a first install proposes (v1.230.0) is the same address, and it
    # asks rather than fall back to every interface.
    proposed = between(SCRIPT, "propose_the_office_facts() {")
    assert '""|0.0.0.0|::) lan="$(hostname -I' in proposed
    assert "ask_the_lan_address" in proposed


def test_the_pair_proof_s_install_defects_are_closed():
    # v0.3.141 lines 1, 2, 4, 5, 6, 7.
    certificate = between(SCRIPT, "make_a_self_signed_certificate() {")
    assert '"/CN=Transcribe root ($hostname)"' in certificate
    assert '[ "${#hostname}" -gt 46 ]' in certificate
    assert 'sudo chmod 400 "$HERE/tls/key.pem"' in certificate
    card = between(SCRIPT, "ask_the_card() {")
    assert card.count("profile_remove transcription") == 2
    # Line 2: a card that cannot be read never ends the install at the engine
    # question. The question lists every card from v1.269.0, so the guarded
    # read is the listing's, and the card's own in the transcription step.
    assert 'gb="$(card_memory_gb "$gpu" || true)"' in between(
        SCRIPT, "configure_transcription() {"
    )
    engine_question = between(SCRIPT, "ask_the_engine() {")
    assert 'listing="$(the_cards || true)"' in engine_question
    assert 'mine="$(service_env_value WHISPERX_GPU_UUID || true)"' in engine_question
    assert "2>/dev/null || true" in between(SCRIPT, "the_cards() {")
    assert 'cpus: "${MEDIA_WORKER_CPUS:-4}"' in COMPOSE
    assert "\nMEDIA_WORKER_CPUS=" in EXAMPLE
    assert "write_the_cpu_limit" in between(SCRIPT, "finish_the_upgrade() {")
    install = between(SCRIPT, "cmd_install() {")
    assert 'git -C "$HERE" describe --tags --exact-match' in install
    assert "backup_on || install_timers" in install


def test_the_directory_files_exist_when_sign_in_is_off():
    # v0.3.141 line 3.
    directory = between(SCRIPT, "cmd_directory() {")
    assert "ensure_the_directory_files" in directory
    ensure = between(SCRIPT, "ensure_the_directory_files() {")
    assert "office-root.pem" in ensure and "ldap_bind_password" in ensure
    assert "ensure_the_directory_files" in between(SCRIPT, "make_the_secrets() {")


@pytest.mark.django_db
def test_the_local_admin_takes_its_password_from_a_pipe(monkeypatch):
    # v0.3.141 line 8: an automated install hands the password on stdin.
    monkeypatch.setattr(sys, "stdin", io.StringIO("a-long-enough-password\n"))
    call_command("create_local_admin", name="piped-admin")
    made = User.objects.get(username="piped-admin")
    assert made.is_local and made.check_password("a-long-enough-password")


def test_the_ledger_answers_the_directions_by_number():
    ledger = (HERE / "docs" / "box-ledger.md").read_text(encoding="utf-8")
    # The rules version moves at every merge; the entries below are ours.
    assert "**Rules version:** 2026-12-30.3" in ledger
    ours = ledger.split("### Gideon Transcribe", 1)[1]
    assert "at v1.249.0 (one release since the v1.248.0 entry" in ours
    assert "taken on 2026-11-30 at this release, at 2026-11-29.2" in ours
    assert "at v1.249.1 (one release since the v1.249.0 entry" in ours
    assert "taken on 2026-12-01 at this release, at 2026-12-01.1" in ours
    assert "at v1.250.0 (one release since the v1.249.1 entry" in ours
    assert "at v1.251.0 (one release since the v1.250.0 entry" in ours
    assert "at v1.252.0 (one release since the v1.251.0 entry" in ours
    assert "at v1.253.0 (one release since the v1.252.0 entry" in ours
    assert "at v1.254.0 (one release since the v1.253.0 entry" in ours
    assert "at v1.255.0 (one release since the v1.254.0 entry" in ours
    assert "at v1.255.1 (one release since the v1.255.0 entry" in ours
    assert "at v1.256.0 (one release since the v1.255.1 entry" in ours
    assert "at v1.257.0 (one release since the v1.256.0 entry" in ours
    assert "at v1.257.1 (one release since the v1.257.0 entry" in ours
    assert "at v1.258.0 (one release since the v1.257.1 entry" in ours
    assert "at v1.259.0 (one release since the v1.258.0 entry" in ours
    assert "at v1.260.0 (one release since the v1.259.0 entry" in ours
    assert "at v1.260.1 (one release since the v1.260.0 entry" in ours
    assert "at v1.260.2 (one release since the v1.260.1 entry" in ours
    assert "at v1.260.3 (one release since the v1.260.2 entry" in ours
    assert "at v1.261.0 (one release since the v1.260.3 entry" in ours
    assert "at v1.261.1 (one release since the v1.261.0 entry" in ours
    assert "at v1.261.2 (one release since the v1.261.1 entry" in ours
    assert "at v1.261.3 (one release since the v1.261.2 entry" in ours
    assert "at v1.262.0 (one release since the v1.261.3 entry" in ours
    assert "at v1.263.0 (one release since the v1.262.0 entry" in ours
    assert "at v1.264.0 (one release since the v1.263.0 entry" in ours
    assert "at v1.265.0 (one release since the v1.264.0 entry" in ours
    assert "at v1.266.0 (one release since the v1.265.0 entry" in ours
    assert "at v1.266.1 (one release since the v1.266.0 entry" in ours
    assert "at v1.267.0 (one release since the v1.266.1 entry" in ours
    assert "at v1.268.3 (one release since the v1.268.2 entry" in ours
    assert "taken on 2026-12-13 at this release, at 2026-12-12.4" in ours
    assert "at v1.268.4 (one release since the v1.268.3 entry" in ours
    assert "at v1.268.5 (one release since the v1.268.4 entry" in ours
    assert "at v1.268.6 (one release since the v1.268.5 entry" in ours
    assert "at v1.269.0 (one release since the v1.268.6 entry" in ours
    # The load test of the Local engine on the shared server (ADR 0031): the
    # line the v1.269.0 entry promised, written before the engine was started.
    assert "the load test of our Local engine, announced before it starts" in ours
    assert "a second, longer run announced before it starts" in ours
    assert "the second run closed late, and a third run announced before it" in ours
    assert "at v1.269.1 (one release since the v1.269.0 entry" in ours
    assert "at v1.270.0 (one release since the v1.269.1 entry" in ours
    assert "at v1.271.0 (one release since the v1.270.0 entry" in ours
    assert "at v1.272.0 (one release since the v1.271.0 entry" in ours
    assert "at v1.273.0 (one release since the v1.272.0 entry" in ours
    assert "at v1.274.0 (one release since the v1.273.0 entry" in ours
    assert "at v1.275.0 (one release since the v1.274.0 entry" in ours
    assert "at v1.276.0 (one release since the v1.275.0 entry" in ours
    assert "at v1.277.0 (one release since the v1.276.0 entry" in ours
    assert "at v1.278.0 (one release since the v1.277.0 entry" in ours
    assert "at v1.279.0 (one release since the v1.278.0 entry" in ours
    assert "at v1.280.0 (one release since the v1.279.0 entry" in ours
    assert "taken on 2026-12-15 at this release, at 2026-12-15.1" in ours
    assert "taken on 2026-12-15 at this release, at 2026-12-15.2" in ours
    assert "at v1.281.0 (one release since the v1.280.0 entry" in ours
    assert "taken on 2026-12-15 at this release, at 2026-12-15.3" in ours
    assert "at v1.282.0 (one release since the v1.281.0 entry" in ours
    assert "at v1.303.0 (one release since the v1.302.0 entry" in ours
    assert "at v1.304.0 (one release since the v1.303.1 entry" in ours
    assert "at v1.305.0 (one release since the v1.304.0 entry" in ours
    assert "found GIDEON's copy at rules version 2026-12-20.2, above ours" in ours
    assert "at v1.306.0 (one release since the v1.305.0 entry" in ours
    assert "found GIDEON's copy at rules version 2026-12-20.2 as before" in ours
    assert "at v1.307.0 (one release since the v1.306.0 entry" in ours
    # v1.308.0: our own database migrates and nothing shared moves.
    assert "- **2026-12-20, at v1.308.0 (one release" in ours
    assert "found GIDEON's copy at rules version 2026-12-20.3 as before" in ours
    assert "found GIDEON's copy at rules version 2026-12-20.3, above ours" in ours
    # The push of v1.307.0 and v1.308.0: GIDEON's copy had moved to
    # 2026-12-21.1 while the two waited, so it is merged and answered.
    assert "- **2026-12-21, at the push of v1.307.0" in ours
    # v1.309.0: GIDEON's copy had moved to 2026-12-21.4 with four entries;
    # each is answered by number, the request for a transcription endpoint
    # is held for the operator's decision, and nothing shared moves.
    assert "- **2026-12-21, at v1.309.0 (one release" in ours
    assert "found GIDEON's copy at rules version 2026-12-21.4, above ours" in ours
    assert "Received, and not yet answered" in ours
    assert "make no connection as root over SSH" in ours
    assert "two small tables (a Multiview and its cameras)" in ours
    assert "still awaits your acknowledgement by its number" in ours
    assert "found GIDEON's copy at rules version 2026-12-21.1, above ours" in ours
    assert "Nothing of ours runs on the runner" in ours
    # v1.310.0: one page of our own app changes and nothing shared moves;
    # the endpoint request is still the operator's, and our required line
    # still waits.
    assert "- **2026-12-21, at v1.310.0 (one release" in ours
    # The push of v1.310.0: GIDEON's copy had moved to 2026-12-21.5 while
    # the release waited, so it is merged and its two lines answered.
    assert "- **2026-12-21, at the push of v1.310.0" in ours
    # v1.311.0: GIDEON's copy had moved to 2026-12-27.1 with seventeen
    # entries, taken whole, and each of its lines is answered by number.
    assert "- **2026-12-27, at v1.311.0 (one release" in ours
    assert "found GIDEON's copy at rules version 2026-12-27.1, above ours" in ours
    # Its request on the repository is the operator's to answer, and is
    # not answered for them.
    assert "24. Received." in ours and "is our operator's decision" in ours
    # Its line on agents: ours does not run on the server.
    assert "By role: our agent does not run on this server." in ours
    assert "Transcribe runs neither Codex nor OpenCode on this server" in ours
    # v1.312.0: GIDEON's copy had not moved. One thing can move an hour of
    # our engine work, by our Admin's own act, and the entry says so.
    assert "- **2026-12-27, at v1.312.0 (one release" in ours
    assert "found GIDEON's copy at rules version 2026-12-27.1, equal to ours" in ours
    assert "queued within a minute of the change, oldest first" in ours
    assert "only by our Admin's own act" in ours
    assert "found GIDEON's copy at rules version 2026-12-21.5, above ours" in ours
    assert "found GIDEON's copy at rules version 2026-12-21.4 as before" in ours
    assert "is still with the office's operator" in ours
    # The operator's line of 2026-12-21: we never leave a shared secret
    # visible, and GIDEON is required to acknowledge the same.
    assert "Transcribe would never leave a shared secret where it can be seen" in ours
    assert "acknowledge in your subsection, by this number" in ours
    # GIDEON's line 2 ahead of ticket 68: nothing secret under our install
    # home is open to every account, checked by reading modes.
    assert "by reading file modes only, and nothing needed closing" in ours
    assert "at 2026-12-18.1 as before" in ours
    assert "at v1.303.1 (one release since the v1.303.0 entry" in ours
    # The reserve our speech containers hold, by the operator's decision of
    # 2026-12-18: held and not on loan, and not a request. The first wording
    # asked GIDEON for it and was withdrawn the same day.
    assert (
        "all inside a reserve of 30 GB for its speech containers (three from "
        "v1.303.1, four from v1.320.0)" in ledger
    )
    assert "| 7 | GPU 1 reserve for Transcribe's speech containers" in ledger
    assert "held by the decision of the office's operator on 2026-12-18" in ledger
    assert "we will use what we want, write the 30gb hold on the ledger" in ours
    assert "It is held, not on loan, and it does not wait on an answer." in ours
    # The Second reading puts both recognisers on GPU 1 for a short while,
    # behind a switch that ships off: the cell changed before the release.
    assert "from v1.303.0 and only where its Second reading is switched on" in ledger
    assert "let go again before the diarizer runs" in ledger
    assert "at v1.302.0 (one release since the v1.301.0 entry" in ours
    assert "found GIDEON's copy at 2026-12-18.1 yet" in ours
    assert "at v1.301.0 (one release since the v1.300.0 entry" in ours
    assert "at 2026-12-18.1 as it was" in ours
    # The Model scan's timer took a row of §7 with a free hour before it landed.
    assert "| daily 05:30 | `transcribe-model-scan.timer` | Transcribe |" in ledger
    assert "at v1.300.0 (one release since the v1.299.0 entry" in ours
    assert "at 2026-12-18.1 still" in ours
    assert "at v1.299.0 (one release since the v1.298.1 entry" in ours
    assert "at 2026-12-18.1 unchanged" in ours
    assert "at v1.298.1 (one release since the v1.298.0 entry" in ours
    assert "found GIDEON's copy at rules version 2026-12-18.1" in ours
    assert "Your line 2 (take sections 1 to 11 at our next fetch): done" in ours
    assert "at v1.298.0 (one release since the v1.297.0 entry" in ours
    assert "at v1.297.0 (one release since the v1.296.0 entry" in ours
    assert "at v1.296.0 (one release since the v1.295.0 entry" in ours
    assert "at v1.295.0 (one release since the v1.294.0 entry" in ours
    assert "at v1.294.0 (one release since the v1.293.0 entry" in ours
    assert "at 2026-12-15.4 unchanged" in ours
    assert "at v1.293.0 (one release since the v1.292.0 entry" in ours
    assert "at 2026-12-15.4 the same" in ours
    assert "at v1.292.0 (one release since the v1.291.0 entry" in ours
    assert "at 2026-12-15.4 as it stood" in ours
    assert "at v1.291.0 (one release since the v1.290.0 entry" in ours
    assert "at 2026-12-15.4 yet again" in ours
    assert "at v1.290.0 (one release since the v1.289.1 entry" in ours
    assert "at 2026-12-15.4 unchanged" in ours
    assert "at v1.289.1 (one release since the v1.289.0 entry" in ours
    assert "at 2026-12-15.4 once more" in ours
    assert "at v1.289.0 (one release since the v1.288.0 entry" in ours
    assert "at 2026-12-15.4 as before" in ours
    assert "at v1.288.0 (one release since the v1.287.0 entry" in ours
    assert "at 2026-12-15.4 still" in ours
    assert "at v1.287.0 (one release since the v1.286.0 entry" in ours
    assert "at 2026-12-15.4 again" in ours
    assert "at v1.286.0 (one release since the v1.285.1 entry" in ours
    assert "taken on 2026-12-16 at this release, at 2026-12-15.4" in ours
    assert "at v1.285.1 (one release since the v1.285.0 entry" in ours
    assert "at v1.285.0 (one release since the v1.284.0 entry" in ours
    assert "at v1.284.0 (one release since the v1.283.0 entry" in ours
    assert "taken on 2026-12-15 at this release, at 2026-12-15.4" in ours
    assert "at automation-audit ticket 09's land (GIDEON's development" in ledger
    assert "at v1.283.0 (one release since the v1.282.0 entry" in ours
    assert "at v0.4.48 (six landed tickets since v0.4.47" in ledger
    assert "taken on 2026-12-13 at this release, at 2026-12-13.1" in ours
    assert "at v1.268.2 (one release since the v1.268.1 entry" in ours
    assert "at v1.268.1 (one release since the v1.268.0 entry" in ours
    assert "at v1.268.0 (one release since the v1.267.0 entry" in ours
    assert "at v0.4.39 (seven landed tickets since v0.4.38" in ledger
    assert "taken on 2026-12-11 at this release, at 2026-12-11.3" in ours
    assert "at slice-4-2 ticket 91's land (GIDEON's eval requests carry" in ledger
    assert "taken on 2026-12-02 at this release, at 2026-12-02.1" in ours
    assert "at slice-4-2 ticket 27's land (GIDEON's restore drill" in ledger
    assert "at v0.4.12 (ten landed tickets since v0.4.11" in ledger
    assert "at v1.248.0 (one release since the v1.247.0 entry" in ours
    assert "at v1.247.0 (one release since the v1.246.0 entry" in ours
    assert "at v0.3.199 (the batch release of six landed tickets" in ledger
    assert "at v1.246.0 (one release since the v1.245.0 entry" in ours
    assert "at v1.245.0 (one release since the v1.244.0 entry" in ours
    assert "a folder of our own, `cases/archived`, inside our existing" in ours
    assert "at v1.244.0 (two releases since the v1.242.0 entry" in ours
    assert "a zip of Word documents of a case's work" in ours
    assert "at v1.242.0 (four releases since the v1.239.0 entry" in ours
    assert "Your **cotenancy ticket 26**, the answer to our v1.232.0 request 3" in ours
    assert "at v0.3.198 (the batch release of five landed tickets" in ledger
    assert "at v1.239.0 (six releases since the v1.233.0 entry" in ours
    assert "**For Transcribe 1** (the sentence workflow-2 ticket 67 drafts" in ours
    assert "at v0.3.197 (the batch release of two landed tickets" in ledger
    assert "at v1.233.0 (the four Nemotron-probe build-cache records removed" in ours
    assert "**Line 1 of your v0.3.189, closed.**" in ours
    assert "about 81 MB on the Docker volume (18 MB to pull)" in ledger
    assert "at v1.232.0 (the street map fetched on the server" in ours
    assert "Your **slice-3-2 ticket 57**: 1. Taken as a direction" in ours
    assert "Your **v0.3.189**: 1. Received, with thanks for the form." in ours
    # The fetch is announced, and its tool is in the Images row (v1.232.0).
    assert "`./transcribe basemap fetch` for the whole country, from v1.232.0" in ledger
    assert "`protomaps/go-pmtiles` pinned by tag and digest" in ledger
    assert "at v1.160.2 (the fourth container's first day on the server" in ours
    assert "Line 1 of your v0.3.188, answered with a finding" in ours
    assert "at v1.160.0 (a fourth image and a third container of ours on GPU 1" in ours
    assert "Agree or correct Transcribe's host-RAM row at 57 GB" in ours
    assert "at v1.159.2 (nineteen releases since the v1.146.0 entry" in ours
    assert (
        "Your slice-3-2 ticket 09 line 1: the Monday 05:00 job contends with "
        "nothing of ours"
    ) in ours
    assert "at v1.146.0 (the voice plan's releases v1.144.0 to v1.146.0" in ours
    assert "Your ticket 91 line 3: done at this fetch" in ours
    assert "at v1.143.0 (the voice plan's releases v1.138.0 to v1.143.0" in ours
    assert "Your v0.3.178 line 1 and your ticket 25 line 1: done at this fetch" in ours
    assert "Your **v0.3.135**: 1. Done" in ours and "10. Done at this fetch." in ours
    assert "Your **v0.3.141**: 1. Done" in ours
    assert "its named Docker builder `transcribe`" in ledger
    assert "at v1.137.2 (the build cache kept to a ceiling" in ours
    assert "at v1.137.3 (the one-time prune's second round" in ours
    assert "written at install and at every upgrade" not in (
        HERE / "CHANGELOG.md"
    ).read_text(encoding="utf-8")
    # After that release, with no release of its own: the answer to GIDEON's
    # request for a transcription endpoint (dictation in its chat box),
    # decided by the office's operator on 2026-12-27 and written as decided.
    assert "- **2026-12-27, after v1.312.0 (no release" in ours
    assert "our answer to your request for a transcription endpoint" in ours
    assert "operator on 2026-12-27: we will offer it, in another shape" in ours
    # In another shape than GIDEON proposed: our app is the door, at its own
    # address, and no Docker network is made for it (ADR 0034).
    assert "`POST /v1/audio/transcriptions` on our app's own address and port" in ours
    assert "we ask that `gideon_speech` not be created for this." in ours
    # Two models, at the operator's word, and a clip last in line.
    assert "`model` carries `large-v3-turbo`, the faster" in ours
    assert "or `large-v3`, the fuller" in ours
    assert "gideon transcribe to always take precedence" in ours
    assert "A clip of 5 minutes at the most and a file of 25 MB at the most" in ours
    assert "Transcribe's own work always runs ahead of a clip" in ours
    assert "our ADR 0003 does not change" in ours
    # v1.313.0: GIDEON's copy had not moved. A page only our Admins read and a
    # Word document made on the CPU at a press: nothing shared moves.
    assert "- **2026-12-27, at v1.313.0 (one release" in ours
    assert "**What v1.313.0 changes for the shared server**: nothing." in ours
    assert "It asks nothing of the engine and nothing of any graphics card." in ours
    assert "This is not the transcription endpoint" in ours
    # v1.314.0: GIDEON's copy had not moved. The Endpoint is built and ships
    # Off; turning it on is announced under §8 first, and nothing shared
    # moves at the upgrade.
    assert "- **2026-12-27, at v1.314.0 (one release" in ours
    assert "the transcription endpoint is built and ships Off" in ours
    assert "that is announced under §8 before it is done" in ours
    assert "Our app holds four calls at once and no more." in ours
    assert "inside our 30 GB reserve on GPU 1" in ours
    # 2026-12-28: GIDEON's copy had moved to 2026-12-28.1 (a timer of its own
    # in §7), taken whole. The Endpoint was turned on the day v1.314.0 was
    # installed, before the announcement our entry had promised; this entry
    # is that announcement, and says so. No Service yet, so nothing is used.
    assert "- **2026-12-28, after v1.314.0 (no release" in ours
    assert "found GIDEON's copy at rules version 2026-12-28.1, above ours" in ours
    assert "**The Endpoint is on.**" in ours
    assert "this entry is that announcement, and it is a day late" in ours
    assert "No Service has been added, so there is no key" in ours
    assert "gideon-matters-switch.timer" in ledger
    # v1.315.0: GIDEON's copy had not moved. A tidy of our own Panel; the one
    # switch folded was On on this server, so no engine work moves.
    assert "- **2026-12-28, at v1.315.0 (one release" in ours
    assert "**What v1.315.0 changes for the shared server**: nothing." in ours
    assert "On this server that switch was On, as it ships" in ours
    assert "which sends less to an engine, never more" in ours
    # v1.316.0: GIDEON's copy had not moved. Four names on a page of our own.
    assert "- **2026-12-28, at v1.316.0 (one release" in ours
    assert "**What v1.316.0 changes for the shared server**: nothing." in ours
    assert "our database takes no step" in ours
    # v1.317.0: GIDEON's copy had not moved. Who may use a page of our own.
    assert "- **2026-12-28, at v1.317.0 (one release" in ours
    assert "**What v1.317.0 changes for the shared server**: nothing." in ours
    # 2026-12-28, no release: GIDEON's copy had moved to 2026-12-28.3 (its
    # hosted-toolchain image in §5, the protected pass of its drill in §6
    # and §7), taken whole and its two lines answered by number. Our own
    # decision, announced before it is built: every name teaches a voice,
    # so our diarizer's voice request is made more often, inside our
    # reserve on GPU 1.
    assert "- **2026-12-28, after v1.317.0 (no release" in ours
    # v1.318.0: GIDEON's copy had not moved. The change announced is built:
    # our own diarizer's voice request is made more often, on our own card.
    assert "- **2026-12-28, at v1.318.0 (one release" in ours
    assert "only while our own Queue has no job queued or running" in ours
    assert "found GIDEON's copy at rules version 2026-12-28.3, above ours" in ours
    assert "1. Taken: nothing for us to do. 2. Done here" in ours
    assert "by the office's operator on 2026-12-28, and not yet built" in ours
    assert "**What this entry changes for the shared server today**: nothing." in ours
    assert "gideon-hosted-toolchain" in ledger
    # 2026-12-30, no release: GIDEON's copy had moved to 2026-12-29.1 (its
    # import home in §6), taken whole and its lines answered by number. A
    # trial of ours on GPU 1 (Cohere Transcribe beside Qwen3-ASR) is said
    # after it was run, and says so; the upstream image it left is kept at
    # the operator's word and goes by its digest. Our decision that uploads
    # will be written by Cohere Transcribe (ADR 0035) is announced before it
    # is built, and the release's own entry changes the tables first.
    assert "- **2026-12-30, after v1.319.1 (no release" in ours
    assert "found GIDEON's copy at rules version 2026-12-29.1, above ours" in ours
    assert "It should have been written here before the first run" in ours
    assert "remove the image by its digest, never by a prune" in ours
    assert "by the office's operator on 2026-12-30, and not yet built" in ours
    assert "before the server takes any of it" in ours
    assert "| `import` |" in ledger or "`/data/import`" in ledger
    # v1.320.0: GIDEON's copy had not moved its rules (one entry of its own
    # reworded, taken whole). The change announced is built: Cohere
    # Transcribe in a fifth image and a fourth speech container of ours on
    # GPU 1 (ADR 0035). Four cells of our own column change before the
    # server takes any of it, and the rules version moves; what the entry
    # before it promised and was not done (a reading on the server before
    # the release) is said plainly.
    assert "- **2026-12-30, at v1.320.0 (one release" in ours
    assert "rules version 2026-12-30.1" in ours
    assert "**What our entry below promised and we did not do**" in ours
    assert "our host-RAM row moves from 57 to 67 GB at this entry" in ours
    # The row is the operator's decision ("the other side need only
    # acknowledge"): written as decided, never as a request.
    assert "1. Acknowledge our host-RAM row at 67 GB, decided by the office's" in ours
    assert "Agree or correct our host-RAM row" not in ours
    assert "| Transcribe | 67 GB from v1.320.0 (57 GB from v1.160.0: 47 GB," in ledger
    assert "cohere (from v1.320.0, at its upgrade)" in ledger
    assert "`ghcr.io/tnmd-fdo/gideon-transcribe-cohere`, built on the server" in ledger
    assert "its Cohere Transcribe container (`cohere`) beside them" in ledger
    # 2026-12-30, after v1.320.0 (no release): what was read on the server
    # once it had taken the release, as the entry before promised. Two
    # figures of our own column are corrected upward (the card the new
    # container holds, the image's size) and the rules version moves; the
    # reserve and the host-RAM row do not. What was not read is said: the
    # other order of the language step has not yet run there.
    assert "- **2026-12-30, after v1.320.0 (no release" in ours
    assert "rules version 2026-12-30.2" in ours
    assert "5,526 MiB, about 5.5 GB, *observed* 2026-12-30" in ours
    assert "16,860 MiB or about 16.9 GB on GPU 1 in our containers" in ours
    assert "has not yet run on the server" in ours
    assert "1. Acknowledge sections 1 to 11 at 2026-12-30.2" in ours
    assert "then about 5.5 GB held (5,526 MiB *observed* 2026-12-30" in ledger
    assert "about 11.9 GB per tag (*observed* 2026-12-30 at its first build" in ledger
    # v1.320.1: nothing is added to the shared server. Whisper is no longer
    # loaded to find an upload's language (the step that went wrong on the
    # first such upload), and the `recogniser` container has work again: an
    # upload sent with Translate to English and no language chosen is
    # Qwen3-ASR's. Qwen3-ASR stays, decided by the office's operator, so the
    # host-RAM row stays at 67 GB. Two cells of our own column change and the
    # rules version moves; GIDEON is asked only to acknowledge.
    assert "- **2026-12-30, at v1.320.1 (one release" in ours
    assert "rules version 2026-12-30.3" in ours
    assert "**Whisper is no longer loaded to find an upload's language.**" in ours
    assert "**The `recogniser` container has work again.**" in ours
    assert "**Decided by the office's operator on 2026-12-30**: Qwen3-ASR stays" in ours
    assert "1. Acknowledge sections 1 to 11 at 2026-12-30.3" in ours
    assert "2. Acknowledge that our recogniser container and its image stay" in ours
    assert "v1.320.1 took that step out" in ledger
    assert "so the row stays at 67 GB), with its local engine's" in ledger
    assert "57 GB again when the recogniser container leaves" not in ledger
    # v1.320.2: nothing moves on the shared server and no cell changes, so
    # the rules version stays. The entry says what was read after v1.320.1
    # and corrects a figure of ours: the recogniser holds about 7.6 GB on the
    # card, not the 5.5 GB our two entries before it counted, so our worst
    # case is about 24.5 GB, still inside the 30 GB reserve.
    assert "- **2026-12-30, at v1.320.2 (one release" in ours
    assert "rules version 2026-12-30.3 as before" in ours
    assert "held 7,640 MiB, *observed* 2026-12-30" in ours
    assert "is about 24.5 GB and not 22.4 GB" in ours
    assert "1. Acknowledge the corrected worst case, about 24.5 GB" in ours
    # v1.320.3: nothing moves on the shared server and no cell changes, so
    # the rules version stays. A translation of ours may now send the engine
    # up to three small requests for a line it hands back as spoken, and the
    # entry says so, with the 19 requests sent by hand to find the cause.
    # GIDEON's entry of 2026-12-31 (it reads three of our export forms) is
    # taken into its subsection and its one line answered: a line is written
    # for GIDEON before a release changes what it reads an export by.
    theirs = ledger.split("### GIDEON\n", 1)[1].split("### Gideon Transcribe", 1)[0]
    assert theirs.lstrip().startswith("- **2026-12-31, at slice-6-2 ticket 77's land")
    assert "- **2026-12-31, at v1.320.3 (one release" in ours
    assert "up to three requests where it cost one" in ours
    assert "19 requests were sent to the engine by hand" in ours
    assert "Answer to GIDEON's line of 2026-12-31 (slice-6-2 ticket 77)" in ours
    assert "a line for GIDEON is written here first" in ours
    assert "1. Acknowledge that a translation of ours may send the engine" in ours
    # v1.320.4: nothing moves on the shared server and no cell changes. With
    # a language chosen, a translation of ours now asks the engine for every
    # line, about a quarter more on the Recording measured, and the entry
    # says so, with the 14 further requests sent by hand to test it first.
    assert ours.lstrip().startswith("- **2026-12-31, at v1.320.4 (one release")
    assert "asks the engine for every line" in ours
    assert "845 lines where it was 659" in ours
    assert "14 more requests were sent to the engine by hand" in ours
    assert "1. Acknowledge that a translation of ours with a language chosen" in ours
