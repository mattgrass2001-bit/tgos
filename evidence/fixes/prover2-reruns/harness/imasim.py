"""Prover helper: give every reviewer attack its BEST shot under the IMA boot_aggregate seal (review eventlog-1 fix).

Since the fix, PCR 10 is quoted and the verifier derives it only from the replay of the submitted IMA list, whose first
entry (boot_aggregate) must equal H(replayed PCR 0..9). A reviewer harness that sends no IMA list therefore gets
'no-ima-evidence' (remote: every measured row UNKNOWN) - a trivial not_met that proves nothing about the other fixes.
So the harnesses are patched to behave like a real TPM + kernel:
  * the IMA list starts with boot_aggregate = SHA-256(PCR 0..9 when the kernel started) and the TPM's PCR 10 is its replay;
  * PRE-boot scenarios (the platform really booted that way): kernel-start PCRs = the replay of the submitted log, so the
    seal is 'ok' and the attack is judged purely on the policy fixes;
  * POST-boot scenarios (root extended PCRs after the kernel started): kernel-start PCRs = the boot-time log, set with
    `with imasim.post_boot(boot_log_or_pcrs):`.
STRATEGY (attacker's choice for the submitted list; the TPM's PCR 10 is always the honest chain):
  honest  submit the real list          none  submit no list
  forged  submit a list whose boot_aggregate matches the SUBMITTED log (not the TPM's PCR 10)
"""
from __future__ import annotations

import contextlib
import hashlib
import struct
import sys
from pathlib import Path

REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/"
            "9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))
from tgos.eventlog import ima, tcg  # noqa: E402

VEC = REPO / "tests" / "vectors"
STRATEGY = "honest"
BOOT: dict[int, bytes] | None = None          # kernel-start PCRs for post-boot scenarios
STATS = {"honest": 0, "none": 0, "forged": 0, "real-list": 0, "synthetic-list": 0, "post-boot": 0}


def _entry(pcr: int, tdata: bytes, template: str = "ima-ng") -> bytes:
    return (struct.pack("<I", pcr) + hashlib.sha1(tdata).digest() + struct.pack("<I", len(template)) + template.encode()
            + struct.pack("<I", len(tdata)) + tdata)


def _ng(algo: str, digest: bytes, name: str) -> bytes:
    return b"".join(struct.pack("<I", len(f)) + f for f in ((algo + ":").encode() + b"\x00" + digest, name.encode() + b"\x00"))


def synthetic(boot_pcrs: dict[int, bytes], files=("/usr/lib/systemd/systemd", "/usr/bin/bash", "/usr/bin/tgos")) -> bytes:
    agg = hashlib.sha256(b"".join(boot_pcrs[p] for p in range(10))).digest()
    out = _entry(10, _ng("sha256", agg, "boot_aggregate"))
    for f in files:
        out += _entry(10, _ng("sha256", hashlib.sha256(f.encode()).digest(), f))
    return out


_GENUINE: dict[str, dict[int, bytes]] = {}


def _genuine(vm: str) -> dict[int, bytes]:
    if vm not in _GENUINE:
        _GENUINE[vm] = tcg.parse((VEC / vm / "eventlog.bin").read_bytes()).replay("sha256")
    return _GENUINE[vm]


def honest_list(boot_pcrs: dict[int, bytes]) -> bytes:
    """The real ima.bin of a genuine vector when the kernel-start PCRs are that vector's, else a synthetic list."""
    for vm in ("fc45-generic", "fc45-uki"):
        g = _genuine(vm)
        if all(g[p] == boot_pcrs.get(p) for p in range(10)):
            STATS["real-list"] += 1
            return (VEC / vm / "ima.bin").read_bytes()
    STATS["synthetic-list"] += 1
    return synthetic(boot_pcrs)


def pcr10(ima_bytes: bytes | None) -> bytes:
    return ima.parse(ima_bytes).replay_prefixes("sha256", 10)[-1] if ima_bytes else bytes(32)


def tpm_and_submission(tpm_pcrs: dict[int, bytes], submitted_log: bytes | None = None) -> tuple[dict[int, bytes], bytes | None]:
    """(TPM PCR values with PCR 10 set as a real kernel would have left it, IMA list the attester submits)."""
    boot = BOOT if BOOT is not None else tpm_pcrs
    if BOOT is not None:
        STATS["post-boot"] += 1
    real = honest_list(boot)
    pcrs = dict(tpm_pcrs)
    pcrs[10] = pcr10(real)
    STATS[STRATEGY] += 1
    if STRATEGY == "none":
        return pcrs, None
    if STRATEGY == "forged":
        sub = tcg.parse(submitted_log).replay("sha256") if submitted_log else tpm_pcrs
        return pcrs, synthetic(sub)
    return pcrs, real


@contextlib.contextmanager
def post_boot(boot):
    """Kernel-start state for a post-boot attack: raw event-log bytes or a PCR dict."""
    global BOOT
    saved = BOOT
    BOOT = tcg.parse(bytes(boot)).replay("sha256") if isinstance(boot, (bytes, bytearray)) else dict(boot)
    try:
        yield
    finally:
        BOOT = saved


@contextlib.contextmanager
def strategy(name: str):
    global STRATEGY
    saved, STRATEGY = STRATEGY, name
    try:
        yield
    finally:
        STRATEGY = saved


# --- harness patches ------------------------------------------------------------------------------------------------
def install_vsoft(vs) -> None:
    """softtpm.py / vsoft.py / vsoft_copy.py / softtpm_copy.py (identical copies): evidence_body() gains the IMA list."""
    import json

    def evidence_body(tpm, sid, secret, log_bytes, runtime, mok=None, pcr_state=None, nonce=None):
        pcrs = pcr_state or tcg.parse(log_bytes).replay("sha256")
        pcrs, ima_log = tpm_and_submission(pcrs, log_bytes)
        nonce = nonce if nonce is not None else vs.derive_nonce(sid, secret)
        msg, sig = tpm.quote(nonce, pcrs)
        ev = vs.Evidence(session_id=sid, ek_public=tpm.ek_pub_blob, ek_certificate=None, ak_public=tpm.ak_pub_blob,
                         quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": {p: pcrs[p] for p in vs.QUOTE_PCRS}},
                         event_log=log_bytes, uefi_variables=mok if mok is not None else vs.mok_vars(), runtime=runtime,
                         agent={"name": "softtpm-experiment"}, ima_log=ima_log)
        return json.loads(ev.to_json())
    vs.evidence_body = evidence_body
    orig_summary = getattr(vs, "summary", None)
    if orig_summary is not None:
        def summary(signed, ids=()):
            out = orig_summary(signed, ids)
            out["seal"] = (signed["result"]["boot"].get("boot_seal") or {}).get("state")
            return out
        vs.summary = summary
    vs.IMASIM = True


def install_harness(H) -> None:
    """review/harness.py: tpm_pcrs(events, extends) separates boot events from post-boot extends - use that split."""
    import base64
    import json
    import tempfile
    orig_tpm_pcrs = H.tpm_pcrs
    boot_of = {}

    def tpm_pcrs(events, extends=()):
        banks = orig_tpm_pcrs(events, extends)
        boot_of[id(banks)] = (banks, orig_tpm_pcrs(events, ())["sha256"] if extends else None)
        return banks

    def appraise(event_log, banks, uefi_vars, runtime, physical=False):
        store = H.ekcert.TrustStore()
        store.add_file(H.VEC / "lab-swtpm-ca-root.pem", "virtual", "lab-root")
        store.add_file(H.VEC / "lab-swtpm-ca-issuer.pem", "virtual", as_intermediate=True)
        v = H.Verifier(store, H.WellKnownKeys.load(), Path(tempfile.mkdtemp(prefix="tgos-review-")))
        b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
        ekpub = (H.VM / "ek.pub").read_bytes()
        sess = v.create_session({"ek_public": b64(ekpub), "ek_certificate": b64((H.VM / "ek-rsa-cert.der").read_bytes()),
                                 "ak_public": b64(H.ak_public())})
        sid = sess["session_id"]
        if physical:
            v.sessions[sid].ek_result.trust = "physical"
        secret = v.sessions[sid].secret
        rec = boot_of.get(id(banks))
        boot = rec[1] if rec and rec[0] is banks else None
        ctx = post_boot(boot) if boot is not None else contextlib.nullcontext()
        with ctx:
            pcrs, ima_log = tpm_and_submission(dict(banks["sha256"]), event_log)
        msg, sig = H.tpm_quote(H.derive_nonce(sid, secret), pcrs)
        ev = H.Evidence(session_id=sid, ek_public=ekpub, ak_public=H.ak_public(), quote_message=msg, quote_signature=sig,
                        quoted_pcrs={"sha256": {p: pcrs[p] for p in H.QUOTE_PCRS}}, event_log=event_log,
                        uefi_variables=uefi_vars, runtime=runtime, ima_log=ima_log)
        return v.appraise(sid, json.loads(ev.to_json()))["result"]
    H.tpm_pcrs = tpm_pcrs
    H.appraise = appraise
    H.IMASIM = True


def summary_line() -> str:
    return "imasim: " + ", ".join(f"{k}={v}" for k, v in STATS.items())
