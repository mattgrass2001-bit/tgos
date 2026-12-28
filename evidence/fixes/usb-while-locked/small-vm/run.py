"""The base's own kernel in QEMU, with USB devices that are plugged in and pulled out while `tgos-devices-while-locked` runs. About two minutes, without KVM too.

    python3 -I evidence/fixes/usb-while-locked/small-vm/run.py UNPACKED-BASE [pci | dock | card | razer]        (unpacked by tools/unpack-base.py)

guest.py is the first program in the VM; with "pci" or "dock" it is evidence/fixes/pci-while-locked/small-vm/guest.py, with devices for PCI Express slots, with "card" evidence/fixes/cards-while-locked/small-vm/guest.py, with SD cards, and with "razer" evidence/fixes/razer-while-locked/small-vm/guest.py, with openrazer's driver and the base's programs that give a device another driver. A line "HOST: command {arguments}" of it is given to QEMU (QMP), and "ASLEEP: [[command, {arguments}], ...]" is done two seconds later, while the VM sleeps.
The screen is a stand-in there: a file says whether it is open."""
import importlib.util
import json
import lzma
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE, PCI, CARD, RAZER = Path(__file__).resolve().parent, sys.argv[2:] in (["pci"], ["dock"]), sys.argv[2:] == ["card"], sys.argv[2:] == ["razer"]
REPO, BASE, L = HERE.parents[3], Path(sys.argv[1]), "usr/libexec/tgos/"
SCREEN = b'#!/usr/bin/python3 -I\nimport os, sys\nsys.exit(0 if os.path.exists("/tmp/open") else 1)\n'
SYSTEM = b'#!/usr/bin/python3 -I\nprint("running")\n'                                  # systemctl is-system-running
LOGIND = b'''#!/usr/bin/python3 -I
import os, time
was = None
while True:
    if (now := os.path.exists("/tmp/open")) != was:
        print("changed", flush=True)
    was = now
    time.sleep(0.05)
'''


def initrd(target: Path) -> None:
    """lab/small-kernel-vm.py's own, with this guest, the program and some more of Python's parts."""
    source = (REPO / "lab/small-kernel-vm.py").read_text()
    spec = importlib.util.spec_from_file_location("small_kernel_vm", REPO / "lab/small-kernel-vm.py")
    vm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vm)
    vm.INIT = (REPO / f"evidence/fixes/{'pci' if PCI else 'cards' if CARD else 'razer'}-while-locked/small-vm" if PCI or CARD or RAZER else HERE).joinpath("guest.py").read_text()
    drivers = next((BASE / "usr/lib/modules").glob("*/kernel/drivers"))
    vm.EXTRA = {Path(n).name: drivers / n for n in ("net/mii.ko", "net/usb/usbnet.ko", "net/usb/cdc_ether.ko", "hid/hid-cherry.ko", "net/ethernet/intel/e1000e/e1000e.ko",
                                               "mmc/core/mmc_core.ko", "misc/rpmb-core.ko", "mmc/core/mmc_block.ko", "mmc/host/sdhci.ko", "mmc/host/sdhci-uhs2.ko", "mmc/host/cqhci.ko", "mmc/host/sdhci-pci.ko")} | {L + "tgos-devices-while-locked": REPO / "image/files" / L / "tgos-devices-while-locked", L + "tgos-screen-open": SCREEN, "usr/bin/gdbus": LOGIND, "usr/bin/timeout": SYSTEM}
    if RAZER:
        vm.EXTRA |= razer(target.parent)
    text = source[source.index("def initrd("):source.index("def start(")]
    for old, new in (('    files["usr/lib64/ld-linux-x86-64.so.2"] = loader\n', '    files["usr/lib64/ld-linux-x86-64.so.2"] = loader\n    files |= EXTRA\n'),
                     ('next(library.glob("lib-dynload/_ctypes.*.so"))', '*(next(library.glob(f"lib-dynload/{m}.*.so")) for m in ("_ctypes", "_hashlib", "_socket", "select", "_posixsubprocess", "_json"))')):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    exec(text, vm.__dict__)
    vm.initrd(BASE, target)


def razer(work: Path) -> dict:
    """The base's programs that take a device away from the plain driver, as they are ("base-") and as the image has them ("image-"), a shell for them, and the drivers that they want."""
    spec = importlib.util.spec_from_file_location("quiet_start", REPO / "image/build/quiet-start.py")
    quiet = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(quiet)
    found, names = {}, ("usr/lib/udev/razer_mount", "usr/lib/udev/rules.d/72-logitech-g923-rebind.rules")
    for name in names:
        (work / "image" / name).parent.mkdir(parents=True, exist_ok=True)
        (work / "image" / name).write_text((BASE / name).read_text())
        found["base-" + Path(name).name] = BASE / name
    quiet.edit(work / "image", [e for e in quiet.EDITS if e[0] in names])
    found |= {"image-" + Path(name).name: work / "image" / name for name in names}
    for program in ("bash", "cat", "grep", "sleep", "chgrp", "readlink", "basename"):
        found[f"usr/bin/{program}"] = BASE / "usr/bin" / program
        said = subprocess.run([BASE / "usr/lib64/ld-linux-x86-64.so.2", "--library-path", BASE / "usr/lib64", "--list", BASE / "usr/bin" / program], capture_output=True, text=True, check=True).stdout
        found |= {f"usr/lib64/{Path(p).name}": Path(p) for p in re.findall(r"=> (/\S+)", said)}
    extra = next((BASE / "usr/lib/modules").glob("*/extra"))
    return found | {n: lzma.decompress((extra / f"{folder}/{n}.xz").read_bytes()) for folder, n in (("openrazer", "razerkbd.ko"), ("logitech-trueforce", "hid-logitech-dd.ko"))}


def main() -> int:
    work, failed, talk = Path(tempfile.mkdtemp(prefix="usb-vm.")), 1, None
    initrd(work / "initrd")
    (work / "disk").write_bytes(bytes(1 << 20))
    disks = [w for n in ("d1", "d2") for w in ("-blockdev", f"driver=raw,node-name={n},read-only=on,file.driver=file,file.filename={work}/disk")]
    # Slots with the hot plug of PCI Express itself, as in a Thunderbolt dock, not that of QEMU's ACPI tables.
    slots = [w for n in range(1, 7) for w in ("-device", f"pcie-root-port,id=rp{n},chassis={n},slot={n}")] + ["-global", "ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off"] if PCI else ["-device", "qemu-xhci,id=x,p2=12,p3=12"]
    if CARD:
        for n in (1, 2):                                                        # the size is all that tells QEMU's cards apart
            with (work / f"card{n}").open("wb") as f:
                f.truncate(n * (64 << 20))
            disks += ["-blockdev", f"driver=raw,node-name=c{n},file.driver=file,file.filename={work}/card{n}"]
        for n in (3, 4):
            with (work / f"card{n}").open("wb") as f:
                f.truncate((n - 2) * (64 << 20))
            disks += ["-blockdev", f"driver=raw,node-name=c{n},file.driver=file,file.filename={work}/card{n}"]
        slots = ["-device", "sdhci-pci", "-drive", "if=none,id=slot", "-device", "sd-card,id=card,drive=slot", "-device", "qemu-xhci", "-drive", "if=none,id=slot2", "-device", "usb-bot,id=bot", "-device", "scsi-hd,removable=on,bus=bot.0,id=reader,drive=slot2"]
    vm = subprocess.Popen(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-nographic", "-no-reboot", "-net", "none", "-netdev", "user,id=n,restrict=on", "-monitor", "none",
                           "-kernel", str(next((BASE / "usr/lib/modules").glob("*/vmlinuz"))), "-initrd", str(work / "initrd"), "-append", "console=ttyS0 quiet loglevel=4 panic=-1 what=" + "".join(sys.argv[2:]), "-serial", "stdio",
                           "-qmp", f"unix:{work}/qmp,server,nowait", "-chardev", "null,id=nobody", *slots, *disks], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    end = time.monotonic() + 300

    def ask(command: str, arguments: dict) -> dict:
        talk.write(json.dumps({"execute": command, "arguments": arguments}) + "\n")
        talk.flush()
        while not {"return", "error"} & (answer := json.loads(talk.readline())).keys():
            pass
        return answer
    for line in vm.stdout:
        print(line := line.decode(errors="replace").rstrip("\r\n"), flush=True)
        orders = [(m[1], json.loads(m[2]))] if (m := re.search(r"HOST: ([\w-]+) (\{.*\})", line)) else json.loads(m[1]) if (m := re.search(r"ASLEEP: (\[.*\])", line)) else []
        if orders:
            if talk is None:
                s = socket.socket(socket.AF_UNIX)
                s.connect(f"{work}/qmp")
                talk = s.makefile("rw")
                talk.readline()
                ask("qmp_capabilities", {})
            time.sleep(2 * ("ASLEEP" in line))
            for command, arguments in orders:
                if "error" in (answer := ask(command, arguments)):
                    print("QEMU:", answer["error"]["desc"], flush=True)
                time.sleep(0.1)
        if m := re.search(r"checks failed: (\d+)", line):
            failed = int(m[1])
        if time.monotonic() > end:
            vm.kill()
    vm.wait()
    shutil.rmtree(work)
    return int(failed != 0)


if __name__ == "__main__":
    sys.exit(main())
