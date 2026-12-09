#!/usr/bin/env python3
"""ONE evidence upload (below the 32 MiB limit) against `tgos verifier` run exactly like lab/verifier-start.sh runs it
(systemd-run, MemoryMax=2G, MemorySwapMax=0, Restart=on-failure), own unit, port and state; the client holds a TPM the verifier
trusts (simulated, VIRTUAL anchor) and extends an 11 MiB "kernel line" into PCR 8 the way GRUB logs one.
Usage: PYTHONPATH=<tree>/src p6b_one_request_oom.py <tree> [MiB]"""
import json, subprocess, sys, time, urllib.error, urllib.request
import base64
from pathlib import Path
import h
S, tcg, ima = h.S, h.tcg, h.ima
tree, mib = Path(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 11
PORT, UNIT, STATE = 8093, "tgos-verifier-d4bp", "/srv/tgos-lab/verifier-r4b-d4bp"
URL = f"http://127.0.0.1:{PORT}"


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout.strip()


tpm, _ = h.harness()
sh("systemctl", "stop", UNIT + ".service"); sh("systemctl", "reset-failed", UNIT + ".service")
subprocess.run(["systemd-run", "--quiet", f"--unit={UNIT}", f"--property=WorkingDirectory={tree}", f"--setenv=PYTHONPATH={tree}/src",
                "--setenv=PYTHONDONTWRITEBYTECODE=1", "--property=MemoryMax=2G", "--property=MemorySwapMax=0", "--property=Restart=on-failure",
                "--property=RestartSec=2", "python3", "-m", "tgos", "verifier", "--host", "127.0.0.1", "--port", str(PORT), "--state", STATE,
                "--qualified-signer-check", "report", "--trust-virtual", str(tpm.ca_path)], check=True)
for _ in range(60):
    try:
        urllib.request.urlopen(URL + "/healthz", timeout=2).read(); break
    except OSError:
        time.sleep(.3)


def post(path, obj):
    req = urllib.request.Request(URL + path, json.dumps(obj).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


raw, edits = S.raw_log(h.VM), {}
pad = " ".join(["a"] * int(mib * 2**20 / 2))
for e in tcg.parse(raw).by_pcr(8):
    text = e.data.rstrip(b"\x00").decode()
    if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
        prefix, rest = text.split(": ", 1)
        new = rest + " " + pad
        edits[e.index] = S.tcg_event(8, tcg.EV_IPL, f"{prefix}: {new}".encode() + b"\x00", new.encode())
log_bytes = S.rewrite(raw, edits)
ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(h.VM), S.aggregate(log_bytes))
pcrs = S.quoted_pcrs(h.VM)
pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in h.REQUIRED_BOUND_PCRS})
pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
b64 = lambda b: base64.b64encode(b).decode()
sess = post("/v1/sessions", {"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public), "ek_certificate": b64(tpm.ek_cert_der)})
bystander = post("/v1/sessions", {"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public), "ek_certificate": b64(tpm.ek_cert_der)})
secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
msg, sig = tpm.quote(S.derive_nonce(sess["session_id"], secret), pcrs, S.QUOTE_PCRS)
ev = S.Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der, ak_public=tpm.ak_public,
                quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": {p: pcrs[p] for p in S.QUOTE_PCRS}}, event_log=log_bytes,
                uefi_variables={n: (S.VEC / h.VM / "mok" / n).read_bytes() for n in S.MOK_NAMES}, runtime={}, ima_log=ima_bytes)
body = ev.to_json().encode()
t = time.time()
try:
    req = urllib.request.Request(f"{URL}/v1/sessions/{sess['session_id']}/evidence", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        out = f"HTTP {r.status}: signed result, " + json.loads(r.read())["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
except urllib.error.HTTPError as exc:
    out = f"HTTP {exc.code}: {exc.read()[:200]!r}"
except OSError as exc:
    out = f"connection lost: {exc!r}"
print(f"one evidence body of {len(body) / 2**20:.1f} MiB -> {out} after {time.time() - t:.1f} s")
time.sleep(4)
print("unit:", sh("systemctl", "show", UNIT + ".service", "-p", "NRestarts,MemoryPeak,ActiveState").replace("\n", " "))
print("journal:", " | ".join(l.split(": ", 1)[-1] for l in sh("journalctl", "-u", UNIT + ".service", "-n", "40", "-o", "short", "--no-pager",
                                                                "--since", f"@{int(t) - 2}").splitlines() if "oom" in l.lower() or "Killed" in l or "Scheduled restart" in l)[:400] or "no OOM")
try:
    post(f"/v1/sessions/{bystander['session_id']}/evidence", {})
except urllib.error.HTTPError as exc:
    print("another client's open session afterwards:", exc.read()[:110].decode())
except OSError as exc:
    print("another client's open session afterwards:", exc)
sh("systemctl", "stop", UNIT + ".service"); sh("systemctl", "reset-failed", UNIT + ".service")
