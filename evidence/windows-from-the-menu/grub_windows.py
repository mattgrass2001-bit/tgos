#!/usr/bin/env python3
"""GRUB's own Windows line and the count of starts (KI-492), in Bazzite's real GRUB, in QEMU without KVM.

The base's grub2-mkconfig writes the boot menu, once with the base's 30_os-prober and once with TGOS's step in it (image/build/os-prober-count.sh, put in as
image/build/build.sh does). Two programs are stand-ins, because no real disk is there to ask: grub2-probe, and os-prober, which answers with one line for Windows.
"Windows" is a small program on the EFI partition that says its name on the screen and stops. Then the base's grubx64.efi starts with that menu, the Windows line is
picked with the keyboard, and the environment block of GRUB is read. Each case is one start; two make several starts one after another. The last one has a boot disk that refuses
every write.

  python3 evidence/windows-from-the-menu/grub_windows.py /tmp/base/root      (as root; tools/unpack-base.py unpacks the base)

VIRTUAL for GRUB itself; no TGOS system and no real Windows starts here. Needs qemu-system-x86_64, OVMF, mtools, e2fsprogs, grub-mkstandalone with the x86_64-efi
modules (Ubuntu: grub-efi-amd64-bin) and unshare. Writes only into a new folder in /tmp and, in a mount namespace of its own, over the base's folder.
"""
import concurrent.futures
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASE = Path(sys.argv[1])
OVMF = Path("/usr/share/OVMF")
WORK = Path(tempfile.mkdtemp(prefix="grub-windows-"))
PROBE = """#!/usr/bin/bash
t="" d=""
while [[ $# -gt 0 ]]; do case $1 in --target=*) t=${1#--target=} ;; --target | -t) t=$2; shift ;; --device) d=$2; shift ;; esac; shift; done
if [[ $d == /dev/vda1 ]]; then
  case $t in partmap) echo gpt ;; fs) echo fat ;; fs_uuid) echo ABCD-1234 ;; esac
  exit 0
fi
case $t in
  device) echo /dev/vdb ;; fs) echo ext2 ;; fs_uuid) echo 11111111-2222-3333-4444-555555555555 ;; partuuid) echo aa ;; drive) echo '(hd1)' ;;
esac
"""
PROBER = "#!/usr/bin/bash\necho '/dev/vda1@/EFI/Microsoft/Boot/bootmgfw.efi:Windows Boot Manager:Windows:efi'\n"


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, **kw).stdout


def menus():
    """grub2-mkconfig's output with the base's 30_os-prober, and with TGOS's step in it."""
    own = WORK / "own"
    own.mkdir()
    (own / "probe").write_text(PROBE)
    (own / "prober").write_text(PROBER)
    theirs = (BASE / "etc/grub.d/30_os-prober").read_text()
    line = '. "$pkgdatadir/grub-mkconfig_lib"\n'
    assert theirs.count("\n" + line) == 1
    (own / "theirs").write_text(theirs)
    (own / "ours").write_text(theirs.replace(line, line + (REPO / "image/build/os-prober-count.sh").read_text()))
    for f in own.iterdir():
        f.chmod(0o755)
    out = {}
    for which in ("theirs", "ours"):
        script = f"""set -e; B={BASE}; O={own}
mount -t tmpfs none $B/run; mount -t tmpfs none $B/tmp; mkdir -p $B/run/own; cp $O/* $B/run/own/; : >$B/run/own/nothing
mount -t proc proc $B/proc; mount --rbind /dev $B/dev
mount -t tmpfs none $B/boot; mkdir -p $B/boot/grub2; : >$B/boot/grub2/grubenv
mount --bind $B/run/own/probe $B/usr/sbin/grub2-probe 2>/dev/null || mount --bind $B/run/own/probe $B/usr/bin/grub2-probe
mount --bind $B/run/own/prober $B/usr/bin/os-prober
mount --bind $B/run/own/{which} $B/etc/grub.d/30_os-prober
mount --bind {REPO}/image/files/etc/default $B/etc/default
chroot $B /usr/bin/env -i PATH=/usr/sbin:/usr/bin grub2-mkconfig"""
        r = subprocess.run(["unshare", "-m", "bash", "-c", script], capture_output=True, text=True)
        assert r.returncode == 0 and "Windows Boot Manager" in r.stdout, r.stderr[-3000:] + r.stdout[-500:]
        out[which] = r.stdout
    return out


def prepare():
    grub = next(BASE.glob("usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi"))
    esp = WORK / "esp.img"
    (WORK / "win.cfg").write_text("echo THIS-IS-WINDOWS\nsleep 600\n")
    sh("grub-mkstandalone", "-O", "x86_64-efi", "-o", WORK / "bootmgfw.efi", "--modules=echo sleep", "--locales=", "--fonts=", "--themes=",
       f"boot/grub/grub.cfg={WORK}/win.cfg")
    sh("mkfs.vfat", "-i", "ABCD1234", "-C", esp, "65536")
    sh("mmd", "-i", esp, "::/EFI", "::/EFI/BOOT", "::/EFI/fedora", "::/EFI/Microsoft", "::/EFI/Microsoft/Boot")
    sh("mcopy", "-i", esp, grub, "::/EFI/BOOT/BOOTX64.EFI")
    sh("mcopy", "-i", esp, WORK / "bootmgfw.efi", "::/EFI/Microsoft/Boot/bootmgfw.efi")
    for d in ("BOOT", "fedora"):
        sh("mcopy", "-i", esp, BASE / "usr/lib/bootupd/grub2-static/grub-static-efi.cfg", f"::/EFI/{d}/grub.cfg")


def boot_disk(menu: str, env: dict) -> Path:
    d = Path(tempfile.mkdtemp(dir=WORK))
    boot = d / "boot"
    (boot / "grub2").mkdir(parents=True)
    (boot / "loader/entries").mkdir(parents=True)
    (boot / "grub2/grub.cfg").write_text(menu)
    (boot / "grub2/grubenv").write_bytes(("# GRUB Environment Block\n" + "".join(f"{k}={v}\n" for k, v in env.items())).encode().ljust(1024, b"#"))
    os.link(next(BASE.glob("usr/lib/modules/*/vmlinuz")), boot / "vmlinuz")
    for i, v in enumerate("AB"):
        (boot / f"loader/entries/ostree-{2 - i}.conf").write_text(
            f"title {v} (ostree:{i})\nversion {2 - i}\nlinux /vmlinuz\noptions entry={v}. console=ttyS0 earlyprintk=ttyS0 panic=-1\n")
    sh("mke2fs", "-q", "-t", "ext4", "-L", "boot", "-U", "11111111-2222-3333-4444-555555555555", "-d", boot, d / "boot.img", "64M")
    sh("cp", OVMF / "OVMF_VARS_4M.fd", d / "vars.fd")
    return d


def start(d: Path, windows: bool, disk: str = "cache=writethrough") -> str:
    """One start; with `windows` that line is picked in the menu. What started: A, B, windows or nothing."""
    log = d / "serial.log"
    down = 1 if environment(d).get("boot_counter") in ("0", "-1") else 2      # the mark stands on the second line then: the count has ended
    log.unlink(missing_ok=True)
    q = subprocess.Popen([str(x) for x in (
        "qemu-system-x86_64", "-M", "q35", "-m", "512", "-display", "none", "-no-reboot", "-net", "none", "-serial", f"file:{log}", "-monitor", "stdio",
        "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF}/OVMF_CODE_4M.fd", "-drive", f"if=pflash,format=raw,file={d}/vars.fd",
        "-drive", f"if=virtio,format=raw,readonly=on,file={WORK}/esp.img", "-drive", f"if=virtio,format=raw,{disk},file={d}/boot.img")],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    said, until, picked = "nothing", time.time() + 120, not windows
    while time.time() < until and q.poll() is None:
        text = log.read_bytes().decode(errors="replace") if log.exists() else ""
        if not picked and "Windows Boot Manager" in text:
            for key in ["down"] * down + ["ret"]:
                q.stdin.write(f"sendkey {key}\n".encode())
                q.stdin.flush()
                time.sleep(0.5)
            picked = True
        if m := re.search(r"entry=(\w)\.|(THIS-IS-WINDOWS)", text):
            said = m[1] or "windows"
            break
        time.sleep(0.2)
    q.kill()
    q.wait()
    return said


def environment(d: Path) -> dict:
    raw = sh("debugfs", "-R", "cat /grub2/grubenv", d / "boot.img").decode()
    return dict(ln.split("=", 1) for ln in raw.splitlines() if "=" in ln and not ln.startswith("#"))


def main():
    prepare()
    made = menus()
    for which, text in made.items():
        (WORK / f"{which}.cfg").write_text(text)
    print("the Windows line with TGOS's step:\n" + re.search(r"^menuentry 'Windows.*?^}\n", made["ours"], re.S | re.M)[0])
    names = {"theirs": "as Bazzite writes it", "ours": "with TGOS's step"}

    def picked_once(which, count):
        d = boot_disk(made[which], {"boot_success": "0"} | ({"boot_counter": count} if count else {}))
        said = start(d, True)
        return [f"{names[which]}: boot_counter {count or 'not set'} -> Windows is picked, {said} starts -> boot_counter {environment(d).get('boot_counter', 'not set')}"]

    def picked_often(which, _):
        d = boot_disk(made[which], {"boot_success": "0", "boot_counter": "4"})
        out = [f"{names[which]}: Windows once more, {start(d, True)} starts -> boot_counter {environment(d).get('boot_counter')}" for _ in range(5)]
        return out + [f"{names[which]}: then nothing is picked: {start(d, False)} starts -> boot_counter {environment(d).get('boot_counter')}"]

    def never_finishes(which, _):
        d = boot_disk(made[which], {"boot_success": "0", "boot_counter": "4"})
        return [f"{names[which]}: the first line starts and never finishes: "
                + ", ".join(f"{start(d, False)} (boot_counter {environment(d).get('boot_counter')})" for _ in range(5))]

    def refuses(which, _):
        d, began = boot_disk(made[which], {"boot_success": "0", "boot_counter": "4"}), time.time()
        said = start(d, True, "readonly=on")
        shown = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "\n", (d / "serial.log").read_bytes().decode(errors="replace"))
        return [f"{names[which]}, on a boot disk that refuses every write: Windows is picked, {said} starts after {time.time() - began:.0f} s -> boot_counter {environment(d).get('boot_counter')}; "
                f"GRUB says {shown.count('failure writing sector')} times that it cannot write, and {shown.count('Press any key')} times to press a key"]

    cases = [(f, which, count) for which in made for f, counts in ((picked_once, (None, "4", "1", "0", "-1", "-2")), (picked_often, (0,)), (never_finishes, (0,)), (refuses, (0,)))
             for count in counts]
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("JOBS", "4"))) as pool:
        for lines in pool.map(lambda c: c[0](*c[1:]), cases):
            print("\n".join(lines), flush=True)
    print(f"menus and logs: {WORK}", file=sys.stderr)


if __name__ == "__main__":
    main()
