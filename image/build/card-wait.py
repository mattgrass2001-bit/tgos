#!/usr/bin/python3
"""Let an SD card, and a disk with the name "steamgames", wait until the PC is unlocked (KI-318, D-271), keep ntfsfix away from Windows' disks (KI-505, D-440), and repair no file away on a card with FAT or exFAT (KI-513, D-443).

usage: card-wait.py [ROOT]

The base's udev rules start /usr/libexec/hwsupport/block-device-event.sh as root for each such disk that is plugged in. It checks that the disk came within the last 30 seconds and
then has it repaired and mounted, also while the screen is locked and before anybody has logged in. This puts one line before that: wait for tgos-wait-for-unlock.
It has to stand after the check of the 30 seconds, or a disk that waited longer would never be mounted. tgos-wait-for-unlock also ends it there for a disk that is built in: the rules
start for an eMMC disk too, which has a name like an SD card's and may hold Windows.
For a disk with NTFS the second script, steamos-automount.sh, runs ntfsfix. That empties the journal, which a Windows that is asleep (Fast Startup) still needs, and marks each NTFS volume as damaged, a sound one
too. This takes that line out. The driver that mounts the disk next looks by itself: when Windows is asleep it mounts read-only and changes nothing. A card that was pulled out while something was written may
not open then (its two copies of the first entries differ), and a notice says who can repair it.
For FAT and exFAT it ran `fsck -y`, which deletes a file whose entry is damaged, or cuts it short. tgos-card-check looks in its place and writes nothing; with errors that harm a file the script mounts the
card read-only, and a notice says so once it is known whether that worked. An SD card with ext4 has its journal played back and is looked at too; `fsck.ext4 -p` repairs the rest only when no
file would have to go.
f2fs, btrfs and a disk named steamgames are checked as before. A card with its lock switch on is opened read-only.
The build stops when one of the base's six files is no longer the one that was read (AS_READ), when another file starts one of its two scripts, `ntfsfix` or a mount that deletes the memory file of a sleeping Windows, or when another udev rule names a mount.
Whoever stops here reads the new files, looks where the line belongs, and writes their new SHA-256 into AS_READ.
"""
import hashlib
import os
import re
import sys
from pathlib import Path

EVENT = "usr/libexec/hwsupport/block-device-event.sh"
MOUNTS = "usr/libexec/hwsupport/steamos-automount.sh"
WAIT = '/usr/libexec/tgos/tgos-wait-for-unlock "$DEVBASE" || exit 0'
REPAIR = '        ntfsfix "${DEVICE}" || ret=$?\n'
NO_REPAIR = """        : # TGOS (D-440): no ntfsfix. It empties the journal that a sleeping Windows still needs; the driver mounts such a disk read-only.
    elif [[ "${ID_FS_TYPE}" == "vfat" || "${ID_FS_TYPE}" == "exfat" ]]; then
        # TGOS (D-443): a look that writes nothing, in the place of a repair that nobody was asked about
        /usr/libexec/tgos/tgos-card-check look "${ID_FS_TYPE}" "${DEVICE}" || { TGOS_FOUND=$?; ret=4; }
    elif [[ "${ID_FS_TYPE}" == "ext4" && "${DEVBASE}" == mmcblk* ]]; then
        # TGOS (D-443): play the journal back and repair what costs no file. With -y a file with a damaged entry was deleted. 4: something is left that a person has to decide
        # -p, too, deletes the name of a file whose entry reads as empty, and says 1, "repaired". So a look comes between the journal and the repair. 8 after the journal: the card can't be written to
        # A damaged journal comes before everything: the playback would throw it away, with what was saved last, and go on with the whole of -p. The kernel opens such a card only without it (noload)
        /usr/libexec/tgos/tgos-card-check look journal "${DEVICE}" || { ret=4; OPTS+=",noload"; }
        (( ret != 0 )) || fsck.ext4 -p -E journal_only "${DEVICE}" || ret=$?
        if (( ret < 4 )); then
            ret=0
            /usr/libexec/tgos/tgos-card-check look ext4 "${DEVICE}" || { TGOS_FOUND=$?; ret=4; }
            (( ret != 0 )) || fsck.ext4 -p "${DEVICE}" || ret=$?
        fi
        (( (ret & 4) == 0 )) || TGOS_FOUND="${TGOS_FOUND:-7}"
"""
TELLS = [                                                                       # (a line of the base's, what comes in its place)
    ("""        OPTS+=",rw"\n""", """        OPTS+=",rw"
        # TGOS (D-443): the lock switch of a card. A look that only reads doesn't notice it, and the kernel refuses to open such a card for writing
        [[ "$(blockdev --getro "${DEVICE}" 2>/dev/null)" != 1 ]] || OPTS+=",ro"\n"""),
    ("""        send_steam_url "system/devicemountresult" "${DEVBASE}/${FSCK_ERROR}"\n""", """        send_steam_url "system/devicemountresult" "${DEVBASE}/${FSCK_ERROR}" || true # TGOS: a card is opened also when Steam doesn't listen\n"""),
    ("""                                 options s "$OPTS")\n""", """                                 options s "$OPTS") || { /usr/libexec/tgos/tgos-card-check closed "${TGOS_FOUND:-${ID_FS_TYPE}}" "${ID_FS_LABEL}" "${DEVICE}" || true; exit 1; }
    [[ -z "${TGOS_FOUND:-}" ]] || /usr/libexec/tgos/tgos-card-check open "${TGOS_FOUND}" "${ID_FS_LABEL}" || true\n"""),
]
PLACE = re.compile(r'^( +)(/usr/libexec/hwsupport/steamos-automount\.sh add "\$\{DEVBASE\}")$', re.M)
AS_READ = {                                                                     # Bazzite 45.20261221
    EVENT: "a648cd3602665b0e1daa861d3942a4cca5d9d5b109fde3cc10a4e2b09247619d",
    MOUNTS: "6dad4e8213d4613811d4a3b6d0aebe47899f3922caddbcebebe883a44d2ad3d2",
    "usr/libexec/hwsupport/common-functions": "c72763d04e5271ab8649a0f47063c376be30309452b48e9d201fc052e2118a2c",       # the lock for each disk's name
    "etc/default/steamos-btrfs": "1d0423d691743f2178ef5ac0d91459101a985b9ef2ee29373b0dc02777a8ecca",                     # the mount options for each kind
    "usr/lib/udev/rules.d/99-steamos-automount.rules": "8328243959dedd544cd4b9c769778b18b05f2eb2c028031286f5247a53e6469e",
    "usr/lib/udev/rules.d/99-framework-steam-automount.rules": "1be730cb09282d162a5678c530071b31c6140bc52833a7bbd02d65589309a7d2",
}
SCRIPTS = re.compile(rb"steamos-automount\.sh|block-device-event\.sh")
HARMS_WINDOWS, NTFS_3G = re.compile(rb"ntfsfix|remove_hiberfile"), ("ntfsfix", "ntfs-3g", "lowntfs-3g", "mount.ntfs-3g", "mount.lowntfs-3g")
SAYS_IT = {"usr/libexec/tgos/tgos-game-drives"}                                   # `ujust check-game-drives` names ntfsfix in an advice and starts nothing
LOOKED_AT = ("etc", "usr/bin", "usr/lib/systemd", "usr/lib/udev", "usr/libexec", "usr/share/applications", "usr/share/dbus-1", "usr/share/polkit-1", "usr/share/ublue-os")
RULES = ("etc/udev/rules.d", "usr/lib/udev/rules.d")
STARTS_A_MOUNT = re.compile(r"^(?!\s*#).*\b(?:RUN|PROGRAM|IMPORT|SYSTEMD_(?:USER_)?WANTS)\b.*(?i:mount)")
NO_DISKS = {                                                                    # rules that mount something else than a disk
    ("99-systemd.rules", 'ENV{SYSTEMD_WANTS}+="sys-fs-fuse-connections.mount"'), ("99-systemd.rules", 'ENV{SYSTEMD_WANTS}+="sys-kernel-config.mount"'),
    ("99-razer.rules", 'RUN+="razer_mount $env{RAZER_DRIVER} $kernel"'),
}


def names_a_script(f: Path) -> bool:
    """A file with the name of one of the scripts in it, or a link to one."""
    if f.is_symlink():
        return SCRIPTS.search(os.fsencode(os.readlink(f))) is not None
    return f.is_file() and SCRIPTS.search(f.read_bytes()) is not None


def main(root: Path) -> str | None:
    """None, or why the build has to stop."""
    for name, digest in AS_READ.items():
        if not (root / name).is_file():
            return f"/{name} is not there: read how the base mounts SD cards now"
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            return f"/{name} has changed: read it again, and where the wait for the unlocked screen belongs"
    others = [str(f.relative_to(root)) for top in LOOKED_AT for f in sorted((root / top).rglob("*")) if str(f.relative_to(root)) not in AS_READ and names_a_script(f)]
    if others:
        return f"something else starts the scripts that mount a disk with nobody at the PC: {', '.join(others)}"
    harms = [str(f.relative_to(root)) for top in LOOKED_AT for f in sorted((root / top).rglob("*"))
             if f.name not in NTFS_3G and str(f.relative_to(root)) not in {*AS_READ, *SAYS_IT} and f.is_file() and not f.is_symlink() and HARMS_WINDOWS.search(f.read_bytes())]
    if harms:
        return f"something else may change the disk of a sleeping Windows, with ntfsfix or remove_hiberfile: {', '.join(harms)}"
    rules = [f"{f.relative_to(root)}: {line.strip()}" for top in RULES for f in sorted((root / top).glob("*.rules")) if f.is_file()
             for line in f.read_text(errors="replace").replace("\\\n", " ").splitlines() if STARTS_A_MOUNT.match(line) and not any(f.name == n and end in line for n, end in NO_DISKS)]
    if rules:
        return f"another udev rule names a mount: {'; '.join(rules)}"
    text = (root / EVENT).read_text()
    if len(PLACE.findall(text)) != 1:
        return f"/{EVENT} has no single place for the wait"
    mounts = (root / MOUNTS).read_text()
    if mounts.count(REPAIR) != 1 or mounts.count("ntfsfix") != 1:
        return f"/{MOUNTS} does not start ntfsfix once: read how it treats NTFS now"
    for old, new in [(REPAIR, NO_REPAIR), *TELLS]:
        if mounts.count(old) != 1:
            return f"/{MOUNTS} does not have this line once: {old.strip()}"
        mounts = mounts.replace(old, new)
    (root / MOUNTS).write_text(mounts)
    (root / EVENT).write_text(PLACE.sub(lambda m: f"{m[1]}{WAIT}\n{m[0]}", text))
    return None


if __name__ == "__main__":
    why = main(Path(sys.argv[1] if len(sys.argv) > 1 else "/"))
    if why:
        sys.exit(why)
    print("SD cards and disks named steamgames wait until the PC is unlocked, and nothing repairs NTFS, FAT or exFAT by itself")
