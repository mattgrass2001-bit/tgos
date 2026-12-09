"""Review (protocol + agent lens, round 3): independent adversarial probes against the REAL Verifier/agent objects.

Reuses the genuine fc45/tgos-dev vectors and the test QNTPM signer (tests/test_protocol_hardening.py, test_ima_seal.py)
but exercises attacks the shipped tests do not: PCR-bank/selection substitution in the quote, duplicate JSON keys,
base64 variants, AK attribute edge cases, a session-state race, challenge echo, and verify-result binding. Every
verifier/agent code path is the real one; only TPM signing is simulated.

usage: PYTHONPATH=<repo>/src:<repo>/tests python3 probe.py
Prints PROBE/RESULT lines; a line starting '!!' marks attacker-favourable behaviour worth a finding.
"""
from __future__ import annotations

import base64
import copy
import json
import struct
import threading
from pathlib import Path

import test_ima_seal as seal          # SimTPM, genuine-vector helpers
import test_protocol_hardening as ph  # QNTPM (real qualifiedSigner), verifier_for, session, body, appraise
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import structures as s
from tgos.verifier import service

VEC = Path(ph.__file__).parent / "vectors"
OUT = Path(__file__).parent


def say(*a):
    print(" ".join(str(x) for x in a), flush=True)


def verdict(r):
    return r["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


# --------------------------------------------------------------------------------------------------------------
def probe_genuine(tmp: Path):
    """Each genuine vector end-to-end through the enforcing verifier, with runtime.txt's REAL /proc/cmdline (not a
    test-constructed BOOT_IMAGE+body). Watch for a genuine boot wrongly rejected (critical) or MB-3 FAIL on it."""
    say("\n== PROBE genuine vectors through the enforcing verifier (real runtime.txt) ==")
    for vm in ("fc45-generic", "fc45-uki", "tgos-dev-general", "tgos-dev-protected"):
        d = VEC / vm
        if not (d / "runtime.txt").exists():
            say(f"  {vm}: no runtime.txt"); continue
        tpm = ph.QNTPM(tmp / f"t-{vm}")
        v = ph.verifier_for(tpm, tmp / f"v-{vm}", qualified_signer="enforce")
        rt = ph._vector_runtime(vm)
        r = ph.appraise(v, tpm, vm, runtime=rt)
        by = ph.by_id(r)
        mb3 = by.get("MB-3", {})
        say(f"  {vm}: verdict={verdict(r)} quote.ok={r['quote']['ok']} seal={r['boot']['boot_seal']['state']} "
            f"MB-3={mb3.get('status')} failing={r['verdicts']['eac_linux_v2_platform_requirements']['failing']}")
        say(f"      proc_cmdline={rt['proc_cmdline'][:70]!r}")
        say(f"      measured   ={str(r['boot']['measured_kernel_cmdline'])[:70]!r}")
        say(f"      MB-3 detail: {mb3.get('detail','')[:150]}")
        if mb3.get("status") == "fail":
            say("  !! MB-3 FAIL on a genuine boot (would read as kexec/tamper to anyone reading the result)")


# --------------------------------------------------------------------------------------------------------------
def probe_pcr_selection(tmp: Path):
    """Can a quote carry a SECOND pcr selection (e.g. a sha1 bank, or sha256 PCRs repeated) to confuse the digest
    recomputation? expected_pcr_digest iterates ALL selections. body()/QNTPM.quote use one selection; craft more."""
    say("\n== PROBE quote PCR-selection / bank substitution ==")
    tpm = ph.QNTPM(tmp / "t")
    v = ph.verifier_for(tmp / "unused" and tpm, tmp / "v", qualified_signer="enforce") if False else \
        ph.verifier_for(tpm, tmp / "v", qualified_signer="enforce")

    # Patch QNTPM.quote to emit two selections: the real sha256 set plus a bogus sha1 selection the verifier has no
    # values for. If the verifier ignored extra selections it could be tricked; it should KeyError->fail.
    real_quote = tpm.quote

    def two_bank_quote(nonce, pcrs, selection=QUOTE_PCRS, key=None):
        digest_src = b"".join(pcrs[p] for p in sorted(selection))
        import hashlib
        digest = hashlib.sha256(digest_src).digest()
        sels = s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, tuple(sorted(selection))),
                                             s.PCRSelection(s.ALG_SHA1, (0,))])
        att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE)
               + ph._tpm2b(tpm.qualified_name) + ph._tpm2b(nonce)
               + struct.pack(">QIIB", 123456789, 7, 0, 1) + struct.pack(">Q", 0x2024012500120000)
               + sels + ph._tpm2b(digest))
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        sig = tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256())
        return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + ph._tpm2b(sig)

    tpm.quote = two_bank_quote
    sid, secret, _ = ph.session(v, tpm)
    r = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret), "fc45-generic"))["result"]
    say(f"  two-bank quote (sha256 real + sha1 PCR0 the verifier has no value for): verdict={verdict(r)} "
        f"quote.ok={r['quote']['ok']} problems={r['quote']['problems'][:1]}")
    if r["quote"]["ok"]:
        say("  !! a quote with an extra unverifiable bank/selection was accepted")
    tpm.quote = real_quote


# --------------------------------------------------------------------------------------------------------------
def probe_json_tricks(tmp: Path):
    """Duplicate keys, base64 whitespace/urlsafe, and a huge-int PCR key in the evidence JSON (round-3 verifier-10
    claims every malformation is named before the session is consumed). Also check the session is NOT consumed."""
    say("\n== PROBE JSON/encoding tricks in evidence ==")
    tpm = ph.QNTPM(tmp / "t")
    v = ph.verifier_for(tpm, tmp / "v", qualified_signer="enforce")

    # (a) duplicate session_id keys: json.loads keeps the LAST. Does the admitted session_id match the URL?
    sid, secret, _ = ph.session(v, tpm)
    good = ph.body(tpm, sid, derive_nonce(sid, secret), "fc45-generic")
    raw = json.dumps(good)
    # inject a second "session_id":"attacker" BEFORE the real one in the serialized text
    dup = raw.replace('"session_id":', '"session_id": "WRONGSID", "session_id":', 1) if '"session_id":' in raw \
        else raw.replace('"session_id": ', '"session_id": "WRONGSID", "session_id": ', 1)
    try:
        body2 = json.loads(dup)
        kept = body2.get("session_id")
    except ValueError as e:
        kept = f"<parse error {e}>"
    say(f"  duplicate session_id in body -> json.loads keeps {kept!r} (url sid {sid[:8]}..)")
    try:
        r = v.appraise(sid, body2)["result"]
        say(f"    appraise with dup-key body: verdict={verdict(r)}  (session consumed)")
    except service.VerifierError as e:
        say(f"    appraise refused: {str(e)[:90]}")
    still = sid in v.sessions and not v.sessions[sid].used
    say(f"    session still open after that call: {still}")

    # (b) base64 variants for ek_public: standard with embedded newline, and urlsafe alphabet
    sid2, secret2, _ = ph.session(v, tpm)
    b = ph.body(tpm, sid2, derive_nonce(sid2, secret2), "fc45-generic")
    for name, mangle in (("newline-in-b64", lambda t: t[:8] + "\n" + t[8:]),
                         ("urlsafe-b64", lambda t: t.replace("+", "-").replace("/", "_"))):
        bb = copy.deepcopy(b)
        bb["ek_public"] = mangle(bb["ek_public"])
        try:
            r = v.appraise(sid2, bb)
            say(f"  ek_public {name}: appraise returned verdict={verdict(r['result'])}")
        except service.VerifierError as e:
            say(f"  ek_public {name}: refused: {str(e)[:80]}")
        openq = sid2 in v.sessions and not v.sessions[sid2].used
        say(f"    session still open: {openq}")

    # (c) huge integer PCR key
    sid3, secret3, _ = ph.session(v, tpm)
    b = ph.body(tpm, sid3, derive_nonce(sid3, secret3), "fc45-generic")
    b["quote"]["pcrs"]["sha256"]["9" * 5000] = "00" * 32
    try:
        r = v.appraise(sid3, b)
        say(f"  huge-int PCR key: verdict={verdict(r['result'])}")
    except (service.VerifierError, ValueError) as e:
        say(f"  huge-int PCR key: refused: {type(e).__name__}: {str(e)[:80]}")
    say(f"    session still open: {sid3 in v.sessions and not v.sessions[sid3].used}")


# --------------------------------------------------------------------------------------------------------------
def probe_ak_attributes(tmp: Path):
    """An AK that is restricted+sign+fixed but ALSO has an unexpected scheme or extra attributes. check_attestation_key
    should still gate it. Try: scheme=NULL (wildcard), and adminWithPolicy+userWithAuth both set."""
    say("\n== PROBE AK attribute edge cases ==")
    import hashlib

    from cryptography.hazmat.primitives.asymmetric import rsa

    def ak_area(attrs, scheme=s.ALG_RSASSA, scheme_hash=s.ALG_SHA256):
        key = rsa.generate_private_key(65537, 2048)
        n = key.public_key().public_numbers().n.to_bytes(256, "big")
        sch = struct.pack(">H", scheme) + (struct.pack(">H", scheme_hash) if scheme != s.ALG_NULL else b"")
        bodyb = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + ph._tpm2b(b"")
                 + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) if False else
                 struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + ph._tpm2b(b"") + struct.pack(">H", s.ALG_NULL)
                 + sch + struct.pack(">HI", 2048, 0) + ph._tpm2b(n))
        return ph._tpm2b(bodyb)

    base = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_RESTRICTED | s.OA_SIGN_ENCRYPT)
    cases = {
        "scheme=NULL (wildcard) restricted-sign": ak_area(base | s.OA_USER_WITH_AUTH, scheme=s.ALG_NULL),
        "decrypt+sign both set": ak_area(base | s.OA_DECRYPT | s.OA_USER_WITH_AUTH),
        "not restricted": ak_area((base & ~s.OA_RESTRICTED) | s.OA_USER_WITH_AUTH),
        "no fixedTPM": ak_area((base & ~s.OA_FIXED_TPM) | s.OA_USER_WITH_AUTH),
    }
    for name, akpub in cases.items():
        probs = s.check_attestation_key(s.parse_public(akpub))
        say(f"  {name}: check_attestation_key -> {probs if probs else 'ACCEPTED'}")
        if not probs and ("NULL" in name or "decrypt" in name or "not restricted" in name or "no fixed" in name):
            say(f"  !! AK with '{name}' was accepted as an attestation key")


# --------------------------------------------------------------------------------------------------------------
def probe_session_race(tmp: Path):
    """Two concurrent appraise() calls on the SAME session with the SAME valid evidence. The session is single-use;
    at most one may be appraised. If both produce a signed result, the activation token was spent twice."""
    say("\n== PROBE session-state race (same valid evidence, 8 threads) ==")
    tpm = ph.QNTPM(tmp / "t")
    v = ph.verifier_for(tpm, tmp / "v", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    ev = ph.body(tpm, sid, derive_nonce(sid, secret), "fc45-generic")
    results, errors = [], []
    barrier = threading.Barrier(8)

    def worker():
        barrier.wait()
        try:
            results.append(v.appraise(sid, copy.deepcopy(ev)))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{type(e).__name__}: {str(e)[:50]}")

    ts = [threading.Thread(target=worker) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    say(f"  signed results: {len(results)}  refusals: {len(errors)} (e.g. {errors[:1]})")
    if len(results) > 1:
        say(f"  !! the single-use session was appraised {len(results)} times concurrently")


# --------------------------------------------------------------------------------------------------------------
def probe_challenge_and_verify_result(tmp: Path):
    """The relying-party challenge must be echoed and bound into the nonce; verify-result must detect a wrong one.
    Also: is the SAME signed result accepted by verify-result for a different expected AK/pseudonym (substitution)?"""
    say("\n== PROBE relying-party challenge + verify-result binding ==")
    tpm = ph.QNTPM(tmp / "t")
    v = ph.verifier_for(tpm, tmp / "v", qualified_signer="enforce")
    chal = bytes(range(16))
    sess = v.create_session({"ek_public": ph._b64(tpm.ek_public), "ak_public": ph._b64(tpm.ak_public),
                             "ek_certificate": ph._b64(tpm.ek_cert_der), "challenge": ph._b64(chal)})
    sid = sess["session_id"]
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    nonce = derive_nonce(sid, secret, chal)
    signed = v.appraise(sid, ph.body(tpm, sid, nonce, "fc45-generic"))
    r = signed["result"]
    say(f"  echoed challenge == sent: {r.get('relying_party_challenge') == ph._b64(chal)}; "
        f"subject.ak_name set: {bool(r.get('subject',{}).get('ak_name'))}; expires_at set: {'expires_at' in r}")
    # a quote made with the WRONG challenge must be refused (session left open)
    sess2 = v.create_session({"ek_public": ph._b64(tpm.ek_public), "ak_public": ph._b64(tpm.ak_public),
                              "ek_certificate": ph._b64(tpm.ek_cert_der), "challenge": ph._b64(chal)})
    sid2 = sess2["session_id"]
    secret2 = tpm.activate_credential(base64.b64decode(sess2["credential"]))
    wrong = ph.body(tpm, sid2, derive_nonce(sid2, secret2, b"\x00" * 16), "fc45-generic")  # nonce w/o challenge
    try:
        v.appraise(sid2, wrong)
        say("  !! quote not bound to the challenge was accepted")
    except service.VerifierError as e:
        say(f"  wrong-challenge quote refused: {str(e)[:70]}; session open: {sid2 in v.sessions and not v.sessions[sid2].used}")

    # verify-result: substitution. Write the result to a file and run cmd_verify_result with a DIFFERENT expected AK.
    import argparse

    from tgos import cli
    f = OUT / "probe-result.json"
    f.write_text(json.dumps(signed))
    pin = v.public_key_b64

    def run(**kw):
        ns = argparse.Namespace(file=str(f), public_key=pin, challenge=None, expect_ak_name=None,
                                expect_ek_pseudonym=None)
        ns.__dict__.update(kw)
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.cmd_verify_result(ns)
        return rc, buf.getvalue().strip()

    say("  verify-result pinned, no expectations:", run())
    say("  verify-result wrong --challenge:", run(challenge="aa" * 16))
    say("  verify-result wrong --expect-ak-name:", run(expect_ak_name="deadbeef"))
    rc, _ = run(challenge=chal.hex())
    say(f"  verify-result correct --challenge: rc={rc}")


def main():
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="r3-protocol-probe-"))
    say(f"# tgos {__import__('tgos').__version__}, service.py under test: {service.__file__}")
    probe_genuine(tmp)
    probe_pcr_selection(tmp)
    probe_json_tricks(tmp)
    probe_ak_attributes(tmp)
    probe_session_race(tmp)
    probe_challenge_and_verify_result(tmp)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
