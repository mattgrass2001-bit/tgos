"""[Round 4 copy of evidence/fixes/round3/review/falsefail/ff_ekchain.py, adapted minimally: REPO path (one level up), step 2 also lists pinned non-strict files that the round-4 store no longer skips. Run with PYTHONPATH=<tree>/src.]
Falsefail review (round 3): physical TPM EK chains the verifier's trust store cannot complete.

Run inside tgos-lab:  cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/review/falsefail/ff_ekchain.py

Only the genuine CA certificates shipped in data/tpm-roots (Microsoft TrustedTpm.cab, hash-pinned) are used. No EK
certificate of a Tiger Lake / Emmitsburg / Mule Creek Canyon machine was available, so the chain walk starts at the
genuine per-platform Intel On-Die issuing CA (the certificate the TPM's on-die ROM CA chains to) instead of at an EK.
The walk is the real tgos.tpm.ekcert.validate_ek_certificate(); its EK-key comparison fails in every row by design
(the "leaf" is a CA, not an EK) and is filtered out - the rows differ only in whether a trust anchor is reached.
"""
from __future__ import annotations

from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tgos.policy.checks import EvalContext, REMEDIATION, evaluate
from tgos.policy.wellknown import WellKnownKeys
from tgos.tpm import ekcert
from tgos.tpm.structures import parse_public

REPO = Path(__file__).resolve().parents[4]   # round 4: copied one directory level up (evidence/fixes/round4/protocol)
ROOTS = REPO / "data" / "tpm-roots"
KEYMISMATCH = "EK certificate public key does not match"


def _strict_fails(p: Path) -> bool:
    """Round 4 adaptation: the round-4 store no longer reports pinned non-strict intermediates as skipped, so step 2 also
    looks at every DER file a strict parser refuses (PEM files are loaded by the PEM path and are not candidates)."""
    data = p.read_bytes()
    if b"-----BEGIN" in data:
        return False
    try:
        x509.load_der_x509_certificate(data)
        return False
    except ValueError:
        return True


def spki(key) -> bytes:
    return key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def tbs_and_signature(der: bytes) -> tuple[bytes, bytes]:
    """Original signed TBS bytes and signature value of a certificate, without a strict parser."""
    _, c0, _, _ = ekcert._der_element(der, 0)
    _, _, _, tbs_end = ekcert._der_element(der, c0)
    _, _, _, alg_end = ekcert._der_element(der, tbs_end)
    tag, b0, b1, _ = ekcert._der_element(der, alg_end)
    assert tag == 0x03 and der[b0] == 0
    return der[c0:tbs_end], der[b0 + 1:b1]


def main() -> None:
    # 1. The store exactly as `tgos verifier --trust-physical-dir data/tpm-roots/physical
    #    --physical-intermediates-dir data/tpm-roots/intermediates` builds it (src/tgos/cli.py:155-161).
    store = ekcert.TrustStore()
    store.add_dir(ROOTS / "physical", "physical")
    skipped = store.add_dir(ROOTS / "intermediates", "physical", as_intermediate=True)
    print(f"trust store: {len(store.anchors)} anchors, {len(store.intermediates)} usable intermediates, "
          f"{len(skipped)} skipped intermediates")
    for s in skipped:
        print(f"  skipped: {s[:150]}")

    # 2. For each skipped intermediate: is there a usable twin (same subject + same key)? Which issuing CAs hang off it?
    print("\n== skipped intermediates: usable twin? certificates in the store that only it can issue")
    lenient = {}
    for p in sorted((ROOTS / "intermediates").glob("**/*")):
        if p.is_file() and (any(s.startswith(p.name + ":") for s in skipped) or _strict_fails(p)):   # round 4: no longer skipped
            a = ekcert._lenient_anchor(p.read_bytes(), "physical", f"{p.parent.name}/{p.name}")
            lenient[p.name] = (p, a)
            twins = [c for c in store.intermediates if c.subject.public_bytes() == a.subject_der
                     and spki(c.public_key()) == spki(a.public_key)]
            twins += [t for t in store.anchors if t.subject_der == a.subject_der and spki(t.public_key) == spki(a.public_key)]
            children = [c for c in store.intermediates if a.issues(c)]
            print(f"  {a.label}: twin={'yes (' + str(len(twins)) + ')' if twins else 'NO'}; "
                  f"children only it can issue: {[c.subject.rfc4514_string() for c in children] if not twins else '-'}")

    # 3. The real chain walk, CA1 (through the skipped 'OnDie CA CSME Intermediate CA') vs CA2 (anchored).
    ek = parse_public((REPO / "tests" / "vectors" / "tgos-dev-protected" / "ek.pub").read_bytes())
    print("\n== validate_ek_certificate() chain walk from the genuine Intel On-Die issuing CA (key-mismatch problem filtered)")
    for f in ("TGL_PROD_00002004_OnDie_CA.cer", "EBG_PROD_00002001_OnDie_CA.cer", "MCC_PROD_00001881_OnDie_CA.cer",
              "ADL_PROD_00002226_ODCA_CA2.cer", "MTP_00003145_ODCA_CA2.cer"):
        der = (ROOTS / "intermediates" / "intel" / f).read_bytes()
        res = ekcert.validate_ek_certificate(der, ek, store)
        probs = [p for p in res.problems if not p.startswith(KEYMISMATCH)]
        print(f"  {f:34} anchor={res.anchor or '-':45} problems={probs}")

    # 4. The dropped link is genuine: the CSME Intermediate's key signs the TGL issuing CA, and the OnDie root's key
    #    signs the CSME Intermediate over its original TBS bytes.
    _, csme = lenient["OnDie_CA_CSME_Intermediate.cer"]
    tgl = x509.load_der_x509_certificate((ROOTS / "intermediates" / "intel" / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes())
    root = next(a for a in store.anchors if "OnDie_CA_RootCA" in a.label)
    tbs, sig = tbs_and_signature((ROOTS / "intermediates" / "intel" / "OnDie_CA_CSME_Intermediate.cer").read_bytes())
    try:
        root.public_key.verify(sig, tbs, ec.ECDSA(hashes.SHA384()))
        root_ok = True
    except Exception as exc:  # noqa: BLE001
        root_ok = f"no: {exc}"
    print("\n== signatures over the original bytes")
    print(f"  OnDie CA CSME Intermediate CA signed 'On Die CSME P_TGL 00002004 Issuing CA': {csme.issues(tgl)}")
    print(f"  OnDie CA Root Cert Signing (pinned anchor {root.label}) signed the CSME Intermediate: {root_ok}")
    print(f"  CSME Intermediate validity: {csme.not_before:%Y-%m-%d} .. {csme.not_after:%Y-%m-%d}")

    # 5. What the verifier concludes for such a TPM (remote mode, EK chain not ok; AK and quote fine).
    ctx = EvalContext(mode="remote", tpm_trust="untrusted", ek_ok=False, ak_bound=True, quote_ok=True,
                      tpm_detail="no trusted issuer found for OU=OnDie CA CSME Intermediate CA,CN=www.intel.com")
    tpm1 = next(c for c in evaluate(None, None, WellKnownKeys.load(), ctx) if c.id == "TPM-1")
    print("\n== TPM-1 for a genuine PTT whose EK chain needs the skipped intermediate")
    print(f"  status={tpm1.status} detail={tpm1.detail!r}")
    print(f"  remediation={tpm1.remediation!r}  (REMEDIATION['tpm'] = {REMEDIATION['tpm']!r})")


if __name__ == "__main__":
    main()
