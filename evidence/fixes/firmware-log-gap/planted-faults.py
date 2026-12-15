"""Planted faults in D-107's change (E-213): each is applied to a COPY of src/, and tests/test_firmware_log_gap.py runs
against it. python3 -I evidence/fixes/firmware-log-gap/planted-faults.py REPO_ROOT"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

C, M, COL, IMA, SVC = ("src/tgos/policy/checks.py", "src/tgos/policy/measured.py", "src/tgos/status/collectors.py",
                       "src/tgos/eventlog/ima.py", "src/tgos/verifier/service.py")
FAULTS = [
    ("F0 unchanged copy (control)", C, "def gap_excused(", "def gap_excused("),
    ("F1 gap_excused ignores the seal", C, 'and gap and ctx.boot_seal == "ok" and', "and gap and"),
    ("F2 PCR 2 left out of POLICY_PCRS", M, "POLICY_PCRS = (2, 4, 7, 8, 9, 14)", "POLICY_PCRS = (4, 7, 8, 9, 14)"),
    ("F3 collector sets a gap without the policy PCRs bound", COL, "if mismatched and not missing and set(mbmod.POLICY_PCRS) <= bound:", "if mismatched and not missing:"),
    ("F4 gap_excused does not check the bound policy PCRs", C, "and mb.bound_pcrs is not None and policy <= mb.bound_pcrs", "and mb.bound_pcrs is not None"),
    ("F5 collector compares the seal with the replay", COL, "tpm_pcrs=out.pcrs if out.context.log_gap else None)", "tpm_pcrs=None)"),
    ("F6 seal against the TPM never mismatches", IMA, "        if hmac.compare_digest(expected, digest):\n            seal.detail = (\"IMA boot_aggregate (PCR 0-9 when the kernel started, bound to the TPM through PCR 10) \"\n", "        if True:\n            seal.detail = (\"IMA boot_aggregate (PCR 0-9 when the kernel started, bound to the TPM through PCR 10) \"\n"),
    ("F7 verifier takes the policy PCRs from the attester too", SVC, "            for p in mbmod.POLICY_PCRS:\n                alt[\"sha256\"][p] = replayed[p]\n", ""),
    ("F8 verifier calls a log with a gap bound", SVC, "log is not None and not log_gap),", "log is not None),"),
    ("F9 verifier binds the gap PCRs in interpret()", SVC, "bound_pcrs=set(REQUIRED_BOUND_PCRS) - set(log_gap) if qv.ok", "bound_pcrs=set(REQUIRED_BOUND_PCRS) if qv.ok"),
    ("F10 verifier's second seal against the replay", SVC, "log,\n                                          tpm_pcrs=alt[\"sha256\"])", "log)"),
    ("F11 cascade not narrowed", C, "if mb is not None and ctx.log_bound is False and not gap_excused(mb, ctx):", "if mb is not None and ctx.log_bound is False:"),
    ("F12 MB-1 passes on an excused gap", C, '            add(Check("MB-1", "Measured boot log bound to TPM", FAIL, "measured",\n                      (ctx.log_detail', '            add(Check("MB-1", "Measured boot log bound to TPM", PASS, "measured",\n                      (ctx.log_detail'),
    ("F13 gap_excused accepts any gap PCR", C, "and gap <= set(REQUIRED_BOUND_PCRS) - policy and", "and"),
    ("F14 gap_excused accepts a gap PCR that is bound", C, " and not gap & mb.bound_pcrs)", ")"),
    ("F15 the seal accepts SHA-384 against SHA-256 values", IMA, 'if algo != "sha256" or any(', "if any("),
    ("F16 second quote try without the nonce check", SVC, "and qv.signature_valid and qv.nonce_matches and qv.pcr_digest_matches is False", "and qv.pcr_digest_matches is False"),
    ("F17 verifier accepts a gap in a policy PCR", SVC, "if qv2.ok and gap and not set(gap) & set(mbmod.POLICY_PCRS):", "if qv2.ok and gap:"),
    ("F19 MB-2 and K-1 not downgraded on a gap (review RG-1)", C, "            if c.id in GAP_UNPROVABLE and c.status in (PASS, WARN, NA):", "            if False:"),
    ("F20 K-1 left out of GAP_UNPROVABLE", C, 'GAP_UNPROVABLE = ("MB-2", "K-1")', 'GAP_UNPROVABLE = ("MB-2",)'),
    ("F21 the seal field holds the TPM's hash again (review RG-4)", IMA, "bound_entries, tpm_pcr0_9=expected.hex())", "bound_entries)"),
    ("F22 the verifier's second try never runs", SVC, "and any(claimed[p] != replayed.get(p) for p in unread)):", "and False):"),
    ("F18 = F7 + F17 (both guards gone)", [(SVC, "            for p in mbmod.POLICY_PCRS:\n                alt[\"sha256\"][p] = replayed[p]\n", ""),
                                           (SVC, "if qv2.ok and gap and not set(gap) & set(mbmod.POLICY_PCRS):", "if qv2.ok and gap:")], None, None),
]


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    for name, rel, old, new in FAULTS:
        edits = rel if isinstance(rel, list) else [(rel, old, new)]
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(repo / "src", Path(tmp) / "src", ignore=shutil.ignore_patterns("__pycache__"))
            os.symlink(repo / "data", Path(tmp) / "data")          # the data the code reads beside src/
            applied = True
            for r, o, n in edits:
                target = Path(tmp) / r
                text = target.read_text()
                if text.count(o) != 1:
                    applied = False
                    break
                target.write_text(text.replace(o, n))
            if not applied:
                print(f"{name}: NOT APPLIED")
                continue
            env = dict(os.environ, PYTHONPATH=f"{tmp}/src", PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "--no-header",
                                "tests/test_firmware_log_gap.py"], cwd=repo, env=env, capture_output=True, text=True,
                               timeout=900)
            last = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
            first = next((ln.split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED")), "")
            print(f"{name}: " + (("CAUGHT by " + first.replace("FAILED ", "")) if r.returncode else "passes: " + last),
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
