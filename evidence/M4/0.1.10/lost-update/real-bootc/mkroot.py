"""mkroot.py BASE TO : a small root out of the base's own files (programs, their libraries, python, systemd)."""
import os, re, shutil, subprocess, sys
from pathlib import Path
base, to = Path(sys.argv[1]), Path(sys.argv[2])
loader = base / "usr/lib64/ld-linux-x86-64.so.2"
def put(rel):
    src, dst = base / rel, to / rel
    if dst.exists() or dst.is_symlink(): return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        link = os.readlink(src); os.symlink(link, dst)
        t = Path(os.path.normpath((base / link.lstrip("/")) if link.startswith("/") else src.parent / link))
        if t.exists(): put(str(t.relative_to(base)))
        return
    if src.is_dir():
        dst.mkdir(exist_ok=True)
        for f in src.iterdir():
            if f.name not in ("__pycache__", "test", "idlelib", "tkinter", "site-packages"): put(str(f.relative_to(base)))
        return
    shutil.copy2(src, dst)
    if open(src, "rb").read(4) == b"\x7fELF":
        said = subprocess.run([loader, "--library-path", f"{base/'usr/lib64'}:{base/'usr/lib64/systemd'}:{base/'usr/lib/systemd'}", "--list", src], capture_output=True, text=True).stdout
        for p in re.findall(r"=> (/\S+)", said):
            put(str(Path(os.path.normpath(p)).relative_to(base)))
for d in ("dev", "proc", "sys", "run", "tmp", "var/lib", "var/tmp", "etc", "root", "m", "usr/lib64", "usr/bin", "boot", "sysroot"): (to / d).mkdir(parents=True, exist_ok=True)
for n in ("bin", "sbin", "lib", "lib64"): os.symlink("usr/" + ("bin" if n == "sbin" and (base/"usr/sbin").is_symlink() else n), to / n)
if (base / "usr/sbin").is_symlink(): os.symlink(os.readlink(base / "usr/sbin"), to / "usr/sbin")
py = next(p.name for p in (base / "usr/bin").glob("python3.*") if re.fullmatch(r"python3\.\d+", p.name))
names = ["bash", "sh", "cat", "sleep", "mkdir", "mount", "umount", "kill", "ls", "grep", "sync", "true", "rm", "id", "stat", "chcon", "tar", "gzip", "zstd", "unshare", "setsid", "head", "tail", "seq",
         "ostree", "bootc", "skopeo", "strace", "systemctl", "journalctl", "oomctl", "systemd-run", "systemd-cgls", "bwrap", "mkfs.btrfs", "swapon", "mkswap", "modprobe", "kmod", "zramctl", "cp", "find", "gpg", "gpgconf", "date", "echo", "rpm-ostree", "du", "tr"]
for n in names + ["python3", py]:
    for d in ("usr/bin", "usr/sbin"):
        if (base / d / n).exists() and not (base / d).is_symlink(): put(f"{d}/{n}")
put(f"usr/lib64/{py}"); put("usr/lib64/ld-linux-x86-64.so.2"); put("usr/libexec/libostree")
for n in ("systemd", "systemd-oomd", "systemd-executor", "systemd-journald", "systemd-shutdown", "oomd.conf", "oomd.conf.d"): put(f"usr/lib/systemd/{n}")
for f in (base / "usr/lib64").glob("libnss_*"): put(f"usr/lib64/{f.name}")
for f in list((base / "usr/lib64").glob("libsystemd-*")) + list((base / "usr/lib64/systemd").glob("libsystemd-*")): put(str(f.relative_to(base)))
U = "usr/lib/systemd/system"
for u in ("basic.target sysinit.target shutdown.target reboot.target final.target umount.target paths.target timers.target slices.target sockets.target local-fs.target swap.target systemd-reboot.service "
          "poweroff.target systemd-poweroff.service multi-user.target system.slice.d service.d systemd-oomd.service systemd-oomd.socket systemd-journald.service systemd-journald.socket systemd-journald-dev-log.socket "
          "uupd.service rpm-ostreed.service bootc-fetch-apply-updates.service").split():
    if (base / U / u).exists(): put(f"{U}/{u}")
km = next((base / "usr/lib/modules").iterdir()).name
for f in (base / "usr/lib/modules" / km).glob("modules.*"): put(str(f.relative_to(base)))
put(f"usr/lib/modules/{km}/kernel/drivers/block/zram/zram.ko")
for f in ("etc/passwd", "etc/group", "etc/nsswitch.conf", "usr/lib/passwd", "usr/lib/group", "usr/lib/os-release", "etc/containers/policy.json", "etc/containers/registries.conf", "usr/lib/ostree/prepare-root.conf", "usr/share/containers/containers.conf"):
    if (base / f).exists(): put(f)
