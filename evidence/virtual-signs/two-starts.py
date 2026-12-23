#!/usr/bin/python3
"""Two small virtual machines with a software TPM, and what `tgos status` says in each (E-690, E-691; README.md beside this file).

  first       an ordinary virtual machine starts, with its own TPM
  handed on   the same TPM stays switched on, and a second virtual machine starts with it. A real chip that a PC hands on to a virtual
              machine is in the same state: another start is in it, and the machine cannot take that back.

In each machine `tgos status` runs twice: with systemd-detect-virt's real answer, and with a stand-in for it that says "none". So no machine
has to be disguised to see what the check says about one that systemd does not report (D-356).

  two-starts.py BASE TREE     BASE: an unpacked Bazzite (tools/unpack-base.py); TREE: the checkout whose tgos runs in them

Needs QEMU, OVMF, swtpm and swtpm_setup, not root and not KVM: about 90 seconds on 4 processors. No machine has a disk or a network.
"""
import base64
import json
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path

ROWS = ("TPM-1", "VIRT-1", "MB-1", "MB-2")
INIT = r'''#!/usr/bin/python3 -I
import base64, ctypes, os, subprocess, zlib
libc = ctypes.CDLL(None)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run"), ("tmpfs", "/var"),
                    ("securityfs", "/sys/kernel/security"), ("efivarfs", "/sys/firmware/efi/efivars")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
os.makedirs("/tmp/none")
with open("/tmp/none/systemd-detect-virt", "w") as f:
    f.write("#!/usr/bin/python3\nprint('none')\nraise SystemExit(1)\n")
os.chmod("/tmp/none/systemd-detect-virt", 0o755)
try:
    for name, path in (("systemd's own answer", "/usr/bin"), ("systemd's answer is none", "/tmp/none:/usr/bin")):
        p = subprocess.run(["/usr/bin/python3", "-m", "tgos.cli", "status", "--json"], capture_output=True,
                           env={"PATH": path, "PYTHONPATH": "/tgos/src", "HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"})
        text = base64.b64encode(zlib.compress(p.stdout)).decode()
        print(f"@@{name}|{len(text)}", *("@" + text[i:i + 900] for i in range(0, len(text), 900)), "@@", sep="\n", flush=True)
finally:
    libc.reboot(0x4321FEDC)
'''


def initrd(base: Path, tree: Path, to: Path) -> None:
    """Python, systemd-detect-virt and TGOS's own code, as an archive that the kernel unpacks."""
    lib = base / "usr/lib64"
    python = next(p for p in (base / "usr/bin").glob("python3.*") if re.fullmatch(r"python3\.\d+", p.name))
    library, packages = lib / python.name, lib / python.name / "site-packages"
    detect = base / "usr/bin/systemd-detect-virt"
    skip = re.compile(r"/(__pycache__|test|idlelib|tkinter|ensurepip|pydoc_data|site-packages)/")
    found = [f for f in library.rglob("*") if not skip.search(f"{f}/")]
    found += [f for name in ("cryptography", "cffi", "yaml", "_yaml") for f in (packages / name).rglob("*") if "__pycache__" not in str(f)]
    found += [*packages.glob("_cffi_backend*.so"), *(base / f"usr/lib/{python.name}/site-packages/pycparser").rglob("*.py")]
    files = {str(f.relative_to(base)): f for f in found if f.is_file()}
    files |= {"init": INIT.encode(), f"usr/bin/{python.name}": python, "usr/bin/python3": python, "usr/bin/systemd-detect-virt": detect}
    loader = lib / "ld-linux-x86-64.so.2"
    for program in [python, detect, *(f for f in found if ".so" in f.suffixes)]:
        said = subprocess.run([loader, "--library-path", f"{lib}:{lib}/systemd", "--list", program], capture_output=True, text=True).stdout
        files |= {f"usr/lib64/{Path(p).name}": Path(p) for p in re.findall(r"=> (/\S+)", said)}
    files["usr/lib64/ld-linux-x86-64.so.2"] = loader
    files |= {f"tgos/{f.relative_to(tree)}": f for d in ("src", "data") for f in (tree / d).rglob("*") if f.is_file() and "__pycache__" not in str(f)}
    with to.open("wb") as out:
        def entry(name, mode, data):
            head = b"070701" + b"".join(b"%08X" % n for n in (0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0)) + name.encode() + b"\0"
            out.write(head + bytes(-len(head) % 4) + data + bytes(-len(data) % 4))
        for folder in sorted({str(p) for f in files for p in Path(f).parents if str(p) != "."}):
            entry(folder, 0o40755, b"")
        entry("lib64", 0o120777, b"usr/lib64")
        for name, source in files.items():
            entry(name, 0o100755, source if isinstance(source, bytes) else source.read_bytes())
        entry("TRAILER!!!", 0, b"")


class Chip:
    """A software TPM and a relay between it and QEMU. QEMU tells an emulated TPM to reset when a machine starts; it never does that to
    a real chip. With `on`, the relay keeps those orders from the TPM, so that the next machine finds it as the last one left it."""
    ORDERS = (0x02, 0x03, 0x0E, 0x11)                      # INIT, SHUTDOWN, STOP, SET_BUFFERSIZE (swtpm's control channel)

    def __init__(self, where: Path):
        self.where, self.on, self.count, self.answers = where, False, 0, {}
        (where / "tpm").mkdir(parents=True)
        subprocess.run(["swtpm_setup", "--tpm2", "--tpmstate", where / "tpm", "--pcr-banks", "sha256"], check=True, capture_output=True)
        self.program = subprocess.Popen(["swtpm", "socket", "--tpm2", "--tpmstate", f"dir={where / 'tpm'}", "--ctrl", f"type=unixio,path={where}/control"])
        while not (where / "control").exists():
            time.sleep(0.02)
        self.control = socket.socket(socket.AF_UNIX)
        self.control.connect(str(where / "control"))
        self.data, theirs = socket.socketpair()
        socket.send_fds(self.control, [struct.pack(">I", 0x10)], [theirs.fileno()])      # SET_DATAFD
        assert self.control.recv(4) == bytes(4)

    def socket_for_qemu(self) -> str:
        self.count += 1
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(f"{self.where}/qemu{self.count}")
        listener.listen(1)
        threading.Thread(target=self.orders, args=(listener,), daemon=True).start()
        return f"{self.where}/qemu{self.count}"

    def orders(self, listener) -> None:
        qemu, _ = listener.accept()
        while True:
            message, given, _, _ = socket.recv_fds(qemu, 4096, 1)
            if not message:
                return
            order = struct.unpack(">I", message[:4])[0]
            if given:
                threading.Thread(target=self.commands, args=(socket.socket(fileno=given[0]),), daemon=True).start()
                qemu.send(bytes(4))
            elif order == 0x03 or self.on and order in self.ORDERS:
                qemu.send(self.answers.get(order, bytes(4)))
            else:
                self.control.send(message)
                self.answers[order] = self.control.recv(4096)
                qemu.send(self.answers[order])

    def commands(self, qemu) -> None:
        def whole(s):
            data = s.recv(8192)
            while data and len(data) < struct.unpack(">I", data[2:6])[0]:
                data += s.recv(8192)
            return data
        while command := whole(qemu):
            self.data.sendall(command)
            qemu.sendall(whole(self.data))


def start(kernel: Path, archive: Path, chip: Chip, work: Path) -> dict:
    """Starts a machine; what `tgos status` said in it, by systemd's answer."""
    ovmf = Path("/usr/share/OVMF")
    shutil.copy(ovmf / "OVMF_VARS_4M.fd", work / "vars.fd")
    p = subprocess.run(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "2500", "-nographic", "-no-reboot", "-net", "none",
                        "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={ovmf}/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,unit=1,file={work}/vars.fd",
                        "-kernel", kernel, "-initrd", archive, "-append", "console=ttyS0 quiet loglevel=3 panic=-1 ima_policy=tcb",
                        "-chardev", f"socket,id=c,path={chip.socket_for_qemu()}", "-tpmdev", "emulator,id=t,chardev=c", "-device", "tpm-crb,tpmdev=t"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    said = {}
    for name, size, body in re.findall(r"@@([^|\n]+)\|(\d+)\n((?:@[^@\n]*\n)+)@@", p.stdout.decode(errors="replace").replace("\r", "")):
        text = "".join(line[1:] for line in body.splitlines())
        said[name] = json.loads(zlib.decompress(base64.b64decode(text))) if len(text) == int(size) else None
    return said


def main() -> int:
    base, tree = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    kernel, = (base / "usr/lib/modules").glob("*/vmlinuz")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        initrd(base, tree, work / "initrd")
        chip, fine = Chip(work / "chip"), True
        try:
            for chip.on, machine in ((False, "first"), (True, "handed on")):
                said = start(kernel, work / "initrd", chip, work)
                fine &= len(said) == 2 and None not in said.values()
                for answer, status in said.items():
                    rows = {c["id"]: c for c in (status or {}).get("checks", [])}
                    print(f"\n{machine}, {answer}")
                    for i in ROWS:
                        print(f"  {i:7}{rows[i]['status']:8}{rows[i]['detail'][:480]}" if i in rows else f"  {i:7}no row")
        finally:
            chip.program.kill()
    return 0 if fine else 1


if __name__ == "__main__":
    sys.exit(main())
