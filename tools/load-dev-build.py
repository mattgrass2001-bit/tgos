#!/usr/bin/env python3
"""Load the newest developer build for the next restart of a PC that has Fedora packages of its own (D-425). It never restarts the PC. For the desktop image.

    python3 -I tools/load-dev-build.py [--look | --back] [--digest sha256:...]

`ujust tgos-updates dev` is the way for every other PC: it uses `bootc switch`, which does not take added packages along (D-140). This does the same with `rpm-ostree rebase`, and
what bootc would have done besides: rpm-ostree does not bring the new version's kernel parameters (KI-08), so those of its protected entry are added to its boot entry.

  before   the running version is the first entry, or a loaded copy of it, which is dropped; its start is the protected one; no update and no game runs; there is room
  then     the running version is pinned (`ostree admin pin`), so that it stays in the boot menu however many developer builds follow
  after    the loaded version is from that address, has the same added packages and every protected parameter of its own image; tgos-verity-migrate has ended (KI-284)

If a step fails after the build was loaded, it is taken back (`rpm-ostree cleanup -p`), and the PC starts the running version as before. --look does the first part only and changes nothing.
--digest: load the build only if the address has this one. --back: the pinned tested version starts next again, with its packages and its settings, whichever version runs now. That is
better than its line in the boot menu, which is for a build that does not start: an update that is loaded while the older version runs for once would take its settings from there. Package names are never printed: they are nobody's business in a log. Runs as a user who may use sudo."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from pathlib import Path

SIGNED = "ostree-image-signed:docker://"
SOURCE = Path("/usr/lib/tgos/data/update-source.json")
PROTECTED = "/usr/lib/bootc/kargs.d/10-tgos-protected.toml"
# What was asked for on a PC, and what of it is not in the image already.
CHANGES = ("requested-packages", "requested-local-packages", "requested-base-removals", "requested-base-local-replacements", "requested-local-fileoverride-packages")
IN_USE = ("packages", "base-removals", "base-local-replacements")
UPDATERS = ("uupd.service", "uupd-manual.service")
ROOM = {"/boot": 400, "/sysroot": 15000}               # MiB: a kernel's folder and a version with much to spare


class Stop(Exception):
    pass


def out(cmd: list[str], why: str = "") -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        raise Stop(f"{why or ' '.join(cmd[:3])}: exit {p.returncode}: {p.stderr.strip()[-300:]}")
    return p.stdout


def deployments() -> list[dict]:
    s = json.loads(out(["rpm-ostree", "status", "--json"]))
    if s.get("transaction"):
        raise Stop("rpm-ostree is at work")
    return s["deployments"]


def digest(d: dict) -> str:
    return d.get("container-image-reference-digest") or (d.get("base-commit-meta") or {}).get("ostree.manifest-digest") or ""


def show(deps: list[dict]) -> None:
    for n, d in enumerate(deps):
        marks = " ".join(w for w in ("booted", "staged", "pinned") if d.get(w)) or "-"
        print(f"  {n}: {marks}: {d.get('version')} {digest(d)[:19]} {d.get('container-image-reference')}, changes: {sum(len(d.get(k) or []) for k in CHANGES)}")


def same_changes(a: dict, b: dict) -> bool:
    return all(sorted(map(str, a.get(k) or [])) == sorted(map(str, b.get(k) or [])) for k in CHANGES + IN_USE)


def key(word: str) -> str:
    return word.partition("=")[0].replace("-", "_")


def missing(have: list[str], want: list[str]) -> list[str]:
    """The protected words that the next start does not have yet. A word that has another value there is not for this program: which one is right cannot be told here."""
    add = [w for w in want if w not in have]
    if other := [w for w in have if key(w) in {key(a) for a in want} and w not in want]:
        raise Stop(f"the next start has another value for {' '.join(sorted({key(w) for w in other}))} than the protected entry of the new version")
    return add


def idle() -> None:
    for u in UPDATERS:
        if (s := out(["systemctl", "show", "-P", "ActiveState", u]).strip()) not in ("inactive", "failed"):
            raise Stop(f"{u} is {s}: an update runs")


def before(image: str) -> tuple[dict, bool]:
    """(the running version, whether a copy of it is loaded for the next start)"""
    idle()
    if subprocess.run(["pgrep", "-x", "wineserver"], capture_output=True, check=False).returncode == 0 or list(Path("/sys/fs/cgroup/user.slice").rglob("app-steam-app*.scope")):
        raise Stop("a game runs")
    if "tgos.mode=protected" not in Path("/proc/cmdline").read_text().split():
        raise Stop("this start is not the protected entry")
    for place, mib in ROOM.items():
        if (free := shutil.disk_usage(place).free >> 20) < mib:
            raise Stop(f"{place} has only {free} MiB free")
    deps = deployments()
    show(deps)
    run = next((d for d in deps if d.get("booted")), None)
    if run is None or not digest(run) or not (run.get("container-image-reference") or "").startswith(f"{SIGNED}{image}:"):
        raise Stop(f"no version of {image} runs")
    first = deps[0]
    if first is run:
        return run, False
    if first.get("staged") and deps[1] is run and digest(first) == digest(run) and same_changes(first, run):
        return run, True
    raise Stop("another version starts next already")


def loaded(run: dict, ref: str, want: str) -> dict:
    """The version that is loaded for the next start, if it is the one that was wanted."""
    deps = deployments()
    show(deps)
    new = deps[0]
    wrong = [text for text, bad in (
        ("nothing is loaded", not new.get("staged")), (f"it does not follow {ref}", new.get("container-image-reference") != ref),
        ("it is another build", digest(new) != want), ("its added packages are not those of the running version", not same_changes(new, run)),
        ("the running version is not the entry after it", len(deps) < 2 or not deps[1].get("booted") or digest(deps[1]) != digest(run)),
        ("the running version is not pinned", len(deps) < 2 or not deps[1].get("pinned"))) if bad]
    if wrong:
        raise Stop("; ".join(wrong))
    return new


def load(image: str, address: str, want: str, wait: int) -> None:
    run, copy = before(image)
    ref = SIGNED + address
    now = json.loads(out(["skopeo", "inspect", "--no-creds", "--no-tags", f"docker://{address}"]))
    version, build = now["Labels"]["org.opencontainers.image.version"], now["Labels"]["org.opencontainers.image.revision"]
    print(f"{address}: {version} {build} {now['Digest']}")
    if want and now["Digest"] != want:
        raise Stop(f"the address has another build than {want}")
    if copy:
        print("a copy of the running version was loaded for the next start: it goes")
        out(["sudo", "rpm-ostree", "cleanup", "-p"])
    if not (deps := deployments()) or not deps[0].get("booted"):
        raise Stop("the running version is not the first entry")
    out(["sudo", "ostree", "admin", "pin", "0"])
    try:
        out(["sudo", "rpm-ostree", "rebase", ref], "the build could not be loaded")
        new = loaded(run, ref, now["Digest"])
        toml = tomllib.loads(out(["sudo", "ostree", "cat", new["checksum"], PROTECTED]))
        words = [w for e in toml["kargs"] for w in e.split()]
        old = [w for w in out(["rpm-ostree", "kargs"]).split() if not w.startswith("ostree=")]
        if add := missing(old, words):
            print("kernel parameters of the new version, added:", *add)
            idle()
            out(["sudo", "rpm-ostree", "kargs", *(f"--append-if-missing={w}" for w in add)])
            loaded(run, ref, now["Digest"])
        have = [w for w in out(["rpm-ostree", "kargs"]).split() if not w.startswith("ostree=")]
        if missing(have, words) or [w for w in have if w not in add] != old:
            raise Stop("the next start's kernel parameters are not the running version's and the new ones")
        print(f"the next start has all {len(words)} parameters of the protected entry, and the {len(old)} it had before")
        time.sleep(wait)                                   # tgos-verity-migrate starts by itself after a version was loaded; a restart in the middle could lose it before 0.1.10
        end = time.monotonic() + 2400
        while out(["systemctl", "show", "-P", "ActiveState", "tgos-verity-migrate.service"]).strip() in ("active", "activating", "deactivating", "reloading"):
            if time.monotonic() > end:
                raise Stop("tgos-verity-migrate still works after 40 minutes")
            time.sleep(5)
        idle()
        loaded(run, ref, now["Digest"])
    except BaseException:
        p = subprocess.run(["sudo", "rpm-ostree", "cleanup", "-p"], capture_output=True, text=True, check=False)
        print("taken back: the running version starts next, as before" if p.returncode == 0 else
              f"NOT taken back ({p.stderr.strip()[-300:]}). Before the next restart, run: sudo rpm-ostree cleanup -p", file=sys.stderr)
        raise
    print(f"LOADED: {version} ({build}) starts at the next restart. {run.get('version')} stays in the boot menu.")


def back(image: str) -> None:
    idle()
    deps = deployments()
    show(deps)
    kept = [d for d in deps if d.get("pinned") and (d.get("container-image-reference") or "").startswith(f"{SIGNED}{image}:")]
    if len(kept) != 1:
        raise Stop(f"{len(kept)} pinned versions of {image}, not one")
    if deps[0].get("staged"):                              # a build that was loaded meanwhile would start instead
        out(["sudo", "rpm-ostree", "cleanup", "-p"])
        deps = deployments()
    n = next((i for i, d in enumerate(deps) if d.get("checksum") == kept[0]["checksum"] and d.get("pinned")), None)
    if n is None:
        raise Stop("the pinned version is gone")
    if n:
        out(["sudo", "ostree", "admin", "set-default", str(n)])
    deps = deployments()
    show(deps)
    if deps[0].get("checksum") != kept[0]["checksum"]:
        raise Stop("another version starts next")
    print(f"BACK: {kept[0].get('version')} starts at the next restart")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--look", action="store_true", help="look only, change nothing")
    what.add_argument("--back", action="store_true", help="the pinned tested version starts next again")
    ap.add_argument("--digest", default="", help="load the build only if the address has this one")
    ap.add_argument("--wait", type=int, default=20, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.digest and not re.fullmatch(r"sha256:[0-9a-f]{64}", a.digest):
        ap.error("--digest: sha256: and 64 hexadecimal digits")
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, lambda n, _: sys.exit(128 + n))    # so that a stopped program takes the build back too
    try:
        source = json.loads(SOURCE.read_text())
        if a.look:
            before(source["desktop"])
            print("LOOK: everything is as it must be, and nothing was changed")
        elif a.back:
            back(source["desktop"])
        else:
            load(source["desktop"], f"{source['dev']['desktop']}:{source['dev']['tag']}", a.digest, a.wait)
    except (Stop, KeyError, ValueError, OSError) as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
