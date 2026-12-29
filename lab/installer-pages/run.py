#!/usr/bin/env python3
"""The installer's own windows without a PC: the graphical installer (Anaconda) of an ISO runs in a container on this machine, on a screen in memory, with the installer's own gnome-kiosk.
No disk of this machine is visible in it; its disks are made up, and nothing can be installed. LAB ONLY, needs root, gcc and squashfs-tools; no KVM.

  run.py unpack ISO DIR                   the installer's system out of an ISO, once (3 GB)
  run.py start NAME DIR [--over TREE]... [--size 1920x1080] [--lang de_DE.UTF-8] [--disks TEXT] [--args "..."] [--early]
                                          TREE: files that lie over the installer's own, as product.img does (the later ones win)
                                          --early: a picture every half second from the first moment on, in NAME/share/early
  run.py do NAME [--picture FILE] <CODE   runs Python code in the installer's window program and prints what it says (helpers.py has what it can use)
  run.py stop NAME
"""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("INSTALLER_PAGES", "/var/tmp/tgos-installer-pages"))
DISKS = "nvme0n1,1000GB,Samsung SSD 980 1TB;sda,2000GB,WDC WD20EZBX-00AYRA0,vfat:100MiB:SYSTEM,ntfs:rest:Windows;sdu,31GB,Kingston DataTraveler 3.0,vfat:rest:PHOTOS"
# $1 the work folder, $2 the lower folders, the rest: name=value for the installer
BOX = r"""
set -e
W=$1 LOWER=$2; shift 2
mount --make-rprivate /
mount -t tmpfs tmpfs "$W/box"; mkdir "$W/box/up" "$W/box/work" "$W/box/root"; M=$W/box/root
mount -t overlay overlay -o "lowerdir=$LOWER,upperdir=$W/box/up,workdir=$W/box/work" "$M"
mount -t proc proc "$M/proc"
mount -t tmpfs tmpfs "$M/dev"
for d in "null 1 3" "zero 1 5" "random 1 8" "urandom 1 9" "tty 5 0"; do mknod -m666 "$M/dev/${d%% *}" c ${d#* }; done
mkdir "$M/dev/pts" "$M/dev/shm"; mount -t devpts devpts "$M/dev/pts" -o newinstance,ptmxmode=0666; ln -s pts/ptmx "$M/dev/ptmx"; ln -s /proc/self/fd "$M/dev/fd"
mount -t sysfs -o ro sysfs "$M/sys"; for d in block class/block; do mount -t tmpfs tmpfs "$M/sys/$d"; done
for d in run tmp; do mount -t tmpfs tmpfs "$M/$d"; done
mkdir -p "$M/run/user/0" "$M/run/install" "$M/run/lock" "$M/tmp/.X11-unix" "$M/share"; mount --bind "$W/share" "$M/share"
hostname tgos-installer
exec setpriv --bounding-set -sys_time,-sys_boot,-sys_module,-sys_rawio chroot "$M" /usr/bin/env -i "$@" /bin/bash /share/inside.sh
"""


class Installer:
    def __init__(self, name: str):
        self.dir = WORK / name
        self.share = self.dir / "share"

    def start(self, root: Path, over: list[Path] = (), size: str = "1920x1080", lang: str = "en_US.UTF-8", disks: str = DISKS, args: str = "", early: bool = False, limit: float = 60) -> None:
        self.stop()
        shutil.rmtree(self.share, ignore_errors=True)
        (self.share / "logs").mkdir(parents=True)
        (self.dir / "box").mkdir(exist_ok=True)
        if early:
            (self.share / "early").mkdir()
        for f in ("inside.sh", "inside.py"):
            shutil.copy(HERE / f, self.share)
        subprocess.run(["gcc", "-shared", "-fPIC", "-O1", "-o", self.share / "open.so", HERE / "open.c", "-ldl"], check=True)
        words = [f"SIZE={size}", f"LANG={lang}", f"DISKS={disks}", f"ARGS={args}"]
        lower = ":".join(str(Path(p).resolve()) for p in (*reversed(list(over)), root))
        with (self.dir / "box.log").open("w") as log:
            box = subprocess.Popen(["unshare", "--mount", "--pid", "--uts", "--ipc", "--net", "--fork", "--kill-child", "bash", "-c", BOX, "box", str(self.dir), lower, *words],
                                   stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        (self.dir / "pid").write_text(str(box.pid))
        end = time.time() + limit
        while "The first page" not in self.do("print('The first page') if any(type(w).__name__ == 'MainWindow' and w.current_action for w in Gtk.Window.list_toplevels()) else None", .5, helpers=True):
            if box.poll() is not None or time.time() > end:
                raise SystemExit(f"the installer did not start:\n{(self.dir / 'box.log').read_text()[-1500:]}\n{self.log('out')[-1500:]}\n{self.log('anaconda')[-1500:]}")

    def stop(self) -> None:
        pid = self.dir / "pid"
        if pid.exists():
            try:                                # after a restart of the PC another program can have the number
                if f"\0box\0{self.dir}\0".encode() in Path(f"/proc/{int(pid.read_text())}/cmdline").read_bytes():
                    os.killpg(int(pid.read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
            pid.unlink()
            time.sleep(.3)

    def do(self, code: str, limit: float = 30, helpers: bool = False) -> str:
        """Runs code in the installer's window program. Returns what it printed; nothing in time is an empty text. The number: an answer that comes too late is not taken for the next one's."""
        number = time.time_ns()
        said = self.share / f"said-{number}"
        (self.share / "do.tmp").write_text(f"# {number}\n" + ((HERE / "helpers.py").read_text() if helpers else "") + "\n" + code)
        os.rename(self.share / "do.tmp", self.share / "do.py")
        end = time.time() + limit
        while time.time() < end:
            if said.exists():
                text = said.read_text()
                said.unlink()
                return text
            time.sleep(.03)
        (self.share / "do.py").unlink(missing_ok=True)
        return ""

    def picture(self, to: Path, settle: float = .4) -> None:
        """What is on the screen, taken by gnome-kiosk itself."""
        time.sleep(settle)
        shot = self.share / "shot.png"
        shot.unlink(missing_ok=True)
        said = self.do("""from gi.repository import Gio
def _done(bus, result):
    try: print(bus.call_finish(result))
    except GLib.Error as e: open("/share/shot.error", "w").write(str(e))
Gio.bus_get_sync(Gio.BusType.SESSION).call("org.gnome.Shell.Screenshot", "/org/gnome/Shell/Screenshot", "org.gnome.Shell.Screenshot", "Screenshot",
    GLib.Variant("(bbs)", (False, False, "/share/shot.png")), None, 0, 10000, None, _done)""")
        end, size = time.time() + 15, -1
        while time.time() < end:
            now = shot.stat().st_size if shot.exists() else 0
            if now and now == size:
                Path(to).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(shot, to)
                return
            size = now
            time.sleep(.1)
        raise SystemExit(f"no picture: {said} {(self.share / 'shot.error').read_text() if (self.share / 'shot.error').exists() else ''}")

    def log(self, name: str) -> str:
        f = self.share / "logs" / f"{name}.log"
        return f.read_text(errors="replace") if f.exists() else ""


def unpack(iso: Path, to: Path) -> None:
    to.mkdir(parents=True)
    img = to.with_name(to.name + ".img")
    subprocess.run(["xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/images/install.img", img], check=True, stderr=subprocess.DEVNULL)
    subprocess.run(["unsquashfs", "-no-progress", "-f", "-d", to, img], check=True, stdout=subprocess.DEVNULL)
    img.unlink()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("unpack")
    p.add_argument("iso", type=Path)
    p.add_argument("dir", type=Path)
    p = sub.add_parser("start")
    p.add_argument("name")
    p.add_argument("dir", type=Path)
    p.add_argument("--over", type=Path, action="append", default=[])
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--lang", default="en_US.UTF-8")
    p.add_argument("--disks", default=DISKS)
    p.add_argument("--args", default="")
    p.add_argument("--early", action="store_true")
    p = sub.add_parser("do")
    p.add_argument("name")
    p.add_argument("--picture", type=Path)
    p = sub.add_parser("stop")
    p.add_argument("name")
    a = ap.parse_args(argv)
    if a.do == "unpack":
        unpack(a.iso, a.dir)
    elif a.do == "start":
        Installer(a.name).start(a.dir, a.over, a.size, a.lang, a.disks, shlex.join(shlex.split(a.args)), a.early)
    elif a.do == "stop":
        Installer(a.name).stop()
    else:
        one = Installer(a.name)
        print(one.do(sys.stdin.read()), end="")
        if a.picture:
            one.picture(a.picture)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
