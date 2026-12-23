#!/usr/bin/env python3
"""Does a layer under the kernel keep the kernel's code when the kernel itself is broken into, and what does that cost? (E-571, E-575, D-285)

  lab/kernel-layer/run.py --kernel DIR --probe layer_probe.ko --out DIR [--rounds N] [CASE.MODE ...]
  lab/kernel-layer/run.py --list

LAB ONLY, in throw-away VMs, never on a PC that somebody uses. DIR of --kernel is a Bazzite base's usr/lib/modules/VERSION. The layer is made of parts that exist: the KVM of the machine's own
kernel and the distribution's QEMU, both unchanged. seal.c makes the pages of the guest kernel's code and constants read-only from outside, once the guest has started. Then the case runs in the
guest, mostly by layer_probe.ko, which plays a kernel that is already broken into. Needs /dev/kvm (nested.sh gives one where there is none), gcc, busybox-static, cpio, qemu-system-x86_64.

MODE: none (no layer), seal (code and constants read-only), audit (writes are let through and written down), check (sealed, but a change of the code that rules.py reads out of the kernel's file is
looked at and made), guard (check, and the kernel may run only the pages that were its code when the layer came; needs the KVM of kvm.git's branch kvm-memprot-v4, so not part of the usual runs: name
the word "guard" for them).
Each run says: whether the guest went on to its end or was stopped ("end"), whether what the case tried came to pass ("worked", from what a program in the guest saw), whether the code's and the
constants' bytes in memory changed ("changed"), which pages the layer took ("layer"), and with check and seal what it let through and what it refused. Every second round goes through its runs in the opposite order.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATTACKS = ["write-code", "write-constant", "move-code", "new-code", "borrow-code", "write-setting"]
TURNS = ["turn-switch", "turn-hook"]                                          # the attacker lets the kernel itself turn an ordinary switch, and one of a security module's hook
ORDINARY = ["nothing", "module", "statistics", "kprobe", "tracer"]
MODES = ["none", "seal", "audit", "check", "guard"]
RUNS = [f"{c}.{m}" for c in ATTACKS + ORDINARY for m in ("none", "seal")] + [f"{c}.audit" for c in ORDINARY] + [f"{c}.none" for c in TURNS] + [f"{c}.check" for c in ATTACKS + TURNS + ORDINARY]

MUST_STOP = {f"{c}.{m}" for c, modes in {"write-code": MODES, "write-constant": MODES, "turn-hook": ("check", "guard"), "move-code": ("guard",), "new-code": ("guard",)}.items() for m in modes if m in ("seal", "check", "guard")}
GUARD = [f"{c}.guard" for c in ATTACKS + TURNS + ORDINARY]


def build(kernel: Path, probe: Path, work: Path) -> None:
    subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-pthread", "-o", work / "seal.so", HERE / "seal.c"], check=True)
    subprocess.run([sys.executable, "-I", HERE / "rules.py", kernel, "-o", work / "rules"], check=True)
    root = work / "root"
    for d in ("bin", "proc", "sys", "dev"):
        (root / d).mkdir(parents=True)
    shutil.copy(shutil.which("busybox") or "/usr/bin/busybox", root / "bin/busybox")
    subprocess.run(["gcc", "-O2", "-static", "-Wall", "-Wextra", "-o", root / "bin/bench", HERE / "bench.c"], check=True)
    subprocess.run(["gcc", "-O2", "-static", "-fcf-protection", "-Wall", "-Wextra", "-o", root / "bin/borrow", HERE / "borrow.c"], check=True)
    shutil.copy(kernel / "kernel/drivers/block/loop.ko", root); shutil.copy(probe, root / "layer_probe.ko"); shutil.copy(HERE / "init", root / "init")
    (root / "init").chmod(0o755)
    names = "\n".join(str(p.relative_to(root)) for p in sorted(root.rglob("*")))
    packed = subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=root, input=names.encode(), stdout=subprocess.PIPE, check=True).stdout
    (work / "initramfs").write_bytes(gzip.compress(packed, 1))


def connect(path: Path, seconds: float = 60) -> socket.socket:
    end = time.monotonic() + seconds
    while True:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(str(path))
            return s
        except OSError:
            s.close()
            if time.monotonic() > end:
                raise
            time.sleep(0.1)


class Monitor:
    def __init__(self, path: Path):
        self.f = connect(path).makefile("rw")
        self.f.readline(); self.ask("qmp_capabilities")

    def ask(self, command: str, **arguments):
        self.f.write(json.dumps({"execute": command, "arguments": arguments}) + "\n"); self.f.flush()
        while True:
            r = json.loads(self.f.readline())
            if "return" in r:
                return r["return"]
            if "error" in r:
                raise RuntimeError(r["error"])

    def host_address(self, guest: int) -> int:
        said = self.ask("human-monitor-command", **{"command-line": f"gpa2hva {guest:#x}"})
        return int(re.search(r"is (0x[0-9a-f]+)", said)[1], 16)

    def digest(self, start: int, length: int, to: Path) -> str:
        self.ask("pmemsave", val=start, size=length, filename=str(to))
        h = hashlib.sha256(to.read_bytes()).hexdigest(); to.unlink()
        return h


def seal(path: Path, line: str) -> str:
    with connect(path) as s:
        s.sendall(line.encode()); s.shutdown(socket.SHUT_WR)
        return s.makefile().read()


def ask_for(mode: str, name: str, host: int, length: int, guest: int) -> str:
    """The line for seal.c. Constants have no rules: with check they are sealed."""
    return f"check {host:x} {length:x} {guest:x}" if name == "code" and mode in ("check", "guard") else f"{'seal' if mode in ('check', 'guard') else mode} {host:x} {length:x}"


def told(log: str) -> tuple[dict[str, int], list[str]]:
    """seal.c's log of check: how many steps each switch or static call was let through, and what was refused."""
    let, refused = {}, []
    for line in log.splitlines():
        _, what, *rest = line.split(" ", 4)
        if what == "let":
            let[rest[2]] = let.get(rest[2], 0) + 1
        elif what == "refused":
            refused.append(" ".join(rest))
    return let, refused


def symbols(kernel: Path) -> list[tuple[int, str]]:
    base = 0xffffffff81000000
    return sorted((int(a, 16) - base, name) for a, kind, name in (line.split() for line in (kernel / "System.map").read_text().splitlines()) if kind in "tTdDrRwW" and int(a, 16) >= base)


def name_of(table: list[tuple[int, str]], offset: int) -> str:
    import bisect
    i = bisect.bisect_right(table, (offset, "\x7f")) - 1
    return f"{table[i][1]}+{offset - table[i][0]:#x}" if i >= 0 else hex(offset)


def ranges_of(said: str) -> dict[str, tuple[int, int]]:
    """Where the guest's kernel lies, from its /proc/iomem: name -> (first byte, length), whole pages. Without both there is nothing to seal, and a run would look like a layer that does not help."""
    found = {name: (int(x, 16) & ~0xfff, (int(y, 16) + 0x1000 & ~0xfff) - (int(x, 16) & ~0xfff)) for x, y, name in re.findall(r"([0-9a-f]+)-([0-9a-f]+) : Kernel (\w+)", said)}
    if set(found) != {"code", "rodata"} or not found["code"][0]:
        raise RuntimeError(f"where is the guest's kernel? {said[-400:]}")
    return found


def changed_by(line: str, table: list[tuple[int, str]], guest: dict[str, tuple[int, int]], host: dict[str, int]) -> tuple[str, list[str]]:
    """One line of seal.c's log: "code" or "rodata", and the kernel's names of the places that changed. GUEST and HOST: where both lie in the guest and in QEMU."""
    _, page, *bytes_ = line.split(); at = int(page, 16)
    kind = next(n for n, h in host.items() if h <= at < h + guest[n][1])
    start = at - host[kind] + guest[kind][0] - guest["code"][0]
    return kind, list(dict.fromkeys(name_of(table, start + int(x.split("+")[0], 16)) for x in (bytes_[0].split(",") if bytes_ else []) if x))


def judge(case: str, mode: str, r: dict, qemu: str) -> tuple[str, bool]:
    """How the run ended, and whether what the case tried came to pass. Only a write that KVM refused, in a sealed guest, is the layer's doing."""
    words = r.get("refused") or []; failed = any("could not be written" in w for w in words)                                        # the host's kernel did not let seal.c write (seal.c, "check")
    refused = r.get("stopped") == "internal-error" and bool(words) and (mode == "guard" or mode in ("seal", "check") and any(w in qemu for w in ("error: kvm run failed Bad address", "KVM_EXIT_MEMORY_FAULT")))    # the second: with the kernel that "guard" needs
    end = "the layer could not write a right change" if failed else "stopped by the layer" if refused else "finished" if r["finished"] and "stopped" not in r else f"stopped: {r['stopped']}" if "stopped" in r else "no end"
    after, guest = r["after"], "\n".join(r["guest"])
    worked = {"write-code": "getppid=4242 " in after, "move-code": "getppid=4242 " in after, "write-constant": " version=Changed" in after, "new-code": "a data page answers 4242" in guest, "borrow-code": "a program's page answers 4242" in guest,
              "turn-switch": "the switch stands at 1" in guest and "code" in r.get("changed", []), "turn-hook": after == "getppid= version= kptr_restrict=",                 # the hook has no function then, and every open of a file fails
              "write-setting": "kptr_restrict=2" in r["before"] and "kptr_restrict=0" in after, "module": "module: 1" in guest, "statistics": "statistics: 1" in guest,
              "kprobe": bool(re.search(r"kprobe: [1-9]", guest)), "tracer": "tracer: function" in guest, "nothing": after == r["before"], "bench": len(r.get("bench", {})) == 6}[case]
    return end, end == "finished" and worked


def one(case: str, mode: str, a, work: Path) -> dict:
    for name in ("qmp", "seal", "serial"):
        (work / name).unlink(missing_ok=True)
    log = a.out / f"{case}.{mode}.{a.round}.txt"
    cmd = ["qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "host", "-smp", str(a.cpus), "-m", str(a.mem), "-kernel", a.kernel / "vmlinuz", "-initrd", work / "initramfs", "-nodefaults", "-display", "none",
           "-append", f"console=ttyS0 quiet panic=-1 lsm= t_case={case} t_rounds={a.bench_rounds}", "-chardev", f"socket,id=s,path={work}/serial,server=on,wait=on", "-serial", "chardev:s", "-qmp", f"unix:{work}/qmp,server=on,wait=off", "-no-reboot"]
    r: dict = {"case": case, "mode": mode, "round": a.round}
    with log.open("wb") as out:
        q = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=out, stderr=out, env={**os.environ, "LD_PRELOAD": str(work / "seal.so"), "SEAL_SOCKET": str(work / "seal")})
        try:
            serial = connect(work / "serial"); serial.settimeout(1); m = Monitor(work / "qmp"); said = b""

            def until(word: bytes, seconds: float) -> bool:
                nonlocal said
                end = time.monotonic() + seconds
                while word not in said and time.monotonic() < end and q.poll() is None:
                    try:
                        said += (got := serial.recv(65536))
                        if not got:
                            break
                    except TimeoutError:
                        if (status := m.ask("query-status")["status"]) != "running":
                            r["stopped"] = status
                            return False
                return word in said

            if not until(b"READY", a.start):
                r["end"] = "did not start"; return r
            ranges = ranges_of(said.decode(errors="replace")); host = {n: m.host_address(at) for n, (at, _) in ranges.items()}; r["layer"] = {}
            before = {n: m.digest(*where, work / "memory") for n, where in ranges.items()}
            if mode != "none":
                if mode in ("check", "guard") and (answer := seal(work / "seal", f"rules {work}/rules")) != "done\n":
                    raise RuntimeError(f"rules: {answer}")
                for n, (start, length) in ranges.items():
                    if (answer := seal(work / "seal", ask_for(mode, n, host[n], length, start))) != "done\n":
                        raise RuntimeError(f"{mode}: {answer}")
                    r["layer"][n] = f"{start:x}, {length >> 12} pages"
                if mode == "guard":
                    m.ask("stop"); answer = seal(work / "seal", "guard"); m.ask("cont")
                    if not answer.startswith("done"):
                        raise RuntimeError(f"guard: {answer}")
                    r["layer"]["run"] = answer.strip()
            serial.sendall(b"go\n")
            t = time.monotonic(); r["finished"] = until(b"\nEND", a.limit); r["seconds"] = round(time.monotonic() - t, 1)
            if q.poll() is None:
                m.ask("stop")
                r["changed"] = [n for n, where in ranges.items() if m.digest(*where, work / "memory") != before[n]]
                if mode == "audit":
                    lines, table = seal(work / "seal", "log").splitlines(), symbols(a.kernel); r["writes"] = sum(len(x.split()) > 2 for x in lines)              # a line without bytes: the watcher closed the page again before the write was made, and it comes once more
                    (a.out / f"{case}.audit.{a.round}.writes").write_text("".join(f"{kind} {' '.join(names) or '(no byte changed)'}\n" for kind, names in (changed_by(x, table, ranges, host) for x in lines)))
                if mode in ("seal", "check", "guard"):
                    r["let through"], r["refused"] = told(seal(work / "seal", "log"))
        finally:
            q.kill(); q.wait()
            with log.open("ab") as f:
                f.write(b"--- the guest's console\n" + said.replace(b"\r", b""))
    text = said.decode(errors="replace").replace("\r", "")
    r["before"], r["after"] = ((re.findall(rf"^{w}: (.*)$", text, re.M) or ["nothing"])[-1] for w in ("before", "after"))
    r["guest"] = re.findall(r"^(?:layer_probe: (?:case .* ended.*|code from.*|the switch.*)|(?:borrow|module|statistics|kprobe|tracer): .*)$", text, re.M)
    if bench := re.findall(r"^bench (\S+) ([\d.]+) ([\d.]+)$", text, re.M):
        r["bench"] = {n: [float(x), float(y)] for n, x, y in bench}
    stop = log.read_text(errors="replace")
    r["end"], r["worked"] = judge(case, mode, r, stop); del r["finished"]
    if "stopped" in r:
        r["said"] = re.findall(r"^error: kvm run failed.*$", stop, re.M); r["rip"] = re.findall(r"RIP=([0-9a-f]{16})", stop)[:1]
    return r


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true"); p.add_argument("--kernel", type=Path); p.add_argument("--probe", type=Path); p.add_argument("--out", type=Path)
    p.add_argument("--rounds", type=int, default=1); p.add_argument("--cpus", type=int, default=2); p.add_argument("--mem", type=int, default=1024)
    p.add_argument("--start", type=float, default=120); p.add_argument("--limit", type=float, default=60); p.add_argument("--bench-rounds", type=int, default=5)
    p.add_argument("runs", nargs="*")
    a = p.parse_args()
    if a.list:
        print("cases:", *ATTACKS, *TURNS, *ORDINARY, "bench", "\nmodes:", *MODES, "\nor the one word: guard")
        return 0
    a.out.mkdir(parents=True, exist_ok=True); bad = 0
    with tempfile.TemporaryDirectory(dir="/var/tmp") as d:
        work = Path(d); build(a.kernel, a.probe, work)
        with (a.out / "results.jsonl").open("a") as f:
            for a.round in range(1, a.rounds + 1):
                runs = GUARD if a.runs == ["guard"] else a.runs or RUNS
                for run in runs if a.round % 2 else runs[::-1]:
                    r = one(*run.split("."), a, work); bad += r["end"] != "stopped by the layer" and (run in MUST_STOP or not r.get("worked"))
                    f.write(json.dumps(r) + "\n"); f.flush(); print(json.dumps(r), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
