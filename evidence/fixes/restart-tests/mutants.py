#!/usr/bin/env python3
"""Planted faults in the safety review's changes to lab/suite/physical_restarts.py and lab/suite/physical.py: each one in a copy of the repository, then
tests/test_physical_restarts.py, which must fail. Usage, from the repository's root: python3 evidence/fixes/restart-tests/mutants.py > evidence/fixes/restart-tests/mutants.txt (about one minute)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
R, P = "lab/suite/physical_restarts.py", "lab/suite/physical.py"
MUTANTS = [
    # S1: a closed terminal or a kill before the first restart
    ("S1: no handler for a closed terminal", R, "        signal.signal(s, stopped)\n", "        pass\n"),
    ("S1: the warning only printed", R, "    ph.sh(\"logger\", \"-t\", \"tgos-restart-tests\", \"-p\", \"user.warning\", text)\n", ""),
    ("S1: the warning first, before the cleanup", R, "        try:\n            remove()\n        finally:\n            shutil.rmtree(HOME, ignore_errors=True)\n            if traces:",
     "        print(TRACES, flush=True)\n        try:\n            remove()\n        finally:\n            shutil.rmtree(HOME, ignore_errors=True)\n            if traces:"),
    ("L1: the files made before the try", R, "    try:                                                           # from here on, everything this run made goes again if it stops (L1)\n        st = start_files(a)\n",
     "    st = start_files(a)\n    try:\n"),
    ("L1: traces said before N-08a ran", R, "    traces, st = False, None\n", "    traces, st = True, None\n"),
    # L2, changed by E-179: a stop signal while `systemctl reboot` runs is held until it is clear whether the restart is queued
    ("L2: the handlers kept while the restart waits", R, "            for s in ph.STOP_SIGNALS[1:]:\n                signal.signal(s, signal.SIG_DFL)\n            for n in HELD:",
     "            for n in HELD:"),
    ("E-179: no signal held while the restart is queued", R, "    before = {s: signal.signal(s, hold) for s in ph.STOP_SIGNALS}\n", "    before = {s: signal.getsignal(s) for s in ph.STOP_SIGNALS}\n"),
    ("E-179: the handlers gone before the restart is queued", R, "    before = {s: signal.signal(s, hold) for s in ph.STOP_SIGNALS}\n",
     "    before = {s: signal.signal(s, signal.SIG_DFL) for s in ph.STOP_SIGNALS}\n"),
    ("E-179: a stopping system not counted as a queued restart", R, "        queued = not p.returncode or stopping()\n", "        queued = not p.returncode\n"),
    ("E-179: a held signal forgotten once the restart is queued", R, "            for n in HELD:\n                if n != signal.SIGINT:\n                    end_quietly(n)\n", ""),
    ("E-179: a held Ctrl+C ends the program once the restart is queued", R, "                if n != signal.SIGINT:\n", "                if True:\n"),
    ("E-179: Ctrl+C not ignored while the restart is under way", R, "            signal.signal(signal.SIGINT, signal.SIG_IGN)\n", ""),
    ("E-179: the handlers not put back when no restart is queued", R, "            for s, h in before.items():\n                signal.signal(s, signal.SIG_DFL if h is None else h)\n", ""),
    ("E-179: a held signal forgotten when no restart is queued", R, "            if HELD:\n                signal.raise_signal(HELD[0])", "            if False:\n                signal.raise_signal(HELD[0])"),
    ("E-179: signals from an earlier restart() still held", R, "    HELD.clear()\n", ""),
    ("E-179: any state but running counts as stopping", R, ".stdout.strip() == \"stopping\"", ".stdout.strip() != \"running\""),
    ("E-179: no time limit when systemd is asked", R, "\"is-system-running\", timeout=30, group=True)", "\"is-system-running\", group=True)"),
    ("E-179: ending quietly runs the handler", R, "    signal.signal(n, signal.SIG_DFL)\n    signal.raise_signal(n)", "    signal.raise_signal(n)"),
    ("E-179: a held Ctrl+C with a stopping system counts as no restart (review 1)", R, "        queued = not p.returncode or stopping()\n",
     "        queued = not p.returncode or (stopping() and signal.SIGINT not in HELD)\n"),
    ("E-179: only the first held signal looked at (review 1)", R, "            for n in HELD:\n                if n != signal.SIGINT:\n", "            for n in HELD[:1]:\n                if n != signal.SIGINT:\n"),
    ("E-179: `systemctl reboot` in the terminal's process group", R, "ph.sh(\"systemctl\", \"reboot\", *options, group=True, env=FULL_RESTART)", "ph.sh(\"systemctl\", \"reboot\", *options, env=FULL_RESTART)"),
    ("E-179: `systemctl is-system-running` in the terminal's process group", R, "timeout=30, group=True)", "timeout=30)"),
    ("E-179: sh() ignores group", P, "**({\"process_group\": 0} if group else {}))", "**({}))"),
    ("E-179: no word that Ctrl+C stops nothing any more", R, "                print(\"The restart is under way: Ctrl+C no longer stops the tests.\", flush=True)\n", "                pass\n"),
    # E-220: a full restart, never a soft reboot or a kexec
    ("E-220: a soft reboot allowed", R, "{\"SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT\": \"1\", ", "{"),
    ("E-220: a kexec allowed", R, ", \"SYSTEMCTL_SKIP_AUTO_KEXEC\": \"1\"}", "}"),
    ("E-220: the switch for the soft reboot off", R, "\"SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT\": \"1\"", "\"SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT\": \"0\""),
    ("E-220: the variables not given to `systemctl reboot`", R, "*options, group=True, env=FULL_RESTART)", "*options, group=True)"),
    ("E-220: sh() drops the variables", P, "env=dict(os.environ, **(env or {}))", "env=dict(os.environ)"),
    ("E-179: ending quietly through the except branch", R, "    signal.signal(n, signal.SIG_DFL)\n    signal.raise_signal(n)", "    sys.exit(128 + n)"),
    ("L3: a second signal stops the handler's exit", R, "    for s in ph.STOP_SIGNALS:\n        signal.signal(s, signal.SIG_IGN)\n    sys.exit(f\"stopped by signal {n}\")", "    sys.exit(f\"stopped by signal {n}\")"),
    ("L3: signals not ignored in the cleanup", R, "        for s in ph.STOP_SIGNALS:                                  # nothing may interrupt the cleanup\n            signal.signal(s, signal.SIG_IGN)\n", ""),
    # S2: an early end in a changed start
    ("S2: never another restart", R, "        finally:\n            if restarting:\n                leave()\n\n\ndef start", "        finally:\n            pass\n\n\ndef start"),
    ("S2: General mode not seen", R, "    return \"tgos.mode=general\" in words or any(", "    return any("),
    ("S2: a word taken out not seen", R, " or any(w not in words for p in PLAN for w in p[4])", ""),
    ("S2: an unreadable command line counts as ordinary", R, "        return True                                                # unknown counts as changed", "        return False                                               # unknown counts as changed"),
    ("S2: no restart when the summary cannot be written", R, "    finally:\n        try:\n            remove(restarting)\n        finally:\n            if restarting:\n                leave()\n\n\ndef start",
     "    finally:\n        remove(restarting)\n    if restarting:\n        leave()\n\n\ndef start"),
    ("S2: the restart before the cleanup", R, "        try:\n            remove(restarting)\n        finally:\n            if restarting:\n                leave()\n\n\ndef start",
     "        if restarting:\n            leave()\n        remove(restarting)\n\n\ndef start"),
    ("S2: no restart after a broken state", R, "            try:\n                remove(restarting)\n            finally:\n                if restarting:\n                    leave()\n        raise", "            remove(restarting)\n        raise"),
    ("S2: a failed restart raised", R, "    except (OSError, RuntimeError) as e:\n        text =", "    except OSError as e:\n        text ="),
    ("S2: a failed restart leaves the login locked", R, "        free_login()\n        warn(text)", "        warn(text)"),
    ("L5: a failed restart not in summary.txt", R, "            with open(HOME / \"summary.txt\", \"a\") as f:\n                f.write(f\"\\n{text}\\n\")\n", "            pass\n"),
    ("S2: restart() returns when it fails", R, "    raise RuntimeError(f\"the PC did not restart; perhaps", "    return\n    raise RuntimeError(f\"the PC did not restart; perhaps"),
    ("L4: the login freed before the last restart", R, "        if restarting:\n            NOLOGIN.write_text(LEAVING); NOLOGIN.chmod(0o644)\n        else:\n            free_login()\n", "        free_login()\n"),
    ("L4: the update timer started before the last restart", R, "            NOLOGIN.write_text(LEAVING); NOLOGIN.chmod(0o644)\n",
     "            NOLOGIN.write_text(LEAVING); NOLOGIN.chmod(0o644); ph.sh(\"systemctl\", \"start\", \"--no-block\", \"uupd.timer\")\n"),
    ("L4: the login lock stays at the end", R, "    NOLOGIN.unlink(missing_ok=True)\n    if not ph.sh", "    if not ph.sh"),
    ("L4: the update timer not started again at the end", R, "        ph.sh(\"systemctl\", \"start\", \"--no-block\", \"uupd.timer\")\n", "        pass\n"),
    ("S2: finish() twice", R, "        if ending:\n            raise\n", ""),
    ("S2: `ending` not set after a power cut", R, "            ending = True; finish(st); return 0\n        if not 0", "            finish(st); return 0\n        if not 0"),
    ("S2: `ending` not set at the time limit", R, "            ending = True; finish(st, \"it took too long\"); return 1", "            finish(st, \"it took too long\"); return 1"),
    ("S2: `ending` not set for another system", R, "            ending = True; finish(st, why); return 1", "            finish(st, why); return 1"),
    ("S2: `ending` not set after the last start", R, "            ending = True; finish(st); return 0\n        select(", "            finish(st); return 0\n        select("),
    # S3 and M3: an update in the middle
    ("S3: the timer not stopped", R, "ExecStartPre=-/usr/bin/systemctl stop uupd.timer\n", ""),
    ("S3: not ordered before the timer", R, "Before=display-manager.service uupd.timer", "Before=display-manager.service"),
    ("unit: the two ExecStartPre lines swapped", R, "ExecStartPre=/usr/bin/touch {NOLOGIN}\nExecStartPre=-/usr/bin/systemctl stop uupd.timer\n",
     "ExecStartPre=-/usr/bin/systemctl stop uupd.timer\nExecStartPre=/usr/bin/touch {NOLOGIN}\n"),
    ("unit: no time limit", R, "RuntimeMaxSec=1200\n", ""),
    ("unit: the login not freed when the service ends", R, "ExecStopPost=/usr/bin/rm -f {NOLOGIN}\n", ""),
    ("unit: Type=oneshot", R, "Type=exec\n", "Type=oneshot\n"),
    ("M3: no condition on the program's copy", R, "ConditionPathExists={PROGRAM}/lab/suite/physical_restarts.py\n", ""),
    ("S3: the version not compared", R, "    if version and version != st[\"tgos\"]:", "    if False:"),
    ("S3: an unreadable version ends the series", R, "    if version and version != st[\"tgos\"]:", "    if version != st[\"tgos\"]:"),
    ("L7: no time limit on tgos --version", R, "ph.sh(\"tgos\", \"--version\", timeout=60)", "ph.sh(\"tgos\", \"--version\")"),
    ("S3: the deployment not compared", R, "    if commit and st.get(\"commit\") and commit != st[\"commit\"]:", "    if False:"),
    ("S3: an unreadable deployment ends the series", R, "    if commit and st.get(\"commit\") and commit != st[\"commit\"]:", "    if st.get(\"commit\") and commit != st[\"commit\"]:"),
    ("M3: the first deployment, not the running one", R, "        return str(next(d for d in deps if d.get(\"booted\"))[\"checksum\"])", "        return str(deps[0][\"checksum\"])"),
    ("S3: no comparison at a start", R, "        if why := changed_system(st):\n            ending = True; finish(st, why); return 1\n", ""),
    ("M3: an rpm-ostree transaction not refused", R, "    if ostree.get(\"transaction\"):", "    if False:"),
    ("M3: an update started by hand not seen", R, "\"uupd.service\", \"uupd-manual.service\", ", "\"uupd.service\", "),
    # S4 and L6: an attestation without a result
    ("S4: no second try", P, "        for attempt in (1, 2):", "        for attempt in (1,):"),
    ("S4: a result asked for again", P, "            try:\n                return json.loads(p.stdout)", "            try:\n                json.loads(p.stdout)\n                if attempt == 2: return json.loads(p.stdout)"),
    ("S4: the reason lost", P, "                why = f\"tgos attest gave no result (exit {p.returncode}): {p.stderr.strip()[-300:] or 'nothing on stderr'}\"", "                why = \"tgos attest gave no result\""),
    ("S4: no wait before the second try", P, "                time.sleep(RETRY_WAIT)", "                pass"),
    ("L6: the second try not noted", P, "                self.retried = why\n", ""),
    ("L6: the note not in the summary", R, "    if getattr(pc, \"retried\", None):", "    if False:"),
    # S6, M1, the gate and a broken start
    ("S6: no free space check", R, "    if shutil.disk_usage(\"/var\").free < FREE:", "    if False:"),
    ("S6: the free space of / instead of /var", R, "shutil.disk_usage(\"/var\")", "shutil.disk_usage(\"/\")"),
    ("S6: 1 MB instead of 1 GB", R, "FREE = 1 << 30 ", "FREE = 1 << 20 "),
    ("M1: the Intel-only start on every processor", R, "    return ALL_PLAN if \"GenuineIntel\" in cpuinfo else", "    return ALL_PLAN if True else"),
    ("gate: rehearsed already", R, "REHEARSED = False\n", "REHEARSED = True\n"),
    ("gate: a container counts as a VM", R, "ph.sh(\"systemd-detect-virt\", \"--vm\")", "ph.sh(\"systemd-detect-virt\")"),
    ("a broken start's attack not counted", R, "                ph.add(PLAN[n][6][0], PLAN[n][6][2], \"\", [f\"not run: the test of {PLAN[n][0]} broke first\"], [])\n", "                pass\n"),
]


def main() -> int:
    caught = 0
    for name, f, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = Path(tmp) / "w"
            shutil.copytree(REPO, w, ignore=shutil.ignore_patterns(".git", "__pycache__", "evidence", "image", "docs"))
            p = w / f
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            if subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode:
                print(f"VOID         {name}: the planted fault does not compile, so it proves nothing")
                continue
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_physical_restarts.py"], cwd=w,
                               capture_output=True, text=True, timeout=600, env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"})
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
