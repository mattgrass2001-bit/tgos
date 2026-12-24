#!/usr/bin/python3 -I
"""`tgos games` and `ujust check-game-drives` with a Steam library on a mount that never answers (KI-574, KI-576).

A FUSE file system whose program holds /dev/fuse open and never answers the kernel's first question: every look at it waits until that program ends, as with a server
that is off. The mount is made in a mount namespace of its own, so nothing else on the machine sees it. A made-up home holds Steam's own folder with one game, a library
on the silent mount, and a third library with another game after it.

    sudo python3 -I a-mount-that-never-answers.py NAME=CHECKOUT...

Each CHECKOUT is a checkout of TGOS; both programs of it are run, each with a limit of 40 seconds."""
import ctypes
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

LIMIT = 40
NOBODY = 65534          # both programs are for a player, not for root
CLONE_NEWNS, MS_REC, MS_PRIVATE = 0x20000, 0x4000, 1 << 18


def main(checkouts: list[str]) -> int:
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.unshare(CLONE_NEWNS) or libc.mount(None, b"/", None, MS_REC | MS_PRIVATE, None):
        sys.exit(f"no mount namespace: {os.strerror(ctypes.get_errno())}")
    top = pathlib.Path(tempfile.mkdtemp(prefix="silent-mount-"))
    home, silent, last = top / "home", top / "nas", top / "disk/Games"
    root = home / ".local/share/Steam"
    for d in (root / "steamapps/common", silent, last / "steamapps/common"):
        d.mkdir(parents=True)
    folders = "".join(f'  "{i}" {{ "path" "{p}" }}\n' for i, p in enumerate((root, silent, last)))
    for place in ("steamapps", "config"):                      # Steam keeps its list in both
        (root / place).mkdir(exist_ok=True)
        (root / place / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n' + folders + "}\n")
    for lib, app, name in ((root, 730, "Counter-Strike 2"), (last, 1245620, "ELDEN RING")):
        (lib / f"steamapps/appmanifest_{app}.acf").write_text(f'"AppState" {{ "appid" "{app}" "name" "{name}" "StateFlags" "4" "installdir" "x" }}\n')
    top.chmod(0o755)
    for d, _dirs, files in os.walk(top):
        for x in (d, *(os.path.join(d, f) for f in files)):
            os.chown(x, NOBODY, NOBODY)
    fd = os.open("/dev/fuse", os.O_RDWR)
    if libc.mount(b"never-answers", os.fsencode(silent), b"fuse", 0, f"fd={fd},rootmode=40000,user_id=0,group_id=0,allow_other".encode()):
        sys.exit(f"mount: {os.strerror(ctypes.get_errno())}")
    print(f"kernel {os.uname().release}; {silent.name}: fuse, its program never answers")
    for arg in checkouts:
        name, _, checkout = arg.partition("=")
        tree = pathlib.Path(checkout).resolve()
        for title, argv in (("tgos games", [sys.executable, "-m", "tgos", "games", "--home", str(home), "--games", str(tree / "data/games/games.yaml")]),
                            ("ujust check-game-drives", [sys.executable, "-I", str(tree / "image/files/usr/libexec/tgos/tgos-game-drives"), "--home", str(home)])):
            start = time.monotonic()
            p = subprocess.Popen(argv, env={"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, user=NOBODY, group=NOBODY)
            try:
                out, end = p.communicate(timeout=LIMIT)[0], f"exit status {p.returncode} after {time.monotonic() - start:.0f} s"
            except subprocess.TimeoutExpired:
                p.kill()
                out, end = p.communicate()[0], f"still running after {LIMIT} s, killed"
            print(f"\n=== {name}: {title}: {end}\n" + re.sub(re.escape(str(top)), "/TMP", out).rstrip())
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
