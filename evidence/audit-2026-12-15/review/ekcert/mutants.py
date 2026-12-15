"""Planted faults in a scratch copy of the NEW ekcert.py; each is run against tests/test_audit_ekcert.py and, separately,
the other ekcert tests. Usage (from the review tree): python3 -I evidence/audit-2026-12-15/review/ekcert/mutants.py"""
import os, shutil, subprocess, sys
from pathlib import Path
BASE = Path("evidence/audit-2026-12-15/review/ekcert")
PRISTINE = BASE / "pristine" / "src"
REVIEW = Path(".").resolve()
MUTANTS = {
 "M1 pathLen count skips the first CA below": ("below = sum(1 for c in chain[1:] if c.subject != c.issuer)",
                                               "below = sum(1 for c in chain[2:] if c.subject != c.issuer)"),
 "M2 self-issued CAs counted": ("below = sum(1 for c in chain[1:] if c.subject != c.issuer)",
                                "below = sum(1 for c in chain[1:])"),
 "M3 intermediate notBefore ignored": ("if not not_before <= now <= not_after:", "if not now <= not_after:"),
 "M4 first candidate, not first problem-free": ("parent, problems = next(((c, p) for c, p in options if not p), options[0])",
                                               "parent, problems = options[0]"),
 "M5 anyExtendedKeyUsage accepted as EK purpose": (
     "if OID_TCG_KP_EK_CERTIFICATE.dotted_string not in _eku(exts[OID_EXTENDED_KEY_USAGE][1]):",
     "if not {OID_TCG_KP_EK_CERTIFICATE.dotted_string, '2.5.29.37.0'} & set(_eku(exts[OID_EXTENDED_KEY_USAGE][1])):"),
 "M6 any TCG SAN attribute replaces the EKU": ('elif attrs.get("manufacturer"):', "elif attrs:"),
 "M7 pinned non-strict pathLen ignored": ("li.not_before, li.not_after, li.is_ca, li.path_length,",
                                          "li.not_before, li.not_after, li.is_ca, None,"),
 "M8 strict intermediate unknown critical ignored": ("cert.not_valid_after_utc, ca, path_length, ku, unknown,",
                                                     "cert.not_valid_after_utc, ca, path_length, ku, (),"),
 "M9 pinned non-strict validity ignored": ("li.not_before, li.not_after, li.is_ca, li.path_length,",
     "dt.datetime.min.replace(tzinfo=dt.timezone.utc), dt.datetime.max.replace(tzinfo=dt.timezone.utc), li.is_ca, li.path_length,"),
 "M10 intermediate without BasicConstraints accepted": ("    if ca is None:\n        problems.append(f\"{name} lacks BasicConstraints\")",
                                                        "    if False:\n        problems.append(f\"{name} lacks BasicConstraints\")"),
 "M11 intermediate cA=FALSE accepted": ("    elif not ca:\n        problems.append(f\"{name} is not a CA\")",
                                        "    elif ca is None:\n        problems.append(f\"{name} is not a CA\")"),
 "M12 intermediate keyCertSign not checked": ("    if ku is not None and _KU_KEY_CERT_SIGN not in ku:\n        problems.append(f\"{name} may not sign",
                                              "    if False:\n        problems.append(f\"{name} may not sign"),
 "M13 leaf unknown critical ignored": ("    if unknown:\n        problems.append(f\"EK certificate carries",
                                       "    if False:\n        problems.append(f\"EK certificate carries"),
 "M14 strict issuer signature not checked": ("for c in pool if c.subject == current.issuer and _issued_by(current, c)]",
                                             "for c in pool if c.subject == current.issuer]"),
 "M15 non-strict leaf SAN not read": ("        return _raw_tcg_attributes(cert)\n", "        return {}\n"),
 "M16 duplicate extensions allowed": ("            if oid in seen:\n                raise", "            if False:\n                raise"),
 "M17 pinned non-strict keyCertSign not checked": ("elif li.key_usage is not None and _KU_KEY_CERT_SIGN not in li.key_usage:",
                                                   "elif False:"),
 "M18 keyUsage bit order reversed": ("& (0x80 >> (i % 8)))", "& (0x01 << (i % 8)))"),
 "M19 leaf cRLSign allowed": ("_KU_NAMES = {_KU_KEY_CERT_SIGN: \"keyCertSign\", _KU_CRL_SIGN: \"cRLSign\"}",
                              "_KU_NAMES = {_KU_KEY_CERT_SIGN: \"keyCertSign\"}"),
 "M20 leaf validity window used for intermediates' clock (now=leaf.notBefore)": (
     "options = [(c, _strict_issuer_problems(c, below, now))", "options = [(c, _strict_issuer_problems(c, below, leaf.not_valid_before_utc))"),
}
SUITES = {"audit": ["tests/test_audit_ekcert.py"],
          "others": ["tests/test_round4_protocol.py", "tests/test_ek_and_credential.py", "tests/test_certificate_reading.py",
                     "evidence/audit-2026-12-15/proof-tests/ekcert/"]}
only = sys.argv[1:] or None
for name, (old, new) in MUTANTS.items():
    if only and not any(name.startswith(o + " ") for o in only):
        continue
    d = BASE / "mut" / name.split()[0]
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(PRISTINE, d / "src")
    (d / "data").symlink_to(REVIEW / "data")
    f = d / "src/tgos/tpm/ekcert.py"
    t = f.read_text()
    assert t.count(old) == 1, (name, t.count(old))
    f.write_text(t.replace(old, new))
    out = []
    for suite, paths in SUITES.items():
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x" if False else "-q", *paths],
                           cwd=REVIEW, env={**os.environ, "PYTHONPATH": str(d / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
                           capture_output=True, text=True, timeout=900)
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        failed = [l.split("::", 1)[1][:70] for l in r.stdout.splitlines() if l.startswith("FAILED")]
        out.append(f"{suite}: {last} {failed[:3]}")
    print(f"{name}\n    " + "\n    ".join(out), flush=True)
