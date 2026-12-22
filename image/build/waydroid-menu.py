#!/usr/bin/python3
"""Waydroid's service of root runs only on a PC whose owner has set Waydroid up (waydroid-container.service.d/50-tgos-only-when-set-up.conf; KI-267, D-240). This step
puts tgos-waydroid into Waydroid's menu entry, which says how to set it up where that has not happened, and stops the build when the base's Waydroid has another name for its service, keeps its
settings elsewhere, is set up by another command, or has another menu entry: then the drop-in would do nothing, or would lock out everybody who uses Waydroid.
"""
import argparse
import re
from pathlib import Path

MENU, OURS = "usr/share/applications/Waydroid.desktop", "/usr/libexec/tgos/tgos-waydroid"
RUNS = ("waydroid", "waydroid init --client")                                    # the entry itself, and its action "Initialize Waydroid"
# (file of the base, what must stand in it, what that is)
NEEDS = (("usr/lib/systemd/system/waydroid-container.service", r"^ExecStart=/usr/bin/waydroid container start$", "the service of the name that TGOS's drop-in is for"),
         ("usr/lib/systemd/system/waydroid-container.service", r"^BusName=id\.waydro\.Container$", "its name on the bus"),
         ("usr/lib/waydroid/tools/config/__init__.py", r"""^\s*"work": "/var/lib/waydroid",$""", "the folder of its settings"),
         ("usr/lib/waydroid/tools/__init__.py", r"""^\s*args\.config = args\.work \+ "/waydroid\.cfg"$""", "the file of its settings"),
         ("usr/share/ublue-os/just/82-bazzite-waydroid.just", r"^\s*sudo waydroid init\b", "the set-up by root in `ujust configure-waydroid`"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    for name, pattern, what in NEEDS:
        text = (root / name).read_text(encoding="utf-8") if (root / name).is_file() else ""
        if not re.search(pattern, text, re.M):
            raise SystemExit(f"waydroid-menu: {name} of the base does not show {what}: read Waydroid's service again (D-240)")
    text = (root / MENU).read_text(encoding="utf-8")
    for runs in RUNS:
        text, count = re.subn(rf"^Exec={re.escape(runs)}$", f"Exec={OURS}{runs.removeprefix('waydroid')}", text, flags=re.M)
        if count != 1:
            raise SystemExit(f"waydroid-menu: {MENU} of the base does not have the one line \"Exec={runs}\": read it again (D-240)")
    (root / MENU).write_text(text, encoding="utf-8")
    print("waydroid-menu: Waydroid's menu entry says how to set it up, where that has not happened")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
