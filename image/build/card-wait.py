#!/usr/bin/python3
"""Let an SD card, and a disk with the name "steamgames", wait until the PC is unlocked (KI-318, D-271).

usage: card-wait.py [ROOT]

The base's udev rules start /usr/libexec/hwsupport/block-device-event.sh as root for each such disk that is plugged in. It checks that the disk came within the last 30 seconds and
then has it repaired and mounted, also while the screen is locked and before anybody has logged in. This puts one line before that: wait for tgos-wait-for-unlock.
It has to stand after the check of the 30 seconds, or a disk that waited longer would never be mounted.
The build stops when the base's script no longer looks as it did when it was read, or when something else starts the program that mounts.
"""
import re
import sys
from pathlib import Path

EVENT = "usr/libexec/hwsupport/block-device-event.sh"
MOUNTS = "steamos-automount.sh"
WAIT = '/usr/libexec/tgos/tgos-wait-for-unlock "$DEVBASE" || exit 0'
PLACE = re.compile(r'^( +)(/usr/libexec/hwsupport/steamos-automount\.sh add "\$\{DEVBASE\}")$', re.M)
LOOKED_AT = ("etc/udev", "etc/systemd", "usr/lib/udev", "usr/lib/systemd", "usr/libexec", "usr/bin")


def main(root: Path) -> str | None:
    """None, or why the build has to stop."""
    event = root / EVENT
    if not event.is_file():
        return f"/{EVENT} is not there: read how the base mounts SD cards now"
    text = event.read_text()
    places = PLACE.findall(text)
    if len(places) != 1 or WAIT in text or text.count(f"{MOUNTS} add") != 1 or "TimeMediaDetected" not in text[:PLACE.search(text).start()]:
        return f"/{EVENT} has changed: read it again, and where the wait for the unlocked screen belongs"
    others = [str(f.relative_to(root)) for top in LOOKED_AT for f in sorted((root / top).rglob("*"))
              if f.is_file() and f.name != MOUNTS and f != event and MOUNTS.encode() in f.read_bytes()]
    if others:
        return f"something else starts {MOUNTS}, which mounts a disk with nobody at the PC: {', '.join(others)}"
    event.write_text(PLACE.sub(lambda m: f"{m[1]}{WAIT}\n{m[0]}", text))
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("SD cards and disks named steamgames wait until the PC is unlocked")
