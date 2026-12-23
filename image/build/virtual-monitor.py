#!/usr/bin/python3
"""Keep the virtual display for Sunshine off the network (KI-347, D-301).

usage: virtual-monitor.py [ROOT]

`ujust setup-sunshine` can give a stream a display of its own. The base's /usr/libexec/sunshine-start-vmon makes it with krfb-virtualmonitor, which is made for another purpose: it also
shows the display to every computer that can reach the PC, over VNC. Sunshine takes the picture from the desktop and does not need that. So the program gets a network of its own that
leads nowhere. Where the PC does not allow that, a new password at each start still stands in the way of other computers. Other accounts of the same PC can read it (/proc/PID/cmdline).
The file with the program's number moves from /tmp, where another account can put one first, to the person's own folder in /run.
The build stops when one of the base's two files is no longer the one that was read (AS_READ), or when another file starts krfb-virtualmonitor.
"""
import hashlib
import re
import sys
from pathlib import Path

START, STOP = "usr/libexec/sunshine-start-vmon", "usr/libexec/sunshine-stop-vmon"
AS_READ = {                                                                     # Bazzite 45.20261221
    START: "b542b0ba5ff7b52712fb2b3186e36b84251628852deead62c4861f1cc52377e5",
    STOP: "92bec7cc7c0199a58dba62099b60dc7fb02574826542cdeb9944c444053e521d",
}
PROGRAM = re.compile(rb"krfb-virtualmonitor")
ITS_OWN = {START, "usr/share/applications/org.kde.krfb.virtualmonitor.desktop"}  # the second one says what KWin lets it do, and is not in the menu
LOOKED_AT = ("etc", "usr/bin", "usr/lib/systemd", "usr/libexec", "usr/share/applications", "usr/share/dbus-1", "usr/share/ublue-os/just")
OLD = re.compile(r'^krfb-virtualmonitor --resolution "\$RES" --name "\$NAME" --password "[^"$]+" --port 5905 &\n', re.M)
NEW = '''# TGOS (D-301): the program also shows the display over VNC. Nothing here uses that, so it gets a network that leads nowhere, and a new password.
alone=(unshare --map-current-user --net --)
"${alone[@]}" true 2>/dev/null || { alone=(); echo "This PC allows no network of its own for the virtual display: only a new password protects it"; }
"${alone[@]}" krfb-virtualmonitor --resolution "$RES" --name "$NAME" --password "$(head -c 6 /dev/urandom | base64)" --port 5905 &
'''
OLD_NUMBER, NEW_NUMBER = "/tmp/sunshine-vmon.pid", '"${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/sunshine-vmon.pid"'


def main(root: Path) -> str | None:
    """None, or why the build has to stop."""
    for name, digest in AS_READ.items():
        if not (root / name).is_file():
            return f"/{name} is not there: read how the base makes a virtual display for Sunshine now"
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            return f"/{name} has changed: read it again, and who can reach the display that it makes"
    others = [name for top in LOOKED_AT for f in sorted((root / top).rglob("*"))
              if f.is_file() and not f.is_symlink() and (name := str(f.relative_to(root))) not in ITS_OWN and f.name != "krfb-virtualmonitor" and PROGRAM.search(f.read_bytes())]
    if others:
        return f"something else starts krfb-virtualmonitor, which opens a port to the network: {', '.join(others)}"
    start, stop = (root / START).read_text(), (root / STOP).read_text()
    if len(OLD.findall(start)) != 1 or start.count(OLD_NUMBER) != 1 or stop.count(OLD_NUMBER) != 3 or stop.count(f'"$(cat {OLD_NUMBER})"') != 1:
        return f"/{START} or /{STOP} does not have the lines that TGOS changes"
    (root / START).write_text(OLD.sub(lambda _: NEW, start).replace(OLD_NUMBER, NEW_NUMBER))
    (root / STOP).write_text(stop.replace(OLD_NUMBER, NEW_NUMBER))              # inside "$(cat ...)" the quotes are a pair of their own
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("Sunshine's virtual display is not on the network")
