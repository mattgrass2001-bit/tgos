"""Planted faults: each must make at least one test of the key proof, of the answer limit or of the firmware tables fail (E-710). From the root of
the repository: `python3 evidence/tpm-reference-code/planted-faults.py [words of one fault]`. About a minute with four processors."""
import concurrent.futures as cf, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
KP, SV, AG, CH, TF, RC, CL = ("src/tgos/tpm/keyproof.py", "src/tgos/verifier/service.py", "src/tgos/agent/agent.py", "src/tgos/policy/checks.py",
                          "src/tgos/policy/tpmfirmware.py", "src/tgos/status/tpmrefcode.py", "src/tgos/cli.py")
M = [
 ("the HMAC is not checked", KP, "if not hmac.compare_digest(sig.hmac,", "if False and not hmac.compare_digest(sig.hmac,"),
 ("the signature's algorithm is not checked", KP, "if sig.sig_alg != ALG_HMAC or sig.hash_alg != ALG_SHA256:", "if False:"),
 ("the type of the statement is not checked", KP, "or att.type != TPM_ST_ATTEST_CERTIFY", ""),
 ("the magic is not checked", KP, "att.magic != TPM_GENERATED_VALUE or", ""),
 ("the signer is not checked", KP, "if not hmac.compare_digest(att.qualified_signer, challenge.qualified_name(ek)):", "if False:"),
 ("the key's name is not checked", KP, "if not hmac.compare_digest(att.certified_name, ak.name):", "if False:"),
 ("the qualified name is not checked", KP, "or not hmac.compare_digest(att.certified_qualified_name, ak_qualified_name_under_ek(ek, ak))", ""),
 ("the number of answers is not checked", KP, "if not challenges or len(answers) != len(challenges):", "if False:"),
 ("no challenges prove the key", KP, "if not challenges or len(answers)", "if len(answers)"),
 ("only the first answer is judged", KP, "for n, (c, a) in enumerate(zip(challenges, answers, strict=True), 1)]", "for n, (c, a) in enumerate(zip(challenges, answers, strict=True), 1) if n == 1]"),
 ("one key for all challenges", SV, "[keyproof.make_challenge(ek) for _ in range(keyproof.KEYS)]", "[keyproof.make_challenge(ek)] * keyproof.KEYS"),
 ("the HMAC key is not restricted", KP, "OA_SIGN_ENCRYPT | OA_RESTRICTED | OA_NO_DA", "OA_SIGN_ENCRYPT | OA_NO_DA"),
 ("the key proof does not count in ak_bound", SV, "ak_bound=qv.nonce_matches and qv.signature_valid and proof.accepted", "ak_bound=qv.nonce_matches and qv.signature_valid"),
 ("the key proof does not count in the trust", SV, "and qv.qualified_signer_matches is not False and proof.accepted)", "and qv.qualified_signer_matches is not False)"),
 ("the pseudonym counts as bound", SV, '"ek_pseudonym_bound": qn_matches and proof.state == "certified"', '"ek_pseudonym_bound": qn_matches'),
 ("the pseudonym counts as bound where the operator accepts a missing proof", SV, 'qn_matches and proof.state == "certified"', "qn_matches and proof.accepted"),
 ("verify-result does not name a missing key proof", CL, 'gap = f"; note: {gap}" if gap else ""', 'gap = ""'),
 ("--require-met takes a result without the key proof", CL, "if gap and (require_met or require_baseline is not None):", "if gap and require_baseline is not None:"),
 ("--require-baseline takes a result without the key proof", CL, "if gap and (require_met or require_baseline is not None):", "if gap and require_met:"),
 ("a bad proof is accepted in report mode", SV, 'return KeyProof("failed" if problems else "certified", not problems, problems)', 'return KeyProof("failed" if problems else "certified", not problems or not enforce, problems)'),
 ("a missing proof is accepted", SV, 'return KeyProof("missing", not enforce)', 'return KeyProof("missing", True)'),
 ("tgos verifier does not enforce", "src/tgos/cli.py", 'choices=("enforce", "report"), default="enforce",\n                   help="enforce (default): the TPM itself', 'choices=("enforce", "report"), default="report",\n                   help="enforce (default): the TPM itself'),
 ("no answer limit", SV, "if (now if received is None else received) - sess.created > self.answer_limit:", "if False:"),
 ("the wait for a slot counts", SV, "else verifier.appraise(sid, body, received))", "else verifier.appraise(sid, body))"),
 ("the limit ends with the request's first byte", SV, "            try:\n                raw = self.rfile.read(length)", "            received = _uptime()\n            try:\n                raw = self.rfile.read(length)"),
 ("a waiting session is dropped", SV, "if now - v.created > SESSION_TTL or v.used", "if now - v.created > self.answer_limit or v.used"),
 ("the agent hides the failure", AG, '        print(f"tgos attest: this PC\'s TPM did not certify', '        0 and print(f"tgos attest: this PC\'s TPM did not certify'),
 ("the agent does not send the proof", AG, "pcr11_log=pcr11_log, key_proof=key_proof)", "pcr11_log=pcr11_log)"),
 ("the agent takes any kind of key", AG, "if not all(keyproof.is_challenge(c[\"public\"]) for c in out):", "if False:"),
 ("only the start of the key's kind is checked", KP, "return public == _tpm2b(_public(public[-32:]))", "return public[:6] == _tpm2b(_public(bytes(32)))[:6] and len(public) == len(_tpm2b(_public(bytes(32))))"),
 ("wrong tries of the key count for the lockout", KP, "OA_RESTRICTED | OA_NO_DA | OA_USER_WITH_AUTH", "OA_RESTRICTED | OA_USER_WITH_AUTH"),
 ("TPM-1 says proven for a missing proof", CH, "the TPM opened the credential for this AK; quote", "AK proven resident via credential activation; quote"),
 ("TPM-2 trusts a version that nothing proves", TF, "PASS if certified else UNKNOWN", "PASS"),
 ("TPM-2 stops at an unusual maker's name", TF, "    except ValueError:\n        maker = \"\"", "    except KeyError:\n        maker = \"\""),
 ("zeros count as a Management Engine version", RC, "if m and int(m[1]):", "if m:"),
 ("the Intel note forgets the BitLocker key", RC, "f\". {ME_REPAIR}{KEY_FIRST}\"", "f\". {ME_REPAIR}\""),
 ("a chip without any update gets a warning", RC, "if flaws.named and no_update(manufacturer, version):", "if False:"),
 ("no advice for a missing proof", CH, 'ctx.key_proof in ("missing", "failed")', 'ctx.key_proof in ("failed",)'),
 ("TPM-2 calls an unknown version repaired", TF, "if flaws.clear:", "if not flaws.named:"),
 ("Nuvoton 7.2.5.0 counts as repaired", RC, " and v != (7, 2, 5, 0)", ""),
 ("16.1.38 to .41 count as affected", RC, "if INTEL_ME_OPEN[0] <= me < INTEL_ME_OPEN[1]:", "if False:"),
 ("AMD's day itself counts as before", RC, "< AMD_FIRST_REPAIR", "<= AMD_FIRST_REPAIR"),
]
def run(m):
    name, path, old, new = m
    d = Path(tempfile.mkdtemp(prefix="mut-"))
    try:
        shutil.copytree(ROOT / "src", d / "src", ignore=shutil.ignore_patterns("__pycache__"))
        for x in ("tests", "data", "image", "packaging", "docs"):
            (d / x).symlink_to(ROOT / x)
        f = d / path; t = f.read_text(); assert t.count(old) == 1, (name, t.count(old))
        t = t.replace(old, new)
        if "first byte" in name: t = t.replace("            received = _uptime()              # the answer limit ends here, not after the wait for an appraisal slot\n", "")
        f.write_text(t)
        p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(ROOT / "tests/test_key_proof.py"), str(ROOT / "tests/test_tpm_refcode.py"), str(ROOT / "tests/test_protocol_hardening.py"),
                            *([str(ROOT / "tests/test_verify_result_require.py"), str(ROOT / "tests/test_baseline.py")] if path == CL else [])],
                           cwd=d, env=dict(os.environ, PYTHONPATH=str(d / "src")), capture_output=True, text=True, timeout=200)
        failed = [ln.split(" - ")[0].split("::")[-1] for ln in p.stdout.splitlines() if ln.startswith("FAILED")]
        return name, p.returncode, failed[:1] or p.stdout[-300:]
    finally:
        shutil.rmtree(d)
if __name__ == "__main__":
    M = [m for m in M if len(sys.argv) < 2 or sys.argv[1] in m[0]]
    with cf.ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(run, M))
    for n, rc, f in rs: print("CAUGHT" if rc == 1 else "NOT CAUGHT", "|", n, "|", *([f] if isinstance(f, str) else f))
    print(sum(rc == 1 for _, rc, _ in rs), "of", len(rs), "caught")
