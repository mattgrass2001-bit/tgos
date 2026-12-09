#!/usr/bin/env python3
"""One pass of the CPU / memory-bandwidth / syscall / storage / network micro-benchmarks.

Designed to expose the cost of Protected Gaming Mode parameters: CPU-bound work should be unaffected; syscall- and
DMA-heavy work (storage, network) can pay for strict IOMMU invalidation (iommu.strict=1) and DMA remapping.
Each test reports one primary metric. Repetition and statistics are the orchestrator's job (bench/run.py).

usage: perf_suite.py [--threads N] [--tests cpu,mem,sys,io,net] [--net-peer HOST:PORT] [--io-dir DIR] [--io-size SIZE]
                     [--quick]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, have, log, sh, tail  # noqa: E402

RESULTS: list[dict] = []


def record(test: str, metric: str, unit: str, value, higher_is_better: bool, r: dict | None = None, **extra):
    ok = value is not None
    RESULTS.append({"test": test, "metric": metric, "unit": unit, "value": value, "higher_is_better": higher_is_better,
                    "ok": ok, "seconds": r["seconds"] if r else None,
                    "error": None if ok else tail((r or {}).get("err", "") + (r or {}).get("out", ""), 8), **extra})
    log(f"{test}: {value} {unit}" if ok else f"{test}: FAILED")


def stressng(test: str, stressor: str, args: str, seconds: int):
    """stress-ng --metrics-brief: bogo ops/s (real time)."""
    if not have("stress-ng"):
        return record(test, "bogo_ops_per_s", "ops/s", None, True, {"err": "stress-ng missing", "out": "", "seconds": 0})
    r = sh(f"stress-ng --{stressor} {args} --timeout {seconds}s --metrics-brief", timeout=seconds + 120)
    val = None
    for line in (r["err"] + r["out"]).splitlines():
        m = re.search(r"(?:info|metrc):\s+\[\d+\]\s+(\S+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", line)
        if m and m.group(1) == stressor:
            val = float(m.group(6))
    record(test, "bogo_ops_per_s", "ops/s", val, True, r, cmd=f"stress-ng --{stressor} {args} -t {seconds}s")


def cpu_tests(threads: int, secs: int):
    stressng("cpu.stressng_matrixprod", "cpu", f"{threads} --cpu-method matrixprod", secs)
    if have("sysbench"):
        r = sh(f"sysbench cpu --threads={threads} --time={secs} --cpu-max-prime=20000 run", timeout=secs + 60)
        m = re.search(r"events per second:\s+([\d.]+)", r["out"])
        record("cpu.sysbench_prime", "events_per_s", "events/s", float(m.group(1)) if m else None, True, r)
    if have("7z"):
        r = sh(f"7z b 1 -mmt{threads}", timeout=600)
        m = re.search(r"^Tot:\s+\d+\s+\d+\s+(\d+)", r["out"], re.M)
        record("cpu.7zip_rating", "total_rating_mips", "MIPS", float(m.group(1)) if m else None, True, r)


def mem_tests(secs: int):
    if have("sysbench"):
        r = sh(f"sysbench memory --threads=1 --memory-block-size=1M --memory-total-size=1000G --time={secs} run",
               timeout=secs + 60)
        m = re.search(r"\(([\d.]+) MiB/sec\)", r["out"])
        record("mem.sysbench_write_bw", "bandwidth", "MiB/s", float(m.group(1)) if m else None, True, r)


def perf_bench(test: str, args: str):
    if not have("perf"):
        return record(test, "ops_per_s", "ops/s", None, True, {"err": "perf missing", "out": "", "seconds": 0})
    r = sh(f"perf bench {args}", timeout=300)
    # perf prints thousands separators ("12,345,678 ops/sec") - strip them (lab finding: a naive regex read "678")
    m = re.search(r"([\d,]+(?:\.\d+)?)\s+ops/sec", r["out"])
    u = re.search(r"([\d,]+(?:\.\d+)?)\s+usecs/op", r["out"])
    num = lambda g: float(g.group(1).replace(",", "")) if g else None  # noqa: E731
    record(test, "ops_per_s", "ops/s", num(m), True, r, usecs_per_op=num(u), cmd=f"perf bench {args}")


def sys_tests(secs: int):
    perf_bench("sys.getppid_syscall", "syscall basic --loop 5000000")
    perf_bench("sys.pipe_pingpong", "sched pipe --loop 200000")
    stressng("sys.stressng_switch", "switch", "2", secs)
    stressng("sys.stressng_fork", "fork", "2", secs)
    stressng("sys.stressng_mmap", "mmap", "1 --mmap-bytes 64M", secs)


FIO_ENGINES = ("libaio", "io_uring", "psync")
_engine_cache: list[str] = []


def fio_engine() -> str | None:
    """libaio everywhere when available (io_uring may be disabled by sysctl on hardened systems; Fedora ships libaio
    as fio-engine-libaio). The engine is recorded with every result; compare modes only within one machine/run."""
    if not _engine_cache:
        for e in FIO_ENGINES:
            r = sh(f"fio --name=probe --ioengine={e} --filename=/dev/null --size=4k --rw=read --bs=4k "
                   f"--output-format=terse", timeout=60)
            if r["rc"] == 0:
                _engine_cache.append(e)
                break
        else:
            _engine_cache.append("")
    return _engine_cache[0] or None


def fio(test: str, rw: str, bs: str, depth: int, path: str, secs: int, metric: str, size: str = "1G"):
    if not have("fio"):
        return record(test, metric, "?", None, True, {"err": "fio missing", "out": "", "seconds": 0})
    engine = fio_engine()
    if not engine:
        return record(test, metric, "?", None, True, {"err": f"no usable fio engine among {FIO_ENGINES}", "out": "",
                                                      "seconds": 0})
    cmd = (f"fio --name={test} --filename={path} --size={size} --direct=1 --ioengine={engine} --rw={rw} --bs={bs} "
           f"--iodepth={depth} --numjobs=1 --runtime={secs} --time_based --group_reporting --output-format=json")
    r = sh(cmd, timeout=secs + 180)
    val, lat = None, None
    try:
        j = json.loads(r["out"][r["out"].index("{"):])
        job = j["jobs"][0]
        side = job["read"] if "read" in rw else job["write"]
        if metric == "iops":
            val = round(side["iops"], 1)
        else:
            val = round(side["bw"] / 1024.0, 1)  # KiB/s -> MiB/s
        pct = side.get("clat_ns", {}).get("percentile", {})
        lat = {"p50_us": pct.get("50.000000", 0) / 1000.0, "p99_us": pct.get("99.000000", 0) / 1000.0}
    except (ValueError, KeyError, IndexError):
        pass
    record(test, metric, "IOPS" if metric == "iops" else "MiB/s", val, True, r, engine=engine, clat=lat, cmd=cmd)


def io_tests(io_dir: str, secs: int, size: str = "1G"):
    os.makedirs(io_dir, exist_ok=True)
    path = os.path.join(io_dir, "fio.dat")
    fio("io.randread_4k_qd32", "randread", "4k", 32, path, secs, "iops", size)
    fio("io.randwrite_4k_qd32", "randwrite", "4k", 32, path, secs, "iops", size)
    fio("io.seqread_1m_qd8", "read", "1M", 8, path, secs, "bw", size)
    fio("io.seqwrite_1m_qd8", "write", "1M", 8, path, secs, "bw", size)


def net_tests(peer: str, secs: int):
    host, _, port = peer.rpartition(":")
    here = os.path.dirname(os.path.abspath(__file__))
    for direction in ("send", "recv"):
        r = sh([sys.executable, os.path.join(here, "netperf.py"), "client", "--host", host, "--port", port,
                "--mode", direction, "--seconds", str(secs)], timeout=secs + 60)
        val = None
        try:
            val = json.loads(r["out"])["mbit_per_s"]
        except (ValueError, KeyError):
            pass
        record(f"net.tcp_{'tx' if direction == 'send' else 'rx'}_virtio", "throughput", "Mbit/s", val, True, r,
               peer=peer)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--tests", default="cpu,mem,sys,io,net")
    ap.add_argument("--net-peer", default="")
    ap.add_argument("--io-dir", default="/var/tmp/tgos-bench")
    ap.add_argument("--io-size", default="1G", help="fio file size (e.g. 512M on a small RAM-backed scratch disk)")
    ap.add_argument("--quick", action="store_true", help="short durations (smoke-testing the harness itself)")
    a = ap.parse_args()
    secs = 3 if a.quick else 10
    t0 = time.time()
    sel = set(a.tests.split(","))
    if "cpu" in sel:
        cpu_tests(a.threads, secs)
    if "mem" in sel:
        mem_tests(secs)
    if "sys" in sel:
        sys_tests(max(3, secs // 2))
    if "io" in sel:
        io_tests(a.io_dir, 5 if a.quick else 15, a.io_size)
    if "net" in sel and a.net_peer:
        net_tests(a.net_peer, secs)
    emit({"boot": boot_mode(), "threads": a.threads, "started": t0, "seconds": round(time.time() - t0, 1),
          "tests": RESULTS})


if __name__ == "__main__":
    main()
