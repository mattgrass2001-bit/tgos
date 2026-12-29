#!/usr/bin/python3
"""Which drivers from outside the kernel load while Secure Boot is off, in Protected Gaming Mode and in General mode (E-923, KI-554)? The base's own kernel starts in a small VM whose UEFI firmware has Secure
Boot off. Universal Blue's certificate lies in the variable MokListRT, where shim leaves the enrolled keys for the kernel. It needs neither KVM nor root nor an installed system.

    PYTHONPATH=src python3 evidence/fixes/secure-boot-off/drivers-vm.py . BASE [OUTPUT]          BASE: unpacked by tools/unpack-base.py
"""
import importlib.util
import lzma
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from tgos.bootentries import general_options, load_canonical

repo, base = Path(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("small", repo / "lab/small-kernel-vm.py")
small = importlib.util.module_from_spec(spec)
spec.loader.exec_module(small)
modules, = (base / "usr/lib/modules").glob("*")
WANTED = ("ff-memless", "xone_gip", "xone_dongle", "wl", "hid-tmff-new", "hid-logitech-new", "nct6687")
OVMF = Path("/usr/share/OVMF")

INIT = r'''#!/usr/bin/python3 -I
import ctypes, os
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("securityfs", "/sys/kernel/security"), ("efivarfs", "/sys/firmware/efi/efivars")):
    os.makedirs(where, exist_ok=True)
    if libc.mount(b"none", where.encode(), kind.encode(), 0, None):
        print("cannot mount", kind, os.strerror(ctypes.get_errno()))
VARS = "/sys/firmware/efi/efivars/"
MOK = VARS + "MokListRT-605dab50-e046-4300-abb6-3dd810dd8b23"
def read(f):
    with open(f, "rb") as x:
        return x.read()
line = read("/proc/cmdline").decode()
try:
    if "store-the-key" in line:
        with open(MOK, "wb", buffering=0) as f:
            f.write(bytes((7, 0, 0, 0)) + read("/moklist"))
        print("the key is stored:", len(read(MOK)) - 4, "bytes")
    else:
        sb = VARS + "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
        print("kernel", os.uname().release, "| SecureBoot =", read(sb)[4] if os.path.exists(sb) else "no variable", "| MokListRT:", len(read(MOK)) - 4, "bytes | lockdown",
              read("/sys/kernel/security/lockdown").decode().strip(), "| sig_enforce", read("/sys/module/module/parameters/sig_enforce").decode().strip())
        print("command line:", line.strip())
        for name in read("/order").decode().split():
            f = os.open(f"/mods/{name}.ko", os.O_RDONLY)
            bad = libc.syscall(313, f, b"", 0)
            print("   " + name + ":", os.strerror(ctypes.get_errno()) if bad else "loaded")
    print("THE END", flush=True)
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
'''


def files() -> list:
    """The files of WANTED, each behind the ones that modules.dep names for it."""
    table = dict(line.split(":", 1) for line in (modules / "modules.dep").read_text().splitlines())
    paths = {Path(k).name.split(".")[0]: k for k in table}
    return list(dict.fromkeys(f for w in WANTED for f in [*reversed(table[paths[w]].split()), paths[w]]))


cert = (base / "etc/pki/akmods/certs/akmods-ublue.der").read_bytes()
size = 16 + len(cert)                                                            # one EFI_SIGNATURE_LIST with one certificate, whose owner is shim
moklist = uuid.UUID("a5c059a1-94e4-4aa7-87b5-ab155c2bf072").bytes_le + (28 + size).to_bytes(4, "little") + bytes(4) + size.to_bytes(4, "little") + uuid.UUID("605dab50-e046-4300-abb6-3dd810dd8b23").bytes_le + cert
more = {"moklist": moklist, "order": " ".join(Path(f).name.split(".")[0] for f in files()).encode()}
more |= {f"mods/{Path(f).name.split('.')[0]}.ko": lzma.open(modules / f).read() if f.endswith(".xz") else (modules / f).read_bytes() for f in files()}
lsm = re.search(r'CONFIG_LSM="([^"]*)"', (modules / "config").read_text())[1]
protected = " ".join(w.replace("@LSM@", lsm) for w in (repo / "data/protected-kargs.conf").read_text().splitlines() if w and not w.startswith("#"))
general, _ = general_options(protected, load_canonical(repo / "data/protected-kargs.conf"))

out = ""
with tempfile.TemporaryDirectory() as name:
    folder = Path(name)
    small.initrd(base, folder / "initrd", INIT.encode(), more)
    shutil.copy(OVMF / "OVMF_VARS_4M.fd", folder / "vars")
    for title, line in {"the key is put where shim leaves it": "store-the-key", "Protected Gaming Mode": protected, "General mode, with the line that `tgos bootentries` makes of the protected one": general}.items():
        said = subprocess.run(["qemu-system-x86_64", "-M", "q35,smm=on", "-global", "driver=cfi.pflash01,property=secure,value=on", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-nographic", "-no-reboot", "-net", "none",
                               "-drive", f"if=pflash,unit=0,format=raw,readonly=on,file={OVMF / 'OVMF_CODE_4M.secboot.fd'}", "-drive", f"if=pflash,unit=1,format=raw,file={folder / 'vars'}",
                               "-kernel", modules / "vmlinuz", "-initrd", folder / "initrd", "-append", f"console=ttyS0 loglevel=6 panic=-1 {line}"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=500).stdout.decode(errors="replace").replace("\r", "")
        keep = [x for x in said.splitlines() if re.match(r"(kernel \S+ \||command line:|   \S+: |the key is stored|cannot mount|THE END)|\[.*(is rejected|verification failed|integrity: |Lockdown: |taint)", x)]
        out += f"=== {title}\n" + "\n".join(keep) + "\n\n"
        if "THE END" not in said:
            out += said[-3000:]
            break
print(out)
if len(sys.argv) > 3:
    Path(sys.argv[3]).write_text(out)
