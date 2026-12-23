"""The base's own kernel in QEMU, with USB devices that are plugged in and pulled out while `tgos-usb-while-locked` runs. About two minutes, without KVM too.

    python3 -I evidence/fixes/usb-while-locked/small-vm/run.py UNPACKED-BASE        (unpacked by tools/unpack-base.py)

guest.py is the first program in the VM. A line "HOST: command {arguments}" of it is given to QEMU (QMP), and "ASLEEP: [[command, {arguments}], ...]" is done two seconds later, while the VM sleeps.
The screen is a stand-in there: a file says whether it is open."""
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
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
    vm.INIT = (HERE / "guest.py").read_text()
    drivers = next((BASE / "usr/lib/modules").glob("*/kernel/drivers"))
    vm.EXTRA = {Path(n).name: drivers / n for n in ("net/mii.ko", "net/usb/usbnet.ko", "net/usb/cdc_ether.ko", "hid/hid-cherry.ko")} | {L + "tgos-usb-while-locked": REPO / "image/files" / L / "tgos-usb-while-locked", L + "tgos-screen-open": SCREEN, "usr/bin/gdbus": LOGIND, "usr/bin/timeout": SYSTEM}
    text = source[source.index("def initrd("):source.index("def start(")]
    for old, new in (('    files["usr/lib64/ld-linux-x86-64.so.2"] = loader\n', '    files["usr/lib64/ld-linux-x86-64.so.2"] = loader\n    files |= EXTRA\n'),
                     ('next(library.glob("lib-dynload/_ctypes.*.so"))', '*(next(library.glob(f"lib-dynload/{m}.*.so")) for m in ("_ctypes", "_hashlib", "_socket", "select", "_posixsubprocess", "_json"))')):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    exec(text, vm.__dict__)
    vm.initrd(BASE, target)


def main() -> int:
    work, failed, talk = Path(tempfile.mkdtemp(prefix="usb-vm.")), 1, None
    initrd(work / "initrd")
    (work / "disk").write_bytes(bytes(1 << 20))
    disks = [w for n in ("d1", "d2") for w in ("-blockdev", f"driver=raw,node-name={n},read-only=on,file.driver=file,file.filename={work}/disk")]
    vm = subprocess.Popen(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-nographic", "-no-reboot", "-net", "none", "-netdev", "user,id=n,restrict=on", "-monitor", "none",
                           "-kernel", str(next((BASE / "usr/lib/modules").glob("*/vmlinuz"))), "-initrd", str(work / "initrd"), "-append", "console=ttyS0 quiet loglevel=4 panic=-1", "-serial", "stdio",
                           "-qmp", f"unix:{work}/qmp,server,nowait", "-chardev", "null,id=nobody", "-device", "qemu-xhci,id=x,p2=12,p3=12", *disks], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    end = time.monotonic() + 300

    def ask(command: str, arguments: dict) -> dict:
        talk.write(json.dumps({"execute": command, "arguments": arguments}) + "\n")
        talk.flush()
        while not {"return", "error"} & (answer := json.loads(talk.readline())).keys():
            pass
        return answer
    for line in vm.stdout:
        print(line := line.decode(errors="replace").rstrip("\r\n"), flush=True)
        orders = [(m[1], json.loads(m[2]))] if (m := re.search(r"HOST: (\w+) (\{.*\})", line)) else json.loads(m[1]) if (m := re.search(r"ASLEEP: (\[.*\])", line)) else []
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
