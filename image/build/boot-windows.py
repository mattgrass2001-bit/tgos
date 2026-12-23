#!/usr/bin/python3
"""`ujust setup-boot-windows-steam` puts "Boot Windows" into Steam, and lets it choose the next start without a password. The base's rule for that gives every administrator account the whole of
efibootmgr as root, with any arguments: a program of the person could then also delete or change the PC's boot entries, and more. Only the one command that `boot-windows` runs needs the right (KI-348, D-302).

This step writes the narrow rule into the recipe, and stops the build when the recipe or `boot-windows` is not the one that was read. tgos-boot-windows-rule does the same on a PC that has the wide rule already.
"""
import argparse
import re
from pathlib import Path

RECIPE, PROGRAM, OURS = "usr/share/ublue-os/just/86-bazzite-windows.just", "usr/bin/boot-windows", "usr/libexec/tgos/tgos-boot-windows-rule"
WIDE = "%wheel ALL=(root) NOPASSWD: /usr/sbin/efibootmgr"
NARROW = WIDE + " ^-n [0-9A-F]{4}$"                      # sudo 1.9.10 and later: arguments between ^ and $ are a regular expression


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    recipe = (root / RECIPE).read_text(encoding="utf-8")
    line = f'''    echo "{WIDE}" | sudo tee /etc/sudoers.d/efibootmgr-config\n'''
    if recipe.count(line) != 1 or recipe.count("NOPASSWD") != 1:
        raise SystemExit(f"boot-windows: {RECIPE} of the base does not write the one rule that was read: read it again (D-302)")
    if not re.search(r'^sudo efibootmgr -n "\$\{boot_number\}" && reboot$', (root / PROGRAM).read_text(encoding="utf-8"), re.M):
        raise SystemExit(f"boot-windows: {PROGRAM} of the base does not run the one command that the rule allows: read it again (D-302)")
    ours = (root / OURS).read_text(encoding="utf-8")
    if f"\nWIDE='{WIDE}'\n" not in ours or f"\nNARROW='{NARROW}'\n" not in ours:
        raise SystemExit(f"boot-windows: {OURS} has another rule than this step")
    (root / RECIPE).write_text(recipe.replace(line, f"    echo '{NARROW}' | sudo tee /etc/sudoers.d/efibootmgr-config\n    sudo chmod 0440 /etc/sudoers.d/efibootmgr-config\n"), encoding="utf-8")
    print('boot-windows: "Boot Windows" in Steam may choose the next start without a password, and nothing else')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
