#!/usr/bin/python3
"""Two repairs in the script with which KDE's sign-in service starts every desktop and every sign-in screen, /etc/plasmalogin/wayland-session (KI-638, D-513, evidence/the-look/ways-in.md).

1. The service changes over to the console of the new desktop, and has the kernel report that with a signal. It waits for the change, but the kernel can say "changed" before it sends the signal, above all with two
   screens. By then this script runs in the place of the code that expected the signal, and a signal that nobody expects ends the program: the desktop is gone after a tenth of a second. So the script ignores the
   two signals from its first line on, and what it starts does so too, until it asks for them itself.
2. When a desktop ends that early, the next sign-in screen comes while the old one is still ending. systemd refuses to start its parts then, KDE's program only writes that down, and the screen stays black.
   So nothing of the old screen may be left when a new one starts (tgos-clear-sign-in).

The build stops when the script has changed: somebody has to read then whether KDE has repaired it."""
import argparse
import sys
from pathlib import Path

SCRIPT = "etc/plasmalogin/wayland-session"
FIRST, LAST = "#!/usr/bin/sh\n", "\nexec $@\n"
IGNORE = """# TGOS: the kernel's word that the console has changed (SIGRTMAX-1, and SIGRTMAX before it goes) can come late, and it must not end the desktop (KI-638)
[ -n "$ZSH_NAME" ] || trap '' 63 64
"""
CLEAR = """
# TGOS: nothing of the last sign-in screen may still be ending when a new one starts, or it stays black (KI-638)
case $1 in */startplasma-login-wayland) [ ! -x /usr/libexec/tgos/tgos-clear-sign-in ] || /usr/libexec/tgos/tgos-clear-sign-in ;; esac
"""


def edit(root: Path) -> None:
    path = root / SCRIPT
    text = path.read_text()
    if IGNORE in text and CLEAR in text:
        return
    if not text.startswith(FIRST) or text.count(LAST) != 1 or not text.endswith(LAST) or "trap" in text:
        sys.exit(f"sign-in-session: /{SCRIPT} is not the script that was read (plasma-login-manager 6.8.4). Read whether the desktop still ends when signal 63 comes late, and whether a new sign-in screen waits for the old one")
    path.write_text(FIRST + IGNORE + text[len(FIRST):-len(LAST)] + CLEAR + LAST)


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--root", type=Path, default=Path("/"))
    edit(ask.parse_args().root)
    print("sign-in-session: a late signal no longer ends a desktop, and a new sign-in screen waits for the old one")
