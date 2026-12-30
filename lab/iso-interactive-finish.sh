#!/usr/bin/env bash
# Turn bootc-image-builder's installer ISO into a really interactive one (called by lab/image-iso.sh for the deliverable).
#
#   lab/iso-interactive-finish.sh IN.iso OUT.iso
#
# bootc-image-builder starts Anaconda with a kickstart file (inst.ks=). Anaconda takes that for an automatic installation, even if the file answers no question, and
#   * PRESELECTS EVERY DISK of the PC (pyanaconda/modules/storage/disk_selection/selection.py: select_default_disks()). A person with a Windows disk and a spare disk gets both
#     selected, and "Delete all" in the next window then means both. Without a kickstart file Anaconda selects a disk only if there is just one;
#   * leaves the hardware clock on local time, also without Windows on the PC, and wants every page opened although its value is right.
# So the same text goes to the place for an installer's defaults, /usr/share/anaconda/interactive-defaults.ks, and inst.ks= is removed from the boot menu. The file gets there through
# images/product.img, which Anaconda's start program unpacks into the running installer. The files in image/installer/product go the same way, each to the place that it has there:
#   * etc/anaconda/conf.d/90-tgos.conf: a user needs a password; usr/share/anaconda/addons/org_tgos_user_password: the same in text mode;
#   * usr/share/anaconda/addons/org_tgos_kernel_key: says before the restart what the blue screen will ask, and the password for it.
#   * usr/share/anaconda/tgos-needs-uefi.txt: what the PC says when it started the medium the old BIOS way, in place of the BIOS boot menu and of the installer.
# Nothing else on the medium changes: the kernel, shim, GRUB, the installer system (install.img) and the container are the ones that bootc-image-builder wrote. OUT.iso appears only when
# every check at the end has passed.
set -euo pipefail
umask 022
IN="${1:?IN.iso}"; FINAL="${2:?OUT.iso}"; OUT="$FINAL.part"
[[ -f "$IN" && ! -e "$FINAL" ]] || { echo "usage: iso-interactive-finish.sh IN.iso OUT.iso (OUT must not exist)" >&2; exit 2; }
for t in xorriso cpio implantisomd5 checkisomd5 mcopy sfdisk sha256sum python3; do command -v "$t" >/dev/null || { echo "missing program: $t (packages xorriso, cpio, isomd5sum, mtools, util-linux)" >&2; exit 2; }; done
W=$(mktemp -d "${TMPDIR:-/var/tmp}/tgos-iso.XXXXXX")
trap 'rm -rf "$W" "$OUT"' EXIT
rm -f "$OUT"
die() { echo "$*" >&2; exit 1; }
iso() { xorriso -osirrox on -indev "$1" "${@:2}" 2>"$W/iso.log" || { tail -5 "$W/iso.log" >&2; return 1; }; }

checkisomd5 "$IN" >/dev/null 2>&1 || die "the input medium is damaged: its own checksum is missing or wrong"
iso "$IN" -extract /osbuild.ks "$W/osbuild.ks" -extract /osbuild-base.ks "$W/osbuild-base.ks"
grep -q '^ostreecontainer ' "$W/osbuild-base.ks" || die "unexpected osbuild-base.ks: no ostreecontainer command"
grep -q '^%include /run/install/repo/osbuild-base.ks$' "$W/osbuild.ks" || die "unexpected osbuild.ks: it does not include osbuild-base.ks"
if grep -qE '^ *(clearpart|autopart|ignoredisk|zerombr|reqpart|part|reboot|poweroff|text|cmdline|user|rootpw) ?' "$W/osbuild.ks" "$W/osbuild-base.ks"; then
  die "the kickstart answers a question that the person has to answer"
fi
PRODUCT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/image/installer/product"
D="$W/product/usr/share/anaconda"; mkdir -p "$D" "$W/add/images"
cp -r "$PRODUCT/." "$W/product/"
find "$W/product" -name __pycache__ -prune -exec rm -rf {} +                                    # left there by whoever ran the add-on's tests
[[ -z "$(find "$W/product" ! -type d ! -type f)" ]] || die "$PRODUCT has something else than files and folders"
find "$W/product" -type d -exec chmod 0755 {} + ; find "$W/product" -type f -exec chmod 0644 {} +   # unpacking gives the installer's own folders these rights
{ cat <<'HEAD'
# TGOS: defaults of the interactive installer (lab/iso-interactive-finish.sh). Below the first section it is the same text as /osbuild.ks of this medium, which is not used.
# Text mode marks "Use Free Space" at first. Without this line it marks "Use All Space", and whoever only presses Continue plans to erase Windows. The graphical installer sets the same value itself.
clearpart --none
# The menu's "Rescue a TGOS system" loads this file too. It would run the scripts below on the system that it has mounted, and stop with an error. This section runs before the file is read.
# Started the old BIOS way (a stick for several ISOs can have a menu of its own and skip the one below), the installer says what to do and goes no further: it has not even looked for disks yet.
# An Enter from before the words (one too many in the firmware's menu, or out of impatience) counts for nothing: keys are thrown away until none has come for two seconds.
%pre
if grep -qw inst.rescue /proc/cmdline; then : >/usr/share/anaconda/interactive-defaults.ks; exit 0; fi
while read -r name; do mkdir -p "/$name"; done </usr/share/anaconda/tgos-taken-names.txt
[ ! -d /sys/firmware/efi ] || exit 0
exec </dev/tty >/dev/tty 2>&1
printf '\033[H\033[2J'; cat /usr/share/anaconda/tgos-needs-uefi.txt
while read -r -t 2 key; do :; done; read -r key
systemctl reboot; sleep infinity
%end
HEAD
  sed -e '/^%include \/run\/install\/repo\/osbuild-base.ks$/{r '"$W/osbuild-base.ks" -e 'd}' "$W/osbuild.ks"
cat <<'TAIL'
# TGOS: an installation that nobody could log in to ends with these words instead of "complete". Anaconda goes on when the account could not be made, for example because
# a group of the system was typed into the field for groups. The page for the account asks for a password, so an account without one counts as none.
%post --erroronfail
grep -qE '^[^:]+:[$]' /etc/shadow && exit 0
echo "TGOS was installed, but your account could not be created, so nobody could log in."
echo "Start the installer again and install TGOS once more. On the page for the account, choose"
echo "another user name and leave the field for groups as it is."
echo "If Windows is on the same disk, TGOS's two new partitions (2 GB and the rest) hold its"
echo "free space now. Delete only those two first, and never choose \"Use All Space\" or"
echo "\"Delete all\": they erase Windows. The installation guide says how, in section 2:"
echo "\"Installing TGOS again next to Windows\"."
exit 1
%end
TAIL
} >"$D/interactive-defaults.ks"
find "$W/product" -exec touch -d @0 {} +               # the same input gives the same file
( cd "$W/product" && find . -print0 | LC_ALL=C sort -z | cpio --null --quiet --reproducible -H newc -R 0:0 -o | gzip -n9 >"$W/add/images/product.img" )

# The boot menu exists three times: two files, and the FAT image that the firmware starts from (partition 2 of a USB stick, also kept as a file). In the two for UEFI only the text ' inst.ks=...' goes.
iso "$IN" -extract /EFI/BOOT/grub.cfg "$W/efi.cfg" -extract /boot/grub2/grub.cfg "$W/bios.cfg" -extract /images/efiboot.img "$W/efiboot.img"
chmod u+w "$W"/*.cfg "$W/efiboot.img"
mcopy -n -i "$W/efiboot.img" ::/EFI/BOOT/grub.cfg "$W/fat.cfg"
for g in efi bios fat; do
  n=$(grep -c ' inst\.ks=' "$W/$g.cfg") || true; sed -i -E 's/ inst\.ks=[^ ]+//' "$W/$g.cfg"
  (( n >= 4 )) && ! grep -q 'inst\.ks' "$W/$g.cfg" && [[ $(grep -c 'inst.stage2=hd:LABEL=' "$W/$g.cfg") == "$n" ]] || die "unexpected boot menu ($g)"
done
mcopy -o -n -i "$W/efiboot.img" "$W/fat.cfg" ::/EFI/BOOT/grub.cfg
# The menu for a start the old BIOS way installs nothing: a TGOS that starts that way has no Secure Boot and never meets the requirements. It shows the words of the installer's own stop (above).
# GRUB's "sleep --interruptible" throws away the keys that were pressed before the words, as the installer does.
{ echo '# TGOS: a start the old BIOS way (lab/iso-interactive-finish.sh)'; echo clear; sed 's/.*/echo "&"/' "$W/product/usr/share/anaconda/tgos-needs-uefi.txt"; echo 'sleep --interruptible 2'; echo 'read key'; echo reboot; } >"$W/bios.cfg"
CHANGED=(/EFI/BOOT/grub.cfg /boot/grub2/grub.cfg /images/efiboot.img /images/product.img)
xorriso -indev "$IN" -outdev "$OUT" -joliet on -boot_image any replay -append_partition 2 C12A7328-F81F-11D2-BA4B-00A0C93EC93B "$W/efiboot.img" \
  -map "$W/efi.cfg" /EFI/BOOT/grub.cfg -map "$W/bios.cfg" /boot/grub2/grub.cfg -map "$W/efiboot.img" /images/efiboot.img -map "$W/add/images/product.img" /images/product.img \
  -chown_r 0 "${CHANGED[@]}" -- -chgrp_r 0 "${CHANGED[@]}" -- -chmod 0444 "${CHANGED[@]}" -- >"$W/xorriso.log" 2>&1 || { tail -20 "$W/xorriso.log" >&2; exit 1; }
implantisomd5 --force "$OUT" >/dev/null

# --- check the result, not the intention: one command per line, because "a && b" does not stop a script when a fails -------------------------------------------------------
esp() {  # esp ISO FILE: the EFI partition as the firmware sees it
  local where
  where=$(sfdisk -J "$1" 2>/dev/null | python3 -I -c 'import json,sys; p=[x for x in json.load(sys.stdin)["partitiontable"]["partitions"] if x["type"].upper()=="C12A7328-F81F-11D2-BA4B-00A0C93EC93B"]; len(p)==1 or sys.exit(1); print(p[0]["start"], p[0]["size"])') \
    || die "there is not exactly one EFI partition on $(basename "$1")"
  dd if="$1" of="$2" bs=512 skip="${where% *}" count="${where#* }" status=none
}
esp "$OUT" "$W/new-esp.img"
cmp "$W/new-esp.img" "$W/efiboot.img" || die "the EFI partition is not the image that was written"
iso "$OUT" -extract /EFI/BOOT/grub.cfg "$W/o1" -extract /boot/grub2/grub.cfg "$W/o2" -extract /images/product.img "$W/o3" -extract /images/efiboot.img "$W/o4"
cmp "$W/o1" "$W/efi.cfg" || die "the UEFI boot menu on the medium is not the new one"
cmp "$W/o2" "$W/bios.cfg" || die "the BIOS boot menu on the medium is not the new one"
cmp "$W/o3" "$W/add/images/product.img" || die "product.img on the medium is not the new one"
cmp "$W/o4" "$W/efiboot.img" || die "efiboot.img on the medium is not the new one"
esp "$IN" "$W/old-esp.img"
for f in BOOTX64.EFI grubx64.efi mmx64.efi; do
  rm -f "$W/a" "$W/b"; mcopy -n -i "$W/old-esp.img" "::/EFI/BOOT/$f" "$W/a"; mcopy -n -i "$W/new-esp.img" "::/EFI/BOOT/$f" "$W/b"
  cmp "$W/a" "$W/b" || die "$f in the EFI partition changed"
done
# Label, MBR, GPT and the start records for BIOS and UEFI, without the positions on the medium:
boot() { iso "$1" -report_el_torito as_mkisofs >"$2.raw"; sed -E "s/[0-9]+d-[0-9]+d//; s/start_[0-9]+s//; s/:'[^']*'\$//" "$2.raw" >"$2"; }
boot "$IN" "$W/boot.in"; boot "$OUT" "$W/boot.out"
[[ $(grep -c . "$W/boot.out") -gt 10 ]] || die "the medium has lost its start records"
diff "$W/boot.in" "$W/boot.out" >&2 || die "the start records or the label of the medium changed"
list() { iso "$1" -find / -type f -exec lsdl >"$2.raw"; awk '{print $5, $NF}' "$2.raw" | grep -vE "grub\.cfg|efiboot\.img|product\.img|eltorito\.img|boot\.cat" | LC_ALL=C sort >"$2"; }
list "$IN" "$W/files.in"; list "$OUT" "$W/files.out"
[[ $(grep -c . "$W/files.out") -gt 5 ]] || die "the medium has lost its files"
diff "$W/files.in" "$W/files.out" >&2 || die "other files changed"
for f in /images/install.img /images/pxeboot/vmlinuz /images/pxeboot/initrd.img; do
  rm -f "$W/a" "$W/b"; iso "$IN" -extract "$f" "$W/a"; iso "$OUT" -extract "$f" "$W/b"
  cmp "$W/a" "$W/b" || die "$f changed"
  rm -f "$W/a" "$W/b"
done
iso "$OUT" -extract /container "$W/container"           # what gets installed: the name of each part is its SHA-256
( cd "$W/container/blobs/sha256" && { for f in *; do echo "$f  $f"; done; } >"$W/blobs.sha256" && sha256sum -c --quiet "$W/blobs.sha256" ) >&2 || die "a part of the container is damaged"
checkisomd5 "$OUT" >/dev/null 2>&1 || die "the medium's own checksum is wrong"
[[ ! -e "$FINAL" ]] || die "$FINAL appeared while this script was running"
mv "$OUT" "$FINAL"
echo "interactive ISO: defaults and $(( $(find "$W/product" -type f | grep -c .) - 1 )) more files in images/product.img ($(stat -c %s "$W/add/images/product.img") bytes)," \
  "no kickstart file in the boot menu; start records, EFI programs, installer system and $(grep -c . "$W/blobs.sha256") container parts unchanged"
