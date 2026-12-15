"""A small disk with the image's own boot files (shim, GRUB, MokManager, bootupd's grub.cfg, the TGOS kernel) and two fake deployments, for a lab VM that shows in seconds what
shim and GRUB do with the block that `tgos bootentries regenerate` writes. Run as root in the lab container, after boot-files.sh.
usage: small-disk.py OUT.qcow2 [label=NAME of the EFI partition] [code=FOLDER with the package tgos that writes the block] [key=no] [mm=no] [limit=SECONDS] [password=PBKDF2 HASH]
                     [env=NAME=VALUE,... in grubenv] [custom=LINE before the block] [damage=kernel]"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BF = Path(os.environ.get("M", "/srv/tgos-lab/work/menu")) / "bootfiles"
out = Path(sys.argv[1])
opt = dict(a.split("=", 1) for a in sys.argv[2:])
temp = tempfile.TemporaryDirectory(dir=out.parent)
work = Path(temp.name)
BOOT_UUID = "11111111-2222-4333-8444-555555555555"
KVER = next((BF / "modules").iterdir()).name


def run(*a, **k):
    return subprocess.run([str(x) for x in a], check=True, **k)


# --- /boot: BLS entries of two deployments, the kernel, a tiny initramfs, bootupd's grub.cfg ---------------------------------------------
boot = work / "boot"
sysroot = work / "sysroot"
(boot / "grub2").mkdir(parents=True)
cfg = (BF / "grub2-static/grub-static-pre.cfg").read_text()
for f in sorted((BF / "grub2-static/configs.d").iterdir()):
    cfg += f"\n### BEGIN {f.name} ###\n{f.read_text()}\n### END {f.name} ###\n"
(boot / "grub2/grub.cfg").write_text(cfg)
CSUM = ["a1" * 32, "b2" * 32]
COMMIT = ["c3" * 32, "d4" * 32]
(boot / "loader.1/entries").mkdir(parents=True)
os.symlink("loader.1", boot / "loader")
for n in (0, 1):
    k = boot / f"ostree/default-{CSUM[n]}"
    k.mkdir(parents=True)
    shutil.copy(BF / "modules" / KVER / "vmlinuz", k / f"vmlinuz-{KVER}")
    shutil.copy(BF / "initrd.img", k / f"initramfs-{KVER}.img")
    (boot / f"loader.1/entries/ostree-{2 - n}.conf").write_text(
        f"title TGOS 45.2026112{5 - n}-tgos.0.1.{7 - n} (ostree:{n})\nversion {2 - n}\noptions root=UUID=x rw ostree=/ostree/boot.1/default/{CSUM[n]}/0 lockdown=integrity console=tty0 console=ttyS0\n"
        f"linux /ostree/default-{CSUM[n]}/vmlinuz-{KVER}\ninitrd /ostree/default-{CSUM[n]}/initramfs-{KVER}.img\n")
    dep = sysroot / f"ostree/deploy/default/deploy/{COMMIT[n]}.0"
    (dep / "usr/lib/bootc/kargs.d").mkdir(parents=True)
    (dep / "usr/lib/bootc/kargs.d/10-tgos-protected.toml").write_text('kargs = ["lockdown=integrity"]\n')
    cert = dep / "usr/etc/pki/akmods/certs/akmods-ublue.der"
    cert.parent.mkdir(parents=True)
    shutil.copy(BF / "akmods-ublue.der", cert)
    link = sysroot / f"ostree/boot.1/default/{CSUM[n]}/0"
    link.parent.mkdir(parents=True)
    os.symlink(f"../../../deploy/default/deploy/{COMMIT[n]}.0", link)
env = dict(e.split("=", 1) for e in opt.get("env", "").split(",") if e)
text = "# GRUB Environment Block\n" + "".join(f"{k}={v}\n" for k, v in env.items())
(boot / "grub2/grubenv").write_text(text + "#" * (1024 - len(text)))
if opt.get("password"):
    (boot / "grub2/user.cfg").write_text(f"GRUB2_PASSWORD={opt['password']}\n")
run("python3", "-c", "import sys; from pathlib import Path; from tgos import bootentries as be\nb, s = map(Path, sys.argv[1:3]); be.regenerate(b, s, s)",
    boot, sysroot, env={**os.environ, "PYTHONPATH": opt.get("code", "/work/tgos/src"), "PYTHONDONTWRITEBYTECODE": "1"})
c = boot / "grub2/custom.cfg"
if opt.get("limit"):
    t = c.read_text()
    assert t.count("--interruptible 3600") == 1
    c.write_text(t.replace("--interruptible 3600", f"--interruptible {opt['limit']}"))
if opt.get("custom"):
    c.write_text(opt["custom"] + "\n" + c.read_text())

if opt.get("damage") == "kernel":                      # the default entry's kernel file is cut short
    with open(boot / f"ostree/default-{CSUM[0]}/vmlinuz-{KVER}", "r+b") as f:
        f.truncate(3_000_000)

# --- the EFI partition as bootupd makes it ------------------------------------------------------------------------------------------------
esp = work / "esp"
for d in BF.glob("efi/*/*/EFI"):
    shutil.copytree(d, esp / "EFI", dirs_exist_ok=True)
(esp / "EFI/fedora/grub.cfg").write_text((BF / "grub2-static/grub-static-efi.cfg").read_text())
(esp / "EFI/fedora/bootuuid.cfg").write_text(f'set BOOT_UUID="{BOOT_UUID}"\n')
if opt.get("key", "yes") == "yes":
    shutil.copy(BF / "akmods-ublue.der", esp / "TGOS-KERNEL-KEY.cer")
if opt.get("mm", "yes") == "no":
    (esp / "EFI/fedora/mmx64.efi").unlink()

# --- one disk: BIOS boot, EFI (gpt2), /boot (gpt3), the same numbers as on a TGOS disk ------------------------------------------------------
mib = 1024 * 1024
raw = work / "disk.raw"
with open(raw, "wb") as f:
    f.truncate(700 * mib)
run("sfdisk", "-q", raw, input=b"label: gpt\nstart=1MiB,size=1MiB,type=21686148-6449-6E6F-744E-656564454649\nstart=2MiB,size=200MiB,type=U\nstart=202MiB,size=490MiB,type=L\n")
fat = work / "esp.img"
with open(fat, "wb") as f:
    f.truncate(200 * mib)
run("mkfs.vfat", "-F", "32", *(["-n", opt["label"]] if opt.get("label") else []), fat, stdout=subprocess.DEVNULL)
run("mcopy", "-s", "-i", fat, *sorted(esp.iterdir()), "::/")
ext = work / "boot.img"
run("mke2fs", "-q", "-t", "ext4", "-L", "boot", "-U", BOOT_UUID, "-d", boot, ext, "490M")
with open(raw, "r+b") as f:
    for img, at in ((fat, 2 * mib), (ext, 202 * mib)):
        f.seek(at)
        with open(img, "rb") as i:
            shutil.copyfileobj(i, f, 4 * mib)
run("qemu-img", "convert", "-f", "raw", "-O", "qcow2", raw, out)
shutil.copy(c, str(out) + ".custom.cfg")
temp.cleanup()
print("made", out, {k: v if k != "password" else "a hash" for k, v in opt.items()})
