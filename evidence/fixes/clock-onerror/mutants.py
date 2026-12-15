#!/usr/bin/env python3
"""Planted faults in image/installer/clock.ks's %onerror section (KI-51, E-226): each one in a copy of the installer's fragments, lab/image-iso.sh
(which puts the kickstart together) and tests/test_installer.py, then the clock tests, which must fail. A copy without a fault runs first and must pass.
A fault whose text is not found exactly as often as named counts as not applied. Usage, from the repository's root:
python3 evidence/fixes/clock-onerror/mutants.py > evidence/fixes/clock-onerror/mutants.txt"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KS = "image/installer/clock.ks"
TEST = "tests/test_installer.py"
SELECT = "clock or chip or error or stopped or quitting or windows or utc or kernel_stays"
G1 = '[[ "$(sed -n 3p /mnt/sysroot/etc/adjtime 2>/dev/null)" == LOCAL ]] || { echo "TGOS: the new system does not take the clock chip for local time: the chip is left as it is"; exit 0; }\n'
G2 = '[[ ! -e /mnt/sysroot/root/tgos-ks-clock.log && ! -e /run/tgos-clock-onerror-ran ]] || { echo "TGOS: the clock section has run already: the chip is left as it is"; exit 0; }\n'
# (name, text, replacement, which occurrence: 0 = the only one, 2 = the second one, that is the %onerror copy of the %post's line)
MUTANTS = [
    ("no %onerror section (the code before the change)", "\n%onerror --log=/tmp/tgos-ks-clock-onerror.log\n", "\n%post --nochroot --log=/tmp/x.log\n", 0),
    ("it writes the chip without Anaconda's /etc/adjtime (an error before Anaconda's step, or Quit)", G1, "", 0),
    ("it takes a missing /etc/adjtime for LOCAL", '2>/dev/null)" == LOCAL ]] ||', '2>/dev/null)" != UTC ]] ||', 0),
    ("it reads the wrong line of /etc/adjtime", "$(sed -n 3p /mnt/sysroot/etc/adjtime 2>/dev/null)", "$(sed -n 2p /mnt/sysroot/etc/adjtime 2>/dev/null)", 0),
    ("it runs again after the clock section", G2, "", 0),
    ("it does not look for the clock section's log", "[[ ! -e /mnt/sysroot/root/tgos-ks-clock.log && ! -e /run", "[[ ! -e /run", 0),
    ("it does not look for its own earlier run", " && ! -e /run/tgos-clock-onerror-ran ]]", " ]]", 0),
    ("it does not note its own run", "echo >/run/tgos-clock-onerror-ran\n", ":\n", 0),
    ("it stops Anaconda's error handling when the chip cannot be set", "%onerror --log=", "%onerror --erroronfail --log=", 0),
    ("an option that %onerror does not have", "%onerror --log=", "%onerror --nochroot --log=", 0),
    ("its log goes into the new system", "%onerror --log=/tmp/tgos-ks-clock-onerror.log", "%onerror --log=/mnt/sysroot/root/tgos-ks-clock-onerror.log", 0),
    ("its copy writes the chip without the time zone (as Anaconda does)", "  TZ=$ZONE hwclock --noadjfile", "  hwclock --noadjfile", 2),
    ("its copy does not stop chronyd", "\nsystemctl stop chronyd\n", "\n:\n", 2),
    ("its copy ends with an error when the chip cannot be set",
     'echo "TGOS: WARNING: the clock chip could not be set. Windows or the first start of TGOS may show a wrong time"\nexit 0',
     'echo "TGOS: WARNING: the clock chip could not be set. Windows or the first start of TGOS may show a wrong time"\nexit 1', 2),
    ("its copy does not ask chronyd for the network time", '&& by="it comes from the network"', "", 2),
]


def copy(tmp: str) -> Path:
    w = Path(tmp) / "w"
    shutil.copytree(REPO / "image/installer", w / "image/installer", symlinks=True)
    shutil.copytree(REPO / "lab", w / "lab", symlinks=True)
    (w / "tests").mkdir()
    shutil.copy2(REPO / TEST, w / TEST)
    return w


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-k", SELECT, TEST], cwd=w, capture_output=True, text=True,
                          timeout=600)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        print(f"without a fault: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            print(r.stdout[-3000:])
            return 1
    caught = 0
    for name, a, b, nth in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / KS
            s = p.read_text()
            want = 1 if nth == 0 else nth
            if (s.count(a) != 1) if nth == 0 else (s.count(a) != nth):
                print(f"NOT APPLIED  {name} ({s.count(a)} matches, {want} wanted)")
                continue
            at = -1
            for _ in range(max(nth, 1)):
                at = s.index(a, at + 1)
            p.write_text(s[:at] + b + s[at + len(a):])
            r = run(w)
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
