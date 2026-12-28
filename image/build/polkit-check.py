#!/usr/bin/python3
"""Stop the build if the base's polkit files let a program have something from root without a password that nobody at TGOS has read (KI-96, D-071; KI-266, D-239).

polkitd (127) reads the *.rules files of the four folders in RULES in the order of their names, a file in /etc before one of the
same name in /usr (polkitbackendcommon.c, rules_file_name_cmp), and the first rule that answers decides. When none does, the action's
own .policy file decides. TGOS has two rules files, OURS: one asks for an administrator's password before rpm-ostree changes what the
next start runs, the other before root does a few more things for a program. The base answers yes to all of them without one. So the
build stops when

  * one of OURS is not there with mode 0644 (polkitd reads it as its own user);
  * a rules file that is read before it names what it decides on: that file would decide first;
  * a rules file that says yes, or who counts as an administrator, is not in READ_RULES, by its whole text: a file that changes has to
    be read again;
  * a .policy file answers yes to an action, or to somebody, or is content with somebody's own password, and that does not stand in
    polkit-asks-nobody.txt. An action that another one brings along counts like that one, also when a rules file says yes to the other;
  * an action of TGOS itself keeps a yes (KI-415): the same program would have it for some minutes more, whatever it asks for then and
    whoever sits at the PC;
  * a rules file that decides on systemd's units (manage-units) names one that the image does not have. polkitd sees only a unit's name,
    and a program can ask systemd for a new unit under a name that is free, with a command of its own.

What it does not see: services of root that ask nobody because they do not know polkit (dbus-check.py looks at those on the
system bus), and setuid programs. Whether polkitd really runs TGOS's files is shown only on a running system (docs/known-issues.md, KI-96
and KI-266).
"""
import argparse
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HOME = "usr/share/polkit-1/rules.d"
OURS = {"49-tgos-ask-first.rules": ("the actions of TGOS's rule", ("lowlevelusbaccess", "FirewallD1", "fwupd.update-internal", "manage-units", "uupd", "register-machine", "boot-loader-entry", "inputremapper")),
        "49-tgos-rpm-ostree.rules": ("rpm-ostree's actions", ("rpmostree1", "projectatomic"))}
RULES = ("etc/polkit-1/rules.d", "run/polkit-1/rules.d", "usr/local/share/polkit-1/rules.d", HOME)
ACTIONS = ("etc/polkit-1/actions", "run/polkit-1/actions", "usr/local/share/polkit-1/actions", "usr/share/polkit-1/actions")
UNITS = ("etc/systemd/system", "usr/lib/systemd/system")
ASKS_NOBODY = Path(__file__).with_name("polkit-asks-nobody.txt")
WHO = ("any", "inactive", "active", "self")            # self: whoever gives the password of their own account
IMPLY = "org.freedesktop.policykit.imply"
TOKENS = re.compile(r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|//[^\n]*|/\*.*?\*/""", re.S)

# The base's rules files that answer yes or name the administrators, by their text without comments and spaces (fingerprint()). Read on 2026-12-22 on Bazzite 45.20261221
READ_RULES = {
    "11-fedora-kde-policy.rules": "40c164d0b17dbaa8",                # the clock, for wheel
    "20-privileged-ruser.rules": "4a774233c83c9592",                 # Bazzite's script for the first login; its .policy file says yes already
    "30-waydroid.rules": "70da89bf72263cb6",                         # Bazzite's scripts for Waydroid, for wheel. It is read before TGOS's rule, which asks the other accounts away from the screen
    "50-default.rules": "23cb5c705c374509",                         # the administrators are the group wheel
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
    """A rules file without its comments, every run of spaces and line ends as one space. Read from left to right, so that a word in quotes is no comment, and one comment does not hide
    the start or the end of another."""
    return " ".join(TOKENS.sub(lambda m: m[0] if m[0][0] in "\"'" else " ", text).split())


def fingerprint(text: str) -> str:
    return hashlib.sha256(code(text).encode()).hexdigest()[:16]


def files(root: Path, folders: tuple[str, ...], pattern: str) -> list[tuple[str, Path]]:
    return [(d, f) for d in folders if (root / d).is_dir() for f in sorted((root / d).glob(pattern))]


def answers(root: Path, by_rule: set[str]) -> tuple[dict[str, set[str]], list[str]]:
    """({action: who gets it without an administrator's password from its .policy file, or from that of an action that brings it along}, files that cannot be read). What an action of
    BY_RULE brings along, to which a rules file says yes, goes to `active`: for whom that file says it was read with the file."""
    who, brings, bad = {}, {}, []
    for d, f in files(root, ACTIONS, "*.policy"):
        try:
            actions = list(ET.parse(f).getroot().iter("action"))
        except (ET.ParseError, OSError) as exc:
            bad.append(f"{d}/{f.name} cannot be read: {exc}")
            continue
        for a in actions:
            name = a.get("id", "")
            said = {w: (a.findtext(f"defaults/allow_{w}") or "").strip() for w in WHO[:3]}
            if name.startswith("org.tgos.") and any(s.endswith("_keep") for s in said.values()):
                bad.append(f"{name} keeps a yes for the program that asked: use auth_admin, which asks each time")
            who.setdefault(name, set()).update({w for w in said if said[w] == "yes"} | ({"self"} if any(s.startswith("auth_self") for s in said.values()) else set()))
            for note in a.iter("annotate"):
                if note.get("key") == IMPLY:
                    brings.setdefault(name, set()).update((note.text or "").split())
    for a in by_rule & set(brings):
        for b in brings[a]:
            who.setdefault(b, set()).add("active")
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
    by_rule: set[str] = set()
    for d, f, text in rules:
        if d == HOME and f.name in OURS:
            continue
        if re.search(r"\byes\b|\baddAdminRule\b", code(text), re.I):
            by_rule |= set(re.findall(r"""["']([a-z][\w-]*(?:\.[\w-]+){2,})["']""", code(text)))
            if d != HOME:
                found.append(f"{d}/{f.name} answers yes or names administrators: a base keeps its rules in /{HOME}, so find out where this one comes from")
            elif READ_RULES.get(f.name) != fingerprint(text):
                found.append(f"{d}/{f.name} answers yes or names administrators, and nobody has read it as it is now ({fingerprint(text)}): read what root then does without a password, for whom, and "
                             "add it to READ_RULES or a question to 49-tgos-ask-first.rules")
        if "manage-units" in code(text):
            for unit in sorted(set(re.findall(r"[\w@:.\\-]+\.(?:service|socket|timer|target|path|mount|slice|scope)\b", code(text)))):
                if not any((root / u / name).is_file() for u in UNITS for name in (unit, re.sub(r"@[^.]+\.", "@.", unit))):
                    found.append(f"{d}/{f.name} decides on {unit}, which the image does not have: a program could make a unit of that name")
    said, bad = answers(root, by_rule)
    read = known()
    for action, who in sorted(said.items()):
        if more := who - read.get(action, set()):
            found.append(f"{action} asks nobody for an administrator's password ({' '.join(w for w in WHO if w in more)}): read what root does for it, then add it to {ASKS_NOBODY.name} or a question to 49-tgos-ask-first.rules")
    return found + bad


def nothing_read(root: Path) -> list[str]:
    """Without the base's files check() finds nothing, and that must not count as a base that was read (E-734)."""
    if any((root / HOME / name).is_file() for name in READ_RULES) and any(not f.name.startswith("org.tgos.") for _, f in files(root, ACTIONS, "*.policy")):
        return []
    return [f"none of the base's rules is in {HOME}, or no .policy file of the base is there: where does the base keep them now?"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    found = check(root) + nothing_read(root)
    for f in found:
        print("polkit-check:", f, file=sys.stderr)
    if not found:
        print(f"polkit-check: {' and '.join(OURS)} are the first polkit rules that name what they decide on, and all that the base's polkit files answer with yes was read")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
