#!/bin/bash
# tgos-files, the program of the TGOS stick, on real file systems in image files (KI-606, D-498, E-992). As root, in the repository: damaged-disk.sh FOLDER
# The machine was a cloud container. It has no udev, so lsblk has a stand-in that lists the loop devices, and names the last mount first as the real one does. Its kernel has no FAT, so exFAT comes from exfat-fuse, and no device-mapper, so an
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
    places = [x.split() for x in ask("findmnt", "-rno", "TARGET,FSROOT", "-S", name).splitlines()][::-1] or [[None, None]]
    return {"name": name, "kname": name, "type": "disk" if model else "part", "size": int(ask("blockdev", "--getsize64", name)), "fstype": tag("TYPE"), "uuid": tag("UUID"), "model": model and model.replace("_", " "),
            "hotplug": False, "subsystems": "block:scsi:usb:pci" if outside else "block:nvme:pci", "mountpoints": [x[0] for x in places], "fsroots": [x[1] for x in places], "children": parts}
print(json.dumps({"blockdevices": [device(*x.lstrip("+").split("="), x[0] == "+") for x in os.environ["DISKS"].split()]}))
END
chmod 755 tools/lsblk; [[ -e /usr/sbin/mount.exfat ]] || ln -s mount.exfat-fuse /usr/sbin/mount.exfat
export PATH="$PWD/tools:$PATH" DISKS
say() { printf '\n== %s ==\n' "$*"; }
typed() { printf '$ %s\n' "$*"; if [[ $1 == tgos-files ]]; then "$program" "${@:2}" 2>&1 | tr '\r' '\n' | grep -v '^  .* of .* [KMG]B  '; else "$@" 2>&1; fi; echo "exit ${PIPESTATUS[0]}"; }
loop() { losetup --show -f "$1"; }
unloop() { blockdev --setrw "$@"; losetup -d "$@"; }                    # a loop device that was set to read-only stays so for the next file
zero() { local at; for at in $(btrfs-map-logical -l "$1" "$2" | awk '{for (i = 1; i <= NF; i++) if ($i == "physical") print $(i+1)}'); do dd if=/dev/zero of="$2" bs="$3" count=1 seek="$at" oflag=seek_bytes conv=notrunc status=none; done; }
leave() { umount /run/tgos-files/* 2>/dev/null; unloop "$@"; }
trap 'umount /run/tgos-files/* m 2>/dev/null; for f in *.img; do losetup -j "$PWD/$f" | cut -d: -f1 | while read -r l; do unloop "$l"; done; done' EXIT

say "a disk like TGOS's: btrfs with the subvolumes root and home, files once, lists twice"
truncate -s 400M disk.img; mkfs.btrfs -q -m dup -d single -L fedora_lab disk.img; mount -o loop disk.img m; btrfs -q subvolume create m/root; btrfs -q subvolume create m/home
at=m/home/player; mkdir -p $at/Pictures $at/Saves $at/saves $at/.local/share/Steam/steamapps/{common/Game,compatdata/1}; ln -s Pictures $at/photos
head -c 3000000 /dev/urandom >$at/Pictures/holiday.jpg; head -c 3000000 /dev/urandom >$at/Pictures/broken.jpg; echo "dear diary" >$at/diary.txt; echo 1 >$at/Saves/one; echo 2 >$at/saves/two; echo "exercise" >"$at/Übung: 1.txt"
head -c 50000000 /dev/urandom >$at/.local/share/Steam/steamapps/common/Game/data; echo "level 7" >$at/.local/share/Steam/steamapps/compatdata/1/save; chmod 700 $at; chown -R 1000:1000 $at; touch -d "2019-07-01 12:00" $at/diary.txt $at/Pictures
(cd $at && sha256sum Pictures/* diary.txt) >as-saved; cp $at/Pictures/broken.jpg was.jpg; umount m; cp disk.img sound.img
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
echo "--- as they were saved:"; cat as-saved; echo "--- in the copy:"; (cd m/tgos-files-2/player && sha256sum Pictures/* diary.txt)
python3 - was.jpg m/tgos-files-2/player/Pictures/broken.jpg <<'END'
import sys
was, now = (open(x, "rb").read() for x in sys.argv[1:])
print(f"broken.jpg: {len(was)} bytes, its copy {len(now)}. Other pieces of 4096 bytes, by number:", [n for n in range(len(was) // 4096 + 1) if was[n * 4096:][:4096] != now[n * 4096:][:4096]])
END
umount m
say "what is refused, before anything is written"
sha256sum stick.img >stick-before
truncate -s 300M whole.img; printf 'label: gpt\n,,\n' | sfdisk -q whole.img; whole=$(loop whole.img); partx -a "$whole"; truncate -s 300M raw.img; raw=$(loop raw.img)
truncate -s 5M small.img; mkfs.ext4 -q small.img 2>/dev/null; small=$(loop small.img); DISKS+=" +$whole=Lab_USB_Disk +$raw=New_Disk +$small=Small_Stick"
for x in "$pc" sdx "$whole" "$raw" "$small" "$usb 3" "$usb 1/Musik"; do typed tgos-files $x; done
echo "--- nothing lies in the installer's memory:"; du -s /run/tgos-files/copy; sha256sum -c stick-before; partx -d "$whole"; unloop "$whole" "$raw" "$small"
say "a stick that somebody has opened by hand"
mkdir -p /run/by-hand; mount.exfat "$usb" /run/by-hand; typed tgos-files "$usb"; umount /run/by-hand
say "a drive with a Linux file system keeps the owner, the links and all names"
truncate -s 300M linux.img; mkfs.ext4 -q linux.img; linux=$(loop linux.img); DISKS="$pc=Lab_Disk +$linux=Linux_Disk"; typed tgos-files; typed tgos-files "$linux" all; mount "$linux" m; ls -ln m m/tgos-files-1/player; umount m; unloop "$linux"
leave "$pc" "$usb"
say "not one byte of the PC's disk has changed"
sha256sum -c before

say "the installer has opened only the system's part of a sound disk, for writing, because /boot failed (choice 1)"
pc=$(loop sound.img); DISKS="$pc=Lab_Disk"; mkdir -p /run/sysimage; mount -o subvol=root "$pc" /run/sysimage; typed tgos-files; umount /run/sysimage; leave "$pc"

say "the list of the checksums is damaged too, so nothing tells a damaged file from a good one"
cp sound.img worse.img; sums=$(btrfs inspect-internal dump-tree -r worse.img 2>/dev/null | grep "checksum tree" | grep -oE "[0-9]+ level" | cut -d" " -f1); zero "$sums" worse.img 16384
pc=$(loop worse.img); truncate -s 300M stick2.img; mkfs.exfat -q stick2.img >/dev/null; usb=$(loop stick2.img); DISKS="$pc=Lab_Disk +$usb=Lab_Stick"; typed tgos-files; typed tgos-files "$usb"
say "stopped with Ctrl+C in the middle"
printf '$ tgos-files %s all\n' "$usb"; (for ((i = 0; i < 1000; i++)); do [[ -e /run/tgos-files/copy/tgos-files-2-not-complete/player ]] && break; sleep 0.01; done; printf '\003'; sleep 3) | script -qec "$program $usb all; echo exit \$?" /dev/null | tr -d '\r'; grep "$usb" /proc/mounts; leave "$pc" "$usb"

say "one disk of two is gone (btrfs, files once, lists on both)"
truncate -s 300M one.img two.img; a=$(loop one.img); b=$(loop two.img); mkfs.btrfs -q -d single -m raid1 "$a" "$b"; mount "$a" m; mkdir -p m/home/player; for i in 1 2 3 4 5 6; do head -c 30000000 /dev/urandom >m/home/player/$i; done; umount m; sha256sum one.img two.img >before
DISKS="$a=First_Disk $b=Second_Disk"; echo "--- both are there, looked at twice:"; typed tgos-files; "$program" >again; "$program" | cmp - again && echo "the same again"; umount /run/tgos-files/*; unloop "$b"; btrfs device scan --forget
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
umount /run/tgos-files/* 2>/dev/null; blockdev --setrw "$pc"; echo "--- the stick starts again, choice 1:"; mount "$pc" /run/sysimage; typed tgos-files; grep "$pc" /proc/mounts; ls /run/tgos-files/*/home/kid; umount /run/sysimage; leave "$pc"

say "ext4 beside its own journal: twelve programs were replaced while they ran, and the PC went off some time after that"
truncate -s 20G live.img; mkfs.ext4 -q live.img; mount -o loop live.img m; mkdir -p m/home/kid m/usr/lib; echo "a thesis" >m/home/kid/thesis.txt; for i in {1..12}; do head -c 3000000 /dev/urandom >m/usr/lib/$i.so; done; umount m; mount -o loop live.img m
python3 - <<'END'
import os, subprocess, time
running = [os.open(f"m/usr/lib/{i}.so", os.O_RDONLY) for i in range(1, 13)]
for i in range(1, 13): os.unlink(f"m/usr/lib/{i}.so")
def save(name): f = os.open(f"m/home/kid/{name}", os.O_CREAT | os.O_WRONLY); os.write(f, os.urandom(200_000)); os.fsync(f)
for i in range(5): save(f"new{i}")
os.sync(); time.sleep(36); save("last")
subprocess.run(["cp", "--sparse=always", "live.img", "went-off.img"])
END
umount m; rm live.img; cp --sparse=always went-off.img opened.img; sha256sum went-off.img >before; pc=$(loop went-off.img); DISKS="$pc=Lab_Disk"; dmesg -C; typed tgos-files; echo "--- what the kernel says:"; dmesg | grep EXT4-fs | sed 's/^[^]]*] //; s/[0-9a-f-]\{36\}/(id)/'; leave "$pc"; sha256sum -c before
next_start() { typed e2fsck -p "$1"; typed mount -o loop,errors=remount-ro "$1" m; umount m 2>/dev/null; }
echo "--- the next start of the PC:"; cp --sparse=always went-off.img again.img; next_start again.img; rm again.img
echo "--- for comparison, the same disk opened with ro,noload alone, as the program did it before:"; pc=$(loop opened.img); dmesg -C; mount -t ext4 -o ro,noload "$pc" m; umount m; unloop "$pc"; dmesg | grep EXT4-fs | grep -i orphan | sed 's/^[^]]*] //'; cmp -s opened.img went-off.img || echo "its bytes have changed"; cp --sparse=always opened.img again.img
typed mount -o loop,errors=remount-ro again.img m; umount m 2>/dev/null; next_start opened.img; rm again.img opened.img went-off.img

say "ext2, and an ext4 disk of which the installer (choice 1) shows the system's version in a second place, which lsblk names first"
truncate -s 400M ext2.img; mkfs.ext2 -q ext2.img; mount -o loop ext2.img m; mkdir -p m/home/kid; echo "a thesis" >m/home/kid/thesis.txt; umount m; sha256sum ext2.img >before; pc=$(loop ext2.img); DISKS="$pc=Lab_Disk"; typed tgos-files; ls /run/tgos-files/*/home/kid; leave "$pc"; sha256sum -c before
mkfs.ext4 -q -F ext4.img; pc=$(loop ext4.img); mkdir -p /run/sysroot; mount "$pc" /run/sysimage; mkdir -p /run/sysimage/ostree/deploy/default/{var/home/kid,deploy/abc.0/var/home}; mount --bind /run/sysimage/ostree/deploy/default/deploy/abc.0 /run/sysroot; DISKS="$pc=Lab_Disk"; typed tgos-files; umount /run/tgos-files/* 2>/dev/null
umount /run/sysimage; echo "--- and when only that second place is open:"; typed tgos-files; umount /run/sysroot; leave "$pc"

say "one of the blocks with the names of 4000 photos is gone (btrfs, both copies)"
truncate -s 500M list.img; mkfs.btrfs -q -m dup -d single list.img; mount -o loop list.img m; mkdir -p m/home/kid/{Pictures,Texts}; for i in {1..4000}; do echo $i >m/home/kid/Pictures/holiday-in-the-mountains-$i.jpg; done; echo "a thesis" >m/home/kid/Texts/thesis.txt; umount m
leaves=($(btrfs inspect-internal dump-tree list.img 2>/dev/null | awk '/^leaf /{leaf=$2} /item .* key /{if ($5 == "DIR_INDEX") names[leaf]++; else other[leaf]=1} END {for (x in names) if (!other[x]) print x}' | sort -n)); echo "${#leaves[@]} blocks hold nothing but the names"; zero "${leaves[${#leaves[@]} / 2]}" list.img 16384
sha256sum list.img >before; pc=$(loop list.img); mkfs.ext4 -q -F linux.img; usb=$(loop linux.img); DISKS="$pc=Lab_Disk +$usb=Linux_Disk"; typed tgos-files; typed tgos-files "$usb"; mount "$usb" m; echo "photos in the copy: $(ls m/tgos-files-1/kid/Pictures | wc -l), and with cp -a: $(mkdir m/cp; cp -a /run/tgos-files/*/home/kid/Pictures m/cp 2>/dev/null; ls m/cp/Pictures | wc -l)"; umount m
leave "$pc" "$usb"; sha256sum -c before

say "the same with xfs, and with ext4, whose names have no order that goes on behind a damaged block"
for fs in xfs ext4; do
  rm -f list.img; truncate -s 500M list.img; "mkfs.$fs" -q list.img; mount -o loop list.img m; mkdir -p m/home/kid/Pictures; for i in {1..4000}; do echo $i >m/home/kid/Pictures/holiday-in-the-mountains-$i.jpg; done; sync
  read -r first many < <(filefrag -b4096 -v m/home/kid/Pictures 2>/dev/null | awk '$1 ~ /^[0-9]+:$/ && $6 + 0 >= n + 0 {n = $6 + 0; at = $4 + 0} END {print at, n}'); [[ ${first:-0} != 0 ]] || read -r first many < <(xfs_bmap -v m/home/kid/Pictures | awk '$6 + 0 >= n + 0 {split($3, x, "[.]"); n = $6 + 0; at = x[1] / 8} END {print at, n / 8}')
  umount m; dd if=/dev/zero of=list.img bs=4096 count=1 seek=$((first + many / 2)) conv=notrunc status=none
  pc=$(loop list.img); mkfs.ext4 -q -F linux.img; usb=$(loop linux.img); DISKS="$pc=Lab_Disk +$usb=Linux_Disk"; typed tgos-files >/dev/null; typed tgos-files "$usb" | tail -8; mount "$usb" m; echo "$fs: photos in the copy: $(ls m/tgos-files-1/kid/Pictures | wc -l)"; umount m; leave "$pc" "$usb"
done

say "the first copy of a disk's partition table is gone, and beside the system lies an ISO, which once stood for the stick"
truncate -s 600M table.img; printf 'label: gpt\n,100M\n,\n' | sfdisk -q table.img; pc=$(loop table.img); partx -a "$pc"; mkdir -p iso; echo x >iso/x; xorriso -as mkisofs -quiet -o small.iso iso 2>/dev/null; dd if=small.iso of="${pc}p1" status=none; mkfs.btrfs -q "${pc}p2"; mount "${pc}p2" m
mkdir -p m/home/kid m/root/ostree/deploy/default/var/{lib/libvirt/images,data}; echo "a thesis" >m/home/kid/thesis.txt; echo windows >m/root/ostree/deploy/default/var/lib/libvirt/images/windows11.qcow2; echo photo >m/root/ostree/deploy/default/var/data/photo.jpg; chown 1000 m/root/ostree/deploy/default/var/data; umount m
partx -d "$pc"; unloop "$pc"; dd if=/dev/zero of=table.img bs=512 count=1 seek=1 conv=notrunc status=none; sha256sum table.img >before; pc=$(loop table.img); mkfs.ext4 -q -F linux.img; usb=$(loop linux.img); mount "$usb" m; mkdir m/kid; echo old >m/kid/.bashrc; umount m
DISKS="$pc=Lab_Disk +$usb=My_Backup_Disk"; ls /sys/class/block | grep "${pc##*/}"; typed tgos-files; typed tgos-files "$usb"; typed tgos-files "$usb" all; mount "$usb" m; (cd m && find . -type f | sort); umount m; umount /run/tgos-files/* 2>/dev/null; partx -d "$pc"; leave "$pc" "$usb"; sha256sum -c before

say "a copy that was stopped takes the room that the next one needs"
truncate -s 400M twice.img; mkfs.btrfs -q twice.img; mount -o loop twice.img m; mkdir -p m/home/kid; for i in {1..6}; do head -c 30000000 /dev/urandom >m/home/kid/$i.mkv; done; umount m; pc=$(loop twice.img); truncate -s 260M small-drive.img; mkfs.ext4 -q -F small-drive.img; usb=$(loop small-drive.img)
DISKS="$pc=Lab_Disk +$usb=Stick"; typed tgos-files >/dev/null; printf '$ tgos-files %s\n' "$usb"; (for ((i = 0; i < 2000; i++)); do [[ $(ls /run/tgos-files/copy/tgos-files-1-not-complete/kid 2>/dev/null | wc -l) -gt 3 ]] && break; sleep 0.005; done; printf '\003'; sleep 3) | script -qec "$program $usb; echo exit \$?" /dev/null | tr -d '\r' | tail -4
mount "$usb" m; (cd m && find . -type f -printf '%8s  %P\n' | sort -k2); umount m; typed tgos-files "$usb" | tee answer; line=$(grep '^  tgos-files' answer | tail -1); echo "--- typed:$line"; eval "typed $line"; mount "$usb" m; ls m m/tgos-files-*; umount m; leave "$pc" "$usb"

say "a home folder that is larger than the drive; the last line that is shown is typed word for word"
truncate -s 1200M large.img; mkfs.btrfs -q large.img; mount -o loop large.img m; at=m/home/kid; mkdir -p $at/{Pictures,Documents,"My Music",Vidéos,.cache,Games/Heroic}; ln -s /var/mnt/data/Films $at/Films
head -c 20000000 /dev/urandom >$at/Pictures/1.jpg; echo "a thesis" >$at/Documents/thesis.txt; head -c 5000000 /dev/urandom >"$at/My Music/song.ogg"; head -c 90000000 /dev/urandom >$at/Vidéos/film.mkv; head -c 600000000 /dev/urandom >$at/Games/Heroic/data; head -c 70000000 /dev/urandom >$at/.cache/web; umount m
pc=$(loop large.img); mkfs.ext4 -q -F linux.img; usb=$(loop linux.img); DISKS="$pc=Lab_Disk +$usb=Small_Stick"; typed tgos-files; typed tgos-files "$usb" | tee answer; line=$(grep '^  tgos-files' answer | tail -1); echo "--- typed:$line"; eval "typed $line"; typed tgos-files "$usb" 1/Documents/thesis.txt; mount "$usb" m; (cd m && find tgos-files-* ! -type d); umount m; leave "$pc" "$usb"

say "a disk with films and no home folder, one with an encrypted home folder as Mint makes it, a stick with a folder of its own, and a disk inside the PC that could take the copy"
truncate -s 400M films.img mint.img; mkfs.ext4 -q films.img; mount -o loop films.img m; mkdir m/Photos; echo film >m/wedding.mkv; echo photo >m/Photos/1.jpg; umount m
mkfs.ext4 -q mint.img; mount -o loop mint.img m; mkdir -p m/home/.ecryptfs/kid/.Private m/home/kid m/home/mum; echo secret >m/home/.ecryptfs/kid/.Private/ECRYPTFS_FNEK_ENCRYPTED.FW; ln -s /home/.ecryptfs/kid/.Private m/home/kid/.Private; echo "a thesis" >m/home/mum/thesis.txt
mkdir m/home/dad; echo "a letter" >m/home/dad/letter.txt; ln -s /home/.ecryptfs/dad/.Private m/home/dad/.Private; ln -s /home/.ecryptfs/dad/.ecryptfs m/home/dad/.ecryptfs; umount m      # copied back from such a folder while it was open
mkfs.ext4 -q -F linux.img; mount -o loop linux.img m; mkdir m/Backup; chown 1000 m/Backup; umount m; truncate -s 300M inside.img; mkfs.xfs -q -f inside.img; sha256sum films.img mint.img >before
a=$(loop films.img); b=$(loop mint.img); usb=$(loop linux.img); c=$(loop inside.img); DISKS="$a=Films_Disk $b=Mint_Disk $c=Empty_Disk +$usb=Stick"; typed tgos-files; typed tgos-files "$usb" all; typed tgos-files "$c"; typed tgos-files "$c" --inside; mount "$usb" m; (cd m && find tgos-files-1 -type f | sort); umount m; leave "$a" "$b" "$c" "$usb"; sha256sum -c before

say "two disks of which one is a copy of the other, with btrfs and with xfs, and a disk with games"
cp xfs.img xfs-copy.img; cp sound.img sound-copy.img; a=$(loop xfs.img); b=$(loop xfs-copy.img); c=$(loop sound.img); d=$(loop sound-copy.img); mkfs.ext4 -q -F linux.img; g=$(loop linux.img); mount "$g" m; mkdir -p m/SteamLibrary/steamapps/common/Game; chown -R 1000 m/SteamLibrary; umount m
DISKS="$g=Games_Disk $a=Disk_A $b=Copy_of_A $c=Disk_B $d=Copy_of_B"; typed tgos-files; leave "$a" "$b" "$c" "$d" "$g"

say "disks into which it can't look: the first 80 MB gone; only the start of the file system gone; a volume group; still encrypted"
cp sound.img gone.img; dd if=/dev/zero of=gone.img bs=1M count=80 seek=1 conv=notrunc status=none; dd if=sound.img of=gone.img bs=4096 count=1 skip=16 seek=16 conv=notrunc status=none
cp sound.img start.img; dd if=/dev/zero of=start.img bs=4096 count=1 seek=16 conv=notrunc status=none
truncate -s 400M group.img locked.img; echo "not the passphrase that is typed" | cryptsetup luksFormat -q --pbkdf pbkdf2 --pbkdf-force-iterations 1000 locked.img -; a=$(loop gone.img); b=$(loop start.img); c=$(loop group.img); d=$(loop locked.img); pvcreate -q "$c" >/dev/null 2>&1
DISKS="$a=Lab_Disk_A $b=Lab_Disk_B $c=Lab_Disk_C $d=Lab_Disk_D"; echo '$ tgos-files      (and Enter three times)'; printf '\n\n\n' | script -qec "$program" /dev/null | tr -d '\r'; leave "$a" "$b" "$c" "$d"
