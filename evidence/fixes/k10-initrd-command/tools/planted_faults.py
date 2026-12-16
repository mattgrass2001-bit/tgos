"""Planted faults for E-245 (KI-147): copy src/, tools/, tests/, data/ and image/ to a temp dir (evidence/ and lab/ linked),
apply one fault, run the tests of this change there. A fault is caught when the run fails (or hangs past the time limit).
Usage: python3 planted_faults.py REPO [FAULT-NAME-PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
MB = "src/tgos/policy/measured.py"
CK = "src/tgos/policy/checks.py"
TESTS = ["tests/test_k10_initrd_command.py", "tests/test_boot_files.py", "tests/test_bootpath_anchor.py"]
ONE = "    if len(after_kernel) != 1 or word not in GRUB_INITRD_WORDS:\n"
ODD = "    odd = next((a for a in args if not a.startswith(PLAIN_PATH_START)), None if args else \"\")\n"
CNT = "    if len(args) != files:\n"
FAULTS = [
    ("further commands allowed (only the first is read)", BF, ONE, "    if not after_kernel or word not in GRUB_INITRD_WORDS:\n"),
    ("any command word accepted", BF, ONE, "    if len(after_kernel) != 1:\n"),
    ("dash arguments dropped again", BF, "    args = rest.split(\" \") if rest else []\n",
     "    args = [a for a in rest.split(\" \") if not a.startswith(\"-\")] if rest else []\n"),
    ("empty arguments dropped", BF, "    args = rest.split(\" \") if rest else []\n",
     "    args = [a for a in rest.split(\" \") if a] if rest else []\n"),
    ("newc accepted as a plain path", BF, "PLAIN_PATH_START = (\"/\", \"(\")\n", "PLAIN_PATH_START = (\"/\", \"(\", \"newc:\")\n"),
    ("no plain-path rule", BF, ODD, "    odd = None\n"),
    ("an initrd command without arguments accepted", BF, ODD,
     "    odd = next((a for a in args if not a.startswith(PLAIN_PATH_START)), None)\n"),
    ("count rule off", BF, CNT, "    if False:\n"),
    ("count compared one way only", BF, CNT, "    if len(args) < files:\n"),
    ("K-10 is not given the commands", CK, "                           list(mb.after_kernel_commands) if on_path else None)",
     "                           None)"),
    ("commands after the kernel not recorded", MB, "                mb.after_kernel_commands = list(bodies[i + 2:])\n",
     "                mb.after_kernel_commands = [b for b in bodies[i + 2:] if (b or \"\").startswith(\"initrd\")][-1:]\n"),
    ("unknown measurements dropped", MB, "                mb.after_kernel_commands = list(bodies[i + 2:])\n",
     "                mb.after_kernel_commands = [b for b in bodies[i + 2:] if b is not None]\n"),
]
FAULTS.insert(0, ("control: no fault (must pass)", BF, ONE, ONE))
ONLY = sys.argv[2:]          # optional: names (or beginnings of names) of the faults to plant
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab", "release"):
            os.symlink(REPO / d, t / d)
        f = t / rel
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}: pattern found {text.count(old)} times", flush=True); continue
        f.write_text(text.replace(old, new))
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS],
                               cwd=t, env=env, capture_output=True, text=True, timeout=300)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 300 s)"
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        if name.startswith("control"):
            print(("CONTROL FAILED " if ok else "CONTROL PASSED ") + name + (f"  ({last[0][:110]})" if last else ""),
                  flush=True)
            continue
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""), flush=True)
print(f"{caught} of {len(FAULTS) - 1} caught")
