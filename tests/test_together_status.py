"""The status of the PC while something else changes: an update that waits, a check that is ended in the middle, another boot mode (cases 05 and 11 of evidence/together/README.md).

What a status check does is observed from outside the code: by Python's own audit events, and by the bytes of the file that the dashboard reads. For the change of the mode one PC of real programs (tests/softpc.py: a
software TPM, the root helper, `tgos attest`, a verifier) starts in one mode, attests, and starts in the other. systemd, pkexec, the kernel's sleep, GRUB and Plasma are not in it. A refresh beside a loaded update under
a real systemd was run by hand: evidence/together/README.md.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

import softpc
from test_edge_attestation import VIRTUAL, maker, pc, pcs, verifier  # noqa: F401  (fixtures)
from tgos.dashboard import model, notice, sources

SRC = Path(__file__).resolve().parents[1] / "src"
needs_a_tpm = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")


# --- case 05: a refresh beside an update that waits for the restart -----------------------------------------------------------------------------------------------------------------

WATCHED = """
import json, os, sys
source, out, seen, vector, line = sys.argv[1:]
sys.path.insert(0, source)
did = []
CHANGES = {"os.rename", "os.remove", "os.mkdir", "os.rmdir", "os.link", "os.symlink", "os.truncate", "os.utime", "os.chmod", "os.chown", "os.setxattr", "os.kill", "os.system", "os.exec", "os.posix_spawn", "socket.connect"}
def look(event, a):
    if event == "open" and isinstance(a[0], (str, bytes)) and (a[2] or 0) & (os.O_ACCMODE | os.O_CREAT | os.O_TRUNC):
        did.append(["writes", os.fsdecode(a[0])])
    elif event == "subprocess.Popen":
        did.append(["starts", " ".join([os.path.basename(str(a[0])), *a[1][1:2]])])
    elif event in CHANGES:
        did.append([event, str(a[0])])
sys.addaudithook(look)
from tgos.dashboard import helper
from tgos.status import collectors
collectors.collect_local_measured_boot.__defaults__ = (vector + "/eventlog.bin", vector + "/ima.bin")
read = collectors._read                      # a start in Protected Gaming Mode, whatever the machine that runs the test was started with
collectors._read = lambda path, **how: read(line if path == "/proc/cmdline" else path, **how)
helper.recorded_holders = dict               # and none of that machine's processes is waited for
os.geteuid = lambda: 0
rc = helper.main(["--allow-unprivileged", "status", "--output", out])
done = json.dumps(did)                       # before this program itself writes something
with open(seen, "w") as f:
    f.write(done)
sys.exit(rc)
"""


def test_a_refresh_measures_and_does_nothing_else(tmp_path):
    """INV-18: the person at the screen starts a check as root without a password. Whatever waits for the restart beside it (an update, a planned restart, GRUB's memory) stays what it is, because the check starts three programs
    that only read, opens no connection, and writes nothing but its own file. The real collectors look at the machine that runs the test and at the recorded log and command line of a start in Protected Gaming Mode; what they do is written down
    by Python, not by the check. Twice: the second refresh finds a result."""
    tools, out = tmp_path / "tools", tmp_path / "run/status.json"
    tools.mkdir()
    for name in ("rpm-ostree", "bootc", "ostree", "systemctl", "grub2-editenv", "tpm2_readclock"):     # they are there, as on a TGOS PC, so a check that asks for one of them finds it
        (tools / name).write_text(f"#!/bin/sh\necho {name} >>{tmp_path}/called\nexit 1\n")
        (tools / name).chmod(0o755)
    start, line = softpc.VEC / "tgos-0.1.8-protected", tmp_path / "cmdline"
    line.write_text((start / "runtime.txt").read_text().splitlines()[1] + "\n")
    for _ in range(2):
        ran = subprocess.run([sys.executable, "-I", "-B", "-c", WATCHED, *map(str, (SRC, out, tmp_path / "seen", start, line))], env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "TGOS_STATE": str(tmp_path / "var")}, capture_output=True, text=True, timeout=60)
        assert ran.returncode == 0, ran.stderr
        snap = json.loads(out.read_text())                                               # the control: it did measure
        assert {"TPM-1", "SB-1", "K-10", "IO-1", "PM-2"} <= {c["id"] for c in snap["checks"]} and snap["meta"]["error"] == ""
        did = [tuple(x) for x in json.loads((tmp_path / "seen").read_text())]
        assert {what for how, what in did if how == "starts"} == {"systemd-detect-virt", "tpm2_readclock", "systemctl show"}
        assert not {(how, what) for how, what in did if how != "starts" and what != "/dev/tpmrm0" and Path(what).parent != out.parent and what != str(out.parent)}
        assert set((tmp_path / "called").read_text().split()) == {"tpm2_readclock", "systemctl"}


WRITER = """
import json, sys, time
sys.path.insert(0, sys.argv[1])
from tgos.dashboard import helper
helper.build_snapshot = lambda: {"checks": [{"id": "SB-1", "status": "pass"}] * 3000, "verdict": {"state": sys.argv[3]}, "meta": {"error": ""}}
helper.wait_for_earlier_processes = lambda: ""
def stand_still(*a, **k):
    print("here", flush=True)
    time.sleep(60)
def half(obj, f, **k):
    text = json.dumps(obj, **k)
    f.write(text[:len(text) // 2])
    f.flush()
    stand_still()
if sys.argv[4] == "half":
    helper.json.dump = half
elif sys.argv[4] == "whole":                 # all of it is written, and the file has not got its name yet
    helper.os.replace = stand_still
sys.exit(helper.main(["--allow-unprivileged", "status", "--output", sys.argv[2]]))
"""


@pytest.mark.parametrize("where, sig", [("half", signal.SIGKILL), ("whole", signal.SIGTERM)], ids=["half of it written, killed", "all of it written, stopped"])
def test_a_check_that_is_ended_while_it_writes_leaves_the_result_before(tmp_path, monkeypatch, where, sig):
    """`systemctl stop`, the unit's time limit and a full memory end the check with a signal. The window never reads half a result: it shows the one before, and the next check replaces it."""
    out = tmp_path / "run/status.json"

    def check(state, stop="-"):
        return [sys.executable, "-I", "-B", "-c", WRITER, str(SRC), str(out), state, stop]
    assert subprocess.run(check("met"), timeout=60, capture_output=True).returncode == 0
    before = out.read_bytes()
    ended = subprocess.Popen(check("not_met", where), stdout=subprocess.PIPE, text=True)
    try:
        assert ended.stdout.readline() == "here\n" and out.read_bytes() == before        # a reader in this moment
    finally:
        ended.send_signal(sig)
        ended.communicate(timeout=30)
    assert ended.returncode == -sig and out.read_bytes() == before
    monkeypatch.setattr(sources, "STATUS_SNAPSHOT", out)
    monkeypatch.setattr(sources, "_not_root_only", lambda st: None)                      # the unit tests need not run as root
    assert sources.gather(read_library=False).status["verdict"]["state"] == "met"
    assert subprocess.run(check("not_met"), timeout=60, capture_output=True).returncode == 0
    assert sources.gather(read_library=False).status["verdict"]["state"] == "not_met"


# --- case 11: from Protected Gaming Mode to General mode, and back ------------------------------------------------------------------------------------------------------------------

VECTOR = {"protected": "tgos-0.1.8-protected", "general": "tgos-0.1.8-general"}
VERDICT = {"protected": VIRTUAL, "general": "not_met"}


@pytest.fixture
def desktop(pc, tmp_path, monkeypatch):  # noqa: F811
    """The programs of the person's session on this PC: the window and the login notice, with one folder for the session's marks over all starts."""
    monkeypatch.setattr(sources, "STATUS_SNAPSHOT", pc.run_dir / "status.json")
    monkeypatch.setattr(sources, "ATTEST_RUN", pc.run_dir / "attest-last.json")
    monkeypatch.setattr(sources, "ATTESTATION_LATEST", pc.disk / "var/attestation/latest.json")
    monkeypatch.setattr(sources, "ATTESTATION_CONF", pc.disk / "attestation.conf")
    monkeypatch.setattr(sources, "local_boot_id", lambda: pc.boot_id)
    monkeypatch.setattr(sources, "_not_root_only", lambda st: None)
    shown = []
    monkeypatch.setattr(notice, "show", lambda n, on_sent, **_: shown.append(n.title) or on_sent() or True)

    class Desktop:
        def window(self):
            return model.build_model(sources.gather(read_library=False))

        def login(self) -> list[str]:
            """The login notice of this login, which comes before the first check of this start is done. What it showed."""
            shown.clear()
            found = notice.wait_for_status(boot_id=sources.local_boot_id, sleep=lambda s: pc.helper("status"))
            if found and (n := notice.notice_for(found)):
                notice.tell(n, notice.mark_path(pc.boot_id, {"XDG_RUNTIME_DIR": str(tmp_path)}), sleep=lambda s: None)
            return list(shown)
    return Desktop()


@needs_a_tpm
@pytest.mark.parametrize("first, then", [("protected", "general"), ("general", "protected")], ids=["to General mode", "to Protected Gaming Mode"])
def test_what_the_desktop_brings_back_is_never_shown_as_the_state_of_the_new_mode(pc, verifier, desktop, first, then):  # noqa: F811
    """The desktop opens the window again and runs the login notice again, and even the snapshot of the start before lies in /run once more, as if something had kept it. Each mode is shown by its own check and its own
    attestation; the other one's attestation stays, as history that names its mode. (With no snapshot at all: tests/test_status_over_time.py, KI-414.)"""
    def attested_in(mode) -> bool:
        m = desktop.window()
        a = m.attestation
        return (m.mode.current, a.boot_mode, a.current, a.same_boot, a.mode_matches, a.state) == (mode, mode, True, True, True, VERDICT[mode])

    def notices_of(mode) -> list[str]:
        return ["This PC is in General (developer) mode"] if mode == "general" else []
    pc.config(verifier.url, verifier.key)
    pc.power_on(VECTOR[first])
    assert pc.helper("attest").returncode in (0, 1) and attested_in(first)               # the ordinary case: the result of this start in this mode is current
    assert desktop.login() == notices_of(first)
    kept = (pc.run_dir / "status.json").read_bytes()

    pc.power_on(VECTOR[then])
    (pc.run_dir / "status.json").write_bytes(kept)
    m = desktop.window()
    assert m.source.stale and "different boot" in m.source.stale_reason
    assert desktop.login() == notices_of(then)                                           # it waited for the check of this start, and speaks of this mode
    m, old = desktop.window(), pc.latest()
    assert (m.source.stale, m.mode.current, m.verdict.state) == (False, then, VERDICT[then])
    a = m.attestation
    assert (a.boot_mode, a.current, a.same_boot, a.mode_matches) == (first, False, False, False)
    assert any(model.MODE_LABEL[first] in n and model.MODE_LABEL[then] in n for n in a.notes)
    assert not any(g.attested for g in m.games.items)
    assert old["result"]["boot"]["mode"] == first and old["boot_id"] != pc.boot_id       # it is still there, unchanged

    assert pc.helper("attest").returncode in (0, 1) and attested_in(then)                # normal use afterwards
