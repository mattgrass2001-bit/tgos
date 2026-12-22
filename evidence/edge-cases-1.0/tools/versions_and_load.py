#!/usr/bin/env python3
"""Sections 8.11 and 8.12 of the 1.0 edge cases: agents and verifiers of different TGOS versions, and many PCs at once. Software TPMs, one
machine, loopback.

    python3 evidence/edge-cases-1.0/tools/versions_and_load.py versions DIR_OF_v0.1.6 DIR_OF_v0.1.7 DIR_OF_v0.1.8     (checked-out tags)
    python3 evidence/edge-cases-1.0/tools/versions_and_load.py load PCS SECONDS
"""
import json
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import softpc  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="tgos-edge-"))


def outcome(done) -> str:
    try:
        r = json.loads(done.stdout)["result"]
        v = r["verdicts"]["eac_linux_v2_platform_requirements"]
        return f"{v['state']}{' failing ' + ','.join(v['failing']) if v['failing'] else ''}"
    except (ValueError, KeyError):
        return "no result: " + (done.stderr.strip().splitlines() or ["?"])[-1][:160]


def versions(dirs):
    maker = softpc.Maker(work / "maker")
    srcs = {Path(d).name.removeprefix("src-"): Path(d) / "src" for d in dirs} | {"this tree": ROOT / "src"}
    pc = softpc.SoftPC(work / "pc", maker).power_on()
    print(f"{'agent':10} {'verifier':10} outcome (exit code)")
    for vname, vsrc in srcs.items():
        v = softpc.SoftVerifier(work / f"v-{vname.replace(' ', '')}", maker, src=vsrc).start()
        for aname, asrc in srcs.items():
            pc.src = asrc
            done = pc.attest(v.url, v.key)
            print(f"{aname:10} {vname:10} {outcome(done)} ({done.returncode})", flush=True)
        v.kill()
    pc.power_off()


def load(count, seconds):
    maker = softpc.Maker(work / "maker")
    v = softpc.SoftVerifier(work / "v", maker).start()
    pcs = [softpc.SoftPC(work / f"pc{i}", maker).power_on() for i in range(count)]
    end, seen, times, lock = time.time() + seconds, Counter(), [], threading.Lock()

    def memory():
        return int(next(ln for ln in Path(f"/proc/{v.proc.pid}/status").read_text().splitlines() if ln.startswith("VmRSS")).split()[1]) // 1024
    first = memory()

    def one(pc):
        while time.time() < end:
            t = time.time()
            out = outcome(pc.attest(v.url, v.key))
            with lock:
                seen[out] += 1
                times.append(time.time() - t)
    threads = [threading.Thread(target=one, args=(p,)) for p in pcs]
    for t in threads:
        t.start()
    peak = first
    while any(t.is_alive() for t in threads):
        peak = max(peak, memory())
        time.sleep(0.2)
    times.sort()
    ids = {p.latest()["result"]["subject"]["ek_pseudonym"] for p in pcs}
    print(f"{count} PCs, {seconds} s: {dict(seen)}")
    print(f"one attestation (the agent's whole run): median {times[len(times) // 2]:.2f} s, slowest {times[-1]:.2f} s")
    print(f"verifier's memory: {first} MiB before, {peak} MiB at most, {memory()} MiB after; results name {len(ids)} different TPMs")
    recorded = Counter(r["event"] for r in v.audit())
    print(f"audit log: {dict(recorded)}")
    v.kill()
    for p in pcs:
        p.power_off()


print(f"files: {work}")
versions(sys.argv[2:]) if sys.argv[1] == "versions" else load(int(sys.argv[2]), int(sys.argv[3]))
