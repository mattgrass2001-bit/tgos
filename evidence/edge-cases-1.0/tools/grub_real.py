#!/usr/bin/env python3
"""The simulation's GRUB (tests/softboot.py) against the real one: the base's grubx64.efi, bootupd's static grub.cfg with greenboot's counting
part, and the base's kernel, in QEMU without KVM. Every state of GRUB's environment that matters is started once in both, and the entry that
starts and the environment afterwards are compared.

  PYTHONPATH=src python3 evidence/edge-cases-1.0/tools/grub_real.py /tmp/base/root     (tools/unpack-base.py unpacks the base)

VIRTUAL for GRUB itself: no TGOS system starts here; the kernel's first line on the serial port names the entry and QEMU is stopped.
JOBS=n starts n at a time (4); FIRST=n goes on at case n, after a run that was stopped; COUNTS=-2,-3 takes these values of boot_counter instead.
Needs qemu-system-x86_64, OVMF, mtools and e2fsprogs. No root. Writes only into a new folder in /tmp.
"""
import concurrent.futures
import itertools
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests"))
from softboot import COUNT, FALLBACK, PC, SUCCESS  # noqa: E402

BASE = Path(sys.argv[1])
STATIC = BASE / "usr/lib/bootupd/grub2-static"
OVMF = Path("/usr/share/OVMF")
COUNTS = os.environ["COUNTS"].split(",") if "COUNTS" in os.environ else (None, "4", "1", "0", "-1")
WORK = Path(tempfile.mkdtemp(prefix="grub-real-"))


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, **kw).stdout


def grub_cfg(glued: bool) -> str:
    """As bootupd writes it (evidence/fixes/boot-counting/sources/bootupd-main-grubconfigs.rs). glued: greenboot 0.16.4's fragment has no
    newline at its end."""
    out = (STATIC / "grub-static-pre.cfg").read_text()
    for f in sorted((STATIC / "configs.d").iterdir()):
        text = f.read_text()
        out += f"\n### BEGIN {f.name} ###\n" + (text.rstrip("\n") if glued and "greenboot" in f.name else text) + f"### END {f.name} ###\n"
    return out


def prepare():
    grub = next(BASE.glob("usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi"))
    sh("mkfs.vfat", "-C", WORK / "esp.img", "65536")
    sh("mmd", "-i", WORK / "esp.img", "::/EFI", "::/EFI/BOOT", "::/EFI/fedora")
    sh("mcopy", "-i", WORK / "esp.img", grub, "::/EFI/BOOT/BOOTX64.EFI")
    for d in ("BOOT", "fedora"):
        sh("mcopy", "-i", WORK / "esp.img", STATIC / "grub-static-efi.cfg", f"::/EFI/{d}/grub.cfg")


def started(n: int, kinds: dict, menu: list, env: dict, glued: bool):
    """One start in QEMU: (the entry's name, "menu" or "firmware"; the environment afterwards)."""
    d = WORK / str(n)
    boot = d / "boot"
    (boot / "grub2").mkdir(parents=True)
    (boot / "loader/entries").mkdir(parents=True)
    (boot / "grub2/grub.cfg").write_text(grub_cfg(glued))
    (boot / "grub2/grubenv").write_bytes(("# GRUB Environment Block\n" + "".join(f"{k}={v}\n" for k, v in env.items())).encode().ljust(1024, b"#"))
    os.link(next(BASE.glob("usr/lib/modules/*/vmlinuz")), boot / "vmlinuz")
    for i, v in enumerate(menu):
        kernel = "/vmlinuz" if kinds[v] != "noload" else "/not-there"
        (boot / f"loader/entries/ostree-{len(menu) - i}.conf").write_text(
            f"title {v} (ostree:{i})\nversion {len(menu) - i}\nlinux {kernel}\noptions entry={v}. console=ttyS0 earlyprintk=ttyS0 panic=-1\n")
    sh("mke2fs", "-q", "-t", "ext4", "-L", "boot", "-d", boot, d / "boot.img", "64M")
    sh("cp", OVMF / "OVMF_VARS_4M.fd", d / "vars.fd")
    log = d / "serial.log"
    q = subprocess.Popen([str(x) for x in (
        "qemu-system-x86_64", "-M", "q35", "-m", "512", "-display", "none", "-no-reboot", "-net", "none", "-serial", f"file:{log}",
        "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF}/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={d}/vars.fd",
        "-drive", f"if=virtio,format=raw,readonly=on,file={WORK}/esp.img", "-drive", f"if=virtio,format=raw,cache=writethrough,file={d}/boot.img")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # A kernel says its first line about 5 s after the start, 20 s when GRUB first waits for a key after an error; 90 s without one: its menu.
    said, until = "menu", time.time() + 90
    while time.time() < until:
        text = log.read_bytes().decode(errors="replace") if log.exists() else ""
        if m := re.search(r"entry=(\w)\.", text):
            said = m[1]
            break
        if q.poll() is not None:
            said = "firmware"                                   # fwsetup resets the PC, and -no-reboot ends QEMU
            break
        time.sleep(0.3)
    q.kill()
    q.wait()
    raw = sh("debugfs", "-R", "cat /grub2/grubenv", d / "boot.img").decode()
    return said, dict(ln.split("=", 1) for ln in raw.splitlines() if "=" in ln and not ln.startswith("#"))


def simulated(kinds, menu, env, glued):
    pc = PC(kinds, menu, env, saves_success=not glued)
    pc.check = lambda before: "check"                            # GRUB's part only
    pc.tgos = lambda word: None
    said = pc.start()
    return (pc.booted if said in ("check", "dies") else said), dict(pc.env)


def main():
    prepare()
    cases = []
    for menu, kind, count, success, fallback, glued in itertools.product(
            (["A", "B"], ["A"]), ("ok", "noload"), COUNTS, (None, "0", "1"), (None, "1"), (False, True)):
        env = {k: v for k, v in ((COUNT, count), (SUCCESS, success), (FALLBACK, fallback)) if v is not None}
        cases.append(({"A": kind, "B": "ok"}, menu, env, glued))
    cases, wrong = cases[int(os.environ.get("FIRST", "0")):], 0
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("JOBS", "4"))) as pool:
        for case, real in zip(cases, pool.map(lambda nc: started(nc[0], *nc[1]), enumerate(cases))):
            kinds, menu, env, glued = case
            model = simulated(*case)
            same = real == model
            wrong += not same
            print(f"{'same ' if same else 'OTHER'} menu {'/'.join(menu)}{' (A cannot be loaded)' if kinds['A'] == 'noload' else ''}, "
                  f"{'glued' if glued else 'saved'}, {env or 'nothing set'} -> {real[0]} {real[1]}" + ("" if same else f"   SIMULATED {model[0]} {model[1]}"), flush=True)
    print(f"{len(cases)} starts, {wrong} not as simulated")
    return wrong != 0


if __name__ == "__main__":
    sys.exit(main())
