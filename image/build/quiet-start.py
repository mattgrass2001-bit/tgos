#!/usr/bin/python3
"""Take lines out of files of the base that can only fail on a system like this one, and that say so at every start (D-384, evidence/start-without-warnings).

None of them did anything here: what a line asks for is done elsewhere, or can't be done on a system whose /usr is read-only and whose /home, /root and /srv are links into /var.
An error that is always there hides the one that matters, so they go, and nothing else in these files changes. The last entry is about a notice at the login, which came
to people whom it doesn't concern.

A line that a later base no longer has is only named: then the base repaired it, and its entry here can go. No protection depends on any of them, so the build goes on.
The case `a-start-without-warnings` of the lab names what the log of a start still says."""
import argparse
import sys
from pathlib import Path

LINKS = "/home, /root and /srv are links into /var on this system, and rpm-ostree-0-integration.conf makes the folders behind them with the same rights"
# (file, the text as the base has it, what stands there instead, how often, why)
EDITS = (
    ("usr/lib/tmpfiles.d/home.conf", "\nQ /home 0755 - - -\n", "\n", 1, LINKS),
    ("usr/lib/tmpfiles.d/home.conf", "\nq /srv 0755 - - -\n", "\n", 1, LINKS),
    ("usr/lib/tmpfiles.d/provision.conf", "\nd- /root :0700 root :root -\n", "\n", 1, LINKS),
    ("usr/lib/tmpfiles.d/root.conf", "\nz / 555 - - -\n", "\n", 1, "/ is read-only here, and its rights come with the image"),
    ("usr/lib/sysusers.d/openrazer.conf", "\ng plugdev -\n", "\ng plugdev 46\n", 1, "00-plugdev.conf gives the group this number, and two lines that differ are an error"),
    ("etc/cups/cupsd.conf", "\n  <Limit CUPS-Add-Modify-Printer ", "\n  <Limit Set-Printer-Attributes CUPS-Add-Modify-Printer ", 2,
     "CUPS takes the same limits for this request when none are written down, as the third policy of this file has them"),
    ("usr/lib/udev/rules.d/99-input-remapper.rules", '"input-remapper*", RUN+="/bin/', '"input-remapper*", TEST=="/run/tgos-input-remapper", RUN+="/bin/', 1,
     "the rule asks a service for the key map, and at a start it asks before the service is there; the login loads the key maps (input-remapper.service.d/20-tgos-says-it-is-there.conf makes the file)"),
    ("usr/share/ublue-os/announcements/fcitx5-flatpak.msg.json", '"appstream://org.fcitx.Fcitx5",\n  "seeMoreLabel"',
     '"appstream://org.fcitx.Fcitx5",\n  "if": "[ -d \\"$HOME/.config/fcitx5\\" ] || [ -d \\"$HOME/.local/share/fcitx5\\" ]",\n  "seeMoreLabel"', 1,
     "Bazzite told everybody at every login that it took Fcitx5 out, until they pressed a button; only a person who has used it needs to know"),
)


def edit(root: Path, edits=EDITS) -> list[str]:
    """Makes the edits below `root`. Returns a line for each one that the base no longer needs."""
    gone = []
    for name, old, new, times, _ in edits:
        path = root / name
        text = path.read_text() if path.is_file() and not path.is_symlink() else ""
        if text.count(old) != times:
            gone.append(f"/{name} has {old.strip()!r} {text.count(old)} times, not {times}: read it again, this edit was not made")
            continue
        path.write_text(text.replace(old, new))
    return gone


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    gone = edit(ap.parse_args().root)
    for line in gone:
        print("quiet-start: NOTE:", line, file=sys.stderr)
    print(f"quiet-start: {len(EDITS) - len(gone)} of {len(EDITS)} edits made")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
