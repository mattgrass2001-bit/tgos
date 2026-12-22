#!/usr/bin/python3
"""Stop the build if root would do something for a program without a password that nobody at TGOS has read (KI-96, D-071; KI-266, D-239).

polkitd (127) reads the *.rules files of the four folders in RULES in the order of their names, a file in /etc before one of the
same name in /usr (polkitbackendcommon.c, rules_file_name_cmp), and the first rule that answers decides. When none does, the action's
own .policy file decides. TGOS has two rules files, OURS: one asks for an administrator's password before rpm-ostree changes what the
next start runs, the other before root does a few more things for a program. The base answers yes to all of them without one. So the
build stops when

  * one of OURS is not there with mode 0644 (polkitd reads it as its own user);
  * a rules file that is read before it names what it decides on: that file would decide first;
  * a rules file with a yes in it is not in YES_RULES, by its whole text: a file that changes has to be read again;
  * a .policy file answers yes to an action, or to somebody, that does not stand in polkit-asks-nobody.txt;
  * a rules file that decides on systemd's units (manage-units) names one that the image does not have. polkitd sees only a unit's name,
    and a program can ask systemd for a new unit under a name that is free, with a command of its own.

What it does not see: a rule read before TGOS's that answers for every action without naming one (one for a whole group, for example), if
somebody has added it to YES_RULES. Whether polkitd really runs TGOS's files is shown only on a running system (docs/known-issues.md, KI-96 and KI-266).
"""
import argparse
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HOME = "usr/share/polkit-1/rules.d"
OURS = {"49-tgos-ask-first.rules": ("the actions of TGOS's rule", ("lowlevelusbaccess", "FirewallD1", "fwupd.update-internal", "manage-units", "uupd", "register-machine", "boot-loader-entry")),
        "49-tgos-rpm-ostree.rules": ("rpm-ostree's actions", ("rpmostree1", "projectatomic"))}
RULES = ("etc/polkit-1/rules.d", "run/polkit-1/rules.d", "usr/local/share/polkit-1/rules.d", HOME)
ACTIONS = ("etc/polkit-1/actions", "run/polkit-1/actions", "usr/local/share/polkit-1/actions", "usr/share/polkit-1/actions")
UNITS = ("etc/systemd/system", "usr/lib/systemd/system")
ASKS_NOBODY = Path(__file__).with_name("polkit-asks-nobody.txt")
WHO = ("any", "inactive", "active")
IMPLY = "org.freedesktop.policykit.imply"

# The base's rules files that answer yes, by their text without comments and spaces (fingerprint()). Read on 2026-12-22 on Bazzite 45.20261221
YES_RULES = {
    "11-fedora-kde-policy.rules": "40c164d0b17dbaa8",                # the clock, for wheel
    "20-privileged-ruser.rules": "4a774233c83c9592",                 # Bazzite's script for the first login; its .policy file says yes already
    "30-waydroid.rules": "70da89bf72263cb6",                         # Bazzite's scripts for Waydroid; the same
    "empower.rules": "9d383b7ab714ec76",                             # everything, for the group `empower`, which has no member unless root adds one
    "org.a11y.brlapi.rules": "925c7ce2912ffca4",                     # Braille displays, for their group
    "org.fedoraproject.FirewallD1.rules": "6a3d3c4e7e09f557",        # the firewall, for wheel: TGOS asks first
    "org.freedesktop.Flatpak.rules": "896a42dcd30646ba",             # programs from Flathub for the whole PC, for wheel
    "org.freedesktop.GeoClue2.rules": "279c52fb81a8635a",            # the modem's place, for the service that asks for it
    "org.freedesktop.NetworkManager.rules": "6f7269637c0e74ed",      # networks of the whole PC, for wheel
    "org.freedesktop.bolt.rules": "73c637009fae1b8d",                # Thunderbolt devices, for wheel
    "org.freedesktop.fwupd.rules": "be1a11dbee4d324c",               # firmware without its maker's signature, for wheel: TGOS asks first
    "org.freedesktop.upower.rules": "b1f15d682018ebf0",              # shutdown at an empty battery, for upower.service
    "org.gtk.vfs.file-operations.rules": "9f0a4f0c19d98b48",         # starts the file manager's helper, for wheel; the helper asks for the password itself
    "org.projectatomic.rpmostree1.rules": "863e1b333e6c7c3d",        # what the next start runs: TGOS asks first
    "sssd-pcsc.rules": "d79687f2c02e72bb",                           # card readers, for sssd's own account
    "sssd-realmd.rules": "3d1e8ae64ec0ff4b",                         # a company's network, for the same
    "systemd-networkd.rules": "18322ff528c9aa29",                    # the PC's name and time zone from the network, for networkd's own account
    "uupd.rules": "4e7009100f34d337",                                # the daily update's two services, for everybody: TGOS asks first, except for the start
}


def code(text: str) -> str:
    """A rules file without its comments, every run of spaces and line ends as one space."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return " ".join(re.sub(r"(^|\s)//[^\n]*", r"\1", text).split())


def fingerprint(text: str) -> str:
    return hashlib.sha256(code(text).encode()).hexdigest()[:16]


def files(root: Path, folders: tuple[str, ...], pattern: str) -> list[tuple[str, Path]]:
    return [(d, f) for d in folders if (root / d).is_dir() for f in sorted((root / d).glob(pattern))]


def answers(root: Path) -> tuple[dict[str, set[str]], list[str]]:
    """({action: who gets a yes from its .policy file, or from that of an action that brings it along}, files that cannot be read)."""
    who, brings, bad = {}, {}, []
    for d, f in files(root, ACTIONS, "*.policy"):
        try:
            actions = list(ET.parse(f).getroot().iter("action"))
        except (ET.ParseError, OSError) as exc:
            bad.append(f"{d}/{f.name} cannot be read: {exc}")
            continue
        for a in actions:
            name = a.get("id", "")
            who.setdefault(name, set()).update(w for w in WHO if (a.findtext(f"defaults/allow_{w}") or "").strip() == "yes")
            for note in a.iter("annotate"):
                if note.get("key") == IMPLY:
                    brings.setdefault(name, set()).update((note.text or "").split())
    again = True
    while again:
        again = False
        for a, others in brings.items():
            for b in others:
                if not who[a] <= who.setdefault(b, set()):
                    who[b] |= who[a]
                    again = True
    return who, bad


def known() -> dict[str, set[str]]:
    lines = [line.split() for line in ASKS_NOBODY.read_text().splitlines()]
    return {w[0]: set(w[1:]) for w in lines if w and not w[0].startswith("#")}


def check(root: Path) -> list[str]:
    found = []
    rules = [(d, f, f.read_text(errors="replace")) for d, f in files(root, RULES, "*.rules")]
    for ours, (what, names) in OURS.items():
        mine = root / HOME / ours
        if not mine.is_file() or mine.is_symlink() or mine.stat().st_mode & 0o7777 != 0o644:
            found.append(f"{HOME}/{ours} is missing or not a file with mode 0644: {what} would follow the base's rule")
        for d, f, text in rules:
            first = f.name < ours or (f.name == ours and d != HOME)
            if first and not (d == HOME and f.name in OURS) and any(n in text for n in names):
                found.append(f"{d}/{f.name} names {what} and is read before {ours}: read it, then change TGOS's rule or this check")
    for d, f, text in rules:
        if d == HOME and f.name in OURS:
            continue
        if re.search(r"\byes\b", code(text), re.I) and (d != HOME or YES_RULES.get(f.name) != fingerprint(text)):
            found.append(f"{d}/{f.name} answers yes, and nobody has read it as it is now ({fingerprint(text)}): read what root then does without a password, for whom, and add it to YES_RULES or a question to "
                         "49-tgos-ask-first.rules")
        if "manage-units" in code(text):
            for unit in sorted(set(re.findall(r"[\w@:.\\-]+\.(?:service|socket|timer|target|path|mount|slice|scope)\b", code(text)))):
                if not any((root / u / unit).is_file() for u in UNITS):
                    found.append(f"{d}/{f.name} decides on {unit}, which the image does not have: a program could make a unit of that name")
    said, bad = answers(root)
    read = known()
    for action, who in sorted(said.items()):
        if more := who - read.get(action, set()):
            found.append(f"{action} asks nobody for a password ({' '.join(w for w in WHO if w in more)}): read what root does for it, then add it to {ASKS_NOBODY.name} or a question to 49-tgos-ask-first.rules")
    return found + bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    found = check(ap.parse_args().root)
    for f in found:
        print("polkit-check:", f, file=sys.stderr)
    if not found:
        print(f"polkit-check: {' and '.join(OURS)} are the first polkit rules that name what they decide on, and all that root does without a password was read")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
