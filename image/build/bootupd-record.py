#!/usr/bin/python3
"""Bring bootupd's record of the boot loader in line with the boot loader that the base carries (KI-275, D-230).

/usr/lib/bootupd/updates/EFI.json and BIOS.json say which versions of shim and GRUB an image brings. bootupd compares only this record
with what it installed on the PC (model.rs, can_upgrade_to), never the files. Bazzite 45.20261221 took GRUB 2.12-84 after Fedora's step
that writes the record, which still says 2.12-83: bootupd then answers "At latest version" on every PC, and the new GRUB never reaches
the EFI partition. So before the build takes the first fingerprint of the boot path, this program

  * reads the versions from the folders /usr/lib/efi/<component>/<version>/ and from the package that owns grub2-install,
  * and, only if a record says something else, has bootupd write both records again (`bootupctl backend generate-update-metadata`, the
    command that Fedora's own image build uses), with the build time of the newest of these packages as the date, so that two builds
    give the same bytes.

It stops the build if a record is still wrong after that, or if that command changed any other file in the folders it works on. No shim and
no GRUB is touched. A base whose records are right is left as it is. (--root is for the tests: the real bootupctl refuses any folder but /.)
"""
import argparse
import hashlib
import json
import os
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
    data = json.loads((root / RECORDS / name).read_text())
    return {m["name"]: m["rpm_evr"] for m in data["versions"]}


def differences(root: Path, efi: dict[str, str], bios: str) -> list[str]:
    said = []
    for name, want in (("EFI.json", efi), ("BIOS.json", {"grub2": bios})):
        try:
            have = recorded(root, name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            said.append(f"{name} cannot be read ({type(exc).__name__}: {exc})")
            continue
        if have != want:
            said.append(f"{name} says {have}, the image carries {want}")
    return said


def boot_path(root: Path) -> dict[str, str]:
    """Every file and link of those folders but the two records."""
    seen = {}
    for top in BOOT_PATH:
        for f in sorted((root / top).rglob("*")):
            rel = str(f.relative_to(root))
            if rel not in OURS and (f.is_symlink() or f.is_file()):
                seen[rel] = f"-> {os.readlink(f)}" if f.is_symlink() else hashlib.sha256(f.read_bytes()).hexdigest()
    return seen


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
