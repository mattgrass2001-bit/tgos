#!/usr/bin/python3 -I
"""`tgos games` and `ujust check-game-drives` with a Steam library on a mount that never answers (KI-574, KI-576).

A FUSE file system stands in for a server that is off. It has two states, because the kernel treats them differently:

    never   its program never answers the kernel's first question: a read waits, but the reading program can still be killed
    taken   its program takes each question and does not answer it, as sshfs does when its server is gone: nothing can end a read, not even SIGKILL

The mount is made in a mount namespace of its own, so nothing else on the machine sees it. A made-up home holds Steam's own folder with one game, a library on the silent
mount, and a third library with another game after it. In a second layout Steam's own folder is a link to the silent mount.

    sudo python3 -I a-mount-that-never-answers.py NAME=CHECKOUT...

Each CHECKOUT is a checkout of TGOS that everybody may read; both programs of it are run, each with a limit of 60 seconds."""
import contextlib
import ctypes
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import time

LIMIT = 60
NOBODY = 65534          # both programs are for a player, not for root
CLONE_NEWNS, MS_REC, MS_PRIVATE, MNT_DETACH = 0x20000, 0x4000, 1 << 18, 2
FUSE_INIT = 26
libc = ctypes.CDLL(None, use_errno=True)


def serve(where: pathlib.Path, state: str) -> int:
    """The process id of a file system's program that mounted it and never answers."""
    r, w = os.pipe()
    pid = os.fork()
    if pid:
        os.close(w)
        said = os.read(r, 100)
        os.close(r)
        if said != b"ready":
            sys.exit(said.decode() or "the file system's program ended")
        return pid
    try:
        fd = os.open("/dev/fuse", os.O_RDWR)
        if libc.mount(b"never-answers", os.fsencode(where), b"fuse", 0, f"fd={fd},rootmode=40000,user_id=0,group_id=0,allow_other".encode()):
            os.write(w, f"mount: {os.strerror(ctypes.get_errno())}".encode())
            os._exit(1)
        if state == "never":
            os.write(w, b"ready")
            time.sleep(3600)
        while True:
            _length, question, number = struct.unpack_from("=IIQ", os.read(fd, 1 << 20))
            if question == FUSE_INIT:
                answer = struct.pack("=IIIIHHIIHHI7I", 7, 31, 0, 0, 12, 9, 65536, 1, 0, 0, 0, *[0] * 7)
                os.write(fd, struct.pack("=IiQ", 16 + len(answer), 0, number) + answer)
                os.write(w, b"ready")
    finally:
        os._exit(1)


def made_up_home(top: pathlib.Path, layout: str) -> tuple[pathlib.Path, pathlib.Path]:
    home, silent, last = top / "home", top / "nas", top / "disk/Games"
    root = home / ".local/share/Steam"
    silent.mkdir()
    if layout == "Steam's own folder":
        root.parent.mkdir(parents=True)
        root.symlink_to(silent / "Steam")
    else:
        folders = "".join(f'  "{i}" {{ "path" "{p}" }}\n' for i, p in enumerate((root, silent, last)))
        for lib, app, name in ((root, 730, "Counter-Strike 2"), (last, 1245620, "ELDEN RING")):
            (lib / "steamapps/common").mkdir(parents=True)
            (lib / f"steamapps/appmanifest_{app}.acf").write_text(f'"AppState" {{ "appid" "{app}" "name" "{name}" "StateFlags" "4" "installdir" "x" }}\n')
        for place in ("steamapps", "config"):                  # Steam keeps its list in both
            (root / place).mkdir(exist_ok=True)
            (root / place / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n' + folders + "}\n")
    top.chmod(0o755)
    for d, _dirs, files in os.walk(top):
        for x in (d, *(os.path.join(d, f) for f in files)):
            os.lchown(x, NOBODY, NOBODY)
    return home, silent


def run(argv: list[str], tree: pathlib.Path, home: pathlib.Path, out: pathlib.Path) -> str:
    start = time.monotonic()
    p = subprocess.Popen(argv, env={"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C.UTF-8"},
                         stdout=out.open("wb"), stderr=subprocess.STDOUT, user=NOBODY, group=NOBODY, cwd="/")
    with contextlib.suppress(subprocess.TimeoutExpired):
        return f"exit status {p.wait(LIMIT)} after {time.monotonic() - start:.0f} s"
    p.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        p.wait(2)
        return f"still running after {LIMIT} s, killed"
    return f"still running after {LIMIT} s, and SIGKILL does not end it"


def main(checkouts: list[str]) -> int:
    if libc.unshare(CLONE_NEWNS) or libc.mount(None, b"/", None, MS_REC | MS_PRIVATE, None):
        sys.exit(f"no mount namespace: {os.strerror(ctypes.get_errno())}")
    print(f"kernel {os.uname().release}")
    for arg in checkouts:
        name, _, checkout = arg.partition("=")
        tree = pathlib.Path(checkout).resolve()
        for state in ("never", "taken"):
            for layout in ("a library", "Steam's own folder"):
                for title, argv in (("tgos games", ["-m", "tgos", "games", "--home", "HOME", "--games", str(tree / "data/games/games.yaml")]),
                                    ("ujust check-game-drives", ["-I", str(tree / "image/files/usr/libexec/tgos/tgos-game-drives"), "--home", "HOME"])):
                    top = pathlib.Path(tempfile.mkdtemp(prefix="silent-mount-"))
                    home, silent = made_up_home(top, layout)
                    server = serve(silent, state)
                    end = run([sys.executable, *(str(home) if a == "HOME" else a for a in argv)], tree, home, top / "out")
                    os.kill(server, 9)                         # now every read of it ends with an error
                    os.waitpid(server, 0)
                    libc.umount2(os.fsencode(silent), MNT_DETACH)
                    print(f"\n=== {name}, {layout} is silent ({state}): {title}: {end}\n" + re.sub(re.escape(str(top)), "/TMP", (top / "out").read_text()).rstrip())
                    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
