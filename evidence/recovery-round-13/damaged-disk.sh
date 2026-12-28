#!/bin/bash
# tgos-files, the program of the TGOS stick, on real file systems in image files (KI-606, D-498, E-992). As root, in the repository: damaged-disk.sh FOLDER
# The machine was a cloud container. It has no udev, so lsblk has a stand-in that lists the loop devices. Its kernel has no FAT, so exFAT comes from exfat-fuse, and no device-mapper, so an
# encrypted disk stays locked and a volume group closed. /run is a tmpfs, as on the stick.
[[ -n ${INSIDE-} ]] || INSIDE=1 exec unshare -m --propagation private bash "$0" "$@"
program=$PWD/image/installer/product/usr/bin/tgos-files
rm -rf "$1/new"; mkdir -p "$1/new" && cd "$1/new" || exit 1
mount -t tmpfs none /run && mkdir -p tools m
cat >tools/lsblk <<'END'
#!/usr/bin/python3
# DISKS="/dev/loop0=Name +/dev/loop1=Name": the disks of the PC, and with a + those that are plugged in from outside
import json, os, subprocess
def ask(*command): return subprocess.run(command, capture_output=True, text=True).stdout.strip()
def device(name, model, outside):
    tag = lambda what: ask("blkid", "-c", "/dev/null", "-p", "-o", "value", "-s", what, name) or None
    parts = [device(f"/dev/{x}", None, outside) for x in sorted(os.listdir("/sys/class/block")) if x.startswith(os.path.basename(name) + "p")] if model else []
    return {"name": name, "kname": name, "type": "disk" if model else "part", "size": int(ask("blockdev", "--getsize64", name)), "fstype": tag("TYPE"), "uuid": tag("UUID"), "model": model and model.replace("_", " "),
            "hotplug": False, "subsystems": "block:scsi:usb:pci" if outside else "block:nvme:pci", "mountpoints": ask("findmnt", "-rno", "TARGET", "-S", name).split() or [None], "children": parts}
print(json.dumps({"blockdevices": [device(*x.lstrip("+").split("="), x[0] == "+") for x in os.environ["DISKS"].split()]}))
END
chmod 755 tools/lsblk; [[ -e /usr/sbin/mount.exfat ]] || ln -s mount.exfat-fuse /usr/sbin/mount.exfat
export PATH="$PWD/tools:$PATH" DISKS
say() { printf '\n== %s ==\n' "$*"; }
typed() { printf '$ %s\n' "$*"; if [[ $1 == tgos-files ]]; then "$program" "${@:2}" 2>&1 | tr '\r' '\n' | grep -v '^  .* of .* MB  '; else "$@" 2>&1; fi; echo "exit ${PIPESTATUS[0]}"; }
loop() { losetup --show -f "$1"; }
zero() { local at; for at in $(btrfs-map-logical -l "$1" "$2" | awk '{for (i = 1; i <= NF; i++) if ($i == "physical") print $(i+1)}'); do dd if=/dev/zero of="$2" bs="$3" count=1 seek="$at" oflag=seek_bytes conv=notrunc status=none; done; }
leave() { umount /run/tgos-files/* 2>/dev/null; losetup -d "$@"; }
trap 'umount /run/tgos-files/* m 2>/dev/null; for f in *.img; do losetup -j "$PWD/$f" | cut -d: -f1 | xargs -r losetup -d; done' EXIT

say "a disk like TGOS's: btrfs with the subvolumes root and home, files once, lists twice"
truncate -s 400M disk.img; mkfs.btrfs -q -m dup -d single -L fedora_lab disk.img; mount -o loop disk.img m; btrfs -q subvolume create m/root; btrfs -q subvolume create m/home
at=m/home/player; mkdir -p $at/Pictures $at/Saves $at/saves $at/.local/share/Steam/steamapps/{common/Game,compatdata/1}; ln -s Pictures $at/photos
head -c 3000000 /dev/urandom >$at/Pictures/holiday.jpg; head -c 3000000 /dev/urandom >$at/Pictures/broken.jpg; echo "dear diary" >$at/diary.txt; echo 1 >$at/Saves/one; echo 2 >$at/saves/two; echo "exercise" >"$at/Übung: 1.txt"
head -c 50000000 /dev/urandom >$at/.local/share/Steam/steamapps/common/Game/data; echo "level 7" >$at/.local/share/Steam/steamapps/compatdata/1/save; chmod 700 $at; chown -R 1000:1000 $at; touch -d "2019-07-01 12:00" $at/diary.txt $at/Pictures
(cd $at && sha256sum Pictures/* diary.txt) >as-saved; umount m; cp disk.img sound.img
mount -o loop,ro sound.img m; photo=$(($(filefrag -b4096 -v $at/Pictures/broken.jpg | awk '$1 == "0:" {print $4}' | tr -d .) * 4096)); umount m; zero $((photo + 1048576)) disk.img 4096
root=$(btrfs inspect-internal dump-tree -r disk.img 2>/dev/null | grep "extent tree" | grep -oE "[0-9]+ level" | cut -d" " -f1); zero "$root" disk.img 16384
echo "Both copies of the list of what is in use (the extent tree) are zeroed, and 4 kB in the middle of broken.jpg"
sha256sum disk.img | tee before; pc=$(loop disk.img)
say "how the installer's rescue mode mounts it"
typed mount -t btrfs -o ro "$pc" m
say "tgos-files, and again with a stick plugged in, on which somebody else's copy lies already"
DISKS="$pc=Lab_Disk"; typed tgos-files
truncate -s 300M stick.img; mkfs.exfat -q -n LAB stick.img >/dev/null; usb=$(loop stick.img); mount.exfat "$usb" m; mkdir -p m/tgos-files-1/player; echo "an older copy" >m/tgos-files-1/player/diary.txt; umount m
DISKS="$pc=Lab_Disk +$usb=Lab_Stick"; typed tgos-files
grep tgos-files /proc/mounts
say "the copy"
typed tgos-files "$usb"
say "what is on the stick then"
mount.exfat "$usb" m; (cd m && find . -type f -printf '%TY-%Tm-%Td  %8s  %P\n' | sort -k3); cat m/tgos-files-1/player/diary.txt; echo "--- tgos-files.txt:"; cat m/tgos-files-2/tgos-files.txt
echo "--- as they were saved:"; cat as-saved; echo "--- in the copy:"; (cd m/tgos-files-2/player && sha256sum Pictures/* diary.txt); umount m
say "what is refused, before anything is written"
sha256sum stick.img >stick-before
truncate -s 300M whole.img; printf 'label: gpt\n,,\n' | sfdisk -q whole.img; whole=$(loop whole.img); partx -a "$whole"; truncate -s 300M raw.img; raw=$(loop raw.img)
truncate -s 5M small.img; mkfs.ext4 -q small.img 2>/dev/null; small=$(loop small.img); DISKS+=" +$whole=Lab_USB_Disk +$raw=New_Disk +$small=Small_Stick"
for x in "$pc" sdx "$whole" "$raw" "$small" "$usb 3"; do typed tgos-files $x; done
echo "--- nothing lies in the installer's memory:"; du -s /run/tgos-files/copy; sha256sum -c stick-before; partx -d "$whole"; losetup -d "$whole" "$raw" "$small"
say "a stick that somebody has opened by hand"
mkdir -p /run/by-hand; mount.exfat "$usb" /run/by-hand; typed tgos-files "$usb"; umount /run/by-hand
say "a drive with a Linux file system keeps the owner, the links and all names"
truncate -s 300M linux.img; mkfs.ext4 -q linux.img; linux=$(loop linux.img); DISKS="$pc=Lab_Disk +$linux=Linux_Disk"; typed tgos-files; typed tgos-files "$linux" all; mount "$linux" m; ls -ln m m/tgos-files-1/player; umount m; losetup -d "$linux"
leave "$pc" "$usb"
say "not one byte of the PC's disk has changed"
sha256sum -c before

say "the installer has opened only the system's part of a sound disk, for writing, because /boot failed (choice 1)"
pc=$(loop sound.img); DISKS="$pc=Lab_Disk"; mkdir -p /run/sysimage; mount -o subvol=root "$pc" /run/sysimage; typed tgos-files; umount /run/sysimage; leave "$pc"

say "the list of the checksums is damaged too, so nothing tells a damaged file from a good one"
cp sound.img worse.img; sums=$(btrfs inspect-internal dump-tree -r worse.img 2>/dev/null | grep "checksum tree" | grep -oE "[0-9]+ level" | cut -d" " -f1); zero "$sums" worse.img 16384
pc=$(loop worse.img); truncate -s 300M stick2.img; mkfs.exfat -q stick2.img >/dev/null; usb=$(loop stick2.img); DISKS="$pc=Lab_Disk +$usb=Lab_Stick"; typed tgos-files; typed tgos-files "$usb"
say "stopped with Ctrl+C in the middle"
printf '$ tgos-files %s all\n' "$usb"; (until [[ -e /run/tgos-files/copy/tgos-files-2/player ]]; do sleep 0.01; done; printf '\003'; sleep 3) | script -qec "$program $usb all; echo exit \$?" /dev/null | tr -d '\r'; grep "$usb" /proc/mounts; leave "$pc" "$usb"

say "one disk of two is gone (btrfs, files once, lists on both)"
truncate -s 300M one.img two.img; a=$(loop one.img); b=$(loop two.img); mkfs.btrfs -q -d single -m raid1 "$a" "$b"; mount "$a" m; mkdir -p m/home/player; for i in 1 2 3 4 5 6; do head -c 30000000 /dev/urandom >m/home/player/$i; done; umount m; sha256sum one.img two.img >before
DISKS="$a=First_Disk $b=Second_Disk"; echo "--- both are there, looked at twice:"; typed tgos-files; "$program" >again; "$program" | cmp - again && echo "the same again"; umount /run/tgos-files/*; losetup -d "$b"; btrfs device scan --forget
DISKS="$a=First_Disk"; echo "--- one is gone:"; typed tgos-files; truncate -s 300M stick.img; usb=$(loop stick.img); DISKS+=" +$usb=Lab_Stick"; typed tgos-files "$usb"
echo "--- it is back:"; b=$(loop two.img); DISKS="$a=First_Disk $b=Second_Disk +$usb=Lab_Stick"; typed tgos-files; typed tgos-files "$usb"; leave "$a" "$b" "$usb"; sha256sum -c before

for fs in ext4 xfs; do
  say "$fs, and the PC went off while a file was saved: its journal waits"
  truncate -s 400M $fs.img; mkfs.$fs -q $fs.img; mount -o loop $fs.img m; mkdir -p m/home/kid m/home/mum; echo "a thesis" >m/home/mum/thesis.txt; fsfreeze -f m; fsfreeze -u m
  python3 -c 'import os; f = os.open("m/home/kid/new", os.O_CREAT | os.O_WRONLY); os.write(f, b"new"); os.fsync(f)'
  cp $fs.img went-off.img; umount m; sha256sum went-off.img >before; pc=$(loop went-off.img); DISKS="$pc=Lab_Disk"; typed tgos-files; grep tgos-files /proc/mounts; ls -A /run/tgos-files/*/home/*; leave "$pc"; sha256sum -c before
done
say "the same with a whole home folder that is only in the journal yet, and then with choice 1, where the installer opens the disk for writing"
mkfs.ext4 -q -F ext4.img; mount -o loop ext4.img m; mkdir -p m/home/kid; python3 -c 'import os; f = os.open("m/home/kid/new", os.O_CREAT | os.O_WRONLY); os.write(f, b"new"); os.fsync(f)'; cp ext4.img went-off.img; umount m; pc=$(loop went-off.img); DISKS="$pc=Lab_Disk"; typed tgos-files
umount /run/tgos-files/* 2>/dev/null; mount "$pc" /run/sysimage; typed tgos-files; grep "$pc" /proc/mounts; ls /run/tgos-files/*/home/kid; umount /run/sysimage; leave "$pc"

say "two disks of which one is a copy of the other, with btrfs and with xfs, and a disk with games"
cp xfs.img xfs-copy.img; cp sound.img sound-copy.img; a=$(loop xfs.img); b=$(loop xfs-copy.img); c=$(loop sound.img); d=$(loop sound-copy.img); mkfs.ext4 -q -F linux.img; g=$(loop linux.img); mount "$g" m; mkdir -p m/SteamLibrary/steamapps/common/Game; chown -R 1000 m/SteamLibrary; umount m
DISKS="$g=Games_Disk $a=Disk_A $b=Copy_of_A $c=Disk_B $d=Copy_of_B"; typed tgos-files; leave "$a" "$b" "$c" "$d" "$g"

say "disks into which it can't look: the first 80 MB gone; only the start of the file system gone; a volume group; still encrypted"
cp sound.img gone.img; dd if=/dev/zero of=gone.img bs=1M count=80 seek=1 conv=notrunc status=none; dd if=sound.img of=gone.img bs=4096 count=1 skip=16 seek=16 conv=notrunc status=none
cp sound.img start.img; dd if=/dev/zero of=start.img bs=4096 count=1 seek=16 conv=notrunc status=none
truncate -s 400M group.img locked.img; echo "not the passphrase that is typed" | cryptsetup luksFormat -q --pbkdf pbkdf2 --pbkdf-force-iterations 1000 locked.img -; a=$(loop gone.img); b=$(loop start.img); c=$(loop group.img); d=$(loop locked.img); pvcreate -q "$c" >/dev/null 2>&1
DISKS="$a=Lab_Disk_A $b=Lab_Disk_B $c=Lab_Disk_C $d=Lab_Disk_D"; echo '$ tgos-files      (and Enter three times)'; printf '\n\n\n' | script -qec "$program" /dev/null | tr -d '\r'; leave "$a" "$b" "$c" "$d"
