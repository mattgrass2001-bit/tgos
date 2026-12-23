"""E-261: `tgos verify-result --require-met` and `--require-pass CHECK` (D-128).

`tgos verify-result` exits 0 for any authentic, current result, whatever its verdict (attestation-protocol.md, section 7),
and a relying party that wanted more had to read the JSON itself: "A relying party that wants an unchanged TGOS release
must ask for K-10 = pass and PM-1 = pass" (threat-model R10). These options make that one call. A required check counts
only once, with the exact status `pass`, and on a basis the TPM binds: the attester's own report can add a failure but
never prove a pass (D-023), so a pass on the basis `attester-reported` (PM-2) does not satisfy a requirement.

UNIT: results signed by a test key, and results of the real Verifier on the genuine 0.1.8 boot vectors (a simulated TPM,
VIRTUAL vectors). FAILS on dev 49fbbd8 (the options do not exist; argparse exits 2).
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import test_ima_seal as S
from test_bootpath_r4 import REQUIRED_BOUND_PCRS, runtime, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos import cli
from tgos.agent import agent
from tgos.eventlog import ima, tcg
from tgos.verifier import service

KEY = Ed25519PrivateKey.generate()
PUB = base64.b64encode(KEY.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
PIN = ["--public-key", PUB]
VEC = Path(__file__).parent / "vectors"


def check(cid: str, status: str = "pass", basis: str = "measured") -> dict:
    return {"id": cid, "title": cid, "status": status, "basis": basis, "detail": "", "remediation": "", "requirement": "",
            "evidence": {}}


def result(state: str = "met", trust: str = "physical", checks: list | None = None, **extra) -> dict:
    now = int(time.time())
    r = {"format": "tgos-attestation-result/1", "session_id": "s1", "issued_at": now, "expires_at": now + 600,
         "subject": {"ak_name": "000b" + "11" * 32, "ek_pseudonym": "22" * 16, "ek_pseudonym_bound": True},
         "relying_party_challenge": None, "attestation_key": {"proof": "certified", "problems": [], "enforced": True},
         "checks": checks if checks is not None else [check("PM-1"), check("K-10"), check("K-11", "fail"),
                                                      check("TPM-1", "pass", "tpm"),
                                                      check("IO-1", "pass", "measured+attester-reported"),
                                                      check("PM-2", "pass", "attester-reported")],
         "verdicts": {"eac_linux_v2_platform_requirements": {"state": state}, "hardware_trust": trust}}
    r.update(extra)
    return r


def write(tmp_path: Path, res: dict, key: Ed25519PrivateKey = KEY) -> str:
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    signed = {"result": res, "signature": base64.b64encode(key.sign(service.canonical(res))).decode(),
              "verifier_public_key": base64.b64encode(pub).decode(), "signature_alg": "Ed25519(canonical-json)"}
    f = tmp_path / "result.json"
    f.write_text(json.dumps(signed))
    return str(f)


@pytest.fixture(autouse=True)
def _no_config(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "no-attestation.conf")   # no VERIFIER_PUBLIC_KEY from the host


def run(capsys, path: str, *args: str) -> tuple[int, str]:
    code = cli.main(["verify-result", path, *args])
    out = capsys.readouterr()
    return code, out.out + out.err


# === 1. what a requirement accepts =====================================================================================
def test_an_unchanged_tgos_release_on_a_physical_tpm_satisfies_every_requirement(tmp_path, capsys):
    code, out = run(capsys, write(tmp_path, result()), *PIN, "--require-met", "--require-pass", "PM-1",
                    "--require-pass", "K-10")
    assert code == 0, out
    assert "required: verdict met on a physical TPM, PM-1 pass, K-10 pass" in out and "signed verdict: met" in out


@pytest.mark.parametrize("cid", ["TPM-1", "IO-1"])
def test_a_pass_the_tpm_binds_satisfies_a_requirement(tmp_path, capsys, cid):
    """`tpm` (the EK chain, the credential, the quote) and `measured+attester-reported` (a measured request that the
    attester's report can only fail) are TPM-bound passes."""
    code, out = run(capsys, write(tmp_path, result()), *PIN, "--require-pass", cid)
    assert code == 0, out


def test_without_a_requirement_the_exit_code_still_means_only_authentic(tmp_path, capsys):
    """Unchanged: a not_met result is authentic and current, so exit 0 (section 7 says so)."""
    code, out = run(capsys, write(tmp_path, result("not_met", checks=[check("K-10", "fail")])), *PIN)
    assert code == 0 and "signed verdict: not_met" in out, out


def test_a_pass_says_nothing_about_the_tpm_and_the_output_says_so(tmp_path, capsys):
    """Review RR-1: K-10 and PM-1 pass on a software TPM's consistent log; only --require-met asks for the TPM. Without it
    the output names the hardware trust."""
    res = result("not_met", "untrusted", checks=[check("PM-1"), check("K-10"), check("TPM-1", "fail", "tpm")])
    path = write(tmp_path, res)
    code, out = run(capsys, path, *PIN, "--require-pass", "PM-1", "--require-pass", "K-10")
    assert code == 0 and "hardware_trust is 'untrusted', and --require-pass does not ask for the TPM" in out, out
    assert run(capsys, path, *PIN, "--require-met", "--require-pass", "PM-1", "--require-pass", "K-10")[0] == 1
    code, out = run(capsys, write(tmp_path, result()), *PIN, "--require-pass", "K-10")
    assert code == 0 and "does not ask for the TPM" not in out, out                    # physical: nothing to say


def test_text_from_the_file_is_short_in_the_output(tmp_path, capsys):
    """Review RR-3: a status, basis, state or trust from the file is shown in the requirement messages as at most 40
    characters of its repr. (The signed verdict line after them prints the verifier's own words as before.)"""
    res = result("m" * 5000, "t" * 5000, checks=[check("K-10", "x\n" * 2500), check("PM-1", "pass", "y" * 5000)])
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-met", "--require-pass", "K-10", "--require-pass", "PM-1")
    messages = out.split("; signed verdict:")[0]
    assert code == 1 and "K-10 is '" + "x\\n" * 12 + "..., not 'pass'" in messages, messages
    assert "\n" not in messages and len(messages) < 800, (len(messages), messages)


# === 2. what it refuses ================================================================================================
@pytest.mark.parametrize("state,trust", [("not_met", "physical"), ("met_on_virtual_tpm", "virtual"), ("met", "virtual"),
                                         ("met", None), (None, "physical"), ("MET", "physical"), ("met", "Physical")])
def test_require_met_needs_met_on_a_physical_tpm(tmp_path, capsys, state, trust):
    res = result(state, trust)
    if state is None:
        res["verdicts"] = {"hardware_trust": trust}
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-met")
    assert code == 1, out
    assert "--require-met" in out and "signed verdict" in out, out


@pytest.mark.parametrize("status", ["fail", "warn", "n/a", "unknown", "Pass", "pass ", "", None, True, 1])
def test_a_required_check_must_say_exactly_pass(tmp_path, capsys, status):
    code, out = run(capsys, write(tmp_path, result(checks=[check("K-10", status)])), *PIN, "--require-pass", "K-10")
    assert code == 1 and "K-10" in out, out


@pytest.mark.parametrize("basis", ["attester-reported", "runtime", "", None, "Measured", "attester-reported+measured"])
def test_a_pass_the_tpm_does_not_bind_does_not_satisfy_a_requirement(tmp_path, capsys, basis):
    """D-023: the attester's report can add a failure, never prove a pass. PM-2's basis is `attester-reported`."""
    code, out = run(capsys, write(tmp_path, result(checks=[check("PM-2", "pass", basis)])), *PIN, "--require-pass",
                    "PM-2")
    assert code == 1 and "PM-2" in out and "basis" in out, out


@pytest.mark.parametrize("checks", [[], [check("K-1")], [check("K-10"), check("K-10")],
                                    [check("K-10"), check("K-10", "fail")], [{"id": "K-10"}], ["K-10"], None,
                                    [check("k-10")], [check(" K-10")], [dict(check("K-10"), id=["K-10"])]])
def test_a_required_check_must_be_in_the_result_once(tmp_path, capsys, checks):
    res = result(checks=[])
    res["checks"] = checks if checks is not None else {"K-10": check("K-10")}   # not a list: no checks
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-pass", "K-10")
    assert code == 1 and "K-10" in out, out


def test_every_requirement_is_checked_and_named(tmp_path, capsys):
    res = result("not_met", checks=[check("PM-1", "warn"), check("K-10", "n/a")])
    code, out = run(capsys, write(tmp_path, res), *PIN, "--require-met", "--require-pass", "PM-1", "--require-pass", "K-10")
    assert code == 1
    assert "--require-met" in out and "PM-1 is 'warn'" in out and "K-10 is 'n/a'" in out, out


@pytest.mark.parametrize("value", ["", " ", "k-10", "K-10,PM-1", "K10", "K-10 ", "-K-10", "K-", "VERYLONGNAME-1",
                                   "K-1000"])
def test_a_requirement_that_names_no_check_is_unusable_input(tmp_path, capsys, value):
    """Exit 2, as an empty --challenge since KI-137: a requirement that could never be met by its spelling is a mistake
    of the caller, not a verdict."""
    code, out = run(capsys, write(tmp_path, result()), *PIN, f"--require-pass={value}")
    assert code == 2 and "--require-pass" in out, out


def test_requirements_do_not_replace_the_pinned_key_or_the_signature(tmp_path, capsys):
    path = write(tmp_path, result())
    assert run(capsys, path, "--require-met", "--require-pass", "K-10")[0] == 5                  # nothing pinned
    forged = write(tmp_path, result(), Ed25519PrivateKey.generate())
    assert run(capsys, forged, *PIN, "--require-met", "--require-pass", "K-10")[0] == 1          # another key
    expired = write(tmp_path, result(issued_at=int(time.time()) - 700, expires_at=int(time.time()) - 100))
    code, out = run(capsys, expired, *PIN, "--require-met", "--require-pass", "K-10")
    assert code == 1 and "EXPIRED" in out, out


def test_a_tampered_status_breaks_the_signature(tmp_path, capsys):
    path = write(tmp_path, result(checks=[check("K-10", "fail")]))
    signed = json.loads(Path(path).read_text())
    signed["result"]["checks"][0]["status"] = "pass"
    Path(path).write_text(json.dumps(signed))
    code, out = run(capsys, path, *PIN, "--require-pass", "K-10")
    assert code == 1 and "SIGNATURE INVALID" in out, out


# === 2b. a result without the TPM's own word on its key (D-365) =========================================================
GAPS = {"a verifier that was told to accept it": ({"attestation_key": {"proof": "missing", "enforced": False}}, "attestation_key.proof is 'missing'"),
        "a proof that does not hold": ({"attestation_key": {"proof": "failed"}}, "attestation_key.proof is 'failed'"),
        "a verifier before 0.9": ({"attestation_key": None}, "its verifier is older than 0.9"),
        "a field without its word": ({"attestation_key": {}}, "its verifier is older than 0.9"),
        "a word nobody knows": ({"attestation_key": {"proof": ["certified"]}}, "attestation_key.proof is ['certified']")}


@pytest.mark.parametrize("case", GAPS)
def test_a_result_without_the_key_proof_says_so_and_is_not_met(tmp_path, capsys, case):
    """The verifier's operator chose to accept it; whoever relies on the result did not. FAILS on 7062caf8: exit 0 and no note."""
    field, says = GAPS[case]
    path = write(tmp_path, result(**field))
    code, out = run(capsys, path, *PIN)
    assert code == 0 and f"; note: {says}" in out.replace("the result has no attestation_key.proof (its", "its") and "is in the TPM" in out, out
    code, out = run(capsys, path, *PIN, "--require-met")
    assert code == 1 and "--require-met needs a key that the TPM certified" in out and says in out, out


def test_a_certified_key_needs_no_note(tmp_path, capsys):
    for extra in ([], ["--require-met"]):
        code, out = run(capsys, write(tmp_path, result()), *PIN, *extra)
        assert code == 0 and "attestation_key" not in out and "note:" not in out, out


# === 3. the real verifier on the genuine 0.1.8 boots ===================================================================
def signed_of(vfy, vm: str) -> dict:  # noqa: F811
    """The REAL Verifier's signed answer for an honest boot of the vector `vm` (as test_bootpath_r4.honest, unsigned
    there)."""
    log_bytes = (VEC / vm / "eventlog.bin").read_bytes()
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(vm), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    sid, body = S.evidence_body(vfy, vm, log_bytes, pcrs, ima_bytes, runtime=runtime(vm))
    return vfy[1].appraise(sid, body)


def write_signed(tmp_path: Path, signed: dict, name: str) -> str:
    f = tmp_path / f"{name}.json"
    f.write_text(json.dumps(signed))
    return str(f)


def test_the_real_verifier_on_the_0_1_8_protected_boot(vfy, tmp_path, capsys):  # noqa: F811
    """K-10 and PM-1 pass; the verdict is met on a VIRTUAL TPM, so --require-met refuses it; K-11 fails (0.1.8's initrd
    measures no deployment), so a relying party that asks for the pin is refused too."""
    signed = signed_of(vfy, "tgos-0.1.8-protected")
    path, pin = write_signed(tmp_path, signed, "protected"), ["--public-key", vfy[1].public_key_b64]
    assert run(capsys, path, *pin, "--require-pass", "PM-1", "--require-pass", "K-10")[0] == 0
    code, out = run(capsys, path, *pin, "--require-met")
    assert code == 1 and "met_on_virtual_tpm" in out, out
    code, out = run(capsys, path, *pin, "--require-pass", "K-11")
    assert code == 1 and "K-11 is 'fail'" in out, out


def test_the_real_verifier_on_the_0_1_8_general_boot(vfy, tmp_path, capsys):  # noqa: F811
    """A boot without tgos.mode=protected: PM-1 warns and K-10 has nothing to compare, so the verdict itself is a no since D-330
    (until then it was met_on_virtual_tpm, and only a relying party that asked for K-10 by name was told)."""
    signed = signed_of(vfy, "tgos-0.1.8-general")
    path, pin = write_signed(tmp_path, signed, "general"), ["--public-key", vfy[1].public_key_b64]
    code, out = run(capsys, path, *pin)
    assert code == 0 and "signed verdict: not_met" in out, out
    code, out = run(capsys, path, *pin, "--require-pass", "PM-1", "--require-pass", "K-10")
    assert code == 1 and "PM-1 is 'warn'" in out and "K-10 is 'unknown'" in out, out
