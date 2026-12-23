#!/usr/bin/python3
"""Have Steam's folders on an SD card made without following a link (KI-345, D-300).

usage: card-folders.py [ROOT]

The base's script that mounts an SD card, or a disk with the name `steamgames`, makes and gives away folders on it as root, by their names. TGOS's own program does the same with open
folders instead, and this puts it in the place of those lines. card-wait.py runs before this and pins the whole script by its SHA-256, so a base with another script stops there. This
stops the build when the lines are not found once, or when the script would still change something below the mount by name.
"""
import re
import sys
from pathlib import Path

SCRIPT = "usr/libexec/hwsupport/steamos-automount.sh"
PROGRAM = "/usr/libexec/tgos/tgos-card-folders"
AFTER_THE_MOUNT = re.compile(r'    if \[\[ "\$\{ID_FS_TYPE\}" == "btrfs" \]\]; then\n        # Workaround for .*?\n    fi\n(?=    #### SteamOS Btrfs End ####\n)', re.S)
BEFORE_IT_GOES = re.compile(r'        if mountpoint -q "\$\{mount_point\}"/steamapps/compatdata; then\n.*?\n        fi\n(?=        #### SteamOS Btrfs End ####\n)', re.S)
MAKES = f"""    if [[ "${{ID_FS_TYPE}}" == "btrfs" ]]; then
        # TGOS (D-300): Steam's folders, without following a link on the card. The card is mounted either way.
        {PROGRAM} make "${{mount_point}}" || true
    elif [[ "${{STEAMOS_BTRFS_SDCARD_COMPATDATA_BIND_MOUNT:-0}}" == "1" ]] && \\
        [[ "${{ID_FS_TYPE}}" == "vfat" || "${{ID_FS_TYPE}}" == "exfat" || "${{ID_FS_TYPE}}" == "ntfs" ]]; then
        {PROGRAM} join "${{mount_point}}" || true
    fi
"""
PARTS = f"""        {PROGRAM} part "${{mount_point}}" || true
"""
# Below the mount point nothing may be named any more, but by TGOS's program. The mount point itself, and the file of GNOME's indexer on another edition, are the only exceptions.
BELOW = re.compile(r'\$\{?mount_point\}?"?/|\$\{?DECK_HOME')
NOT_HERE = 'touch "${mount_point}/.trackerignore"'


def main(root: Path) -> str | None:
    """None, or why the build has to stop."""
    script = root / SCRIPT
    text = script.read_text()
    for part, new in ((AFTER_THE_MOUNT, MAKES), (BEFORE_IT_GOES, PARTS)):
        if len(part.findall(text)) != 1:
            return f"/{SCRIPT} does not have its lines for Steam's folders once: read it again"
        text = part.sub(lambda _: new, text)
    left = [line.strip() for line in text.splitlines() if BELOW.search(line) and line.strip() != NOT_HERE]
    if left:
        return f"/{SCRIPT} still names something on the card as root: {'; '.join(left)}"
    script.write_text(text)
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("Steam's folders on an SD card are made without following a link")
