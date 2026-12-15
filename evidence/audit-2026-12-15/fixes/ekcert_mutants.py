"""Planted faults in a scratch copy of src/tgos/tpm/ekcert.py; each one is run against tests/test_audit_ekcert.py and,
separately, the other tests that cover ekcert. A fault is killed when a test fails.

M1 to M20 are the reviewer's faults (evidence/audit-2026-12-15/review/ekcert/mutants.py), with the patterns of M3, M4, M6
and M20 rewritten for the code they changed in the second round. N1 to N10 are faults in the second round's own code
(EKU chaining, the TPM maker of the no-EKU rule, D-043, the OBJECT IDENTIFIER bounds).

Usage, from the repository's root (all mutants, or the named ones):
    python3 evidence/audit-2026-12-15/fixes/ekcert_mutants.py [M1 N3 ...]
The scratch copies go to a temporary directory that is removed at the end.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
MUTANTS = {
    "M1 pathLen count skips the first CA below": ("below = sum(1 for c in chain[1:] if c.subject != c.issuer)",
                                               "below = sum(1 for c in chain[2:] if c.subject != c.issuer)"),
    "M2 self-issued CAs counted": ("below = sum(1 for c in chain[1:] if c.subject != c.issuer)",
                                   "below = sum(1 for c in chain[1:])"),
    "M3 intermediate notBefore ignored": ("    if now < not_before:\n", "    if False:\n"),
    "M4 first candidate, not first problem-free": (
        "parent, problems, cautions = next((o for o in options if not o[1]), options[0])",
        "parent, problems, cautions = options[0]"),
    "M5 anyExtendedKeyUsage accepted as EK purpose": (
        "if OID_TCG_KP_EK_CERTIFICATE.dotted_string not in _eku(exts[OID_EXTENDED_KEY_USAGE][1]):",
        "if not {OID_TCG_KP_EK_CERTIFICATE.dotted_string, '2.5.29.37.0'} & set(_eku(exts[OID_EXTENDED_KEY_USAGE][1])):"),
    "M6 any TCG SAN attribute replaces the EKU": ("elif _names_a_tpm_maker(attrs):", "elif attrs:"),
    "M7 pinned non-strict pathLen ignored": ("li.not_before, li.not_after, li.is_ca, li.path_length,",
                                            "li.not_before, li.not_after, li.is_ca, None,"),
    "M8 strict intermediate unknown critical ignored": ("cert.not_valid_after_utc, ca, path_length, ku, unknown,",
                                                        "cert.not_valid_after_utc, ca, path_length, ku, (),"),
    "M9 pinned non-strict validity ignored": (
        "li.not_before, li.not_after, li.is_ca, li.path_length,",
        "dt.datetime.min.replace(tzinfo=dt.timezone.utc), dt.datetime.max.replace(tzinfo=dt.timezone.utc), li.is_ca, "
        "li.path_length,"),
    "M10 intermediate without BasicConstraints accepted": (
        "    if ca is None:\n        problems.append(f\"{name} lacks BasicConstraints\")",
        "    if False:\n        problems.append(f\"{name} lacks BasicConstraints\")"),
    "M11 intermediate cA=FALSE accepted": ("    elif not ca:\n        problems.append(f\"{name} is not a CA\")",
                                           "    elif ca is None:\n        problems.append(f\"{name} is not a CA\")"),
    "M12 intermediate keyCertSign not checked": (
        "    if ku is not None and _KU_KEY_CERT_SIGN not in ku:\n        problems.append(f\"{name} may not sign",
        "    if False:\n        problems.append(f\"{name} may not sign"),
    "M13 leaf unknown critical ignored": ("    if unknown:\n        problems.append(f\"EK certificate carries",
                                          "    if False:\n        problems.append(f\"EK certificate carries"),
    "M14 strict issuer signature not checked": ("for c in pool if c.subject == current.issuer and _issued_by(current, c)]",
                                                "for c in pool if c.subject == current.issuer]"),
    "M15 non-strict leaf SAN not read": ("        return _raw_tcg_attributes(cert)\n", "        return {}\n"),
    "M16 duplicate extensions allowed": ("            if oid in seen:\n                raise",
                                         "            if False:\n                raise"),
    "M17 pinned non-strict keyCertSign not checked": (
        "elif li.key_usage is not None and _KU_KEY_CERT_SIGN not in li.key_usage:", "elif False:"),
    "M18 keyUsage bit order reversed": ("& (0x80 >> (i % 8)))", "& (0x01 << (i % 8)))"),
    "M19 leaf cRLSign allowed": ("_KU_NAMES = {_KU_KEY_CERT_SIGN: \"keyCertSign\", _KU_CRL_SIGN: \"cRLSign\"}",
                                 "_KU_NAMES = {_KU_KEY_CERT_SIGN: \"keyCertSign\"}"),
    "M20 leaf validity window used for intermediates' clock (now=leaf.notBefore)": (
        "*_strict_issuer_problems(c, below, now, child_not_before=child_not_before)",
        "*_strict_issuer_problems(c, below, leaf.not_valid_before_utc, child_not_before=child_not_before)"),
    "N1 EKU chaining off": ("    if eku is not None and OID_TCG_KP_EK_CERTIFICATE.dotted_string not in eku",
                            "    if False and OID_TCG_KP_EK_CERTIFICATE.dotted_string not in eku"),
    "N2 EKU chaining refuses anyExtendedKeyUsage": (
        "not in eku and OID_ANY_EXTENDED_KEY_USAGE not in eku:", "not in eku:"),
    "N3 pinned non-strict EKU not passed to the walk": ("li.key_usage, li.unknown_critical, li.eku, below,",
                                                        "li.key_usage, li.unknown_critical, None, below,"),
    "N4 TPM maker not checked against the registry": (
        "return attrs.get(\"manufacturer\", \"\").removeprefix(\"id:\").upper() in TPM_MANUFACTURERS",
        "return bool(attrs.get(\"manufacturer\"))"),
    "N5 intermediates judged at the EK certificate's notBefore": (
        "child_not_before = current.not_valid_before_utc", "child_not_before = leaf.not_valid_before_utc"),
    "N6 an expired intermediate is never fatal (D-043 without its condition)": (
        "        if not not_before <= child_not_before <= not_after:\n",
        "        if False:\n"),
    "N7 warnings of the chosen issuer dropped": ("        res.warnings += cautions\n", "        pass\n"),
    "N8 OBJECT IDENTIFIER length not bounded": ("    if len(raw) > _OID_MAX_BYTES:\n", "    if False:\n"),
    "N9 sub-identifier length not bounded": ("        if run > _OID_MAX_SUBID_BYTES:\n", "        if False:\n"),
    "N10 keyUsage read only to bit 4": ("range(min(used, 9))", "range(min(used, 5))"),
}
SUITES = {"audit": ["tests/test_audit_ekcert.py"],
          "others": ["tests/test_round4_protocol.py", "tests/test_ek_and_credential.py", "tests/test_certificate_reading.py",
                     "tests/test_ekcert_intel_odca.py", "evidence/audit-2026-12-15/proof-tests/ekcert/"]}


def main() -> None:
    only = sys.argv[1:] or None
    killed, alive = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for name, (old, new) in MUTANTS.items():
            if only and name.split()[0] not in only:
                continue
            d = Path(tmp) / name.split()[0]
            shutil.copytree(REPO / "src", d / "src", ignore=shutil.ignore_patterns("__pycache__"))
            (d / "data").symlink_to(REPO / "data")               # tgos reads data/ next to src/
            f = d / "src" / "tgos" / "tpm" / "ekcert.py"
            text = f.read_text()
            assert text.count(old) == 1, (name, text.count(old))
            f.write_text(text.replace(old, new))
            out, failed_any = [], False
            for suite, paths in SUITES.items():
                r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *paths], cwd=REPO,
                                   env={**os.environ, "PYTHONPATH": str(d / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
                                   capture_output=True, text=True, timeout=900)
                last = (r.stdout.strip().splitlines() or ["?"])[-1]
                failed = [line.split("::", 1)[1][:90] for line in r.stdout.splitlines() if line.startswith("FAILED")]
                if r.returncode not in (0, 1) or " error" in last:
                    raise SystemExit(f"{name}: {suite} did not run cleanly: {last}")    # an error is not a kill
                failed_any |= bool(failed)
                out.append(f"{suite}: {last} {failed[:3]}")
            (killed if failed_any else alive).append(name.split()[0])
            print(f"{name}\n    " + "\n    ".join(out), flush=True)
    print(f"\nkilled {len(killed)} of {len(killed) + len(alive)}; not killed: {', '.join(alive) or '-'}")


if __name__ == "__main__":
    main()
