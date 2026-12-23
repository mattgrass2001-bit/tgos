#!/usr/bin/python3
"""Nothing out of Homebrew's folder runs for another account than the one that it belongs to (KI-324, D-278, D-279).

usage: homebrew-owner.py [ROOT]

The base puts Homebrew into /home/linuxbrew, and gives the folder to the first account. Three of its files have each shell run `brew` from there, also the shell that starts somebody else's
desktop, and root's; and `sudo` looks there for a program that the system does not have. So whoever can change the first account's files could act as everybody who logs in, and as root.
This has the three files ask /usr/libexec/tgos/tgos-own-homebrew first, and takes the folder out of sudo's list. It also switches off the part of the daily update (uupd, which runs as
root) that updates Homebrew's programs: tgos-homebrew-update.service does that afterwards, and is never root.
The build stops when one of the three is no longer the one that was read (AS_READ), or when another file of the system names the folder. Whoever stops here reads the file, looks as whom it
runs what lies there, and writes the new SHA-256 into AS_READ or KNOWN.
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
# These name the folder too, and are left as they are: whoever starts them asks for Homebrew. With the SHA-256 of the lines that name it, without the spaces around them.
KNOWN = {
    "usr/bin/bbrew-helper": "8b91d595ddbd95bd723f4130933e6ab8ab8308acfe8c820dc06174e0c36810e1",                                        # a menu entry for Homebrew
    "usr/lib/systemd/system/brew-setup.service": "ad316e350174a0f0bae6123a952cb669a94a0711371ef08da5f3ad2d49599a6e",                   # as root, at the very first start, before the folder belongs to anybody
    "usr/lib/systemd/system/brew-update.service": "2f9c468f514e9f02e156cf5261ffc4c54c9cd17989574fedbd05343dfd353262",                  # as the first account, and not switched on
    "usr/lib/systemd/system/brew-upgrade.service": "6919926f2a4661b1b1777b2706eda1638a6d5fa7241f7277a75ea123d4cc761b",                 # the same
    "usr/share/ublue-os/bazaar/hooks.py": "8bc295e4d8285e81d5f8d3fad2d7298261840e05df5aa1364e505845ee603145",                          # a click in the shop for programs
    "usr/share/ublue-os/just/20-clean.just": "57c61d7bb448922e5bec8f5f62c8b4f65a7c8884c40b77c397ae9c823efdc523",                       # `ujust`
    "usr/share/ublue-os/just/82-bazzite-apps.just": "dda5c6880c472bee165217f2163b182e2b8856b8552db1dda8a71d0f99c90bb7",                # the same
    "usr/share/ublue-os/just/82-bazzite-sunshine.just": "ddb669d79e8bf2f74f22a859b0b93065eb553b3dad2a97bcc5c482e63e979335",            # the same
    "usr/share/yafti/yafti.yml": "dbe6d7dc20b9e685f4edfbde3cb6d02680967f4a94dce4c4924898f28b305dc8",                                   # a click in the Bazzite Portal
}
SUNSHINE = "usr/libexec/sunshine-postinst"                                       # `ujust setup-sunshine` has root give the program that Homebrew installed the right to see the screen
LOOKED_AT = ("etc", "usr/bin", "usr/lib/environment.d", "usr/lib/systemd", "usr/lib/tmpfiles.d", "usr/lib/udev", "usr/libexec", "usr/share/applications", "usr/share/dbus-1", "usr/share/fish",
             "usr/share/plasmalogin", "usr/share/polkit-1", "usr/share/ublue-os/bazaar", "usr/share/ublue-os/just", "usr/share/wayland-sessions", "usr/share/yafti", "usr/share/zsh")
OWN = "usr/libexec/tgos/"


def names_the_folder(f: Path) -> str | None:
    """The SHA-256 of a text's lines that name the folder. Programs in machine code are passed over: of those that know the folder, `uupd` is dealt with here, and `fastfetch` counts what is installed."""
    if f.is_symlink() or not f.is_file() or b"linuxbrew" not in (data := f.read_bytes()) or data.startswith(b"\x7fELF"):
        return None
    return hashlib.sha256("\n".join(line.strip() for line in data.decode(errors="replace").splitlines() if "linuxbrew" in line).encode()).hexdigest()


def main(root: Path, as_read: dict = AS_READ, known: dict = KNOWN) -> str | None:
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
    if (root / SUNSHINE).is_file():
        text = (root / SUNSHINE).read_text()
        if text.count("$(which sunshine)") != 1:
            return f"/{SUNSHINE} has changed: read how it finds the program, which sudo no longer does for it (KI-324)"
        new[SUNSHINE] = text.replace("$(which sunshine)", f'$(PATH="$PATH:{FOLDER}/bin" which sunshine)')
    try:
        settings = json.loads((root / UPDATE).read_text())
        settings.setdefault("modules", {}).setdefault("brew", {})["disable"] = True
    except (OSError, ValueError, AttributeError, TypeError) as e:
        return f"/{UPDATE} is not there, or not as it was: read how uupd is told what to update now (KI-324): {e}"
    new[UPDATE] = json.dumps(settings, indent=4) + "\n"
    own = {*CHANGES, SUDOERS, SUNSHINE}
    others = [name for top in LOOKED_AT for f in sorted((root / top).rglob("*"))
              if (name := str(f.relative_to(root))) not in own and not name.startswith(OWN) and (said := names_the_folder(f)) is not None and said != known.get(name)]
    if others:
        return f"these name {FOLDER} in a new way: read as whom they run what lies there (KI-324): {', '.join(others)}"
    for name, text in new.items():
        (root / name).write_text(text)
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("Homebrew's programs run only for the account that its folder belongs to")
