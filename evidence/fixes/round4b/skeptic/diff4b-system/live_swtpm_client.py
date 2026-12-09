"""Skeptic (diff4b-system), S4B-1 step 4: the scenario end to end, with REAL software TPMs (swtpm 0.10.2 + tpm2-tools, driven through the
agent's own prepare_keys/activate/quote) against a real `tgos verifier` process. Every TPM here is VIRTUAL.

  attacker  (198.18.0.3)  opens TWO sessions, sends TWO evidence bodies and closes both sockets at once: it does not wait for an answer.
                          ATTACKER=swtpm: a software TPM whose EK certificate comes from a CA the verifier does not know. It extends its PCRs
                            with the digests of its crafted event log, so the quote verifies and the log replays.
                          ATTACKER=none: no TPM of any kind, two RSA keys in memory (tests/test_protocol_hardening.QNTPM writes them as TPM
                            structures), an EK certificate from an unknown CA, and a "quote" whose PCR digest does NOT match the log.
  honest    (198.18.0.2)  another swtpm, EK certificate from the CA the verifier trusts (--trust-virtual), PCRs extended with the genuine
                          fc45-generic log. Starts 2 s later and behaves like `tgos attest`: one session, one evidence upload with the
                          agent's 60 s timeout (+5 s here, to see the verifier's own 503), then a new attempt, until it is served.
Printed: status and latency of every honest attempt, /healthz meanwhile, the sizes, and when the slots came free (audit log).

usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B live_swtpm_client.py PORT STATE WORKDIR VM WORD N MAX_SECONDS ATTACKER
"""
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT, STATE, WORK = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
VM, WORD, N, MAX_SECONDS, ATTACKER = sys.argv[4], sys.argv[5], int(sys.argv[6]), float(sys.argv[7]), sys.argv[8]
os.environ["TGOS_STATE"] = str(WORK / "agent-state")                      # agent.STATE is replaced per TPM below

from tgos.agent import agent  # noqa: E402
from tgos.eventlog import tcg  # noqa: E402
from tgos.evidence import Evidence, derive_nonce  # noqa: E402

VEC = Path("/srv/tgos-lab/repo/tests/vectors")
b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
T0 = time.monotonic()


def say(text: str) -> None:
    print(f"[{time.monotonic() - T0:7.1f} s] {text}", flush=True)


# --- the crafted event log (own code: GRUB measures the text after "label: ", with and without the trailing NUL in the event data) -----
def event(pcr: int, etype: int, data: bytes, payload: bytes, algs: list[int]) -> bytes:
    import hashlib
    h = {4: hashlib.sha1, 0xB: hashlib.sha256, 0xC: hashlib.sha384, 0xD: hashlib.sha512}
    return (struct.pack("<III", pcr, etype, len(algs)) + b"".join(struct.pack("<H", a) + h[a](payload).digest() for a in algs)
            + struct.pack("<I", len(data)) + data)


def crafted_log(raw: bytes, extra: bytes) -> bytes:
    """`raw` with `extra` appended to GRUB's `linux` command AND to its kernel_cmdline, both re-measured as GRUB does. (Both are needed: with
    the words in the kernel_cmdline event alone, measured.interpret() accepts no command line and the appraisal is cheap - checked.)"""
    pos = 32 + struct.unpack_from("<I", raw, 28)[0]
    out = bytearray(raw[:pos])
    size = {4: 20, 0xB: 32, 0xC: 48, 0xD: 64}
    while pos + 12 <= len(raw):
        start, (pcr, etype, count) = pos, struct.unpack_from("<III", raw, pos)
        pos += 12
        algs = []
        for _ in range(count):
            algs.append(struct.unpack_from("<H", raw, pos)[0])
            pos += 2 + size[algs[-1]]
        dlen = struct.unpack_from("<I", raw, pos)[0]
        data = raw[pos + 4:pos + 4 + dlen]
        pos += 4 + dlen
        if pcr == 8 and data.startswith((b"kernel_cmdline: ", b"grub_cmd: linux ")):
            text = data.rstrip(b"\0") + b" " + extra
            out += event(8, etype, text + b"\0", text[text.index(b": ") + 2:], algs)
        else:
            out += raw[start:pos]
    return bytes(out)


class SwTPM:
    """One swtpm process with its own state, CA and TCTI. No resource manager: transient objects are flushed after every tool."""

    def __init__(self, name: str, port: int):
        self.dir, self.tcti = WORK / name, f"swtpm:host=127.0.0.1,port={port}"
        ca = WORK / f"ca-{name}"
        (self.dir / "tpm").mkdir(parents=True), (self.dir / "agent").mkdir(), (self.dir / "w").mkdir(), (ca / "state").mkdir(parents=True)
        (ca / "localca.conf").write_text(f"statedir = {ca}/state\nsigningkey = {ca}/state/signkey.pem\nissuercert = {ca}/state/issuercert.pem\n"
                                         f"certserial = {ca}/state/certserial\n")
        (ca / "setup.conf").write_text(f"create_certs_tool = /usr/bin/swtpm_localca\ncreate_certs_tool_config = {ca}/localca.conf\n"
                                       "create_certs_tool_options = /etc/swtpm-localca.options\nactive_pcr_banks = sha256\n")
        self.ca = ca
        subprocess.run(["swtpm_setup", "--tpm2", "--tpmstate", str(self.dir / "tpm"), "--config", str(ca / "setup.conf"), "--create-ek-cert",
                        "--pcr-banks", "sha256", "--overwrite"], check=True, capture_output=True)
        self.port = port

    def start(self) -> None:
        self.proc = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={self.dir / 'tpm'}", "--server",
                                      f"type=tcp,port={self.port},bindaddr=127.0.0.1", "--ctrl", f"type=tcp,port={self.port + 1},bindaddr=127.0.0.1",
                                      "--flags", "not-need-init,startup-clear"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                self.tool(["tpm2_getcap", "properties-fixed"])
                return
            except agent.AgentError:
                time.sleep(0.1)
        raise SystemExit("swtpm did not start")

    def tool(self, args: list[str], cwd: Path | None = None) -> bytes:
        os.environ["TPM2TOOLS_TCTI"] = self.tcti
        return plain_run(args, cwd or self.dir / "w")

    def use(self) -> None:
        """Point the agent module at this TPM (the preparation below is single-threaded)."""
        def run(args, cwd, input_=None):
            out = plain_run(args, cwd, input_)
            if args[0] not in ("tpm2_flushcontext",):
                plain_run(["tpm2_flushcontext", "-t"], cwd)
            return out
        os.environ["TPM2TOOLS_TCTI"] = self.tcti
        agent._run, agent.STATE = run, self.dir / "agent"

    def boot(self, log: bytes) -> None:
        """Extend the PCRs exactly as the firmware, shim and GRUB of `log` would have."""
        args = [f"{e.pcr}:sha256={e.digests['sha256'].hex()}" for e in tcg.parse(log).events if e.type != tcg.EV_NO_ACTION]
        for i in range(0, len(args), 16):
            self.tool(["tpm2_pcrextend", *args[i:i + 16]])


plain_run = agent._run


def request(method: str, path: str, body: bytes, source: str, timeout: float, wait: bool = True):
    t = time.monotonic()
    try:
        s = socket.create_connection(("198.18.0.1", PORT), timeout=timeout, source_address=(source, 0))
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: verifier\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
                  "Connection: close\r\n\r\n".encode() + body)
        if not wait:
            s.close()
            return "sent, socket closed", {}, time.monotonic() - t
        data = b""
        while chunk := s.recv(65536):
            data += chunk
        s.close()
    except OSError as exc:
        return type(exc).__name__, {"error": str(exc)}, time.monotonic() - t
    head, _, rest = data.partition(b"\r\n\r\n")
    return int(head.split(b" ", 2)[1]), json.loads(rest or b"{}"), time.monotonic() - t


def evidence(tpm: SwTPM, keys, log: bytes, source: str) -> tuple[str, bytes, dict]:
    """Steps 1 and 2 of the protocol, with the agent's own TPM code: session, ActivateCredential, TPM2_Quote over the derived nonce."""
    tpm.use()
    ek_pub, ek_cert, ak_pub = keys
    code, sess, _ = request("POST", "/v1/sessions", json.dumps({"ek_public": b64(ek_pub), "ek_certificate": b64(ek_cert), "ek_chain": [],
                                                                "ak_public": b64(ak_pub)}).encode(), source, 60)
    assert code == 200, (code, sess)
    w = tpm.dir / "w"
    secret = agent.activate(w, base64.b64decode(sess["credential"]))
    msg, sig, pcrs = agent.quote(w, derive_nonce(sess["session_id"], secret))
    ev = Evidence(session_id=sess["session_id"], ek_public=ek_pub, ek_certificate=ek_cert, ak_public=ak_pub, quote_message=msg,
                  quote_signature=sig, quoted_pcrs=pcrs, event_log=log,
                  uefi_variables={p.name: p.read_bytes() for p in (VEC / VM / "mok").iterdir()}, runtime={}, ima_log=None)
    return sess["session_id"], ev.to_json().encode(), sess["ek_certificate"]


class NoTPM:
    """No TPM at all: software keys, an EK certificate nobody can trust, and a signature over bytes this script made up."""

    def __init__(self):
        import test_protocol_hardening as ph
        self.ph, self.sim = ph, ph.QNTPM(WORK / "notpm")

    def evidence(self, log: bytes, source: str) -> tuple[str, bytes, dict]:
        sim = self.sim
        code, sess, _ = request("POST", "/v1/sessions", json.dumps({"ek_public": b64(sim.ek_public), "ek_chain": [],
                                "ek_certificate": b64(sim.ek_cert_der), "ak_public": b64(sim.ak_public)}).encode(), source, 60)
        assert code == 200, (code, sess)
        sid, secret = sess["session_id"], sim.activate_credential(base64.b64decode(sess["credential"]))
        return sid, json.dumps(self.ph.body(sim, sid, derive_nonce(sid, secret), VM, log_bytes=log, include_ima=False)).encode(), sess["ek_certificate"]


def main() -> None:
    attacker, honest = SwTPM("attacker", 2401) if ATTACKER == "swtpm" else NoTPM(), SwTPM("honest", 2411)
    (WORK / "ready").write_text("")                                        # the shell script now starts the verifier with the honest CA
    for _ in range(300):
        code, _, _ = request("GET", "/healthz", b"", "198.18.0.2", 5)
        if code == 200:
            break
        time.sleep(0.1)
    assert code == 200, "verifier not up"
    genuine = (VEC / VM / "eventlog.bin").read_bytes()
    crafted = crafted_log(genuine, " ".join(WORD.replace("{i}", str(i)) for i in range(N)).encode())
    honest_log = (VEC / "fc45-generic" / "eventlog.bin").read_bytes()
    keys = {}
    for tpm, log in ([(attacker, crafted)] if ATTACKER == "swtpm" else []) + [(honest, honest_log)]:
        tpm.start()
        tpm.boot(log)
        tpm.use()
        keys[tpm] = agent.prepare_keys(tpm.dir / "w")
    # baseline: the honest attester alone
    sid, body, cert = evidence(honest, keys[honest], honest_log, "198.18.0.2")
    code, doc, dt = request("POST", f"/v1/sessions/{sid}/evidence", body, "198.18.0.2", 65)
    r = doc["result"]
    say(f"honest attester alone: HTTP {code} in {dt:.2f} s, body {len(body):,} bytes; EK chain ok={cert['ok']}, trust={r['platform']['tpm_trust']} "
        f"(VIRTUAL TPM), quote ok={r['quote']['ok']}, verdict {r['verdicts']['eac_linux_v2_platform_requirements']['state']}")
    # the attack
    t = time.monotonic()
    jobs = [evidence(attacker, keys[attacker], crafted, "198.18.0.3") if ATTACKER == "swtpm" else attacker.evidence(crafted, "198.18.0.3")
            for _ in range(2)]
    say(f"attacker ({'VIRTUAL TPM: swtpm' if ATTACKER == 'swtpm' else 'NO TPM: software keys'}; both bodies prepared in {time.monotonic() - t:.1f} s): {N:,} x '{WORD}' on the measured line of {VM}; event log {len(crafted) / 1048576:.2f} MiB, evidence body "
        f"{len(jobs[0][1]) / 1048576:.2f} MiB; EK chain ok={jobs[0][2]['ok']} ({jobs[0][2]['problems'][:1]})")
    t_attack, wall = time.monotonic(), time.time()
    for sid, body, _ in jobs:
        code, _, dt = request("POST", f"/v1/sessions/{sid}/evidence", body, "198.18.0.3", 60, wait=False)
        say(f"attacker, session {sid[:8]}: {code} after {dt:.2f} s")
    time.sleep(2)
    health = []
    stop = threading.Event()

    def probe():
        while not stop.is_set():
            code, _, dt = request("GET", "/healthz", b"", "198.18.0.4", 30)
            health.append((dt, code))
            stop.wait(1)
    threading.Thread(target=probe, daemon=True).start()
    served, attempt = False, 0
    while not served and time.monotonic() - t_attack < MAX_SECONDS:
        attempt += 1
        sid, body, _ = evidence(honest, keys[honest], honest_log, "198.18.0.2")
        code, doc, dt = request("POST", f"/v1/sessions/{sid}/evidence", body, "198.18.0.2", 65)
        served = code == 200
        say(f"honest attempt {attempt}: HTTP {code} after {dt:.1f} s" + ("" if served else f": {doc.get('error')}"))
    stop.set()
    say(f"honest attester {'served again' if served else 'STILL NOT SERVED'} {time.monotonic() - t_attack:.1f} s after the attacker sent its two bodies")
    say(f"/healthz meanwhile: {len(health)} requests, all 200: {all(c == 200 for _, c in health)}, slowest {max(d for d, _ in health):.2f} s")
    ids = {j[0] for j in jobs}
    done = []
    for line in (STATE / "audit.jsonl").read_text().splitlines():
        rec = json.loads(line)
        if rec.get("session") in ids and rec["event"] == "appraised":
            done.append(f"session {rec['session'][:8]}: appraised {rec['time'] - wall:.0f} s after it was sent, trust {rec['trust']}, verdict {rec['verdict']}")
    say("attacker's bodies in the audit log: " + ("; ".join(done) or "none appraised yet: both slots are still held"))
    if done:
        sid = next(iter(ids))
        f = next((STATE / "results").glob(f"*-{sid}.json"), None)
        if f:
            r = json.loads(f.read_text())["result"]
            say(f"its signed result: quote ok={r['quote']['ok']}, {f.stat().st_size / 1048576:.1f} MiB on disk")
    for tpm in ([attacker] if ATTACKER == "swtpm" else []) + [honest]:
        tpm.proc.kill()


main()
