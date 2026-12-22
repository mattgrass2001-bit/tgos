"""Planted faults for E-250 and E-251 (the fourth audit's fixes and its review's): copy src/, tools/, tests/, data/ and image/ to a temp
dir (evidence/, lab/ and release/ linked), apply one fault (one or more edits), run the tests of this change there. A
fault is caught when the run fails (or hangs past the time limit). Usage: python3 planted_faults.py REPO [PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
MS = "src/tgos/policy/measured.py"
CK = "src/tgos/policy/checks.py"
EC = "src/tgos/tpm/ekcert.py"
SV = "src/tgos/verifier/service.py"
CLI = "src/tgos/cli.py"
TESTS = ["tests/test_audit4_tpm.py", "tests/test_audit4_boot.py", "tests/test_k10_initrd_command.py",
         "tests/test_boot_files.py", "tests/test_tpm_identity.py"]
MAKE = """        secret = secrets.token_bytes(32)
        try:
            id_obj, enc_secret = credential.make_credential(ek, secret, ak.name)
        except ValueError as exc:
            raise VerifierError("the endorsement key cannot take the credential (not a usable RSA public key)") from exc
"""
SID = "        sid = secrets.token_hex(16)\n"
FAULTS = [
    # B4-1 and RA4-1: the PCR 8 words of an unmeasured path
    ("unmeasured-path words never recorded", [(MS, "if body is not None and UNMEASURED_PATH_WORDS & set(body.split(\" \")):",
                                               "if False:")]),
    ("gfxterm not a word of an unmeasured path", [(MS, 'UNMEASURED_PATH_WORDS = frozenset({"gfxterm", "normal_exit"})',
                                                   'UNMEASURED_PATH_WORDS = frozenset({"normal_exit"})')]),
    ("normal_exit not a word of an unmeasured path", [(MS, 'UNMEASURED_PATH_WORDS = frozenset({"gfxterm", "normal_exit"})',
                                                       'UNMEASURED_PATH_WORDS = frozenset({"gfxterm"})')]),
    ("only the command's first word read", [(MS, "UNMEASURED_PATH_WORDS & set(body.split(\" \"))",
                                             "UNMEASURED_PATH_WORDS & set(body.split(\" \")[:1])")]),
    ("unmeasured paths not judged", [(BF, "problem = ((unmeasured_path_problem(unmeasured_paths or [])\n"
                                          "                or initrd_command_problem(",
                                      "problem = ((\"\"\n                or initrd_command_problem(")]),
    ("K-10 passes no unmeasured paths", [(CK, "list(mb.unmeasured_paths), mb.kernel_image if on_path else None)",
                                          "[], mb.kernel_image if on_path else None)")]),
    ("unmeasured_path_problem always empty", [(BF, "    if not unmeasured_paths:\n        return \"\"\n",
                                               "    return \"\"\n")]),
    # B4-2 and RA4-1: devices
    ("unmeasured devices allowed", [(BF, "    if unmeasured is not None:\n", "    if False:\n")]),
    ("network devices allowed", [(BF, "    if network is not None:\n", "    if False:\n")]),
    ("same-device rule off", [(BF, "        if other is not None:\n", "        if False:\n")]),
    ("K-10 passes no kernel image", [(CK, "list(mb.unmeasured_paths), mb.kernel_image if on_path else None)",
                                      "list(mb.unmeasured_paths), None)")]),
    ("device name read without the partition split", [(BF, '    name = inner.split(",", 1)[0]\n', "    name = inner\n")]),
    ("pxe: not read as pxe", [(BF, '    return "pxe" if name.startswith("pxe:") else name\n', "    return name\n")]),
    ("same-device rule compares only the disk name", [(BF, "other = next((a for a in args if grub_device(a) != device), None)",
                                                       "other = next((a for a in args if device_name(a) != device_name(kernel_image)), None)")]),
    # A4-1
    ("non-RSA keys allowed", [(EC, "    return f\"key is of the type {kind[:40]}, not RSA or EC on P-256, P-384 or P-521\"",
                               "    return \"\"")]),
    ("any EC curve allowed", [(EC, "        if pk.curve.name in CHAIN_KEY_CURVES:", "        if True:")]),
    # A4-2
    ("credential made after the chain walk again", [(SV, MAKE, ""), (SV, SID, MAKE + SID)]),
    # A4-3 and RA4-5
    ("pseudonym always marked bound", [(SV, '"ek_pseudonym_bound": qn_matches,', '"ek_pseudonym_bound": True,')]),
    ("verify-result does not name an unbound pseudonym", [(CLI, 'if subject.get("ek_pseudonym_bound") is False else ""',
                                                           'if False else ""')]),
]
FAULTS.insert(0, ("control: no fault (must pass)", [(SV, SID, SID)]))
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = planted = 0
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
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS,
                                "--deselect", "tests/test_boot_files.py::test_the_verifier_reads_its_own_list"],
                               cwd=t, env=env, capture_output=True, text=True, timeout=600)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 600 s)"
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        if name.startswith("control"):
            print(("CONTROL FAILED " if ok else "CONTROL PASSED ") + name + (f"  ({last[0][:110]})" if last else ""),
                  flush=True)
            continue
        planted += 1
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:130]})" if last else ""), flush=True)
print(f"{caught}/{planted} planted faults caught")
