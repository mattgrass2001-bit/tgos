#!/usr/bin/env python3
"""As whom do shells run what lies in Homebrew's folder? With the base's own shells and files, before and after the change of the build (E-558, KI-324).

usage: sudo python3 -I on-the-base.py UNPACKED-BASE        (the folder that tools/unpack-base.py filled; it is only read)

A layer over the base takes the writes, in name spaces of its own, so nothing outside changes. Homebrew itself is not there: a stand-in for `brew`, one for a file with completions and one for
a program that Homebrew installed write down who runs them. The folder belongs to account 1000, as on an installed system. `sudo` is started by root here, which needs no password.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[3]
SESSION = "/usr/share/plasmalogin/scripts/wayland-session"
WAYS = {
    "a desktop that starts": ["env", "SHELL=/bin/bash", "sh", SESSION, "true"],
    "a login on a text screen": ["bash", "-lic", "true"],
    "a terminal window": ["bash", "-ic", "true"],
    "a terminal window with fish": ["fish", "-ic", "true"],
}


def run(*command, **more):
    return subprocess.run(command, check=True, capture_output=True, text=True, **more)


def inside(root, who: int, *command):
    name = {0: "root", 1000: "first", 1001: "second"}[who]
    return subprocess.run(["chroot", root, "setpriv", f"--reuid={who}", f"--regid={who}", "--clear-groups", "env", "-i", "PATH=/usr/bin:/usr/sbin", f"HOME=/var/home/{name}", f"USER={name}", "TERM=dumb", *command],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)


def layer(base: str, top: str) -> str:
    """A folder with the base in it that can be written to."""
    run("mount", "-t", "tmpfs", "tmpfs", top)
    for d in ("upper", "work", "root"):
        os.mkdir(f"{top}/{d}")
    root = f"{top}/root"
    run("mount", "-t", "overlay", "overlay", "-o", f"lowerdir={base},upperdir={top}/upper,workdir={top}/work", root)
    run("mount", "-t", "proc", "proc", f"{root}/proc")
    run("mount", "--bind", "/dev", f"{root}/dev")
    for d in ("tmp", "run"):
        run("mount", "-t", "tmpfs", "-o", "mode=1777", "tmpfs", f"{root}/{d}")
    for line, file in (("first:x:1000:1000::/var/home/first:/bin/bash\nsecond:x:1001:1001::/var/home/second:/bin/bash\n", "passwd"), ("first:x:1000:\nsecond:x:1001:\n", "group")):
        with open(f"{root}/etc/{file}", "a") as f:
            f.write(line)
    for who, name in ((0, "root"), (1000, "first"), (1001, "second")):
        os.makedirs(f"{root}/var/home/{name}")
        Path(root, "var/home", name, ".bashrc").write_text(Path(root, "etc/skel/.bashrc").read_text())
        os.chown(f"{root}/var/home/{name}", who, who)
    sudo = Path(root, "etc/sudoers.d/90-here")                                      # there is no account service in this layer
    sudo.write_text("Defaults !pam_acct_mgmt, !pam_session\n")
    sudo.chmod(0o440)
    return root


def homebrew(root: str) -> None:
    """Stand-ins for what the first start and the person put there."""
    top = Path(root, "var/home/linuxbrew")
    note = 'echo "$(/usr/bin/id -u) $0" >> /tmp/who\n'
    for name, text in ((".linuxbrew/bin/brew", f"#!/bin/sh\n{note}"), (".linuxbrew/bin/a-program-of-homebrew", f"#!/bin/sh\n{note}"), (".linuxbrew/etc/bash_completion.d/brew", 'echo "$(/usr/bin/id -u) completions" >> /tmp/who\n')):
        (top / name).parent.mkdir(parents=True, exist_ok=True)
        (top / name).write_text(text)
        (top / name).chmod(0o755)
    run("chown", "-R", "1000:1000", str(top))


def heard(root: str) -> str:
    """Who ran something out of the folder since the last look."""
    file = Path(root, "tmp/who")
    said = sorted({line.split()[0] for line in file.read_text().splitlines()}) if file.exists() else []
    file.write_text("")
    file.chmod(0o666)
    return "RUNS IT as " + " ".join(said) if said else "runs nothing"


def look(root: str) -> None:
    heard(root)
    for what, command in WAYS.items():
        for who, name in ((1000, "the first account"), (1001, "the second account"), (0, "root")):
            done = inside(root, who, *command)
            print(f"  {what:28} {name:19} {heard(root)}{'' if done.returncode == 0 else f' (exit code {done.returncode}: {done.stderr[-200:]})'}")
    done = inside(root, 0, "sudo", "a-program-of-homebrew")
    print(f"  {'sudo a-program-of-homebrew':28} {'root':19} {heard(root)} ({done.stderr.strip()[-80:] or 'found'})")


def main(base: str) -> None:
    if "INSIDE" not in os.environ:
        with tempfile.TemporaryDirectory(prefix="homebrew-") as folder:             # what is mounted in it is only there for the program inside
            sys.exit(subprocess.run(["unshare", "--mount", "--propagation", "private", sys.executable, "-u", "-I", str(HERE), base], env={**os.environ, "INSIDE": folder}).returncode)
    for when in ("before", "after"):
        os.mkdir(top := f"{os.environ['INSIDE']}/{when}")
        root = layer(base, top)
        print(when, "the build's change")
        if when == "after":
            print(" ", run(sys.executable, "-I", REPO / "image/build/homebrew-owner.py", root).stdout.strip())
            os.makedirs(f"{root}/usr/libexec/tgos")
            Path(root, "usr/libexec/tgos/tgos-own-homebrew").write_text((REPO / "image/files/usr/libexec/tgos/tgos-own-homebrew").read_text())
            os.chmod(f"{root}/usr/libexec/tgos/tgos-own-homebrew", 0o755)
        homebrew(root)
        look(root)


if __name__ == "__main__":
    main(sys.argv[1])
