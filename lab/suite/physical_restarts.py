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

If the series ends early (the one-hour limit, a broken state, a full disk) while the PC runs a changed start, the PC restarts once more, into its ordinary start. If you can log in but there
is no summary.txt, restart once: the tests go on, or end by themselves.

Not done here: Secure Boot off, the TPM or the IOMMU switched off in the firmware, a foreign key (N-07), because a person has to do them at the screen; a protected kernel that is started with
kexec out of General mode (N-06), because a graphics card may hang then, and only the power button would help.

Until this version has been rehearsed in a lab VM and reviewed for safety again (HANDOFF-restart-tests.md, steps 3 and 4), it refuses to run on a real PC: REHEARSED below.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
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
CMDLINE = Path("/proc/cmdline")
LIMIT = 3600                                                       # seconds after which a series that is still running ends itself
TRACES = "Restart the PC before you start a game: until then the kernel lists the names of the refused test modules among its measured files."
HARDENING = "tgos-protected-hardening.service"
FREE = 1 << 30                                                     # bytes that must be free in /var: a full disk ends a series in the middle (safety review S6)
# False until the version with the safety reviews' changes has passed a recorded rehearsal in a lab VM and a safety review with the VM (HANDOFF-restart-tests.md,
# steps 3 and 4). Until then it runs only with --rehearsal, in a VM.
REHEARSED = False

# id, what is different in this start, mode, words added, words taken out, checks that must fail (none: the PC must be met), attack of the suite's agent with the reason IO-1 must give
ALL_PLAN = [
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


def plan_for(cpuinfo: str) -> list[tuple]:
    """The starts for this processor: intel_iommu=on is a word for Intel's processors only, so N-03d is left out on others."""
    return ALL_PLAN if "GenuineIntel" in cpuinfo else [p for p in ALL_PLAN if p[0] != "N-03d"]


PLAN = plan_for(Path("/proc/cpuinfo").read_text())
LEAVING = "The TGOS tests ended early in a changed start: the PC restarts once more, into its ordinary start.\n"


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
    from tests.system.securitysuite.cases import FORGED_IOMMU, caught, expect
    tid, what, mode, add, drop, fails, attack = plan
    good = ("met_on_virtual_tpm",) if st["lab_ca"] else ("met",)
    seen, words, probs = facts(), CMDLINE.read_text().split(), []
    if f"tgos.mode={mode}" not in words or any(w not in words for w in add) or any(w in words for w in drop) or (not add and any(w in words for p in PLAN for w in p[3])):
        probs.append("the PC did not start what was asked for")
    local, remote = ph.view(pc.status()), ph.view(pc.attest(f"{tid}-attestation"))
    pc.save(f"{tid}-status.json", local)
    for name, s in (("local check", local), ("attestation", remote)):
        probs += [f"{name}: {x}" for x in expect(s, ("not_met",) if fails else good, fail=fails)]
        seen[name.replace(" ", "_")] = {"verdict": s.get("verdict"), "failing": s.get("failing_all")}
    if getattr(pc, "retried", None):                               # S4: published, so that a refused first try is not hidden in raw/
        seen.setdefault("notes", []).append(f"the attestation needed a second try: {pc.retried}")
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
        p, c, x = ph.judge(pc, pc.tamper(scenario), not_met={"IO-1": FORGED_IOMMU[scenario]})
        ph.add(aid, lie, "not met: IO-1 fails all the same, because it rests on the kernel parameters that the TPM has measured", p, c, x)


def changed_start() -> bool:
    """Whether this start is one of the series' changed ones: General mode, or kernel parameters that a step of the plan adds or takes out."""
    try:
        words = CMDLINE.read_text().split()
    except OSError:
        return True                                                # unknown counts as changed: one restart more is the safe side
    return "tgos.mode=general" in words or any(w in words for p in PLAN for w in p[3]) or any(w not in words for p in PLAN for w in p[4])


def warn(text: str) -> None:
    """To the terminal, if there is still one, and to the journal, which a closed terminal does not stop (safety review S1)."""
    ph.sh("logger", "-t", "tgos-restart-tests", "-p", "user.warning", text)
    try:
        print(text, flush=True)
    except OSError:
        pass


def leave() -> None:
    """After an early end in a changed start: one more restart, into the ordinary entry (safety review S2). remove(restarting=True) has taken the copies, next_entry
    and the service away, and has kept the login locked, so this happens once. If the restart fails, the login is free again and the summary says so."""
    try:
        restart("The tests ended early in a changed start: the PC restarts once more, into its ordinary start.", PAST_A_LOCK)
    except (OSError, RuntimeError) as e:
        text = (f"The tests ended early in a changed start, and the PC could not restart by itself ({e}). Restart it, and before you start a game check that "
                "`tgos status` says met.")
        try:
            with open(HOME / "summary.txt", "a") as f:
                f.write(f"\n{text}\n")
        except OSError:
            pass
        free_login()
        warn(text)


def changed_system(st: dict) -> str:
    """Why the system that runs now is not the one the series began with (an update during the series, safety review S3), or nothing. What cannot be read is not
    compared. Short time limits: the service's own limit (RuntimeMaxSec) is 20 minutes."""
    try:
        version = ph.sh("tgos", "--version", timeout=60).stdout.strip()
    except subprocess.TimeoutExpired:
        version = ""
    if version and version != st["tgos"]:
        return f"the system changed during the series, from {st['tgos']} to {version} (an update)"
    commit = booted_commit()
    if commit and st.get("commit") and commit != st["commit"]:
        return f"the system changed during the series: another deployment runs ({st['commit'][:12]} at the beginning, {commit[:12]} now; an update)"
    return ""


def booted_commit() -> str:
    """The running deployment's commit, or nothing if rpm-ostree cannot say."""
    try:
        deps = json.loads(ph.sh("rpm-ostree", "status", "--json", check=True, timeout=60).stdout)["deployments"]
        return str(next(d for d in deps if d.get("booted"))["checksum"])
    except (RuntimeError, ValueError, KeyError, TypeError, StopIteration, subprocess.TimeoutExpired):
        return ""


def select(plan: tuple) -> None:
    """The boot menu takes this entry once, at the next start."""
    _, _, mode, add, drop, _, _ = plan
    t = target(); t.cleanup()
    if mode == "general" or add or drop:
        t.select_next_boot(mode, add, drop)


HELD: list[int] = []                                               # stop signals that came while `systemctl reboot` ran
# Since systemd 255, `systemctl reboot` turns into a soft reboot when an OS tree is prepared in /run/nextroot (from 256 only when it is a mount point;
# ostree's `admin prepare-soft-reboot` and bootc's `--soft-reboot` prepare one), or into a kexec when a kexec kernel is loaded. Neither passes the
# firmware and the boot menu: the start would not take the entry that select() chose, the TPM would not be reset, N-08a's traces would stay, and after a
# soft reboot the boot id stays the same, so boot() would end at once without a word and leave the login locked. The `systemctl` client reads both
# switches (E-220).
FULL_RESTART = {"SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT": "1", "SYSTEMCTL_SKIP_AUTO_KEXEC": "1"}
PAST_A_LOCK = "--check-inhibitors=no"                              # also while a program holds a lock against restarts


def hold(n, _f) -> None:
    HELD.append(n)


def restart(message: str, *options: str) -> None:
    """Queue the restart, then wait for the shutdown to end the program. A stop signal that comes while `systemctl reboot` runs waits until it is clear whether
    the restart is queued (the lab rehearsal's lost series, E-179). Queued: the series must stay for the next start, so the signal ends the program without
    start()'s cleanup. Not queued: it does what it would have done, in start() the cleanup of safety review S1. A system that is shutting down counts as
    queued, because the shutdown can end `systemctl` before it says so; when that shutdown is a power-off, the series goes on at the next start, or ends
    there at its time limit. `systemctl` runs in a process group of its own, so that Ctrl+C or a closed terminal reaches only this program."""
    try:
        print(message, flush=True)
    except OSError:                                                # a terminal that is gone
        pass
    HELD.clear()
    before = {s: signal.signal(s, hold) for s in ph.STOP_SIGNALS}
    queued, p, refused = False, None, ""
    try:
        p = ph.sh("systemctl", "reboot", *options, group=True, env=FULL_RESTART)
        queued = not p.returncode or stopping()
        if not queued and not HELD and PAST_A_LOCK in options:
            # Since UPower 1.91.6 (the base of 0.1.10) root may no longer restart past a program's lock: polkit asks for a password that nobody can type here
            # (KI-286). So ask systemd for the restart itself, in the words that logind uses for it. This is always a full restart: only `systemctl reboot`
            # turns into a soft one or a kexec.
            why = p.stderr.strip()
            warn(f"The restart was refused, so systemd is asked for it past every lock. {why}\n{ph.sh('systemd-inhibit', '--list', '--no-pager', timeout=30).stdout.strip()}")
            p = ph.sh("systemctl", "start", "--no-block", "--job-mode=replace-irreversibly", "reboot.target", group=True)
            queued = not p.returncode or stopping()
            refused = f"systemd refused it too: {p.stderr.strip()} (before that: {why})"
    finally:
        if queued:
            # The shutdown ends this program with SIGTERM (and SIGHUP), by default: start()'s cleanup must not take away what the next start needs. Ctrl+C
            # stops nothing any more, because the restart comes all the same.
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            for s in ph.STOP_SIGNALS[1:]:
                signal.signal(s, signal.SIG_DFL)
            for n in HELD:
                if n != signal.SIGINT:
                    end_quietly(n)
            try:
                print("The restart is under way: Ctrl+C no longer stops the tests.", flush=True)
            except OSError:
                pass
        else:
            for s, h in before.items():
                signal.signal(s, signal.SIG_DFL if h is None else h)
            if HELD:
                signal.raise_signal(HELD[0])                       # its own handler runs now: in start() that is stopped(), or Ctrl+C's KeyboardInterrupt
    if queued:
        time.sleep(120)
    raise RuntimeError("the PC did not restart; " + (refused or f"perhaps a program blocks it (systemd-inhibit --list). {p.stderr.strip()}"))


def stopping() -> bool:
    """Whether systemd is shutting down, for a restart or a power-off: either way the shutdown ends this program, even when `systemctl reboot` did not live
    to say so."""
    try:
        return ph.sh("systemctl", "is-system-running", timeout=30, group=True).stdout.strip() == "stopping"
    except (OSError, subprocess.TimeoutExpired):
        return False


def end_quietly(n: int) -> None:
    """The restart is queued: end as this signal ends any program, without start()'s cleanup."""
    signal.signal(n, signal.SIG_DFL)
    signal.raise_signal(n)


def remove(restarting: bool = False) -> None:
    """Everything except the results. When leave() restarts the PC right after, the login stays locked and the update timer is left to the next start (L4)."""
    try:
        target().cleanup()
    finally:
        ph.sh("systemctl", "disable", UNIT.name)
        UNIT.unlink(missing_ok=True); ph.sh("systemctl", "daemon-reload")
        STATE.unlink(missing_ok=True); shutil.rmtree(PROGRAM, ignore_errors=True)
        if restarting:
            NOLOGIN.write_text(LEAVING); NOLOGIN.chmod(0o644)
        else:
            free_login()


def free_login() -> None:
    NOLOGIN.unlink(missing_ok=True)
    if not ph.sh("systemctl", "is-enabled", "uupd.timer").returncode:
        ph.sh("systemctl", "start", "--no-block", "uupd.timer")


def finish(st: dict, why: str = "") -> None:
    """Write the result and remove everything else; after an early end in a changed start, restart once more. Nothing may come before the try: as long as the service is there,
    it takes the login away at every start."""
    restarting = changed_start()
    try:
        ph.RESULTS[:] = st["results"]
        missing = len(PLAN) - st["next"]
        if missing or why:
            again = "; this start was a changed one, so the PC restarts once more, into its ordinary start" if restarting else ""
            ph.add("END", "The series", f"all {len(PLAN)} starts are examined", [f"it ended {missing} starts early: {why or 'stopped'}{again}"], [])
        virtual = bool(st["lab_ca"])
        ph.write_summary(HOME, f"Attacks of the TGOS security suite that need a restart, on the PC itself ({'VIRTUAL: a rehearsal in a lab VM' if virtual else 'PHYSICAL'}) with lab/suite/physical_restarts.py",
                         "Each start with other kernel parameters was a copy of the boot entry that the boot menu took once; General mode was TGOS's own menu entry, taken once too. "
                         f"The verifier ran on this PC too{'' if virtual else ' and accepts physical TPMs only'}. Not done: changes in the firmware, a foreign key (N-07), kexec out of General mode (N-06).",
                         st["tgos"], st["started"], ph.RESULTS)
        for f in ("summary.json", "summary.txt"):
            (HOME / f).chmod(0o644)
    finally:
        try:
            remove(restarting)
        finally:
            if restarting:
                leave()


def start(a) -> int:
    virtual = ph.sh("systemd-detect-virt", "--vm").stdout.strip() != "none"   # --vm: a container on a real PC (toolbox) is no VM
    if virtual != bool(a.rehearsal):
        sys.exit("this is a virtual machine: use lab/suite/run-suite.sh" if virtual else "--rehearsal is for a virtual machine")
    if not virtual and not REHEARSED:
        sys.exit("this version has not been rehearsed in a lab VM yet (HANDOFF-restart-tests.md, steps 3 and 4): it does not run on a real PC")
    if UNIT.exists():
        sys.exit("a series is running already")
    if games := ph.running(r"wineserver|gamescope|BEService|EasyAntiCheat|start_protected|EpicGames|steam"):
        sys.exit(f"close every game and Steam first (running: {', '.join(games)})")
    if "activating" in ph.sh("systemctl", "is-active", "uupd.service", "uupd-manual.service", "rpm-ostreed-automatic.service").stdout.split():
        sys.exit("an update is being loaded: try again in a few minutes")
    ostree = json.loads(ph.sh("rpm-ostree", "status", "--json", check=True).stdout)
    status = ostree["deployments"]
    if ostree.get("transaction"):                                  # Bazzite's updater app, or rpm-ostree by hand (review of S3, M3)
        sys.exit("rpm-ostree is changing the system right now: try again when it is done")
    if status[0].get("staged") or not status[0].get("booted"):
        sys.exit("a change of the system waits for the next restart (rpm-ostree status): restart once, then start this again")
    if shutil.disk_usage("/var").free < FREE:
        sys.exit(f"less than {FREE >> 30} GB is free in /var: a full disk would end the series in the middle")
    before = ph.view(json.loads(ph.sh("tgos", "status", "--json").stdout))
    if before["verdict"] not in ("met", "met_on_virtual_tpm"):
        sys.exit(f"this PC is {before['verdict']} (failing: {before.get('failing_all')}); the tests need one that is met")
    if not a.yes:
        input(f"The PC restarts {len(PLAN)} times by itself, in about 15 minutes. After each start the login screen appears. Until the tests are done it answers even the right password with\n"
              "\"Login Failed\": that is normal. When you can log in again, they are done. Save your work and close your programs now. Enter starts it, Ctrl+C does not: ")
    # A closed terminal or a kill: run the except branch below all the same (safety review S1). Back to the default once the restart is queued (restart()).
    for s in ph.STOP_SIGNALS[1:]:
        signal.signal(s, stopped)
    os.umask(0o077)
    if HOME.exists():                                              # the result of an earlier series
        HOME.rename(f"{HOME}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(HOME.stat().st_mtime))}")
    traces, st = False, None
    try:                                                           # from here on, everything this run made goes again if it stops (L1)
        st = start_files(a)
        save(st)
        traces = True
        ph.n08a(machine(st, "before"))
        st["results"] = ph.RESULTS; save(st)
        UNIT.write_text(SERVICE)
        UNIT.chmod(0o644); ph.sh("systemctl", "daemon-reload", check=True); ph.sh("systemctl", "enable", UNIT.name, check=True)
        select(PLAN[0])
        restart("The PC restarts now.")
    except BaseException:                                          # nothing has been restarted yet
        for s in ph.STOP_SIGNALS:                                  # nothing may interrupt the cleanup
            signal.signal(s, signal.SIG_IGN)
        try:
            remove()
        finally:
            shutil.rmtree(HOME, ignore_errors=True)
            if traces:                                             # last: printing to a closed terminal fails (safety review S1)
                warn(TRACES)
        raise
    return 0


def stopped(n, _f):
    """A stop signal during start(): the first one ends it through its except branch; any further one is ignored, so that it cannot cut the cleanup short (L3)."""
    for s in ph.STOP_SIGNALS:
        signal.signal(s, signal.SIG_IGN)
    sys.exit(f"stopped by signal {n}")


def start_files(a) -> dict:
    """The result folder, the program's own copy and the state that start() begins with."""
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
    commit = booted_commit()
    return {"next": 0, "results": [], "boot": boot_id(), "user": os.environ["SUDO_USER"], "lab_ca": ca, "tgos": version, "commit": commit, "began": time.time(),
            "fixed_start_check": tuple(int(x) for x in re.findall(r"\d+", version)[:3]) >= (0, 1, 8), "started": ph.now()}


# Nobody may log in while the tests run, so the service comes before the login screen; systemd-user-sessions.service deletes /run/nologin, tgos-bootentries.service reads the boot entries.
# However the program ends, the login is free again afterwards. No update in the middle: the daily update's timer is stopped before it starts (safety review S3; an update that a
# person starts is still possible, and then the next start ends the series). Such an update leaves this unit enabled in the deployment before it, whose /etc is its own:
# the condition makes it do nothing there, because the program's copy in the shared /var is gone by then (second safety review, M3).
# After greenboot's check: since E-273 (D-135) every shutdown after a passing check starts greenboot's count of the next starts, and four
# starts in a row that restart before the check passes would make GRUB start the previous version in the middle of the series, which
# greenboot then makes the default (the release review's point 2). A failed check does not hold the program back (After=, not Requires=).
SERVICE = f"""[Unit]
Description=TGOS restart tests (lab/suite/physical_restarts.py)
After=systemd-user-sessions.service tgos-bootentries.service greenboot-healthcheck.service
Before=display-manager.service uupd.timer
ConditionPathExists={PROGRAM}/lab/suite/physical_restarts.py

[Service]
Type=exec
ExecStartPre=/usr/bin/touch {NOLOGIN}
ExecStartPre=-/usr/bin/systemctl stop uupd.timer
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
    os.umask(0o077); st = None; ending = False                   # ending: finish() runs already, and does not run twice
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
            ending = True; finish(st); return 0
        if not 0 <= time.time() - st["began"] < LIMIT:             # only now, because the network may have set the clock
            ending = True; finish(st, "it took too long"); return 1
        if why := changed_system(st):
            ending = True; finish(st, why); return 1
        pc = machine(st, PLAN[n][0])
        try:
            pc.start_verifier(); examine(pc, st, PLAN[n])
        except Exception as e:  # noqa: BLE001 - one broken test must not end the series, and it counts as a failure
            ph.add(PLAN[n][0], PLAN[n][1], "", [f"the test itself broke: {type(e).__name__}: {e}"], [])
            if PLAN[n][6] and not any(r["id"] == PLAN[n][6][0] for r in ph.RESULTS):   # its attack did not run: a failure too, not a gap
                ph.add(PLAN[n][6][0], PLAN[n][6][2], "", [f"not run: the test of {PLAN[n][0]} broke first"], [])
        finally:
            pc.stop_verifier()
        st["results"], st["next"] = ph.RESULTS, n + 1; save(st)
        if n + 1 == len(PLAN):
            ending = True; finish(st); return 0
        select(PLAN[n + 1]); restart(f"start {n + 1} of {len(PLAN)} is examined; the PC restarts", PAST_A_LOCK)
    except BaseException as e:
        if ending:
            raise
        if st:
            finish(st, f"{type(e).__name__}: {e}")
        else:                                                      # the state cannot be read: no summary, but not left in a changed start (S2)
            restarting = changed_start()
            try:
                remove(restarting)
            finally:
                if restarting:
                    leave()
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
