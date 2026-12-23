#!/usr/bin/python3
"""Bring bootupd's record of the boot loader in line with the boot loader that the base carries (KI-275, D-230).

/usr/lib/bootupd/updates/EFI.json and BIOS.json say which versions of shim and GRUB an image brings. bootupd compares only this record
with what it installed on the PC (model.rs, can_upgrade_to), never the files. Bazzite 45.20261221 took GRUB 2.12-84 after Fedora's step
that writes the record, which still says 2.12-83: bootupd then answers "At latest version" on every PC, and the new GRUB never reaches
the EFI partition. So this program, the first step of the build,

  * reads the versions from the folders /usr/lib/efi/<component>/<version>/ and from the package that owns grub2-install,
  * and, only if a record says something else, has bootupd write both records again (`bootupctl backend generate-update-metadata`, the
    command that Fedora's own image build uses), with the build time of the newest of these packages as the date, so that two builds
    give the same bytes.

It stops the build if a record is still wrong after that, or if that command changed anything else in the folders it works on: a file, a
folder, a link, an owner or a mode. build.sh compares the kernel's modules too, from before this program to the end of the build. No shim and
no GRUB is touched. A base whose records are right is left as it is. (--root is for the tests: the real bootupctl refuses any folder but /.)
"""
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

EFI, RECORDS = "usr/lib/efi", "usr/lib/bootupd/updates"
BOOT_PATH = (EFI, "usr/lib/bootupd", "usr/lib/ostree-boot", "boot")          # where bootupd's command reads, writes and removes (efi.rs, bios.rs)
GRUB_INSTALL = "usr/sbin/grub2-install"                                       # the path that bootupd asks rpm for (bios.rs)
OURS = {f"{RECORDS}/EFI.json", f"{RECORDS}/BIOS.json"}


class Wrong(Exception):
    pass


def carried(root: Path) -> dict[str, str]:
    """{component: version} as /usr/lib/efi holds them. bootupd installs every version folder that it finds, so there must be one of each."""
    found = {}
    for component in sorted((root / EFI).iterdir()):
        versions = sorted(v.name for v in component.iterdir()) if component.is_dir() else []
        if len(versions) != 1 or not (component / versions[0] / "EFI").is_dir():
            raise Wrong(f"/{EFI}/{component.name} holds {versions or 'no folder'}, not one version with a folder EFI: read bootupd's efi.rs again")
        found[component.name] = versions[0]
    if not {"grub2", "shim"} <= set(found):
        raise Wrong(f"/{EFI} holds {sorted(found)}, not shim and grub2")
    return found


def rpm(root: Path, tag: str, *files: str) -> list[str]:
    done = subprocess.run(["rpm", *(["--root", str(root)] if root != Path("/") else []), "-q", "--queryformat", tag + "\\n", "-f", *(f"/{f}" for f in files)],
                          capture_output=True, text=True)
    if done.returncode or not done.stdout.split():
        raise Wrong(f"rpm does not know the package of {', '.join(files)}: {(done.stdout + done.stderr).strip()[:300]}")
    return done.stdout.split()


def recorded(root: Path, name: str) -> dict[str, str]:
    """{component: version}. The record says each version twice: in `versions`, and in the text `version`, with which bootupd compares a PC whose own record is from before it
    had `versions`. Without a `timestamp` bootupd cannot read the record at all."""
    data = json.loads((root / RECORDS / name).read_text())
    if not isinstance(data["timestamp"], str) or not data["timestamp"]:
        raise ValueError("no timestamp")
    versions = {m["name"]: m["rpm_evr"] for m in data["versions"]}
    text = [re.sub(r"\.(x86_64|noarch)$", "", part) for part in data["version"].split(",")]
    if len(versions) != len(data["versions"]) or len(text) != len(versions) or not all(any(t.endswith(f"-{v}") for t in text) for v in versions.values()):
        raise ValueError(f"its text says {data['version']!r}, its list {versions}")
    return versions


def differences(root: Path, efi: dict[str, str], bios: str) -> list[str]:
    said = []
    for name, want in (("EFI.json", efi), ("BIOS.json", {"grub2": bios})):
        try:
            have = recorded(root, name)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            said.append(f"{name} cannot be read ({type(exc).__name__}: {exc})")
            continue
        if have != want:
            said.append(f"{name} says {have}, the image carries {want}")
    return said


def boot_path(root: Path) -> dict[str, str]:
    """Everything in those folders, and the folders themselves: mode with the kind of file, owner, group, and the content or the link's target. Of the two records only the
    first three."""
    seen = {}
    for top in BOOT_PATH:
        for f in [root / top, *(root / top).rglob("*")]:
            if not os.path.lexists(f):
                continue
            rel, st = str(f.relative_to(root)), f.lstat()
            holds = os.readlink(f) if stat.S_ISLNK(st.st_mode) else hashlib.sha256(f.read_bytes()).hexdigest() if stat.S_ISREG(st.st_mode) and rel not in OURS else ""
            seen[rel] = f"{st.st_mode:o} {st.st_uid}:{st.st_gid} {holds}"
    return seen


def standing_loader(root: Path) -> None:
    """The command writes `default-bootloader: null` whatever stood there (efi.rs). Every base so far has null; another value would be lost."""
    for name in ("EFI.json", "BIOS.json"):
        try:
            loader = json.loads((root / RECORDS / name).read_text()).get("default-bootloader")
        except (OSError, ValueError, AttributeError):
            continue
        if loader is not None:
            raise Wrong(f"{name} names a default boot loader ({loader!r}), which `bootupctl backend generate-update-metadata` would take away: read bootupd's efi.rs again")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if a record is wrong (lab/image-build.sh runs this in the finished image)")
    args = ap.parse_args()
    root = args.root
    try:
        efi = carried(root)
        bios = rpm(root, "%|EPOCH?{%{EPOCH}:}:{}|%{VERSION}-%{RELEASE}", GRUB_INSTALL)[0]
        if not (wrong := differences(root, efi, bios)):
            print(f"bootupd-record: bootupd's records are right: {efi}")
            return 0
        if args.check:
            raise Wrong("; ".join(wrong))
        for w in wrong:
            print(f"bootupd-record: {w}", flush=True)
        standing_loader(root)
        files = [str(f.relative_to(root)) for f in sorted((root / EFI).rglob("*")) if f.is_file() and not f.is_symlink()]
        date = max(int(t) for t in rpm(root, "%{BUILDTIME}", GRUB_INSTALL, *files))
        before = boot_path(root)
        subprocess.run(["bootupctl", "backend", "generate-update-metadata", *([str(root)] if root != Path("/") else [])],
                       env={**os.environ, "SOURCE_DATE_EPOCH": str(date)}, check=True)
        after = boot_path(root)
        if changed := sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k)):
            raise Wrong(f"bootupctl changed more than its records: {', '.join(changed[:10])}")
        if wrong := differences(root, efi, bios):
            raise Wrong("still wrong after `bootupctl backend generate-update-metadata`: " + "; ".join(wrong))
        print(f"bootupd-record: bootupd wrote both records again: {efi}, dated {date}")
        return 0
    except (Wrong, OSError, subprocess.CalledProcessError) as exc:
        print(f"bootupd-record: {exc} (KI-275, D-230)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
