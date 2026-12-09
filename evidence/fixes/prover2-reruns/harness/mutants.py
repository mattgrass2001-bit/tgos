"""Counterfactual check of the prover's regression tests: re-introduce each reviewed defect in memory (the pre-fix
behaviour) and confirm the corresponding test FAILS; then confirm it passes again on the real code."""
import sys
import tempfile
from pathlib import Path

REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/"
            "9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
from _pytest.monkeypatch import MonkeyPatch  # noqa: E402

import test_review_regressions as T  # noqa: E402
from tgos.agent import agent  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.tpm import quote as q  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402
from tgos.verifier import service  # noqa: E402


def old_expected_pcr_digest(attest, pcr_values, digest_alg):          # before tpm-3: no length check
    blob = b""
    for sel in attest.pcr_selections:
        bank = pcr_values[sel.hash]
        for p in sel.pcrs:
            blob += bank[p]
    return s.tpm_hash(digest_alg, blob)


def old_check_attestation_key(pub):                                     # before verifier-6: scheme hash unchecked
    return [p for p in ORIG_CAK(pub) if "weaker than SHA-256" not in p and "fixed RSASSA" not in p]


def old_first_der(raw):                                                 # before agent-2: rstrip(b'\xff')
    return raw.rstrip(b"\xff") or None


def old_check_result(signed, session_id, pinned_key):                   # before agent-7: nothing checked
    return "unauthenticated"


def old_write_private(path, data):                                      # before verifier-13: umask-mode file
    Path(path).write_bytes(data)


ORIG_CAK = s.check_attestation_key
CASES = [
    ("tpm-3", T.test_tpm3_pcr_length_smuggling_on_the_genuine_quote_fails_closed, (),
     [(q, "expected_pcr_digest", old_expected_pcr_digest)]),
    ("verifier-6", T.test_verifier6_sha1_attestation_keys_and_quotes_are_refused, (),
     [(s, "check_attestation_key", old_check_attestation_key), (q, "check_attestation_key", old_check_attestation_key),
      (q, "STRONG_HASHES", (s.ALG_SHA1, s.ALG_SHA256, s.ALG_SHA384, s.ALG_SHA512))]),
    ("agent-2/verifier-8", T.test_agent2_ek_certificate_is_taken_by_its_der_length, ("pad",),
     [(agent, "_first_der", old_first_der)]),
    ("agent-7", T.test_agent7_only_results_for_this_session_and_the_pinned_key_are_accepted, (),
     [(agent, "check_result", old_check_result)]),
    ("verifier-13", T.test_verifier13_signing_key_is_never_group_or_world_readable, ("tmp_path",),
     [(service, "_write_private", old_write_private)]),
]


def run(fn, argnames):
    mp = MonkeyPatch()
    try:
        args = []
        for a in argnames:
            args.append(Path(tempfile.mkdtemp()) if a == "tmp_path" else b"\xff" * 64)
        fn(*args)
    finally:
        mp.undo()


for fid, fn, argnames, patches in CASES:
    mp = MonkeyPatch()
    for mod, name, val in patches:
        mp.setattr(mod, name, val)
    try:
        run(fn, argnames)
        verdict = "TEST STILL PASSES WITH THE DEFECT (test is too weak)"
    except Exception as exc:  # noqa: BLE001
        verdict = f"fails as it must ({type(exc).__name__})"
    finally:
        mp.undo()
    run(fn, argnames)                                                    # and passes on the real code
    print(f"{fid:20} {fn.__name__}: with the pre-fix behaviour -> {verdict}; real code -> passes")
