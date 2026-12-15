#!/usr/bin/python3
"""Stop the build if a polkit rule could decide on rpm-ostree's actions before TGOS's rule does (KI-96, D-071).

polkitd (127) reads the *.rules files of the four folders in DIRS in the order of their names, a file in /etc before one of the
same name in /usr (polkitbackendcommon.c, rules_file_name_cmp), and the first rule that answers decides. TGOS's OURS asks for an
administrator's password before rpm-ostree changes what the next start runs. Bazzite's org.projectatomic.rpmostree1.rules,
read after it, answers yes without one for several of those actions. A rule read before TGOS's that names rpm-ostree's actions
would decide first, so this check stops the build, and a person reads that rule. TGOS's file must be there with mode 0644 (polkitd
reads it as its own user).

What it does not see: a rule read before TGOS's that answers for every action without naming rpm-ostree (one for a whole group,
for example). Whether polkitd really runs TGOS's file is shown only on a running system (docs/known-issues.md, KI-96).
"""
import argparse
import sys
from pathlib import Path

OURS = "49-tgos-rpm-ostree.rules"
HOME = "usr/share/polkit-1/rules.d"
DIRS = ("etc/polkit-1/rules.d", "run/polkit-1/rules.d", "usr/local/share/polkit-1/rules.d", HOME)


def check(root: Path) -> list[str]:
    found = []
    ours = root / HOME / OURS
    if not ours.is_file() or ours.is_symlink() or ours.stat().st_mode & 0o7777 != 0o644:
        found.append(f"{HOME}/{OURS} is missing or not a file with mode 0644: rpm-ostree's actions would follow the base's rule")
    for d in DIRS:
        for f in sorted((root / d).glob("*.rules")) if (root / d).is_dir() else []:
            first = f.name < OURS or (f.name == OURS and d != HOME)
            if first and ("rpmostree1" in (text := f.read_text(errors="replace")) or "projectatomic" in text):
                found.append(f"{d}/{f.name} names rpm-ostree's actions and is read before {OURS}: read it, then change TGOS's rule or this check")
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    found = check(ap.parse_args().root)
    for f in found:
        print("polkit-check:", f, file=sys.stderr)
    if not found:
        print(f"polkit-check: {OURS} is the first polkit rule that names rpm-ostree's actions")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
