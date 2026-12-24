#!/usr/bin/env python3
"""What does every kernel parameter do to the protections that TGOS requires? (E-044 and E-058 for the next kernel; VIRTUAL)

Boots a TGOS kernel in QEMU/KVM once per word with TGOS's REAL protected line plus that ONE word. The line is the one that image/build/gen-kargs.py
makes from data/protected-kargs.conf for this kernel, as in E-058. probe.c is the VM's only program: it prints the state of each protection. The
states are compared with those of the line without an extra word. This script only records what the kernel did; report.py asks the policy code.

usage (lab, repository root):
  python3 -B evidence/fixes/real-pc/kernel/param_sweep.py --kernel DIR --words FILE --iommu intel|amd --out FILE.json
     [--firmware bios|efi] [--workers 8] [--timeout 12] [--only REGEX] [--sample N] [--base-extra "WORDS"] [--part I/N]
  python3 -B evidence/fixes/real-pc/kernel/param_sweep.py --merge PART.json... --out FILE.json
--part 1/4 boots every fourth word, beginning with the first: four machines share a sweep (lab/github/run.sh, "sweep"), and --merge puts the parts together.
DIR holds vmlinuz and config of one kernel; FILE is the word list of tables.py (word<TAB>origin), the same one for every kernel that is compared.

WHAT IS DIFFERENT FROM E-058, AND WHY
 1. The kernel is an argument. Two kernels are compared by booting both here: the lab's PC and its virtualisation are not those of E-058, so a
    difference to E-058's numbers would not say anything about the kernel.
 2. The probe is a small static program of our own, no busybox (the lab has none). It reads the same states, and it also tries what the protections
    forbid: loading an unsigned module, kexec, /dev/port, /proc/kcore, I/O ports, BPF as a user, running a data page. A word that leaves a setting
    in place but takes its effect away would show there.
 3. Everything else that can show an effect is compared too: all sysctls, all module parameters, CPU flags, IOMMU group and driver of every PCI
    device, the memory map, the kernel's keys, securityfs, the kernel log. That answers "does this word do the same in both kernels?", which the
    protection states alone cannot.
 4. log_buf_len=8M on every boot: words that print a lot (debug-alternative, early_ioremap_debug) pushed lines out of the log that E-058's probe
    looked for, which looked like lost protections.
 5. The results leave the VM on a virtio port as well as on the serial port, so console= words no longer look like boots that failed.
 6. Values that nobody typed in: for each parameter the text constants in its own handler's machine code (tables.py words, origin 'code').
 7. --firmware efi: OVMF with Secure Boot (the Universal Blue certificate added to db, so that the firmware accepts this kernel without shim) and a software
    TPM 2.0. The words that need UEFI, Secure Boot or a TPM show an effect only there. SeaBIOS (--firmware bios) stays the default: as in E-044 and E-058.
 8. Interrupt remapping works on the emulated AMD-Vi too. This kernel starts it only if the PCI device at 00:14.0, where AMD boards have their
    southbridge, is an SMBus controller or an ISA bridge ("No southbridge IOAPIC found" otherwise: early_amd_iommu_init), so the AMD VM gets an ISA
    bridge there. E-044 and E-058 could not see on AMD which words switch it off.
The VM is E-058's otherwise: q35, emulated VT-d or AMD-Vi, 2 CPUs, 512 MiB, virtio-rng and xHCI behind the IOMMU.

NOT COVERED: real hardware; words that only user space reads (no systemd here; see userspace-keys); parameters of modules that are not loaded.
"""
import argparse
import concurrent.futures as cf
import hashlib
import importlib.util
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
QUIET = "console=ttyS0,115200 quiet loglevel=1 panic=-1 rdinit=/init log_buf_len=8M"
BULK = {"C": "sysctl", "M": "parameter", "U": "file"}              # lines "<tag>:<path>=<value>"
OVMF = Path("/usr/share/edk2/ovmf")
SLOT = threading.local()


def old_sweep():
    spec = importlib.util.spec_from_file_location("sweep_e058", REPO / "evidence/fixes/sweep-real-line/param_sweep.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cpio(entries: list[tuple[str, int, bytes]]) -> bytes:
    """An initramfs (cpio 'newc') without needing root or a tree on disk."""
    out = bytearray()
    for ino, (name, mode, data) in enumerate([*entries, ("TRAILER!!!", 0, b"")], 1):
        n = name.encode() + b"\0"
        out += b"070701" + b"".join(b"%08X" % v for v in (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(n), 0)) + n
        out += b"\0" * (-len(out) % 4) + data
        out += b"\0" * (-len(out) % 4)
    return bytes(out)


def build(d: Path) -> Path:
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-static", "-nostdlib", "-ffreestanding", "-fno-stack-protector", "-fno-builtin", "-no-pie", "-fno-pie",
                    "-o", str(d / "probe"), str(HERE / "probe.c")], check=True)
    (d / "initramfs").write_bytes(cpio([("init", 0o100755, (d / "probe").read_bytes())]))
    return d / "initramfs"


def firmware(d: Path, cert: Path | None) -> None:
    """Secure Boot variables with the certificate that signed this kernel in db, and an empty TPM state: copied for every boot."""
    subprocess.run(["virt-fw-vars", "--input", str(OVMF / "OVMF_VARS_4M.secboot.qcow2"), "--output", str(d / "vars.qcow2"),
                    "--add-db", "a0baa8a3-041d-48a8-bc87-c36d121b5e3d", str(cert)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    (d / "tpm").mkdir()
    subprocess.run(["swtpm_setup", "--tpm2", "--tpmstate", str(d / "tpm"), "--pcr-banks", "sha256"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def boot(a, d: Path, line: str) -> dict:
    """One boot: {'S': states, 'sysctl': .., 'parameter': .., ...}; 'S' without END if the probe did not get through."""
    if not hasattr(SLOT, "dir"):
        SLOT.dir = Path(tempfile.mkdtemp(dir=d, prefix="slot."))
    s = SLOT.dir
    serial, port = s / "serial", s / "port"
    for f in (serial, port):
        f.write_bytes(b"")
    iommu = (["-device", "intel-iommu,intremap=on,caching-mode=on"] if a.iommu == "intel" else
             ["-device", "amd-iommu,intremap=on,dma-remap=on", "-device", "igd-passthrough-isa-bridge,addr=0x14.0"])
    cmd = ["nice", "-n", "15", "qemu-system-x86_64", "-name", f"kern-{s.name[5:]}", "-cpu", "host", "-smp", "2", "-m", "512", "-kernel", str(a.kernel / "vmlinuz"),
           "-initrd", str(d / "initramfs"), "-append", line, "-display", "none", "-serial", f"file:{serial}", "-no-reboot", "-nic", "none", "-monitor", "none"]
    tpm = None
    if a.firmware == "efi":
        shutil.copy(d / "vars.qcow2", s / "vars.qcow2")
        shutil.rmtree(s / "tpm", ignore_errors=True)
        shutil.copytree(d / "tpm", s / "tpm")
        (s / "tpm.sock").unlink(missing_ok=True)
        tpm = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={s / 'tpm'}", "--ctrl", f"type=unixio,path={s / 'tpm.sock'}", "--flags", "startup-clear"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until = time.monotonic() + 5
        while not (s / "tpm.sock").exists() and time.monotonic() < until:
            time.sleep(0.01)
        cmd += ["-machine", "q35,smm=on,accel=kvm,kernel-irqchip=split", "-global", "driver=cfi.pflash01,property=secure,value=on",
                "-drive", f"if=pflash,unit=0,format=qcow2,readonly=on,file={OVMF / 'OVMF_CODE_4M.secboot.qcow2'}", "-drive", f"if=pflash,unit=1,format=qcow2,file={s / 'vars.qcow2'}",
                "-chardev", f"socket,id=tpm,path={s / 'tpm.sock'}", "-tpmdev", "emulator,id=tpm0,chardev=tpm", "-device", "tpm-crb,tpmdev=tpm0"]
    else:
        cmd += ["-machine", "q35,accel=kvm,kernel-irqchip=split"]
    cmd += [*iommu, "-device", "virtio-rng-pci", "-device", "qemu-xhci", "-device", "virtio-serial-pci", "-chardev", f"file,id=probe,path={port}",
            "-device", "virtserialport,chardev=probe,name=tgos.probe"]
    t = time.monotonic()
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = "timeout"
    while time.monotonic() - t < a.timeout:
        try:
            p.wait(0.04)
            end = "exit"
            break
        except subprocess.TimeoutExpired:
            if b"\nE:END\n" in tail(port) or (b"S:END=1" in tail(serial) and not port.stat().st_size):
                end = "done"                                        # a reboot= word can keep the VM from restarting: do not wait for it
                break
    p.kill()
    p.wait()
    if tpm:
        tpm.kill()
        tpm.wait()
    r = parse(port.read_bytes(), serial.read_bytes())
    r["end"], r["seconds"] = end, round(time.monotonic() - t, 1)
    return r


def tail(f: Path) -> bytes:
    with f.open("rb") as h:
        h.seek(max(0, f.stat().st_size - 64))
        return h.read()


def parse(port: bytes, serial: bytes) -> dict:
    text, ser = (x.decode("utf-8", "replace").replace("\r", "") for x in (port, serial))
    src = text if "\nS:END=1\n" in text else ser
    r: dict = {"S": dict(m.split("=", 1) for m in re.findall(r"^S:(.*)$", src, re.M) if "=" in m), "complete": text.endswith("E:END\n")}
    if "END" not in r["S"]:
        panic = re.search(r"(Kernel panic.*|BUG:.*|RIP:.*)", ser)
        r["why"] = panic.group(1)[:120] if panic else f"{len(r['S'])} of the state lines"
    if r["complete"]:
        r.update({v: {} for v in BULK.values()}, flag={}, device={}, memory={}, key={}, process={}, log={})
        for ln in text.splitlines():
            tag, _, rest = ln.partition(":")
            if tag in BULK:
                k, _, v = rest.partition("=")
                r[BULK[tag]][k] = v[:200]
            elif tag == "F":
                r["flag"] = dict.fromkeys(rest.split(), "set")
            elif tag == "D":
                k, _, v = rest.partition(" ")
                r["device"][k] = v
            elif tag == "I" and "Kernel " not in rest:              # where the kernel lies is random (KASLR)
                k, _, v = rest.partition(" : ")
                r["memory"][k.strip()] = v
            elif tag == "K":
                f = rest.split(None, 8)                             # id flags usage timeout perm uid gid type description
                r["key"][" ".join(f[7:])[:120]] = "there"
            elif tag == "P" and rest.split(":")[0] in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs", "Seccomp", "Speculation_Store_Bypass", "SpeculationIndirectBranch"):
                k, _, v = rest.partition(":")
                r["process"][k] = v.strip()
            elif tag == "L":
                m = re.sub(r"^<\d+>\[\s*[\d.]+\]\s?", "", rest)
                r["log"].setdefault(re.sub(r"0x[0-9a-fA-F]+|\b[0-9a-f]{8,}\b|\d+", "#", m)[:160], m[:200])
    return r


KINDS = ("sysctl", "parameter", "file", "flag", "device", "memory", "key", "process")


def stable(boots: list[dict]) -> dict:
    """What every boot without an extra word shows alike. Log: 'must' is in all of them, 'may' in at least one."""
    base = {"S": {k: v for k, v in boots[0]["S"].items() if all(b["S"].get(k) == v for b in boots)}}
    base["unstable"] = {k: sorted({str(b["S"].get(k)) for b in boots}) for k in dict.fromkeys(k for b in boots for k in b["S"]) if k not in base["S"]}
    for kind in KINDS:
        names = dict.fromkeys(k for b in boots for k in b[kind])
        base[kind] = {k: boots[0][kind][k] for k in names if all(b[kind].get(k) == boots[0][kind].get(k) is not None for b in boots)}
        base[kind + "_unstable"] = [k for k in names if k not in base[kind]]
    base["log_must"] = {k: boots[0]["log"][k] for k in boots[0]["log"] if all(k in b["log"] for b in boots)}
    base["log_may"] = set().union(*(b["log"] for b in boots))
    return base


def difference(base: dict, r: dict) -> dict:
    """What one boot shows otherwise: {'state': {name: value}, 'sysctl': {...}, ..., 'log+': [...], 'log-': [...]}; {'noboot': why} if the probe did not get through."""
    if "END" not in r["S"]:
        return {"noboot": f"{r['end']}; {r['why']}"}
    d = {"state": {k: r["S"].get(k, "(absent)") for k in base["S"] if r["S"].get(k) != base["S"][k]}}
    if r["complete"]:
        for kind in KINDS:
            skip = set(base[kind + "_unstable"])
            d[kind] = {k: r[kind].get(k, "(gone)") for k in {**base[kind], **r[kind]} if k not in skip and r[kind].get(k) != base[kind].get(k)}
        d["log+"] = {k: v for k, v in r["log"].items() if k not in base["log_may"]}
        d["log-"] = {k: v for k, v in base["log_must"].items() if k not in r["log"]}
    else:
        d["partial"] = {"port": "no virtio port: only the protection states were read"}
    return {k: v for k, v in d.items() if v}


def both(x: dict, y: dict) -> dict:
    """Only what two boots with the same word show alike counts (a value may differ from boot to boot: then it says so)."""
    if "noboot" in x or "noboot" in y:
        return {"noboot": x.get("noboot") or y["noboot"]} if "noboot" in x and "noboot" in y else {"unsteady": "one of two boots did not get to the probe", **(y if "noboot" in x else x)}
    out = {}
    for kind in x:
        if kind in y and isinstance(x[kind], dict):
            same = {k: v if y[kind][k] == v or kind.startswith("log") else f"{v} / {y[kind][k]}" for k, v in x[kind].items() if k in y[kind]}
            if same:
                out[kind] = same
    return out


def own(word: str, d: dict) -> bool:
    """Only the kernel's messages about this very word, or its own parameter file: the word made them, no second boot is needed to know that."""
    name = word.split("=")[0].replace("-", "_")
    leaf = name.split(".")[-1]
    return set(d) <= {"log+", "parameter"} and all(name in v.replace("-", "_") for v in d.get("log+", {}).values()) and all(k.endswith("/" + leaf) for k in d.get("parameter", {}))


def merge(parts: list[Path], out: Path) -> int:
    """One sweep from its parts, in the word list's order. The parts must be of one kernel, line and list. Each word was compared with the boots
    without an extra word of its own machine, so the machines may have different processors: a row then names its part's states ("base"). Any other
    difference between the machines' states stops the merge, because it would show that they did not start the same system."""
    got = {}
    for p in parts:
        d = json.loads(p.read_text())
        i, n = map(int, d["head"]["part"].split("/"))
        assert i not in got, f"part {i} is there twice"
        got[i] = d
    first = got[min(got)]
    assert sorted(got) == list(range(1, n + 1)), f"parts {sorted(got)} of {n}"
    for i, d in got.items():
        assert all(d["head"][k] == first["head"][k] for k in ("kernel", "iommu", "firmware", "line", "words_sha256")), f"part {i} is of another sweep"
        assert d["head"]["part"].endswith(f"/{n}"), f"part {i} is of another division"
        other = {k: (a, b) for k in {**first["baseline"]["S"], **d["baseline"]["S"]} if (a := first["baseline"]["S"].get(k)) != (b := d["baseline"]["S"].get(k))}
        assert all(k.startswith(("cpu_", "vuln_")) for k in other), f"part {i}'s machine shows other states without an extra word: {other}"
        for r in d["rows"] if other else ():
            r["base"] = {k: b for k, (_, b) in other.items()}
    rows = [r for group in itertools.zip_longest(*(got[i]["rows"] for i in range(1, n + 1))) for r in group if r]
    assert len(rows) == first["head"]["words"] and len({r["word"] for r in rows}) == len(rows), "a word is missing or there twice"
    head = {**first["head"], "part": f"all {n} parts", "seconds": max(d["head"]["seconds"] for d in got.values())}
    write(out, head, first["baseline"], rows)
    print(f"{out}: {len(rows)} words of {head['kernel']}, {head['iommu']}, from {n} parts")
    return 0


def write(out: Path, head: dict, base: dict, rows: list[dict]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:                                         # one line per word: easy to read, easy to compare
        f.write('{"head": ' + json.dumps(head) + ',\n"baseline": ' + json.dumps(base) + ',\n"rows": [\n')
        f.write(",\n".join(json.dumps(r) for r in rows) + "\n]}\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    if "--merge" in sys.argv:
        ap.add_argument("--merge", type=Path, nargs="+", required=True)
        ap.add_argument("--out", type=Path, required=True)
        a = ap.parse_args()
        return merge(a.merge, a.out)
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--kernel", type=Path, required=True)
    ap.add_argument("--words", type=Path, required=True)
    ap.add_argument("--iommu", choices=("intel", "amd"), default="intel")
    ap.add_argument("--firmware", choices=("bios", "efi"), default="bios")
    ap.add_argument("--cert", type=Path, help="--firmware efi: the certificate (PEM) that signed the kernel")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=12)
    ap.add_argument("--only")
    ap.add_argument("--sample", type=int, help="N words spread over the whole list (a trial)")
    ap.add_argument("--base-extra", default="")
    ap.add_argument("--baselines", type=int, default=16)
    a = ap.parse_args()
    old = old_sweep()
    old.KDIR = a.kernel
    protected, source = old.gen_kargs()
    a.line = f"{QUIET} {a.base_extra} {protected}".replace("  ", " ")
    todo = [ln.split("\t")[:2] for ln in a.words.read_text().splitlines() if ln and not ln.startswith("#")]
    todo = [w for w in todo if not a.only or re.search(a.only, w[0])]
    if a.sample:
        todo = todo[:: max(1, len(todo) // a.sample)][:a.sample]
    whole, (i, n) = len(todo), map(int, a.part.split("/"))
    assert 1 <= i <= n, "--part I/N, from 1/N to N/N"
    todo = todo[i - 1::n]
    print(f"{source['kernel']}, {a.iommu}, {a.firmware}: {len(todo)} words, {a.workers} at a time\nline: {a.line}", flush=True)
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="kern-sweep.") as td:
        d = Path(td)
        build(d)
        if a.firmware == "efi":
            firmware(d, a.cert)
        with cf.ThreadPoolExecutor(a.workers) as ex:
            boots = list(ex.map(lambda _: boot(a, d, a.line), range(a.baselines)))      # under the same load as the sweep: shows what is not stable by itself
            bad = [b for b in boots if "END" not in b["S"] or not b["complete"]]
            if bad:
                print("the line without an extra word does not boot:", json.dumps(bad[0], indent=1)[:3000])
                return 2
            base = stable(boots)
            print("baseline:", json.dumps(base["S"], indent=1), "\nnot stable by themselves, not compared:", json.dumps(base["unstable"]),
                  {k: len(base[k + "_unstable"]) for k in KINDS}, "log lines", len(base["log_must"]), "of", len(base["log_may"]),
                  f"\n{a.baselines} baseline boots, {min(b['seconds'] for b in boots)} to {max(b['seconds'] for b in boots)} s", flush=True)

            def one(w):
                x = difference(base, r := boot(a, d, f"{a.line} {w[0]}"))
                if x and not own(w[0], x):
                    x = both(x, difference(base, r := boot(a, d, f"{a.line} {w[0]}")))      # a difference must be reproducible
                return {"word": w[0], "origin": w[1], "seconds": r["seconds"], **({"diff": x} if x else {})}
            rows, t1 = [], time.monotonic()
            for i, row in enumerate(ex.map(one, todo), 1):
                rows.append(row)
                if i % 500 == 0:
                    print(f"{i}/{len(todo)} after {time.monotonic() - t1:.0f} s", flush=True)
    took = round(time.monotonic() - t1)
    base["log_may"] = len(base["log_may"])
    head = {"kernel": source["kernel"], "iommu": a.iommu, "firmware": a.firmware, "protected": protected, "line": a.line, "timeout": a.timeout, "workers": a.workers,
            "seconds": took, "seconds_total": round(time.monotonic() - t0), "baseline_boots": a.baselines, "part": a.part, "words": whole,
            "words_sha256": hashlib.sha256(a.words.read_bytes()).hexdigest(), "protected_source": {k: v for k, v in source.items() if k != "kernel_config"}}
    write(a.out, head, base, rows)
    noboot = sum("noboot" in r.get("diff", {}) for r in rows)
    print(f"{len(rows)} words in {took} s; {sum('state' in r.get('diff', {}) for r in rows)} change a protection state, {noboot} do not reach the probe, "
          f"{sum('diff' in r for r in rows)} change anything at all -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
