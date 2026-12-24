#!/usr/bin/env python3
"""TGOS security suite - malicious attester (guest side, run as root).

Speaks the real tgos attestation protocol (POST /v1/sessions, ActivateCredential, TPM2_Quote, POST evidence) with
the machine's real TPM and the same persisted AK as the honest agent, but tampers with the evidence on purpose so
the suite can show that the verifier rejects every manipulation. It never touches the verifier's code or keys.

Usage: tamper_agent.py SCENARIO --verifier URL --out DIR [options]
Scenarios (each writes DIR/<scenario>.json with every HTTP exchange and verifier answer):
  honest                 untampered run (baseline; also saves the submitted evidence for later replay)
  replay --replay FILE   re-submit an evidence body captured in an earlier session (old session / new session)
  eventlog-data --cmdline TEXT          rewrite the PCR 8 kernel_cmdline event text, keep its digests
  eventlog-data-digest --cmdline TEXT   rewrite the text AND recompute the event digests
  forge-runtime [--claim-cmdline TEXT]  report protected-looking runtime state
  forge-vendor                          claim an AMD CPU and DMA-translated IOMMU groups (true command line kept)
  forge-handheld                        claim a handheld chassis (SMBIOS type 0x1E); everything else genuine
  mok-substitute --mok FILE             replace MokListRT with other bytes (e.g. a clean list hiding a rogue MOK)
  mok-omit                              leave MokListRT out
  reduced-pcrs --pcrs 0,1,...           quote a reduced PCR selection (correct nonce)
  foreign-ak --ak-pub F --ak-priv F     open the session with an AK from another TPM
  foreign-ek --ek-pub F --ek-cert F     open the session with the EK (+certificate) of another TPM
  prepare-session --save F              build correct evidence for a new session and save it (no submission)
  submit --body F                       submit a saved evidence body (the host controls the timing)
  export-keys                           print this TPM's EK/AK public areas (base64) for host-side MakeCredential
  activate --cred FILE                  ActivateCredential with the persisted AK; prints the secret (hex)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def _import_tgos():
    try:
        import tgos  # noqa: F401
        return
    except ImportError:
        pass
    for p in (os.environ.get("TGOS_PYTHONPATH"), "/usr/local/lib/tgos/src", "/usr/lib/tgos/src", "/usr/share/tgos/src"):
        if p and (Path(p) / "tgos").is_dir():
            sys.path.insert(0, p)
            return
    sys.exit("tgos package not found (set TGOS_PYTHONPATH)")


_import_tgos()
from tgos import __version__  # noqa: E402
from tgos.agent import agent as A  # noqa: E402
from tgos.evidence import QUOTE_PCRS, Evidence, b64, derive_nonce, runtime_to_dict, unb64  # noqa: E402
from tgos.status import collectors  # noqa: E402

LOG: list[dict] = []


def post(url: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - lab verifier
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"error": body.decode(errors="replace")}


def record(step: str, status: int | None = None, response: dict | None = None, **extra) -> None:
    entry = {"step": step, "http_status": status}
    if response is not None:
        if "result" in response:  # keep the signed result whole (the host verifies its signature)
            entry["response"] = response
            r = response["result"]
            entry["verdict"] = r["verdicts"]["eac_linux_v2_platform_requirements"]
            entry["quote"] = r.get("quote")
            entry["failing_checks"] = sorted(c["id"] for c in r["checks"] if c["status"] == "fail")
        else:
            entry["response"] = response
    entry.update(extra)
    LOG.append(entry)
    print(f"[tamper] {step}: HTTP {status} " + (json.dumps(entry.get("verdict") or response)[:300] if response else ""),
          file=sys.stderr)


def tpm(args: list[str], w: Path, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ, TPM2TOOLS_TCTI=os.environ.get("TPM2TOOLS_TCTI", "device:/dev/tpmrm0"))
    p = subprocess.run(args, cwd=w, capture_output=True, env=env, timeout=120)
    if check and p.returncode != 0:
        raise A.AgentError(f"{' '.join(args)} failed: {p.stderr.decode(errors='replace').strip()}")
    return p


def under_ek(w: Path, *args: str) -> subprocess.CompletedProcess:
    """One TPM command that the EK's policy has to allow. Its session never stays in the TPM, whatever happens."""
    tpm(["tpm2_startauthsession", "--policy-session", "-S", "s.ctx"], w)
    try:
        tpm(["tpm2_policysecret", "-S", "s.ctx", "-c", "e"], w)
        return tpm([*args, "-P", "session:s.ctx"], w, check=False)
    finally:
        tpm(["tpm2_flushcontext", "s.ctx"], w, check=False)


def open_session(verifier: str, ek_pub: bytes, ek_cert: bytes | None, ak_pub: bytes, label: str,
                 w: Path | None = None) -> dict | None:
    """With `w` (this TPM's own certificate) the issuing certificates that the TPM stores are sent too, as the real
    agent does: those of Intel's firmware TPM exist nowhere else. Never with another TPM's certificate."""
    chain = A.read_ek_chain(w) if w else []
    status, sess = post(f"{verifier}/v1/sessions", {"ek_public": b64(ek_pub), "ek_certificate": b64(ek_cert),
                                                     "ek_chain": [b64(c) for c in chain], "ak_public": b64(ak_pub)})
    record(f"{label}: create session", status, {k: v for k, v in sess.items() if k not in ("credential", "key_challenges")})
    return sess if status == 200 else None


def quote_sel(w: Path, nonce: bytes, pcrs: tuple[int, ...]) -> tuple[bytes, bytes, dict]:
    sel = "sha256:" + ",".join(map(str, pcrs))
    import yaml
    out = tpm(["tpm2_quote", "-c", "ak.ctx", "-l", sel, "-q", nonce.hex(), "-m", "quote.msg", "-s", "quote.sig",
               "-o", "quote.pcrs", "-g", "sha256"], w).stdout
    doc = yaml.safe_load(out.decode())
    vals = {bank: {int(k): int(v).to_bytes(32 if bank == "sha256" else 20, "big") for k, v in d.items()}
            for bank, d in (doc.get("pcrs") or {}).items()}
    return (w / "quote.msg").read_bytes(), (w / "quote.sig").read_bytes(), vals


def mok_variables() -> dict[str, bytes]:
    out = {}
    for name in ("MokListRT", "MokListXRT", "MokListTrustedRT", "SbatLevelRT"):
        p = Path(collectors.MOK_DIR) / name
        if p.exists():
            out[name] = p.read_bytes()
    return out


def key_proof(w: Path, sess: dict) -> list | None:
    """The TPM's own statement about the AK, as the real agent sends it (D-365). None with a TGOS or a verifier before 0.9."""
    asked = A.key_challenges(sess) if hasattr(A, "key_challenges") else None
    return None if asked is None else A.prove_key(w, asked)


def build_evidence(w: Path, sid: str, ek_pub: bytes, ek_cert: bytes | None, ak_pub: bytes, nonce: bytes,
                   pcrs: tuple[int, ...] = QUOTE_PCRS) -> Evidence:
    msg, sig, vals = quote_sel(w, nonce, pcrs)
    ima_log = A.read_ima_log()                                                      # after the quote, like the real agent (IMA boot_aggregate seal)
    pcr11 = {"pcr11_log": A.systemd_log.read()} if hasattr(A, "systemd_log") else {}       # and the record of PCR 11, without which K-5 and IO-1 do not pass (D-331). Not before 0.1.9
    return Evidence(session_id=sid, ek_public=ek_pub, ek_certificate=ek_cert, ak_public=ak_pub,
                    quote_message=msg, quote_signature=sig, quoted_pcrs=vals,
                    event_log=Path(collectors.EVENTLOG).read_bytes(), uefi_variables=mok_variables(),
                    runtime=runtime_to_dict(collectors.collect_runtime()),
                    agent={"name": "tgos-suite-tamper-agent", "version": __version__, "time": int(time.time())},
                    ima_log=ima_log, **pcr11)


def honest_round(verifier: str, w: Path, label: str, mutate=None, pcrs: tuple[int, ...] = QUOTE_PCRS,
                 out: Path | None = None) -> tuple[int, dict, dict]:
    """One protocol round with the real TPM; `mutate(evidence_dict)` tampers with the body before submission."""
    ek_pub, ek_cert, ak_pub = A.prepare_keys(w)
    sess = open_session(verifier, ek_pub, ek_cert, ak_pub, label, w)
    if sess is None:
        return 0, {}, {}
    secret = A.activate(w, unb64(sess["credential"]))
    proof = key_proof(w, sess)
    nonce = derive_nonce(sess["session_id"], secret)
    ev = build_evidence(w, sess["session_id"], ek_pub, ek_cert, ak_pub, nonce, pcrs)
    ev.key_proof = proof
    body = json.loads(ev.to_json())
    if mutate:
        mutate(body)
    if out:
        (out / f"evidence-{label}.json").write_text(json.dumps(body))
    status, res = post(f"{verifier}/v1/sessions/{sess['session_id']}/evidence", body)
    record(f"{label}: submit evidence", status, res, nonce=nonce.hex(), session_id=sess["session_id"])
    return status, res, body


# --- event-log rewriting --------------------------------------------------------------------------------------
HASHES = {0x0004: "sha1", 0x000B: "sha256", 0x000C: "sha384", 0x000D: "sha512"}


def rewrite_cmdline_event(raw: bytes, new_cmdline: str, recompute: bool) -> tuple[bytes, dict]:
    """Replace the text of the (last) PCR 8 EV_IPL 'kernel_cmdline: ' event. Returns (new log, info)."""
    size = struct.unpack_from("<I", raw, 28)[0]
    spec = raw[32:32 + size]
    nalg = struct.unpack_from("<I", spec, 24)[0]
    sizes = {}
    for i in range(nalg):
        alg, dsz = struct.unpack_from("<HH", spec, 28 + 4 * i)
        sizes[alg] = dsz
    pos, events = 32 + size, []
    while pos + 12 <= len(raw):
        pcr, etype, count = struct.unpack_from("<III", raw, pos)
        if pcr == 0xFFFFFFFF or count == 0:
            break
        p, digests = pos + 12, []
        for _ in range(count):
            alg = struct.unpack_from("<H", raw, p)[0]
            digests.append((alg, raw[p + 2:p + 2 + sizes[alg]]))
            p += 2 + sizes[alg]
        esize = struct.unpack_from("<I", raw, p)[0]
        events.append((pos, p + 4 + esize, pcr, etype, digests, raw[p + 4:p + 4 + esize]))
        pos = p + 4 + esize
    target = [e for e in events if e[2] == 8 and e[3] == 0x0D and e[5].startswith(b"kernel_cmdline: ")]
    if not target:
        raise ValueError("no kernel_cmdline event in PCR 8")
    start, end, pcr, etype, digests, data = target[-1]
    prefix = b"kernel_cmdline: "
    old_text = data.rstrip(b"\x00")[len(prefix):]
    image = old_text.split(b" ", 1)[0]
    nul = data.endswith(b"\x00")
    new_text = image + b" " + new_cmdline.encode()
    new_data = prefix + new_text + (b"\x00" if nul else b"")
    # How did GRUB hash it? (text after the prefix, with or without the NUL) - reproduce exactly for the forgery.
    with_nul = any(hashlib.new(HASHES[a], old_text + b"\x00").digest() == d for a, d in digests if a in HASHES)
    if recompute:
        payload = new_text + (b"\x00" if with_nul else b"")
        digests = [(a, hashlib.new(HASHES[a], payload).digest()) for a, _ in digests]
    rec = struct.pack("<III", pcr, etype, len(digests))
    for a, d in digests:
        rec += struct.pack("<H", a) + d
    rec += struct.pack("<I", len(new_data)) + new_data
    info = {"old_cmdline": old_text.decode(errors="replace"), "new_cmdline": new_text.decode(errors="replace"),
            "digests_recomputed": recompute, "digest_covers_nul": with_nul}
    return raw[:start] + rec + raw[end:], info


# --- scenarios ------------------------------------------------------------------------------------------------
def sc_honest(a, w, out):
    honest_round(a.verifier, w, "honest", out=out)


def sc_replay(a, w, out):
    old = json.loads(Path(a.replay).read_text())
    old_sid = old["session_id"]
    status, res = post(f"{a.verifier}/v1/sessions/{old_sid}/evidence", old)
    record("replay A: old evidence to its own (already used) session", status, res, session_id=old_sid)
    ek_pub, ek_cert, ak_pub = A.prepare_keys(w)
    for label, rewrite in (("replay B: old evidence (old session_id inside) to a NEW session", False),
                           ("replay C: old evidence with session_id rewritten to a NEW session", True)):
        sess = open_session(a.verifier, ek_pub, ek_cert, ak_pub, label, w)
        if sess is None:
            continue
        body = dict(old)
        if rewrite:
            body["session_id"] = sess["session_id"]
        status, res = post(f"{a.verifier}/v1/sessions/{sess['session_id']}/evidence", body)
        record(label, status, res, session_id=sess["session_id"], replayed_from=old_sid)


PROTECTED_LOOKING_RUNTIME = {"lockdown": "integrity", "sig_enforce": True, "kexec_load_disabled": 1, "iommu_groups": 6,
                             "iommu_domain_types": ["DMA"] * 6, "dmar_or_ivrs_present": True, "ptrace_scope": 2,
                             "unprivileged_bpf_disabled": 1, "kptr_restrict": 1, "perf_event_paranoid": 3}


def sc_eventlog(a, w, out, recompute: bool):
    info = {}

    def mutate(body):
        raw = base64.b64decode(body["event_log"])
        new, i = rewrite_cmdline_event(raw, a.cmdline, recompute)
        info.update(i)
        body["event_log"] = base64.b64encode(new).decode()
        # A real attacker also lies about everything attester-reported, so only TPM-bound evidence can catch it.
        body["runtime"].update(PROTECTED_LOOKING_RUNTIME)
        body["runtime"]["proc_cmdline"] = i["new_cmdline"].split(" ", 1)[1]
    honest_round(a.verifier, w, a.scenario, mutate=mutate, out=out)
    LOG[-1]["tamper"] = dict(info, forged_runtime=True)


def sc_forge_runtime(a, w, out):
    def mutate(body):
        body["runtime"].update(PROTECTED_LOOKING_RUNTIME)
        if a.claim_cmdline:
            body["runtime"]["proc_cmdline"] = a.claim_cmdline
    honest_round(a.verifier, w, a.scenario, mutate=mutate, out=out)
    LOG[-1]["tamper"] = {"forged_runtime": True, "claimed_proc_cmdline": a.claim_cmdline}


FORGED_AMD_IOMMU = {"cpu_vendor": "AuthenticAMD", "iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6,
                    "iommu_group_devices": [], "dmar_or_ivrs_present": True}


def sc_forge_vendor(a, w, out):
    """Only the CPU vendor and the IOMMU runtime facts are lies; /proc/cmdline and everything TPM-bound are genuine."""
    def mutate(body):
        body["runtime"].update(FORGED_AMD_IOMMU)
    honest_round(a.verifier, w, a.scenario, mutate=mutate, out=out)
    LOG[-1]["tamper"] = {"forged_runtime": FORGED_AMD_IOMMU, "real_cpu_vendor": collectors.collect_runtime().cpu_vendor}


def sc_forge_handheld(a, w, out):
    """Only the SMBIOS chassis type is a lie (0x1E = tablet): the IOMMU requirement has a handheld exemption."""
    def mutate(body):
        body["runtime"]["chassis_type"] = 0x1E
    honest_round(a.verifier, w, a.scenario, mutate=mutate, out=out)
    LOG[-1]["tamper"] = {"forged_runtime": {"chassis_type": 0x1E},
                         "real_chassis_type": collectors.collect_runtime().chassis_type}


def sc_mok_substitute(a, w, out):
    sub = Path(a.mok).read_bytes()

    def mutate(body):
        body["uefi_variables"]["MokListRT"] = base64.b64encode(sub).decode()
    honest_round(a.verifier, w, a.scenario, mutate=mutate, out=out)
    real = mok_variables().get("MokListRT", b"")
    LOG[-1]["tamper"] = {"real_moklistrt_sha256": hashlib.sha256(real).hexdigest(),
                         "submitted_moklistrt_sha256": hashlib.sha256(sub).hexdigest()}


def sc_mok_omit(a, w, out):
    honest_round(a.verifier, w, a.scenario, mutate=lambda body: body["uefi_variables"].pop("MokListRT", None), out=out)


def sc_reduced_pcrs(a, w, out):
    pcrs = tuple(int(x) for x in a.pcrs.split(","))
    honest_round(a.verifier, w, a.scenario, pcrs=pcrs, out=out)
    LOG[-1]["tamper"] = {"quoted_pcrs": list(pcrs)}


def sc_foreign_ak(a, w, out):
    ek_pub, ek_cert, ak_pub = A.prepare_keys(w)
    f_pub, f_priv = Path(a.ak_pub).read_bytes(), Path(a.ak_priv).read_bytes()
    sess = open_session(a.verifier, ek_pub, ek_cert, f_pub, "foreign AK", w)
    if sess is None:
        return
    (w / "f.pub").write_bytes(f_pub)
    (w / "f.priv").write_bytes(f_priv)
    (w / "cred.blob").write_bytes(unb64(sess["credential"]))
    p = under_ek(w, "tpm2_load", "-C", "ek.ctx", "-u", "f.pub", "-r", "f.priv", "-c", "f.ctx")
    record("foreign AK: load the other TPM's AK private blob under this TPM's EK", None, None,
           rc=p.returncode, stderr=p.stderr.decode(errors="replace").strip()[-400:])
    p = under_ek(w, "tpm2_activatecredential", "-c", "ak.ctx", "-C", "ek.ctx", "-i", "cred.blob", "-o", "secret.bin")
    record("foreign AK: ActivateCredential with this TPM's own AK instead", None, None,
           rc=p.returncode, stderr=p.stderr.decode(errors="replace").strip()[-400:])
    # Without the secret the nonce is unknown: guess one and submit a quote signed by the local AK, once declaring
    # the session's (foreign) AK and once declaring the local AK (in a fresh session, sessions are single-use).
    nonce = derive_nonce(sess["session_id"], secrets.token_bytes(32))
    ev = build_evidence(w, sess["session_id"], ek_pub, ek_cert, f_pub, nonce)
    status, res = post(f"{a.verifier}/v1/sessions/{sess['session_id']}/evidence", json.loads(ev.to_json()))
    record("foreign AK: submit a local-AK quote (guessed nonce) declaring the session's foreign AK", status, res)
    sess = open_session(a.verifier, ek_pub, ek_cert, f_pub, "foreign AK, second session", w)
    if sess is None:
        return
    nonce = derive_nonce(sess["session_id"], secrets.token_bytes(32))
    ev = build_evidence(w, sess["session_id"], ek_pub, ek_cert, ak_pub, nonce)
    status, res = post(f"{a.verifier}/v1/sessions/{sess['session_id']}/evidence", json.loads(ev.to_json()))
    record("foreign AK: submit a local-AK quote (guessed nonce) declaring the local AK", status, res)


def sc_foreign_ek(a, w, out):
    _, _, ak_pub = A.prepare_keys(w)
    f_ek, f_cert = Path(a.ek_pub).read_bytes(), Path(a.ek_cert).read_bytes()
    sess = open_session(a.verifier, f_ek, f_cert, ak_pub, "foreign EK")
    if sess is None:
        return
    (w / "cred.blob").write_bytes(unb64(sess["credential"]))
    p = under_ek(w, "tpm2_activatecredential", "-c", "ak.ctx", "-C", "ek.ctx", "-i", "cred.blob", "-o", "secret.bin")
    record("foreign EK: ActivateCredential of a credential made for the other TPM's EK", None, None,
           rc=p.returncode, stderr=p.stderr.decode(errors="replace").strip()[-400:])
    nonce = derive_nonce(sess["session_id"], secrets.token_bytes(32))
    ev = build_evidence(w, sess["session_id"], f_ek, f_cert, ak_pub, nonce)
    status, res = post(f"{a.verifier}/v1/sessions/{sess['session_id']}/evidence", json.loads(ev.to_json()))
    record("foreign EK: submit quote with a guessed nonce", status, res)


def sc_prepare_session(a, w, out):
    """Build correct evidence for a fresh session and save it WITHOUT submitting (the host decides when)."""
    ek_pub, ek_cert, ak_pub = A.prepare_keys(w)
    sess = open_session(a.verifier, ek_pub, ek_cert, ak_pub, "prepared session", w)
    if sess is None:
        return
    secret = A.activate(w, unb64(sess["credential"]))
    proof = key_proof(w, sess)
    ev = build_evidence(w, sess["session_id"], ek_pub, ek_cert, ak_pub, derive_nonce(sess["session_id"], secret))
    ev.key_proof = proof
    Path(a.save).write_text(ev.to_json())
    record("prepared session: correct evidence built and saved, not submitted", None, None,
           session_id=sess["session_id"], expires_in=sess.get("expires_in"), saved=a.save)


def sc_submit(a, w, out):
    body = json.loads(Path(a.body).read_text())
    status, res = post(f"{a.verifier}/v1/sessions/{body['session_id']}/evidence", body)
    record("submit saved evidence", status, res, session_id=body["session_id"])


def sc_export_keys(a, w, out):
    ek_pub, ek_cert, ak_pub = A.prepare_keys(w)
    print(json.dumps({"ek_public": b64(ek_pub), "ek_certificate": b64(ek_cert), "ak_public": b64(ak_pub)}))


def sc_activate(a, w, out):
    A.prepare_keys(w)
    try:
        secret = A.activate(w, Path(a.cred).read_bytes())
        print(json.dumps({"ok": True, "secret": secret.hex()}))
    except A.AgentError as exc:
        print(json.dumps({"ok": False, "error": str(exc)[-400:]}))


SCENARIOS = {"honest": sc_honest, "replay": sc_replay,
             "eventlog-data": lambda a, w, o: sc_eventlog(a, w, o, False),
             "eventlog-data-digest": lambda a, w, o: sc_eventlog(a, w, o, True),
             "forge-runtime": sc_forge_runtime, "forge-vendor": sc_forge_vendor, "forge-handheld": sc_forge_handheld,
             "mok-substitute": sc_mok_substitute, "mok-omit": sc_mok_omit,
             "reduced-pcrs": sc_reduced_pcrs, "foreign-ak": sc_foreign_ak, "foreign-ek": sc_foreign_ek,
             "prepare-session": sc_prepare_session, "submit": sc_submit, "export-keys": sc_export_keys,
             "activate": sc_activate}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("scenario", choices=sorted(SCENARIOS))
    p.add_argument("--verifier", default="http://10.0.2.2:8080")
    p.add_argument("--out", default="/var/tmp/tgos-suite/out")
    for opt in ("--replay", "--cmdline", "--claim-cmdline", "--mok", "--pcrs", "--ak-pub", "--ak-priv", "--ek-pub",
                "--ek-cert", "--cred", "--save", "--body"):
        p.add_argument(opt)
    a = p.parse_args()
    a.verifier = a.verifier.rstrip("/")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tgos-tamper-") as tmp:
        try:
            SCENARIOS[a.scenario](a, Path(tmp), out)
        except Exception as exc:  # report harness/TPM errors as data, the host decides what they mean
            record("exception", None, None, error=f"{type(exc).__name__}: {exc}"[-800:])
    if a.scenario not in ("export-keys", "activate"):
        (out / f"{a.scenario}.json").write_text(json.dumps({"scenario": a.scenario, "steps": LOG}, indent=1))
        print(json.dumps({"scenario": a.scenario, "steps": LOG}))


if __name__ == "__main__":
    main()
