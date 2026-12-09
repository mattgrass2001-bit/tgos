#!/usr/bin/env python3
"""Skeptic D4BP-3, client side: N evidence uploads at the same time, each with an over-long measured kernel line, against a `tgos verifier`
that lab/verifier-start.sh itself started (own unit, port and state; every option at its default, so --qualified-signer-check=enforce).

ATTACKER=untrusted  software keys only (tests/test_protocol_hardening.QNTPM), an EK certificate from a CA the verifier does NOT know: what any
                    client on the network can make without a TPM. The session is still created and the evidence still appraised.
Own code for the crafted log; nothing in src/ or tests/ is changed.  VIRTUAL/simulated TPM throughout.
Usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B s3_oom_client.py PORT MIB N_CONCURRENT"""
import base64, json, sys, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path
import test_ima_seal as S
import test_protocol_hardening as ph
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS, derive_nonce

PORT, MIB, N = int(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
URL, VM = f"http://127.0.0.1:{PORT}", "tgos-dev-protected"
b64 = lambda b: base64.b64encode(b).decode()                                                    # noqa: E731


def post(path, raw, timeout=400):
    req = urllib.request.Request(URL + path, raw, {"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read()), time.time() - t
    except urllib.error.HTTPError as exc:
        return exc.code, {"error": exc.read()[:160].decode("utf-8", "replace")}, time.time() - t
    except OSError as exc:
        return "connection lost", {"error": type(exc).__name__}, time.time() - t


raw, edits = S.raw_log(VM), {}
pad = "a " * int(MIB * 2**20 / 2)
for e in tcg.parse(raw).by_pcr(8):
    text = e.data.rstrip(b"\0").decode()
    if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
        prefix, rest = text.split(": ", 1)
        new = rest + " " + pad.rstrip()
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, f"{prefix}: {new}".encode() + b"\0", new.encode())
log = S.rewrite(raw, edits)
ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(VM), S.aggregate(log))
pcrs = S.quoted_pcrs(VM)
pcrs.update({p: v for p, v in tcg.parse(log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
tpm = ph.QNTPM(Path(tempfile.mkdtemp(prefix="sk4bp-")) / "tpm")


def session():
    code, sess, _ = post("/v1/sessions", json.dumps({"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public), "ek_chain": [],
                                                     "ek_certificate": b64(tpm.ek_cert_der)}).encode())
    assert code == 200, (code, sess)
    return sess


bystander = session()
jobs = []
for _ in range(N):
    sess = session()
    nonce = derive_nonce(sess["session_id"], tpm.activate_credential(base64.b64decode(sess["credential"])))
    jobs.append((sess, json.dumps(ph.body(tpm, sess["session_id"], nonce, VM, log_bytes=log, pcrs=pcrs, ima_bytes=ima_bytes)).encode()))
cert = jobs[0][0]["ek_certificate"]
print(f"attacker: EK chain ok={cert['ok']} {cert['problems'][:1]}; {N} evidence bod{'y' if N == 1 else 'ies at the same time'} of "
      f"{len(jobs[0][1]) / 2**20:.1f} MiB (limit 32), measured line {MIB} MiB", flush=True)
out = [None] * N


def send(i):
    out[i] = post(f"/v1/sessions/{jobs[i][0]['session_id']}/evidence", jobs[i][1])


threads = [threading.Thread(target=send, args=(i,)) for i in range(N)]
[t.start() for t in threads]; [t.join() for t in threads]
for i, (code, doc, dt) in enumerate(out):
    v = doc["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] if "result" in doc else doc
    print(f"  upload {i + 1}: {code} after {dt:.1f} s: {v}", flush=True)
time.sleep(4)
code, doc, _ = post(f"/v1/sessions/{bystander['session_id']}/evidence", b"{}")
print(f"  another client's open session afterwards: {code} {doc}", flush=True)
