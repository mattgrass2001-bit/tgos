#!/usr/bin/env python3
"""Planted faults in the --ek-template part of tools/first-start-report.py (E-228): each one in a copy of the tool, its tests and the
files the tests read, then the tests, which must fail. A copy without a fault runs first and must pass; a fault that does not
compile counts as void, not as caught. Usage, from the repository's root:
python3 evidence/fixes/first-start-ek-template/mutants.py > evidence/fixes/first-start-ek-template/mutants.txt (a few minutes)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
T = "tools/first-start-report.py"
TEST = "tests/test_first_start_report.py"
FILES = (T, TEST, "src/tgos/tpm/structures.py", "src/tgos/agent/agent.py", "tests/vectors/fc45-generic/ek.pub")
MUTANTS = [
    # no key without the flag, and none when the TPM's answer is not clear
    ("the key is made without the flag", "    if ek is not None and not ek(label):", "    if True:"),
    ("the key is made when the folder cannot be written (review F3)", "    if ek is not None and not ek(label):", "    if ek is not None:"),
    ("the flag counts only before the folder", '    ek = "--ek-template" in argv', '    ek = argv[:1] == ["--ek-template"]'),
    ("a password on the endorsement hierarchy is ignored", '    if flags["endorsementAuthSet"] != ["0"] or ', "    if "),
    ("a switched-off endorsement hierarchy is ignored", ' or flags["ehEnable"] != ["1"]', ""),
    ("a lockout is ignored", ' or flags["inLockout"] != ["0"]', ""),
    ("tpm2_getcap's exit code is ignored", '    if rc != 0 or any(len(v) != 1 for v in flags.values()):',
     '    if any(len(v) != 1 for v in flags.values()):'),
    ("a field shown twice is taken", "any(len(v) != 1 for v in flags.values())", "any(len(v) == 0 for v in flags.values())"),
    ("any value of a field is read", r'([01])\s*$", out, re.M)', r'(\S+)\s*$", out, re.M)'),
    ("the key is made before the check is found", "    where, s = pc.checker()\n", "    where, s = pc.checker()\n    pc.ek_area()\n"),
    # the call
    ("tpm2_createek without the resource manager", '("tpm2_createek", "-T", "device:/dev/tpmrm0", "-c"', '("tpm2_createek", "-c"'),
    ("tpm2_createek without its own flush", '"-u", "ek.pub", "-R")', '"-u", "ek.pub")'),
    ("the key is made persistent", '"-c", "ek.ctx", "-G", "rsa"', '"-c", "0x81010001", "-G", "rsa"'),
    ("tpm2_createek's output is kept instead of its errors", "        rc, _, err = run_command(EK_CREATE, cwd=d)",
     "        rc, err, _ = run_command(EK_CREATE, cwd=d)"),
    ("the key is made in the current folder", "run_command(EK_CREATE, cwd=d)", "run_command(EK_CREATE)"),
    ("the temporary folder is left", '    with tempfile.TemporaryDirectory(prefix="tgos-ek-template-") as d:',
     '    if d := tempfile.mkdtemp(prefix="tgos-ek-template-"):'),
    ("a failed call's ek.pub is read", 'area = (Path(d) / "ek.pub").read_bytes() if rc == 0 else None', 'area = (Path(d) / "ek.pub").read_bytes()'),
    ("the check is loaded as the tgos package's own module", 'f"tgos_ek_structures_{i}"', '"tgos.tpm.structures"'),
    # what is reported
    ("the modulus is written", "        fields = ek_template(s, pub)\n", "        fields = ek_template(s, pub) + [pub.rsa_modulus.hex()]\n"),
    ("the key's Name is written", "        fields = ek_template(s, pub)\n", "        fields = ek_template(s, pub) + [pub.name.hex()]\n"),
    ("the area is written", "        fields = ek_template(s, pub)\n", "        fields = ek_template(s, pub) + [area.hex()]\n"),
    ("an ECC key's point is written", '        return lines + [f"area: {len(pub.raw)} bytes; not an RSA key',
     '        return lines + [pub.ecc_x.hex(), f"area: {len(pub.raw)} bytes; not an RSA key'),
    ("the exponent is the parsed one (0 read as 65537)", '    exponent = int.from_bytes(pub.raw[at:at + 4], "big")',
     "    exponent = pub.rsa_exponent"),
    ("the exponent's place ignores the length of authPolicy", "    at = 10 + len(pub.auth_policy) +", "    at = 10 + 32 +"),
    ("the exponent's place ignores a null symmetric", "(2 if pub.sym_alg == s.ALG_NULL else 6)", "6"),
    ("the exponent's place ignores the scheme's hash", "(4 if pub.scheme in (s.ALG_RSASSA, s.ALG_RSAPSS, s.ALG_OAEP)\n", "(2 if False\n"),
    ("another template passes", "    return Check(name, PASS if not problems else FAIL,", "    return Check(name, PASS,"),
    ("the report always says that the template was not read", "    if ek is None:\n        lines[-1:]", "    if True:\n        lines[-1:]"),
    # review F2: any function of the key
    ("a digest of the modulus in the row (review F2)", "f\"check_endorsement_key {answer} ({where}); {short_fields}; ",
     "f\"check_endorsement_key {answer} ({where}); {short_fields}; {__import__(\"hashlib\").sha256(pub.rsa_modulus).hexdigest()[:16]}; "),
    ("a digest of the modulus in raw/ when refused (review F2)", '    answer = "accepted: template L-1" if not problems else "refused: " + "; ".join(problems)',
     '    answer = "accepted: template L-1" if not problems else "refused: " + "; ".join(problems) + __import__("hashlib").sha1(area).hexdigest()'),
    ("the modulus on stderr (review F2)", "        problems = s.check_endorsement_key(pub)\n",
     "        problems = s.check_endorsement_key(pub)\n        print(pub.raw[-20:].hex(), file=sys.stderr)\n"),
    # review F4: where the check comes from
    ("0.1.8's structures.py is taken (review F4)", '        if hasattr(mod, "check_endorsement_key") and hasattr(mod, "parse_public"):', "        if True:"),
    ("no fallback to the installed version (review F4)", '("the installed", INSTALLED))', '("the installed", Path("/nonexistent")))'),
    ("the installed version comes first (review F4)", "    for i, (where, base) in enumerate(places):", "    for i, (where, base) in enumerate(reversed(places)):"),
    # review F5: a stopped report
    ("SIGTERM and SIGHUP skip the cleanup (review F5)", "    old = {sig: signal.signal(sig, _stop) for sig in (signal.SIGTERM, signal.SIGHUP)}",
     "    old = {}"),
    ("the old signal handlers are not put back", "            signal.signal(sig, handler)", "            pass"),
]


def copy(tmp: str) -> Path:
    w = Path(tmp) / "w"
    for f in FILES:
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / f, w / f)
    return w


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", TEST], cwd=w, capture_output=True,
                          text=True, timeout=600)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        print(f"without a fault: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            return 1
    caught = void = 0
    for name, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / T
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            ok = subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode == 0
            if not ok:
                void += 1
                print(f"VOID         {name} (does not compile)")
                continue
            r = run(w)
            if r.returncode:
                caught += 1
                failed = next((ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))), "?")
                print(f"caught       {name}: {failed.split(' - ')[0]}")
            else:
                print(f"NOT CAUGHT   {name}")
    print(f"{caught} of {len(MUTANTS)} planted faults caught, {void} void")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
