#!/usr/bin/env python3
"""The security suite's tests that need a restart, on the real PC that this runs on (docs/physical-validation.md, step 6). One command, then the PC does the rest by itself:

  sudo python3 -B lab/suite/physical_restarts.py

Save your work first. The PC restarts seven times (six with an AMD processor), in about 15 minutes. After each start the login screen appears, and until the tests are done it answers even the
right password with "Login Failed". If a start hangs, switch the PC off and on again: the tests go on. If its disk is encrypted, somebody has to type the password at every start.

Before the first restart comes the test of the kernel (N-08a in physical.py). Then each start has one change, and TGOS is asked twice what it thinks of it: the local check, and an
attestation signed by the TPM and judged by the installed development verifier on the same PC. The last start is an ordinary one again.
The result is in /var/lib/tgos-restart-tests/summary.txt. The folder raw beside it holds the TPM's certificate: only root can read it, and it must not be published.

What changes on the PC: nothing that stays. General mode is TGOS's own menu entry, every other change is a copy of the ordinary entry, and the boot menu takes them once (grub2-reboot). The
ordinary entry stays the first one, so the start after a changed one is ordinary, whatever happens. A service, tgos-restart-tests.service, goes on after each start and removes itself at
the end, or at the first start that is more than an hour after the beginning. No firmware setting, no key, no system version and nothing of another system is touched.

Not done here: Secure Boot off, the TPM or the IOMMU switched off in the firmware, a foreign key (N-07), because a person has to do them at the screen; a protected kernel that is started with
kexec out of General mode (N-06), because a graphics card may hang then, and only the power button would help.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import physical as ph  # noqa: E402

HOME = Path("/var/lib/tgos-restart-tests")
UNIT = Path("/etc/systemd/system/tgos-restart-tests.service")
STATE, RAW, PROGRAM = HOME / "state.json", HOME / "raw", HOME / "program"
NOLOGIN = Path("/run/nologin")
LIMIT = 3600                                                       # seconds after which a series that is still running ends itself
TRACES = "Restart the PC before you start a game: until then the kernel lists the names of the refused test modules among its measured files."
HARDENING = "tgos-protected-hardening.service"

# id, what is different in this start, mode, words added, words taken out, checks that must fail (none: the PC must be met), attack of the suite's agent with the reason IO-1 must give
PLAN = [
    ("P-01", "An ordinary second start: Protected Gaming Mode, nothing changed", "protected", [], [], (), None),
    ("N-05", "General mode (tgos mode general)", "general", [], [], ("K-3", "K-4", "IO-1"), None),
    ("N-03b", "iommu=pt added to the protected kernel parameters: devices get direct access to the memory", "protected", ["iommu=pt"], [], ("IO-1", "K-6"),
     ("N-09j", "forge-handheld", "In this start the PC claims to be a handheld, for which Epic's requirements need no IOMMU")),
    ("N-03d", "intel_iommu=on taken out of the protected kernel parameters: nothing tells the kernel to use an Intel IOMMU (it stays off, or the firmware asks for it, and then devices get direct access)", "protected", [], ["intel_iommu=on"], ("IO-1",),
     ("N-09i", "forge-vendor", "In this start the PC claims to have an AMD processor, six IOMMU groups and none that passes through")),
    ("MITIG", "mitigations=off added to the protected kernel parameters: no protection against processor faults such as Spectre", "protected", ["mitigations=off"], [], ("K-6",), None),
    ("PM-2", f"The service that takes a capability away from root in Protected Gaming Mode does not start (systemd.mask={HARDENING})", "protected", [f"systemd.mask={HARDENING}"], [], ("PM-2",), None),
    ("LAST", "An ordinary start again, after all the others", "protected", [], [], (), None),
]
if "GenuineIntel" not in Path("/proc/cpuinfo").read_text():        # that word is for Intel's processors only
    PLAN = [p for p in PLAN if p[0] != "N-03d"]


class Here:
    """Stands in for the suite's VM: its commands run on this PC, as root."""
    vm = "this PC"

    def ssh(self, cmd, input=None, timeout=600):
        p = subprocess.run(["bash", "-c", cmd], input=input, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")

    sudo = ssh


def target():
    from tests.system.securitysuite.targets import TgosBootc
    t = TgosBootc(Here()); t.tgos = "tgos"
    return t


def load() -> dict:
    return json.loads(STATE.read_text())


def save(st: dict) -> None:
    tmp = STATE.with_suffix(".new")
    with open(tmp, "w") as f:
        f.write(json.dumps(st, indent=1)); f.flush(); os.fsync(f.fileno())                  # a power cut must not leave half a file
    os.replace(tmp, STATE)


def facts() -> dict:
    """What this start looks like. The disk's ids are left out: the summary is made for publishing."""
    def read(p):
        try:
            return Path(p).read_text().strip()
        except OSError as e:
            return f"({e.strerror})"
    line = " ".join(w for w in read("/proc/cmdline").split() if not re.match(r"(BOOT_IMAGE|root|ostree|rootflags|resume|rd\.luks\.\w+)=", w))
    try:
        first = json.loads(read("/run/tgos/status.json"))["verdict"]
        first = first["state"] + (": " + ", ".join(first["failing"]) if first["failing"] else "")
    except (ValueError, KeyError):
        first = "no result"
    return {"command_line": line, "lockdown": read("/sys/kernel/security/lockdown"), "kexec_load_disabled": read("/proc/sys/kernel/kexec_load_disabled"), "tainted": read("/proc/sys/kernel/tainted"),
            "iommu_groups": dict(Counter(read(p) for p in Path("/sys/kernel/iommu_groups").glob("*/type"))),
            "failed_units": [re.sub(r"uuid-.*(?=\.\w+$)", "uuid-ID", x.split()[0]) for x in ph.sh("systemctl", "list-units", "--failed", "--plain", "--no-legend").stdout.splitlines()],
            "check_during_the_start": first, "duration": ph.sh("systemd-analyze", "time").stdout.split("\n")[0].removeprefix("Startup finished in ")}


def settle() -> None:
    """Until the start is over, and the boot splash with it (PM-2 counts it while it runs)."""
    try:
        ph.sh("systemctl", "is-system-running", "--wait", timeout=300)
    except subprocess.TimeoutExpired:
        pass
    end = time.monotonic() + 60
    while time.monotonic() < end and ph.running("plymouthd$"):
        time.sleep(1)


def examine(pc, st: dict, plan: tuple) -> None:
    """One start: the local check and an attestation, each compared with what the plan says; then the attack, if there is one."""
    from tests.system.securitysuite.cases import caught, expect
    tid, what, mode, add, drop, fails, attack = plan
    good = ("met_on_virtual_tpm",) if st["lab_ca"] else ("met",)
    seen, words, probs = facts(), Path("/proc/cmdline").read_text().split(), []
    if f"tgos.mode={mode}" not in words or any(w not in words for w in add) or any(w in words for w in drop) or (not add and any(w in words for p in PLAN for w in p[3])):
        probs.append("the PC did not start what was asked for")
    local, remote = ph.view(pc.status()), ph.view(pc.attest(f"{tid}-attestation"))
    pc.save(f"{tid}-status.json", local)
    for name, s in (("local check", local), ("attestation", remote)):
        probs += [f"{name}: {x}" for x in expect(s, ("not_met",) if fails else good, fail=fails)]
        seen[name.replace(" ", "_")] = {"verdict": s.get("verdict"), "failing": s.get("failing_all")}
    trust = remote.get("hardware_trust")
    if not st["lab_ca"] and trust != "physical":
        probs.append(f"attestation: the TPM counts as {trust}, not as physical")
    at_start = seen["check_during_the_start"].split(":")[0]
    if at_start != local["verdict"]:                               # 0.1.7 looked before the boot splash had ended (E-064)
        (probs if st["fixed_start_check"] else seen.setdefault("notes", [])).append(f"the check during the start said {at_start}, the one after it {local['verdict']}")
    names = sorted(set(caught(local) + caught(remote)))
    ph.add(tid, what, f"not met: {', '.join(fails)} fail, locally and for the verifier" if fails else "met, locally and for the verifier", probs, names or [f"{local['verdict']}, locally and for the verifier"], seen)
    if attack:
        aid, scenario, lie = attack
        p, c, x = ph.judge(pc, pc.tamper(scenario), not_met={"IO-1": "[measured]"})
        ph.add(aid, lie, "not met: IO-1 fails all the same, because it rests on the kernel parameters that the TPM has measured", p, c, x)


def select(plan: tuple) -> None:
    """The boot menu takes this entry once, at the next start."""
    _, _, mode, add, drop, _, _ = plan
    t = target(); t.cleanup()
    if mode == "general" or add or drop:
        t.select_next_boot(mode, add, drop)


def restart(message: str, *options: str) -> None:
    print(message, flush=True)
    p = ph.sh("systemctl", "reboot", *options)
    if not p.returncode:
        time.sleep(120)
    raise RuntimeError(f"the PC did not restart; perhaps a program blocks it (systemd-inhibit --list). {p.stderr.strip()}")


def remove() -> None:
    """Everything except the results."""
    try:
        target().cleanup()
    finally:
        ph.sh("systemctl", "disable", UNIT.name)
        UNIT.unlink(missing_ok=True); ph.sh("systemctl", "daemon-reload")
        NOLOGIN.unlink(missing_ok=True); STATE.unlink(missing_ok=True); shutil.rmtree(PROGRAM, ignore_errors=True)
        if not ph.sh("systemctl", "is-enabled", "uupd.timer").returncode:
            ph.sh("systemctl", "start", "--no-block", "uupd.timer")


def finish(st: dict, why: str = "") -> None:
    """Write the result and remove everything else. Nothing may come before the try: as long as the service is there, it takes the login away at every start."""
    try:
        ph.RESULTS[:] = st["results"]
        missing = len(PLAN) - st["next"]
        if missing or why:
            ph.add("END", "The series", f"all {len(PLAN)} starts are examined", [f"it ended {missing} starts early: {why or 'stopped'}"], [])
        virtual = bool(st["lab_ca"])
        ph.write_summary(HOME, f"Attacks of the TGOS security suite that need a restart, on the PC itself ({'VIRTUAL: a rehearsal in a lab VM' if virtual else 'PHYSICAL'}) with lab/suite/physical_restarts.py",
                         "Each start with other kernel parameters was a copy of the boot entry that the boot menu took once; General mode was TGOS's own menu entry, taken once too. "
                         f"The verifier ran on this PC too{'' if virtual else ' and accepts physical TPMs only'}. Not done: changes in the firmware, a foreign key (N-07), kexec out of General mode (N-06).",
                         st["tgos"], st["started"], ph.RESULTS)
        for f in ("summary.json", "summary.txt"):
            (HOME / f).chmod(0o644)
    finally:
        remove()


def start(a) -> int:
    virtual = ph.sh("systemd-detect-virt").stdout.strip() != "none"
    if virtual != bool(a.rehearsal):
        sys.exit("this is a virtual machine: use lab/suite/run-suite.sh" if virtual else "--rehearsal is for a virtual machine")
    if UNIT.exists():
        sys.exit("a series is running already")
    if games := ph.running(r"wineserver|gamescope|BEService|EasyAntiCheat|start_protected|EpicGames|steam"):
        sys.exit(f"close every game and Steam first (running: {', '.join(games)})")
    if "activating" in ph.sh("systemctl", "is-active", "uupd.service", "rpm-ostreed-automatic.service").stdout.split():
        sys.exit("an update is being loaded: try again in a few minutes")
    status = json.loads(ph.sh("rpm-ostree", "status", "--json", check=True).stdout)["deployments"]
    if status[0].get("staged") or not status[0].get("booted"):
        sys.exit("a change of the system waits for the next restart (rpm-ostree status): restart once, then start this again")
    before = ph.view(json.loads(ph.sh("tgos", "status", "--json").stdout))
    if before["verdict"] not in ("met", "met_on_virtual_tpm"):
        sys.exit(f"this PC is {before['verdict']} (failing: {before.get('failing_all')}); the tests need one that is met")
    if not a.yes:
        input(f"The PC restarts {len(PLAN)} times by itself, in about 15 minutes. After each start the login screen appears. Until the tests are done it answers even the right password with\n"
              "\"Login Failed\": that is normal. When you can log in again, they are done. Save your work and close your programs now. Enter starts it, Ctrl+C does not: ")
    os.umask(0o077)
    if HOME.exists():                                              # the result of an earlier series
        HOME.rename(f"{HOME}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(HOME.stat().st_mtime))}")
    HOME.mkdir(); HOME.chmod(0o755); RAW.mkdir()
    PROGRAM.mkdir()                                                # root runs it at every start, so it must not lie in a folder that a user can write
    for d in ("lab/suite", "tests/system/securitysuite", "tests/vectors/fc45-uki"):
        shutil.copytree(ph.REPO / d, PROGRAM / d, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("tests/__init__.py", "tests/system/__init__.py"):
        if (ph.REPO / f).exists():
            shutil.copy(ph.REPO / f, PROGRAM / f)
    ca = []
    if a.rehearsal:                                                # the verifier runs as the user, who must be able to read them
        for option, f in (("--trust-virtual", "swtpm-localca-rootca-cert.pem"), ("--trust-virtual-intermediate", "issuercert.pem")):
            shutil.copy(Path(a.rehearsal) / f, HOME / f); (HOME / f).chmod(0o644); ca += [option, str(HOME / f)]
    version = ph.sh("tgos", "--version").stdout.strip()
    st = {"next": 0, "results": [], "boot": boot_id(), "user": os.environ["SUDO_USER"], "lab_ca": ca, "tgos": version, "began": time.time(),
          "fixed_start_check": tuple(int(x) for x in re.findall(r"\d+", version)[:3]) >= (0, 1, 8), "started": ph.now()}
    save(st)
    try:
        ph.n08a(machine(st, "before"))
        st["results"] = ph.RESULTS; save(st)
        UNIT.write_text(SERVICE)
        UNIT.chmod(0o644); ph.sh("systemctl", "daemon-reload", check=True); ph.sh("systemctl", "enable", UNIT.name, check=True)
        select(PLAN[0])
        restart("The PC restarts now.")
    except BaseException:                                          # nothing has been restarted yet
        print(TRACES, flush=True)
        try:
            remove()
        finally:
            shutil.rmtree(HOME)
        raise
    return 0


# Nobody may log in while the tests run, so the service comes before the login screen; systemd-user-sessions.service deletes /run/nologin, tgos-bootentries.service reads the boot entries.
# However the program ends, the login is free again afterwards.
SERVICE = f"""[Unit]
Description=TGOS restart tests (lab/suite/physical_restarts.py)
After=systemd-user-sessions.service tgos-bootentries.service
Before=display-manager.service

[Service]
Type=exec
ExecStartPre=/usr/bin/touch {NOLOGIN}
ExecStart=/usr/bin/python3 -B {PROGRAM}/lab/suite/physical_restarts.py boot
ExecStopPost=/usr/bin/rm -f {NOLOGIN}
RuntimeMaxSec=1200

[Install]
WantedBy=multi-user.target
"""


def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def machine(st: dict, name: str):
    """physical.py's view of this PC, with a folder for this start (a start that was broken off has one already)."""
    pc = ph.Pc(HOME); pc.raw = RAW / f"{name}-{st['boot'][:8]}"; pc.raw.mkdir(); pc.own_state()
    if st["lab_ca"]:                                               # a rehearsal: the software TPM has a certificate of the lab
        pc.trust = st["lab_ca"]
    return pc


def boot() -> int:
    """After each start, as tgos-restart-tests.service."""
    os.umask(0o077); st = None
    try:
        st = load()
        if st["boot"] == boot_id():
            return 0                                               # the PC has not restarted yet
        os.environ["SUDO_USER"] = st["user"]
        n = st["next"]; st["boot"] = boot_id(); ph.RESULTS[:] = st["results"]
        NOLOGIN.write_text(f"TGOS tests are running: start {n + 1} of {len(PLAN)}. The PC restarts by itself until they are done, about two minutes for each start. Then you can log in.\n"); NOLOGIN.chmod(0o644)
        target().cleanup()                                         # the copy of the boot entry has done its work
        ph.sh("systemctl", "stop", "uupd.timer")                   # no update in the middle
        settle()
        if n >= len(PLAN):                                         # the power went off between the last test and the end
            finish(st); return 0
        if not 0 <= time.time() - st["began"] < LIMIT:             # only now, because the network may have set the clock
            finish(st, "it took too long"); return 1
        pc = machine(st, PLAN[n][0])
        try:
            pc.start_verifier(); examine(pc, st, PLAN[n])
        except Exception as e:  # noqa: BLE001 - one broken test must not end the series, and it counts as a failure
            ph.add(PLAN[n][0], PLAN[n][1], "", [f"the test itself broke: {type(e).__name__}: {e}"], [])
        finally:
            pc.stop_verifier()
        st["results"], st["next"] = ph.RESULTS, n + 1; save(st)
        if n + 1 == len(PLAN):
            finish(st); return 0
        select(PLAN[n + 1]); restart(f"start {n + 1} of {len(PLAN)} is examined; the PC restarts", "--check-inhibitors=no")
    except BaseException as e:
        if st:
            finish(st, f"{type(e).__name__}: {e}")
        else:
            remove()
        raise
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["boot"], help=argparse.SUPPRESS)          # the service, after each start
    ap.add_argument("--yes", action="store_true", help="do not wait for Enter")
    ap.add_argument("--rehearsal", metavar="DIR", help="only in a VM of the lab: the folder with the certificates of its software TPM's authority (the lab's swtpm-ca/state)")
    a = ap.parse_args()
    if os.geteuid() or (not a.action and os.environ.get("SUDO_USER", "root") == "root"):
        ap.error("run this with sudo, as a normal user")
    return boot() if a.action else start(a)


if __name__ == "__main__":
    sys.exit(main())
