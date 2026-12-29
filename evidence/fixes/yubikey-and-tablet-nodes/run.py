"""The base's own kernel, udevd and rules in a small VM, with made-up YubiKeys, a keyboard and a tablet, before and after the two repairs (KI-556, KI-557, D-474), while one account and then another is at the screen.
Five to eight minutes without KVM.

    python3 -I evidence/fixes/yubikey-and-tablet-nodes/run.py UNPACKED-BASE       (unpacked by tools/unpack-base.py)

guest.py is the first program in the VM. It is the devices (over USB/IP, the kernel's own way to a USB device that is elsewhere) and starts the base's `ykchalresp` and `ykman` as the person at the screen."""
import importlib.util
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE, BASE = Path(__file__).resolve().parent, Path(sys.argv[1]).resolve()
REPO, RULE, BEFORE = HERE.parents[2], "image/files/usr/lib/udev/rules.d/72-tgos-input-access.rules", "ae80e48f"
KEYBOARD = "1532 0221"                                                        # one of the keyboards in 60-openrgb.rules
STOPGAP = 'SUBSYSTEM=="usb", ATTR{idVendor}=="1050", TAG+="uaccess"\nSUBSYSTEM=="hidraw", KERNELS=="0003:1050:*", TAG+="uaccess"\n'     # the way until 0.9 that KI-556 names
TABLETS = "".join(f'{which}, ATTRS{{idVendor}}=="256c", ATTRS{{idProduct}}=="006e", TAG+="uaccess", TAG+="udev-acl"\n' for which in ('KERNEL=="hidraw*"', 'SUBSYSTEM=="usb"'))    # as OpenTabletDriver's generate-rules.sh writes them


def files() -> dict:
    """What the VM needs besides Python: udev and its rules, Yubico's programs, their libraries."""
    python = next(p.name for p in (BASE / "usr/lib").glob("python3.*"))
    programs = ["usr/bin/udevadm", "usr/lib/udev/fido_id", "usr/bin/ykchalresp", "usr/bin/ykman"]
    more = {p: BASE / p for p in programs + ["etc/udev/hwdb.bin", "usr/lib64/libpcsclite.so.1", "usr/lib64/libacl.so.1", "usr/lib64/libkmod.so.2"]} | {"usr/lib/systemd/systemd-udevd": BASE / "usr/bin/udevadm"}
    more |= {str(f.relative_to(BASE)): f for d in ("usr/lib/udev/rules.d", "etc/udev/rules.d") for f in (BASE / d).glob("*.rules")}
    more |= {str(f.relative_to(REPO / "image/files")): f for f in (REPO / "image/files/usr/lib/udev/rules.d").glob("*.rules")}
    for d in ("lib", "lib64"):
        for part in ("yubikit", "ykman", "yubikey_manager-*", "click", "fido2", "keyring", "jeepney", "secretstorage", "cryptography", "smartcard", "cffi", "_cffi_backend*", "jaraco", "more_itertools", "pycparser", "pskc"):
            for top in (BASE / "usr" / d / python / "site-packages").glob(part):
                more |= {str(f.relative_to(BASE)): f for f in ([top] if top.is_file() else top.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}
    more |= {f"{m}.ko": next((BASE / "usr/lib/modules").glob(f"*/kernel/drivers/usb/usbip/{m}.ko")) for m in ("usbip-core", "vhci-hcd")}
    more |= {str(f.relative_to(BASE)): f for f in next((BASE / "usr/lib64").glob(python + "/lib-dynload")).glob("*.so")}
    loader = BASE / "usr/lib64/ld-linux-x86-64.so.2"
    for f in [f for n, f in more.items() if n in programs[:3] or ".so" in n]:
        said = subprocess.run([loader, "--library-path", f"{BASE}/usr/lib64:{BASE}/usr/lib64/systemd", "--list", f], capture_output=True, text=True).stdout
        more |= {f"usr/lib64/{Path(p).name}": Path(p) for p in re.findall(r"=> (/\S+)", said)}
    more["usr/libexec/tgos/tgos-hid-keyboard"] = REPO / "image/files/usr/libexec/tgos/tgos-hid-keyboard"
    return more | {"rule.before": subprocess.run(["git", "-C", REPO, "show", f"{BEFORE}:{RULE}"], capture_output=True, check=True).stdout, "rule.after": REPO / RULE, "tablets.rules": TABLETS.encode(), "stopgap.rules": STOPGAP.encode()}


def main() -> int:
    spec = importlib.util.spec_from_file_location("small_kernel_vm", REPO / "lab/small-kernel-vm.py")
    vm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vm)
    v, p = KEYBOARD.split()
    if not re.search(rf'idVendor\}}=="{v}", ATTRS\{{idProduct\}}=="{p}", TAG\+="uaccess"', (BASE / "usr/lib/udev/rules.d/60-openrgb.rules").read_text()):
        raise SystemExit("60-openrgb.rules does not name the keyboard")
    with tempfile.TemporaryDirectory() as work:
        vm.initrd(BASE, Path(work, "initrd"), (HERE / "guest.py").read_text().replace("(KEYBOARD)", f"({v}:{p})").replace('"KEYBOARD"', f'"{KEYBOARD}"').encode(), files())
        said = vm.start(next((BASE / "usr/lib/modules").glob("*/vmlinuz")), Path(work, "initrd"), "loglevel=1")
    print(re.sub(r"(?s)^.*?(?=kernel \d)", "", said).partition("\nTHE END")[0].strip())
    return int("\nTHE END\n" not in said)


if __name__ == "__main__":
    sys.exit(main())
