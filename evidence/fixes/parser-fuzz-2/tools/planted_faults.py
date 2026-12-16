"""Planted faults for E-247 (the fuzz targets added for code written after E-218): copy src/, tools/, tests/, data/ and
image/ to a temp dir (evidence/, lab/ and release/ linked), apply one fault, run only the new fuzz tests there. A fault is
caught when that run fails (or hangs past the time limit). Usage: python3 planted_faults.py REPO [FAULT-NAME-PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
ST = "src/tgos/tpm/structures.py"
DP = "src/tgos/policy/deployment.py"
SL = "src/tgos/eventlog/systemd_log.py"
TESTS = ["tests/test_fuzz_regression.py", "-k", "pcr11 or tpm_public or template_l1 or k11"]
FAULTS = [
    ("control: no fault (must pass)", [(DP, "def judge(", "def judge(")]),
    ("EK rule ignores the policy", [(ST, "fields = (pub.type, pub.name_alg, pub.attributes, pub.auth_policy,",
                                     "fields = (pub.type, pub.name_alg, pub.attributes, EK_L1_POLICY,")]),
    ("EK rule ignores the written exponent", [(ST, "or len(pub.raw) != 314 or pub.raw[52:56] != bytes(4)):",
                                               "or len(pub.raw) != 314):")]),
    ("EK rule takes a short modulus", [(ST, "    if int.from_bytes(pub.rsa_modulus, \"big\").bit_length() != 2048:\n",
                                        "    if False:\n")]),
    ("K-11 takes a record that is not a plain word", [(DP, "        if not plain:\n", "        if False:\n")]),
    ("K-11 takes composefs without fs-verity", [(DP, "    if f.mode != \"composefs-verity\":\n", "    if False:\n")]),
    ("K-11 takes an unlisted deployment", [(DP, "    named = [e for e in reference.entries if e.cfs_sha256 == f.cfs_sha256]\n",
                                            "    named = list(reference.entries)[:1]\n")]),
    ("K-11 takes a withdrawn deployment", [(DP, "    if withdrawn:\n", "    if False:\n")]),
    ("K-11 takes anything after leave-initrd", [(DP, "    if tuple(rest) != AFTER[:len(rest)]:\n", "    if False:\n")]),
    ("K-11 does not need enter-initrd first", [(DP, "    if words[0] != ENTER:\n", "    if False:\n")]),
    ("log reader keeps a digest that is not hex", [(SL, "digest = value if _HEX64.fullmatch(value) else None",
                                                    "digest = value")]),
    ("log reader keeps an empty word", [(SL, "word = word if isinstance(word, str) and 0 < len(word) <= MAX_WORD else None",
                                         "word = word if isinstance(word, str) else None")]),
    ("log reader keeps one record past the limit", [(SL, "        if len(out) == MAX_RECORDS:\n",
                                                     "        if len(out) == MAX_RECORDS + 1:\n")]),
]
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = 0
for name, edits in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab", "release"):
            os.symlink(REPO / d, t / d)
        stale = False
        for rel, old, new in edits:
            f = t / rel
            text = f.read_text()
            if text.count(old) != 1:
                print(f"STALE  {name}: pattern found {text.count(old)} times in {rel}", flush=True); stale = True; break
            f.write_text(text.replace(old, new))
        if stale:
            continue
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
