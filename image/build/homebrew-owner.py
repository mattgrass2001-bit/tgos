#!/usr/bin/python3
"""Nothing out of Homebrew's folder runs for another account than the one that it belongs to (KI-324, D-278, D-279).

usage: homebrew-owner.py [ROOT]

The base puts Homebrew into /home/linuxbrew, and gives the folder to the first account. Three of its files have each shell run `brew` from there, also the shell that starts somebody else's
desktop, and root's; and `sudo` looks there for a program that the system does not have. So whoever can change the first account's files could act as everybody who logs in, and as root.
This has the three files ask /usr/libexec/tgos/tgos-own-homebrew first, and takes the folder out of sudo's list. It also switches off the part of the daily update (uupd, which runs as
root) that updates Homebrew's programs: tgos-homebrew-update.service does that afterwards, and is never root.
The build stops when one of the three is no longer the one that was read (AS_READ), or when another file of the system names the folder. Whoever stops here reads the file, looks as whom it
runs what lies there, and writes the new SHA-256 into AS_READ, or its name into KNOWN.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

FOLDER = "/home/linuxbrew/.linuxbrew"
ASK = "/usr/libexec/tgos/tgos-own-homebrew"
AS_READ = {                                                                     # Bazzite 45.20261221
    "etc/profile.d/brew.sh": "abd69f09dd6496a7750d0b5cab706eee5f6ab1263f0992fbdea3010965396cd0",
    "etc/profile.d/brew-bash-completion.sh": "527f96a81a956afc03713993911ecca3cd98cea09b503652d6bff40701c05fd9",
    "usr/share/fish/vendor_conf.d/ublue-brew.fish": "e863c3d73088fd928197457071c13f7cf6da9ac88fb307f282edf1a476b541c8",
}
CHANGES = {
    "etc/profile.d/brew.sh": ('! "$PATH" =~ "/home/linuxbrew/.linuxbrew" ]]; then\n', f'! "$PATH" =~ "/home/linuxbrew/.linuxbrew" ]] && {ASK}; then\n'),
    "etc/profile.d/brew-bash-completion.sh": ('-a "x${BREW_BASH_COMPLETION-}" = x ]; then\n', f'-a "x${{BREW_BASH_COMPLETION-}}" = x ] && {ASK}; then\n'),
    "usr/share/fish/vendor_conf.d/ublue-brew.fish": ("if status --is-interactive\n", f"if status --is-interactive; and {ASK}\n"),
}
SUDOERS = "etc/sudoers"
UPDATE = "usr/lib/uupd/config.json"                                              # /etc/uupd/config.json goes before it, where somebody has made one
IN_SUDO = re.compile(rf"^(Defaults\s+secure_path\s*=\s*\S+):{re.escape(FOLDER)}/bin$", re.M)
KNOWN = {                                                                       # these name the folder, and are left as they are
    "usr/bin/bbrew-helper",                                                     # a menu entry for Homebrew, started by the person
    "usr/lib/systemd/system/brew-setup.service",                                # as root, at the very first start, before the folder belongs to anybody
    "usr/lib/systemd/system/brew-update.service", "usr/lib/systemd/system/brew-upgrade.service",     # as the first account
    "usr/share/ublue-os/just/20-clean.just", "usr/share/ublue-os/just/82-bazzite-apps.just", "usr/share/ublue-os/just/82-bazzite-sunshine.just",      # `ujust`, started by the person
}
LOOKED_AT = ("etc", "usr/bin", "usr/lib/environment.d", "usr/lib/systemd", "usr/lib/tmpfiles.d", "usr/lib/udev", "usr/libexec", "usr/share/applications", "usr/share/dbus-1", "usr/share/fish",
             "usr/share/plasmalogin", "usr/share/polkit-1", "usr/share/ublue-os/just", "usr/share/wayland-sessions", "usr/share/zsh")
OWN = "usr/libexec/tgos/"


def names_the_folder(f: Path) -> bool:
    """A text with the folder's name in it. Programs in machine code are passed over: `uupd` knows the folder, and works as its owner there."""
    if f.is_symlink() or not f.is_file():
        return False
    data = f.read_bytes()
    return b"linuxbrew" in data and not data.startswith(b"\x7fELF")


def main(root: Path, as_read: dict = AS_READ) -> str | None:
    """None, or why the build has to stop."""
    new = {}
    for name, (old, instead) in CHANGES.items():
        if not (root / name).is_file():
            return f"/{name} is not there: read how shells find Homebrew now (KI-324)"
        text = (root / name).read_bytes()
        if hashlib.sha256(text).hexdigest() != as_read[name]:
            return f"/{name} has changed: read it again, and for whom it runs something out of {FOLDER} (KI-324)"
        text = text.decode()
        if text.count(old) != 1:
            return f"/{name} has no single place for the question whose folder it is"
        new[name] = text.replace(old, instead)
    sudoers = (root / SUDOERS).read_text()
    new[SUDOERS], places = IN_SUDO.subn(r"\1", sudoers)
    if places > 1 or "linuxbrew" in new[SUDOERS]:
        return f"/{SUDOERS} names {FOLDER} in a new way: root must run nothing out of it (KI-324)"
    try:
        settings = json.loads((root / UPDATE).read_text())
        settings.setdefault("modules", {}).setdefault("brew", {})["disable"] = True
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return f"/{UPDATE} is not there, or not as it was: read how uupd is told what to update now (KI-324): {e}"
    new[UPDATE] = json.dumps(settings, indent=4) + "\n"
    others = [name for top in LOOKED_AT for f in sorted((root / top).rglob("*")) if (name := str(f.relative_to(root))) not in {*CHANGES, SUDOERS, *KNOWN} and not name.startswith(OWN) and names_the_folder(f)]
    if others:
        return f"something else names {FOLDER}: read as whom it runs what lies there (KI-324): {', '.join(others)}"
    for name, text in new.items():
        (root / name).write_text(text)
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("Homebrew's programs run only for the account that its folder belongs to")
