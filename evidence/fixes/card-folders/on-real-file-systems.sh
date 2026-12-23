#!/bin/bash
# Steam's folders on real file systems in image files (E-600). Needs root, the kernel's loop devices, and an account with the number 1000.
# usage: on-real-file-systems.sh REPOSITORY EMPTY_FOLDER
set -u; export LC_ALL=C
[[ ${3-} == inside ]] || exec unshare --mount --propagation private bash "$0" "$1" "$2" inside
program="$1/image/files/usr/libexec/tgos/tgos-card-folders"; work=$(realpath "$2"); cd "$work" || exit 1
home=$(getent passwd 1000 | cut -d: -f6); mkdir -p home card other; chown 1000:1000 home; mount --bind home "$home"
good=0; bad=0
check() { if eval "$2"; then good=$((good + 1)); echo "PASS $1"; else bad=$((bad + 1)); echo "FAIL $1"; fi; }
run() { said=$(python3 -I "$program" "$1" "$work/card" 2>&1); code=$?; echo "     $1: exit code $code ${said}"; }
folder() { [[ $(stat -c '%i %u:%g' "card/steamapps/$1") == "256 1000:1000" && $(lsattr -d "card/steamapps/$1") == *C*card* ]]; }

echo "== a new btrfs card"; truncate -s 300M btrfs.img; mkfs.btrfs -q -f btrfs.img; mount -o loop btrfs.img card
run make
check "both folders are subvolumes of the first account, without copy-on-write" 'folder downloading && folder temp && [[ $code == 0 ]]'
check "steamapps belongs to the first account" '[[ $(stat -c %u:%g card/steamapps) == 1000:1000 ]]'
echo game >card/steamapps/downloading/half; run make
check "the second time nothing changes, and what lies there stays" '[[ $code == 0 && $(cat card/steamapps/downloading/half) == game ]]'

echo "== a card from another PC: ordinary folders, of root"
btrfs subvolume delete card/steamapps/temp >/dev/null; mkdir -p card/steamapps/temp/deep; echo x >card/steamapps/temp/deep/file; chown 0:0 card/steamapps; run make
check "the ordinary folder has become a subvolume, and steamapps is the first account's" 'folder temp && [[ $(stat -c %u card/steamapps) == 1000 && ! -e card/steamapps/temp/deep ]]'

echo "== a card on which a run did not come to its end, and which compresses everything"
btrfs subvolume delete card/steamapps/temp card/steamapps/downloading >/dev/null; btrfs subvolume create card/steamapps/downloading >/dev/null; btrfs property set card/steamapps compression zstd; run make
check "the folder that was root's is the first account's, and the new one has no copy-on-write and no compression" '[[ $code == 0 && $(stat -c %u card/steamapps/downloading) == 1000 ]] && folder temp'
btrfs property set card/steamapps compression ""; btrfs subvolume delete card/steamapps/downloading >/dev/null; run make

echo "== a card on which the folder is a link"
echo untouched >other/file; before=$(stat -c '%u:%g %a %Y' other; ls -A other); mv card/steamapps card/real; ln -s "$work/other" card/steamapps
for what in make join part; do run $what; done
check "nothing changed at the other end of the link, and nothing is mounted there" '[[ $(stat -c "%u:%g %a %Y" other; ls -A other) == "$before" ]] && ! grep -q "$work/other" /proc/self/mountinfo'
rm card/steamapps; mv card/real card/steamapps
rm -rf card/steamapps/temp; ln -s "$work/other" card/steamapps/temp; run make
check "a link in the place of the inner folder goes, and what it led to stays" 'folder temp && [[ $(cat other/file) == untouched && $(stat -c "%u:%g %a %Y" other; ls -A other) == "$before" ]]'
mount --bind other card/steamapps; run make
check "another mount in the place of the folder is left alone" '[[ $code == 1 && $(ls -A other) == file ]]'; umount card/steamapps; umount card

echo "== a card with Proton's folder in the home (only when the PC's administrator has turned that on; the base does it for FAT, exFAT and NTFS, here the card is ext4)"
truncate -s 64M other.img; mkfs.ext4 -q -F other.img || exit 1; mount -o loop other.img card || exit 1; run part
check "without it there is nothing to end" '[[ $code == 0 ]]'
run join; echo prefix >"$home/.local/share/Steam/steamapps/compatdata/file"
check "the folder in the home belongs to the person, and shows up on the card" '[[ $code == 0 && $(cat card/steamapps/compatdata/file) == prefix && $(stat -c %u "$home/.local" "$home/.local/share/Steam/steamapps/compatdata" | sort -u) == 1000 ]]'
run join
check "the second time nothing is mounted over it" '[[ $code == 0 && $(grep -c compatdata /proc/self/mountinfo) == 1 ]]'
run part
check "before the card goes the mount is gone, and the folder in the home still has its file" '[[ $code == 0 && ! -e card/steamapps/compatdata/file && -e $home/.local/share/Steam/steamapps/compatdata/file ]] && umount card'
echo; echo "$good passed, $bad failed"; [[ $bad == 0 ]]
