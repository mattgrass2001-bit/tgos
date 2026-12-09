"""Round 4b protocol engineer: DS-1 was one request that froze the verifier in code round 4 had added BEFORE the parser. Is there a
similar request AFTER it, in the appraisal? The JSON pre-scan bounds the body's structure, but the event log is one base64
string of up to ~24 MiB that the policy code takes apart. Anyone can get that far: a software TPM with its own CA opens a
session, activates the credential and quotes whatever PCR values its event log replays to.

Each case is one valid evidence body (quote verifies, log replays) appraised in a fresh child process; printed: body size,
time and the increase of the peak RSS (VmHWM) caused by the appraisal alone.
  cmdline words    a GRUB kernel_cmdline event of N one-letter words ("a a a ...")
  cmdline sysctls  N words "sysctl.a.b=1" (each distinct)
  cmdline dashes   N words "-a" after "--" (PID-1 arguments)
  one long word    one word of N bytes
  many events      N minimal events in PCR 5 (the parser's own cap is 100,000)
  grub commands    N "grub_cmd: a" events in PCR 8

usage (tgos-lab): PYTHONPATH=<tree>/src:<tree>/tests python3 -B appraisal_amplification.py            all cases
                  ... appraisal_amplification.py CASE N                                                one case (child)
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CASES = [("cmdline words", n) for n in (1_000, 100_000, 1_000_000, 4_000_000)] + \
        [("cmdline sysctls", n) for n in (1_000, 10_000, 100_000)] + \
        [("cmdline dashes", n) for n in (1_000, 100_000, 1_000_000)] + \
        [("one long word", n) for n in (1_000_000, 8_000_000)] + \
        [("many events", n) for n in (10_000, 99_000)] + [("grub commands", n) for n in (1_000, 10_000, 90_000)]


def child(case: str, n: int) -> None:
    import test_ima_seal as seal
    import test_protocol_hardening as ph
    from tgos.eventlog import ima, tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS, derive_nonce

    raw = seal.raw_log("fc45-generic")
    log = tcg.parse(raw)
    cmd_index = next(e.index for e in log.by_pcr(8) if e.data.startswith(b"kernel_cmdline: "))
    boot = log.events[cmd_index].data.rstrip(b"\x00")[len(b"kernel_cmdline: "):]
    if case == "cmdline words":
        body = boot + b" a" * n
    elif case == "cmdline sysctls":
        body = boot + b"".join(b" sysctl.a.b%d=1" % i for i in range(n))
    elif case == "cmdline dashes":
        body = boot + b" --" + b" -a" * n
    elif case == "one long word":
        body = boot + b" " + b"a" * n
    else:
        body = boot
    edits = {cmd_index: seal.tcg_event(8, tcg.EV_IPL, b"kernel_cmdline: " + body + b"\x00", body)}
    extra = b""
    if case == "many events":
        extra = seal.tcg_event(5, tcg.EV_IPL, b"a") * n
    elif case == "grub commands":
        edits[cmd_index] = seal.tcg_event(8, tcg.EV_IPL, b"grub_cmd: a\x00", b"a") * n + edits[cmd_index]
    log_bytes = seal.rewrite(raw, edits) + extra
    ima_bytes = seal.ima_with_boot_aggregate(seal.raw_ima("fc45-generic"), seal.aggregate(log_bytes))
    pcrs = seal.quoted_pcrs("fc45-generic")
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    work = Path(tempfile.mkdtemp(prefix="amp-"))
    tpm = ph.QNTPM(work / "t")
    v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    evidence = ph.body(tpm, sid, derive_nonce(sid, secret), log_bytes=log_bytes, pcrs=pcrs, ima_bytes=ima_bytes,
                       runtime=seal.protected_runtime(body[:2000].decode()))
    size = len(json.dumps(evidence))

    def kb(field: str) -> int:
        return next(int(ln.split()[1]) for ln in open("/proc/self/status") if ln.startswith(field))

    Path("/proc/self/clear_refs").write_text("5")                                   # VmHWM := VmRSS
    base = kb("VmRSS:")
    t = time.perf_counter()
    result = v.appraise(sid, evidence)["result"]
    dt = time.perf_counter() - t
    out = len(json.dumps(result))
    print(f"   {case:16} N={n:>9,}: evidence {size / 1048576:5.1f} MiB (log {len(log_bytes) / 1048576:5.1f} MiB) -> appraised in {dt:7.2f} s, "
          f"peak RSS +{(kb('VmHWM:') - base) // 1024:5} MiB, result {out / 1048576:.1f} MiB, quote ok {result['quote']['ok']}, "
          f"verdict {result['verdicts']['eac_linux_v2_platform_requirements']['state']}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 2:
        child(sys.argv[1], int(sys.argv[2]))
    else:
        import tgos
        print(f"# {Path(tgos.__file__).resolve().parent}; python {sys.version.split()[0]}")
        for case_, n_ in CASES:
            try:
                p = subprocess.run(["bash", "-c", 'ulimit -v 6000000; exec "$@"', "x", sys.executable, "-B", __file__, case_,
                                    str(n_)], capture_output=True, text=True, timeout=120)
                print(p.stdout.rstrip() if p.returncode == 0 else
                      f"   {case_:16} N={n_:>9,}: exit {p.returncode}: {p.stderr.strip().splitlines()[-1][:160] if p.stderr.strip() else ''}",
                      flush=True)
            except subprocess.TimeoutExpired:
                print(f"   {case_:16} N={n_:>9,}: NOT FINISHED after 120 s", flush=True)
