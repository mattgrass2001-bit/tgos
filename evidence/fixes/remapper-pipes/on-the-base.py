#!/usr/bin/python3
"""input-remapper's helper of root, its pipes and the file it saved, with the base's own files and Python, before and after image/build/remapper-pipes.py (KI-110).

usage (as root, away from any PC in use): on-the-base.py UNPACKED-BASE

It puts a layer over the unpacked base (tools/unpack-base.py), so the base stays as it is, and starts the helper there as `pkexec` does. A small program of an ordinary account with
input-remapper's own class `Pipe` stands for the window. There are no keyboards in this layer, so the helper sends an empty list, and it cannot be asked to read a mouse. So the last step runs the part of it that comes
before a mouse is read, which asks for the names of the keys, as root and under the helper's name, with a stand-in for the X program `xmodmap`.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
STEP = HERE.parents[3] / "image/build/remapper-pipes.py"
WINDOW = """
import sys, time
from inputremapper.gui.reader_service import ReaderService
from inputremapper.ipc.pipe import Pipe
results, commands = (Pipe(p) for p in ReaderService.get_pipe_paths())
print("made", flush=True)
sys.stdin.readline()
seen = []
for _ in range(100):
    while results.poll():
        seen.append(results.recv()["type"])
    if "groups" in seen: break
    time.sleep(0.1)
print("heard", *seen, flush=True)
commands.send("terminate")
time.sleep(1)
"""
FOLDER = "import os; from inputremapper.gui.reader_service import ReaderService; print(os.path.dirname(ReaderService.get_pipe_paths()[0]))"
NAMES = """
import sys
sys.argv[0] = "/usr/bin/input-remapper-reader-service"
from inputremapper.configs.keyboard_layout import keyboard_layout
print(len(list(keyboard_layout.list_names())) > 100)
"""
PERSON = ["setpriv", "--reuid=1000", "--regid=1000", "--clear-groups", "env", "HOME=/var/home/lab", "USER=lab"]


def inside(root: str, *command, **more):
    return subprocess.run(["chroot", root, *command], capture_output=True, text=True, timeout=60, **more)


def helper(root: str) -> subprocess.Popen:
    return subprocess.Popen(["chroot", root, "env", "USER=root", "PKEXEC_UID=1000", "timeout", "8", "/usr/bin/python3", "-B", "/usr/bin/input-remapper-reader-service"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def said(process: subprocess.Popen) -> str:
    """The last line that the helper wrote."""
    lines = [line for line in process.communicate(timeout=30)[0].splitlines() if line.strip()]
    text = re.sub(r"\x1b\[[0-9;]*m", "", lines[-1]).strip() if lines else "nothing"
    return f"{text} (exit code {process.returncode})"


def tries(root: str) -> None:
    folder = Path(inside(root, *PERSON, "/usr/bin/python3", "-B", "-c", FOLDER).stdout.strip())
    print("  the folder:", folder)
    here = Path(root + str(folder))
    names = [here / f"reader-{kind}{end}" for kind in ("results", "commands") for end in "rw"]

    window = subprocess.Popen(["chroot", root, *PERSON, "/usr/bin/python3", "-B", "-c", WINDOW], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if "made" not in (line.strip() for line in window.stdout):                  # reads up to that line; warnings may come before it
        sys.exit("the window made no pipes")
    print("  1. the window makes the pipes, in a folder with the rights", oct(here.stat().st_mode)[-3:], "of", here.stat().st_uid)
    root_helper = helper(root)
    window.stdin.write("\n"), window.stdin.flush()
    print("     the window", window.stdout.read().strip().splitlines()[-1])
    print("     the helper:", said(root_helper))

    def instead(behind: str) -> None:
        inside(root, "rm", "-rf", str(folder))
        inside(root, *PERSON, "mkdir", "-p", str(folder))
        inside(root, *PERSON, "touch", "/var/home/lab/empty")
        for name in names:                                                      # the helper reads from an empty file and writes to what is looked at
            inside(root, *PERSON, "ln", "-s", behind if name.name.endswith("w") else "/var/home/lab/empty", str(folder / name.name))

    secret = Path(root + "/run/a-file-of-root")
    secret.write_text("a file that only root may change\n"), secret.chmod(0o600)
    instead("/run/a-file-of-root")
    print("  2. a file of root lies there instead. The helper:", said(helper(root)))
    print("     the file is", "as it was" if secret.read_text() == "a file that only root may change\n" else "OVERWRITTEN")

    pipe = root + "/run/a-pipe-of-another-account"
    os.path.exists(pipe) or os.mkfifo(pipe)
    os.chmod(pipe, 0o666), os.chown(pipe, 1001, 1001)
    keep = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
    instead("/run/a-pipe-of-another-account")
    process = helper(root)
    answer = said(process)
    try:
        got = len(os.read(keep, 65536))
    except BlockingIOError:
        got = 0
    os.close(keep)
    print("  3. a pipe of another account lies there. The helper:", answer)
    print("     the other account", "reads what the helper sends" if got else "reads nothing")

    settings = "/var/home/lab/.config/input-remapper-2"
    inside(root, *PERSON, "mkdir", "-p", settings)
    inside(root, *PERSON, "ln", "-s", "/run/a-file-of-root", f"{settings}/xmodmap.json")
    os.path.exists(f"{root}/usr/bin/xmodmap") and os.unlink(f"{root}/usr/bin/xmodmap")
    Path(f"{root}/usr/bin/xmodmap").write_text("#!/usr/bin/sh\necho 'keycode  38 = a A a A'\n"), os.chmod(f"{root}/usr/bin/xmodmap", 0o755)
    secret.write_text("a file that only root may change\n")
    names = inside(root, "env", "USER=root", "PKEXEC_UID=1000", "/usr/bin/python3", "-B", "-c", NAMES)
    print("  4. a file of root lies where the names of the keys are saved. The helper knows the names of the keys:", names.stdout.strip() or names.stderr.strip()[-200:])
    print("     the file is", "as it was" if secret.read_text() == "a file that only root may change\n" else "OVERWRITTEN")


def main(base: str) -> None:
    if "INSIDE" not in os.environ:
        with tempfile.TemporaryDirectory(prefix="remapper-") as folder:             # what is mounted in it is only there for the program inside
            sys.exit(subprocess.run(["unshare", "--mount", "--propagation", "private", sys.executable, "-u", "-I", str(HERE), base], env={**os.environ, "INSIDE": folder}).returncode)
    for when in ("before", "after"):
        top = f"{os.environ['INSIDE']}/{when}"
        os.mkdir(top)
        subprocess.run(["mount", "-t", "tmpfs", "tmpfs", top], check=True)
        for name in ("upper", "work", "root"):
            os.mkdir(f"{top}/{name}")
        root = f"{top}/root"
        subprocess.run(["mount", "-t", "overlay", "overlay", "-o", f"lowerdir={base},upperdir={top}/upper,workdir={top}/work", root], check=True)
        for kind, place in (("proc", "proc"), ("tmpfs", "tmp"), ("tmpfs", "run")):
            os.makedirs(f"{root}/{place}", exist_ok=True)
            subprocess.run(["mount", "-t", kind, kind, f"{root}/{place}"], check=True)
        os.chmod(f"{root}/tmp", 0o1777)
        subprocess.run(["mount", "--bind", "/dev", f"{root}/dev"], check=True)
        with open(f"{root}/etc/passwd", "a") as people, open(f"{root}/etc/group", "a") as groups:
            for number, name in ((1000, "lab"), (1001, "other")):
                people.write(f"{name}:x:{number}:{number}::/var/home/{name}:/bin/bash\n"), groups.write(f"{name}:x:{number}:\n")
        for place in ("run/user/1000", "var/home/lab"):
            os.makedirs(f"{root}/{place}", exist_ok=True), os.chown(f"{root}/{place}", 1000, 1000), os.chmod(f"{root}/{place}", 0o700)
        print(f"{when} the build's change")
        if when == "after":
            print(" ", subprocess.run([sys.executable, "-I", str(STEP), root], capture_output=True, text=True, check=True).stdout.strip())
        tries(root)


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
