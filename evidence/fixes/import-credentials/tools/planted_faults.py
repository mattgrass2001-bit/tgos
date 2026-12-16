"""Planted faults for E-241 (KI-146, D-122): copy src/, tools/, tests/, data/ and image/ to a temp dir (evidence/ and lab/ linked),
apply one fault, run the tests of this change there. A fault is caught when the run fails (or hangs past the time limit).
Usage: python3 planted_faults.py REPO [FAULT-NAME-PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
CM = "src/tgos/policy/cmdline.py"
CONF = "data/protected-kargs.conf"
FIX = "tests/fixtures/kernel/userspace-keys-tgos-0.1.8.tsv"
TESTS = ["tests/test_import_credentials.py", "tests/test_update_kargs.py", "tests/test_honest_machines.py",
         "tests/test_round4c.py", "tests/test_cmdline_semantics.py"]
RULE = "        elif base == CREDENTIAL_IMPORT and (v is None or v.lower() not in SYSTEMD_FALSE):\n"
FAULTS = [
    ("K-6 rule missing", CM, RULE + "            why = CREDENTIAL_IMPORT_WHY + (\" (initrd form)\" if k != base else \"\")\n", ""),
    ("rd. form not counted", CM, RULE,
     "        elif k == CREDENTIAL_IMPORT and (v is None or v.lower() not in SYSTEMD_FALSE):\n"),
    ("bare word not counted", CM, RULE,
     "        elif base == CREDENTIAL_IMPORT and (v is not None and v.lower() not in SYSTEMD_FALSE):\n"),
    ("value compared with case", CM, RULE,
     "        elif base == CREDENTIAL_IMPORT and (v is None or v not in SYSTEMD_FALSE):\n"),
    ("only parse_boolean's true values count", CM, RULE,
     "        elif base == CREDENTIAL_IMPORT and (v is None or v.lower() in (\"1\", \"yes\", \"y\", \"true\", \"t\", \"on\")):\n"),
    ("=no counted too (every protected PC fails)", CM, RULE, "        elif base == CREDENTIAL_IMPORT:\n"),
    ("initrd form not named", CM, "            why = CREDENTIAL_IMPORT_WHY + (\" (initrd form)\" if k != base else \"\")\n",
     "            why = CREDENTIAL_IMPORT_WHY\n"),
    ("finding does not name KI-146", CM, "systemd.unit-dropin.* credentials define units and drop-ins (KI-146)\")",
     "systemd.unit-dropin.* credentials define units and drop-ins\")"),
    ("protected list without the word", CONF, "systemd.import_credentials=no\n", ""),
    ("protected list misspells the word", CONF, "systemd.import_credentials=no\n", "systemd.import_credential=no\n"),
    ("protected list names the word twice", CONF, "systemd.import_credentials=no\n",
     "systemd.import_credentials=no\nsystemd.import_credentials=no\n"),
    ("reviewed key not counted", FIX, "systemd.import_credentials\tcounted\tsystemd",
     "systemd.import_credentials\twhether and when system credentials are accepted; the words that inject one count\tsystemd"),
]
ONLY = sys.argv[2:]          # optional: names (or beginnings of names) of the faults to plant
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab"):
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
        caught += ok
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:110]})" if last else ""), flush=True)
print(f"{caught} of {len(FAULTS)} caught")
