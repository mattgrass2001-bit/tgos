#!/usr/bin/env python3
"""Load the newest developer build for the next restart of a PC that has Fedora packages of its own (D-425). It never restarts the PC. For the desktop image.

    python3 -I tools/load-dev-build.py [--look | --back] [--digest sha256:... [--hold]]

`ujust tgos-updates dev` is the way for every other PC: it uses `bootc switch`, which does not take added packages along (D-140). This does the same with `rpm-ostree rebase`, and
what bootc would have done besides: rpm-ostree does not bring the new version's kernel parameters (KI-08), so they are added to its boot entry.

  before   the running version is the next start too, or a loaded copy of it is; its start is the protected one; no update and no game runs; there is room
  then     the running version is pinned (`ostree admin pin`), so that it stays in the boot menu however many developer builds follow. When a developer build runs already, the tested
           version has to be pinned from before, and a pin that TGOS set by itself is set anew, for good
  loading  the build is loaded locked: a shutdown in the middle does not start it. It must be from that address, have the same added packages, every parameter that the next start had,
           and those of its own kargs.d; tgos-verity-migrate has ended (KI-284). Only then it is unlocked

If a step fails or the program is stopped, the build is taken back, which waits until rpm-ostree, whose service goes on without its client (D-061), has ended. --look does the first part
only and changes nothing. --digest: load the build only if the address has this one. --hold: that build by its digest, so that the daily update brings no newer one. --back: the pinned tested version starts next again, with its packages and its settings, whichever
version runs now. That is better than its line in the boot menu, which is for a build that does not start: an update that is loaded while the older version runs for once would take its
settings from there. What a failed command said is kept in a file for this user alone, because it can name packages. Runs as a user who may use sudo."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

SIGNED = "ostree-image-signed:docker://"
SOURCE = Path("/usr/lib/tgos/data/update-source.json")
KARGS_D = Path("/usr/lib/bootc/kargs.d")
PROTECTED = "10-tgos-protected.toml"
KEPT = Path("/var/lib/tgos/kept-version.json")             # the pins that tgos-keep-version set
# What was asked for on a PC, and what of it is not in the image already.
CHANGES = ("requested-packages", "requested-local-packages", "requested-base-removals", "requested-base-local-replacements", "requested-base-remote-replacements",
           "requested-local-fileoverride-packages", "regenerate-initramfs", "initramfs-etc", "packages", "base-removals", "base-local-replacements")
UPDATERS = ("uupd.service", "uupd-manual.service")
ROOM = {"/boot": 400, "/sysroot": 15000}               # MiB: a kernel's folder and a version with much to spare
STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
HELD: list[int] = []                                   # a signal that asked this program to stop


class Stop(Exception):
    pass


def say(text: str) -> None:
    try:
        print(text, flush=True)
    except OSError:                                        # the terminal is gone: the work goes on
        sys.stdout = open(os.devnull, "w")


def deaf() -> None:
    for s in STOPS:
        signal.signal(s, signal.SIG_IGN)


def stopped(number: int, _frame) -> None:
    """Only noted. The program ends between two commands (E-846): one that is killed in the middle of a command ends its sudo alone, and the rpm-ostree that sudo began goes on, loading a build
    after everything was looked at."""
    HELD.append(number)
    with contextlib.suppress(OSError):                     # not say(): the signal may have come in the middle of a print
        if len(HELD) == 1:
            os.write(1, b"\nStopping as soon as the command that runs now has ended ...\n")


def may_go_on() -> None:
    if HELD:
        sys.exit(128 + HELD[0])


def nap(seconds: int) -> None:
    for _ in range(seconds):
        may_go_on()
        time.sleep(1)


def call(cmd: list[str]) -> subprocess.CompletedProcess:
    """Its output goes through pipes. With a file there, sudo takes the terminal's keys for the command alone, and Ctrl+C does not reach this program."""
    may_go_on()
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    may_go_on()
    return p


def out(cmd: list[str], why: str = "", patience: int = 1200) -> str:
    """What a command prints. rpm-ostree refuses at once while another program holds ostree's lock, which every `bootc status` does for a moment (KI-283) and `ostree admin post-copy` for
    minutes: then again."""
    end, told = time.monotonic() + patience, False
    while (p := call(cmd)).returncode != 0 and "ransaction in progress" in p.stderr and time.monotonic() < end:
        if not told:
            say("Another program is changing the system's versions. Waiting for it, for 20 minutes at most ...")
        told = True
        nap(5)
    if p.returncode != 0:
        fd, name = tempfile.mkstemp(prefix="load-dev-build-", suffix=".txt")          # 0600
        with open(fd, "w") as f:
            f.write(p.stdout + p.stderr)
        raise Stop(f"{why or ' '.join(cmd[:4])}: exit {p.returncode}; what it said is in {name}, and can name packages")
    return p.stdout


def deployments(patience: int = 0) -> list[dict]:
    end = time.monotonic() + patience
    while (s := json.loads(out(["rpm-ostree", "status", "--json"]))).get("transaction"):
        if time.monotonic() >= end:
            raise Stop("rpm-ostree is at work")
        nap(5)
    return s["deployments"]


def digest(d: dict) -> str:
    return d.get("container-image-reference-digest") or (d.get("base-commit-meta") or {}).get("ostree.manifest-digest") or ""


def follows(d: dict) -> str:
    return (d.get("container-image-reference") or "").removeprefix(SIGNED)


def is_locked() -> bool:
    """Whether a shutdown leaves the loaded version alone, from ostree itself: rpm-ostree 2026.3 does not name the lock that its own --lock-finalization sets."""
    deps = json.loads(out(["sudo", "ostree", "admin", "status", "--json"]))["deployments"]
    return any(d["staged"] and d["finalization-locked"] for d in deps)


def show(deps: list[dict]) -> None:
    for n, d in enumerate(deps):
        marks = " ".join(w for w in ("booted", "staged", "pinned") if d.get(w)) or "-"
        say(f"  {n}: {marks}: {d.get('version')} {digest(d)[:19]} {follows(d)}, changes: {sum(len(v) for k in CHANGES[:6] if isinstance(v := d.get(k), list))}")


def same_changes(a: dict, b: dict) -> bool:
    def value(d: dict, k: str):
        v = d.get(k)
        return sorted(map(str, v)) if isinstance(v, list) else v or []
    return all(value(a, k) == value(b, k) for k in CHANGES)


def key(word: str) -> str:
    return word.partition("=")[0].replace("-", "_")


def missing(have: list[str], want: list[str]) -> list[str]:
    """The protected words that the next start does not have yet. A word that has another value there is not for this program: which one is right cannot be told here."""
    add = [w for w in want if w not in have]
    if other := [w for w in have if key(w) in {key(a) for a in want} and w not in want]:
        raise Stop(f"the next start has another value for {' '.join(sorted({key(w) for w in other}))} than the protected entry of the new version")
    return add


def words(text: str) -> list[str]:
    doc = tomllib.loads(text)
    return [w for e in doc["kargs"] for w in e.split()] if "x86_64" in doc.get("match-architectures", ["x86_64"]) else []


def new_words(checksum: str, have: list[str]) -> list[str]:
    """What the loaded version's kargs.d brings: every protected word, and from the base's own files what the running version's files did not name."""
    files = [ln.split()[-1] for ln in out(["sudo", "ostree", "ls", checksum, str(KARGS_D)]).splitlines() if ln.endswith(".toml")]
    new = {Path(f).name: words(out(["sudo", "ostree", "cat", checksum, f])) for f in files}
    if not new.get(PROTECTED):
        raise Stop("the build names no protected parameters")
    known = {w for f in KARGS_D.glob("*.toml") for w in words(f.read_text())}
    return missing(have, new.pop(PROTECTED)) + sorted({w for ws in new.values() for w in ws} - known - set(have))


def kargs() -> list[str]:
    """The next start's parameters."""
    return [w for w in out(["rpm-ostree", "kargs"]).split() if not w.startswith("ostree=")]


def idle() -> None:
    for u in UPDATERS:
        if (s := out(["systemctl", "show", "-P", "ActiveState", u]).strip()) not in ("inactive", "failed"):
            raise Stop(f"{u} is {s}: an update runs")


def is_build(d: dict, image: str) -> bool:
    return follows(d).startswith((f"{image}-dev:", f"{image}-dev@"))


def before(image: str) -> tuple[list[dict], dict, dict]:
    """All versions, the running one, and the tested version to go back to: that one, or the pinned one when a developer build runs."""
    idle()
    if call(["pgrep", "-x", "wineserver"]).returncode == 0 or list(Path("/sys/fs/cgroup/user.slice").rglob("app-steam-app*.scope")):
        raise Stop("a game runs")
    if "tgos.mode=protected" not in Path("/proc/cmdline").read_text().split():
        raise Stop("this start is not the protected entry")
    for place, mib in ROOM.items():
        if (free := shutil.disk_usage(place).free >> 20) < mib:
            raise Stop(f"{place} has only {free} MiB free")
    deps = deployments()
    show(deps)
    n, run = next(((n, d) for n, d in enumerate(deps) if d.get("booted")), (0, {}))
    tested = run
    if is_build(run, image):
        tested = next((d for d in deps if d.get("pinned") and follows(d).startswith(f"{image}:")), {})
        if not tested:
            raise Stop("a developer build runs and no tested version is pinned, so there would be no way back to one")
    if not digest(run) or not follows(tested).startswith(f"{image}:"):
        raise Stop(f"no version of {image} runs")
    if n == 0 or n == 1 and deps[0].get("staged") and digest(deps[0]) == digest(run) and same_changes(deps[0], run):
        return deps, run, tested
    if deps[0].get("staged") and is_build(deps[0], image) and digest(deps[0]) != digest(run):
        raise Stop("a developer build is loaded already. If it is one that an earlier run of this program left behind, " + (
            "--back takes it away" if tested is run else f"this takes it away, and the build that runs stays the next start: sudo rpm-ostree cleanup -p. --back goes to {tested.get('version')}"))
    raise Stop("the next start is another version than the one that runs, or has other packages. Restart into it first")


def loaded(run: dict, tested: dict, address: str, want: str, locked: bool) -> dict:
    """The version that is loaded for the next start, if it is the one that was wanted."""
    deps = deployments(patience=600)
    show(deps)
    new, second = deps[0], deps[1] if len(deps) > 1 else {}
    wrong = [text for text, bad in (
        ("nothing is loaded", not new.get("staged")), (f"it does not follow {address}", new.get("container-image-reference") != SIGNED + address),
        ("it is another build", digest(new) != want), ("its added packages are not those of the running version", not same_changes(new, run)),
        ("it is not locked" if locked else "it is still locked", is_locked() != locked),
        ("the running version is not the entry after it", not second.get("booted") or digest(second) != digest(run)),
        ("the tested version is not pinned", not any(d.get("pinned") and d.get("checksum") == tested["checksum"] for d in deps))) if bad]
    if wrong:
        raise Stop("; ".join(wrong))
    return new


def take_back(address: str, seconds: int = 1800) -> list[dict]:
    """The versions without the build, or nothing if it could not be removed. rpm-ostree may still be loading it, and refuses the removal until it has ended."""
    end = time.monotonic() + seconds
    nap(3)                                                 # rpm-ostree's list is renewed at the end of a change that succeeded, and a moment later after one that failed or was canceled
    while True:
        try:
            deps = deployments()
            if not any(d.get("staged") and follows(d) == address for d in deps):
                return deps
            call(["sudo", "rpm-ostree", "cleanup", "-p"])
        except (Stop, ValueError, KeyError, OSError):
            pass
        if time.monotonic() > end:
            return []
        nap(5)


def no_updates(d: dict, image: str) -> str:
    return "" if follows(d) == f"{image}:stable" else \
        f"\nIt follows {follows(d)}, where nothing newer comes. For the tested versions, with the added packages: sudo rpm-ostree rebase {SIGNED}{image}:stable"


def pin(n: int, d: dict) -> None:
    """Pin a version for good. tgos-keep-version takes a pin of its own away again at a shutdown, unless that pin was removed and set anew. Any other pin is left alone."""
    if d.get("pinned") and not (KEPT.exists() and d["checksum"] in KEPT.read_text()):
        return
    held = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)               # not between the two
    try:
        if d.get("pinned"):
            out(["sudo", "ostree", "admin", "pin", "--unpin", str(n)])
        out(["sudo", "ostree", "admin", "pin", str(n)])
    except Stop as e:
        raise Stop(f"{e}. {d.get('version')} may not be pinned now. Before the next restart, run: sudo ostree admin pin {n}" if d.get("pinned") else str(e)) from None
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, held)
        may_go_on()


def load(image: str, address: str, want: str, wait: int) -> None:
    deps, run, tested = before(image)
    if any(follows(d) == address for d in deps[:deps.index(run) + 1]):   # rpm-ostree refuses a rebase to the address that is followed already
        raise Stop(f"the build that runs follows {address} already" + ("" if "@" in address else
                   ", so the daily update brings the newer ones. To load one now and stay on it: --digest sha256:... --hold"))
    now = json.loads(out(["skopeo", "inspect", "--no-creds", "--no-tags", f"docker://{address}"]))
    version, build = now["Labels"]["org.opencontainers.image.version"], now["Labels"]["org.opencontainers.image.revision"]
    say(f"{address}: {version} {build} {now['Digest']}")
    if want and now["Digest"] != want:
        raise Stop(f"the address has another build than {want}")
    old = kargs()
    pin(deps.index(tested), tested)
    say("Loading it takes some minutes. Leave this window open.")
    try:
        out(["sudo", "rpm-ostree", "rebase", "--lock-finalization", SIGNED + address], "the build could not be loaded")
        new = loaded(run, tested, address, now["Digest"], locked=True)
        if add := new_words(new["checksum"], old):
            say(f"kernel parameters of the new version, added: {' '.join(add)}")
            idle()
            out(["sudo", "rpm-ostree", "kargs", "--lock-finalization", *(f"--append-if-missing={w}" for w in add)])
        have = kargs()
        if [w for w in have if w not in add] != old or not set(add) <= set(have):
            raise Stop("the next start's kernel parameters are not those of before and the new ones")
        say(f"the next start has the {len(old)} kernel parameters of before and {len(add)} new ones")
        nap(wait)                                          # tgos-verity-migrate starts by itself after a version was loaded; a restart in the middle could lose it before 0.1.10
        end = time.monotonic() + 2400
        while out(["systemctl", "show", "-P", "ActiveState", "tgos-verity-migrate.service"]).strip() in ("active", "activating", "deactivating", "reloading"):
            if time.monotonic() > end:
                raise Stop("tgos-verity-migrate still works after 40 minutes")
            nap(5)
        idle()
        loaded(run, tested, address, now["Digest"], locked=True)
        out(["sudo", "ostree", "admin", "lock-finalization", "--unlock"])
        loaded(run, tested, address, now["Digest"], locked=False)
        may_go_on()
    except BaseException:
        deaf()                                             # also when a step failed by itself: a signal now must not end the way back
        HELD.clear()
        say("It did not work. Taking the build back; this can take some minutes ...")
        if deps := take_back(address):
            say(f"Taken back: {deps[0].get('version') if tested is run else 'the build that runs, ' + digest(run)[:19] + ','} starts at the next restart. {tested.get('version')} stays pinned.")
            if tested is run and not deps[0].get("staged"):
                say(no_updates(deps[0], image).strip())
        else:
            say("NOT taken back. Before the next restart, run: sudo rpm-ostree cleanup -p")
        raise
    hold = "" if follows(tested) == f"{image}:stable" else " hold"
    say(f"LOADED: {version} ({build}) starts at the next restart. {tested.get('version')} stays in the boot menu.\n"
        f"Back from it while it runs: this program with --back. If it does not start: choose the line of the boot menu without the word pre-release, the upper one if there are two, "
        f"and run there at once: ujust tgos-updates{hold}\n"
        "If that says that the added packages are not taken along, answer n: the version that runs is the next start already."
        + (f"\nThis build stays until you change it. For the newer ones again: this program without --digest and --hold" if "@" in address else ""))


def back(image: str) -> None:
    idle()
    deps = deployments()
    show(deps)
    kept = [d for d in deps if d.get("pinned") and follows(d).startswith(f"{image}:")]
    if not kept:
        raise Stop(f"no version of {image} is pinned")
    to = next((d for d in kept if d.get("booted")), kept[0])         # the newest one is first in the list
    if deps[0].get("staged"):                              # a build that was loaded meanwhile would start instead
        out(["sudo", "rpm-ostree", "cleanup", "-p"])
        deps = deployments()
    n = next((i for i, d in enumerate(deps) if d.get("checksum") == to["checksum"] and d.get("pinned")), None)
    if n is None:
        raise Stop("the pinned version is gone")
    if n:
        out(["sudo", "ostree", "admin", "set-default", str(n)])
    deps = deployments()
    show(deps)
    if deps[0].get("checksum") != to["checksum"]:
        raise Stop(f"{deps[0].get('version')} still starts next")
    say(f"BACK: {to.get('version')} starts at the next restart.{no_updates(to, image)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--look", action="store_true", help="look only, change nothing")
    what.add_argument("--back", action="store_true", help="the pinned tested version starts next again")
    ap.add_argument("--digest", default="", help="load the build only if the address has this one")
    ap.add_argument("--hold", action="store_true", help="with --digest: follow this build alone, so that no newer one comes")
    ap.add_argument("--wait", type=int, default=20, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.digest and not re.fullmatch(r"sha256:[0-9a-f]{64}", a.digest):
        ap.error("--digest: sha256: and 64 hexadecimal digits")
    if a.hold and not a.digest:
        ap.error("--hold needs --digest")
    for s in STOPS:
        if signal.getsignal(s) != signal.SIG_IGN:          # nohup
            signal.signal(s, stopped)
    try:
        if not a.look:
            me = open(__file__, "rb")                      # noqa: SIM115: held until the program ends
            fcntl.flock(me, fcntl.LOCK_EX | fcntl.LOCK_NB)
        source = json.loads(SOURCE.read_text())
        if a.look:
            before(source["desktop"])
            say("LOOK: everything is as it must be, and nothing was changed")
        elif a.back:
            back(source["desktop"])
        else:
            load(source["desktop"], source["dev"]["desktop"] + (f"@{a.digest}" if a.hold else f":{source['dev']['tag']}"), a.digest, a.wait)
    except BlockingIOError:
        say("STOP: this program runs already")
        return 1
    except SystemExit:
        if a.back:
            say("Stopped before it was done. Run --back again.")
        raise
    except (Stop, KeyError, ValueError, OSError) as e:
        say(f"STOP: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
