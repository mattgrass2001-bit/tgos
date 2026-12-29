#!/usr/bin/env bash
# Install TGOS into free space NEXT TO WINDOWS ON THE SAME DISK, sharing Windows' EFI partition (VIRTUAL lab). Our first
# installation on real hardware (2026-12-10) failed there: the EFI partition still held \EFI\fedora\grub.cfg of an older Linux, so ostree took
# GRUB for the active boot loader and ran grub2-mkconfig, which cannot work in the installer (DEVELOPMENT.md E-062).
#
#   lab/beside-windows-test.sh VM ESP.img stale|clean ISO [KICKSTART-FRAGMENT]
#
#   VM         is deleted and made again
#   ESP.img    raw 100 MB image of a Windows PC's EFI partition (never goes into the repository)
#   stale      the image as it is (with the older Linux's files); clean: without them, the fallback loader being Windows' own
#   ISO        a *-LAB-unattended.iso; the test makes a copy whose kickstart keeps all partitions and uses the free space
#   FRAGMENT   kickstart text to add (a fix to test that is not in the ISO yet)
# The disk: EFI (the image), MSR, NTFS "Windows", free space, recovery partition. Prints what happened; log of the installer: serial.log.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need sgdisk sfdisk losetup mkfs.ntfs qemu-img xorriso implantisomd5 python3
VM="${1:?VM}"; ESP="${2:?ESP image}"; KIND="${3:?stale or clean}"; ISO="${4:?LAB unattended ISO}"; FRAG="${5:-}"
[[ "$KIND" == stale || "$KIND" == clean ]] || die "stale or clean, not $KIND"
W="$LAB_ROOT/build/beside-windows/$VM"
[[ -n "${FIRST_START_ONLY:-}" ]] || rm -rf "$W"; mkdir -p "$W"     # FIRST_START_ONLY=1: the VM is installed already, go on from there
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
running() { pgrep -f "process=tgos-$VM" >/dev/null; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $VM: $*"; }
LOOPS=(); trap 'umount "$W/m" 2>/dev/null || true; for l in "${LOOPS[@]}"; do losetup -d "$l" 2>/dev/null || true; done' EXIT
part() {  # part N: a loop device over partition N of the raw disk, in $P (WSL makes no device files for partitions of a loop device)
  local a; read -r -a a < <(sfdisk -J "$W/disk.raw" | python3 -I -c 'import json, sys; x = json.load(sys.stdin)["partitiontable"]["partitions"][int(sys.argv[1]) - 1]; print(x["start"] * 512, x["size"] * 512)' "$1")
  P=$(losetup -f --show -o "${a[0]}" --sizelimit "${a[1]}" "$W/disk.raw"); LOOPS+=("$P")
}
esp_list() { ( cd "$1" && find . -type f -iname '*' | LC_ALL=C sort | while IFS= read -r f; do printf '%s %s\n' "$(sha256sum <"$f" | cut -c1-16)" "$f"; done ); }

if [[ -z "${FIRST_START_ONLY:-}" ]]; then
step "a disk like the PC's: EFI partition ($KIND), MSR, Windows, 100 GB free, recovery"
truncate -s 112G "$W/disk.raw"
sgdisk -o -n1:2048:+100M -t1:EF00 -n2:0:+16M -t2:0C01 -n3:0:+8G -t3:0700 -n4:-949M:0 -t4:2700 "$W/disk.raw" >/dev/null   # no -q: with it this sgdisk writes nothing and still exits 0
mkdir -p "$W/m"; part 1; ESPDEV=$P; part 3; WIN=$P; part 4; REC=$P
dd if="$ESP" of="$ESPDEV" bs=1M status=none
mkfs.ntfs -Q -q "$WIN"; mkfs.ntfs -Q -q "$REC"
head -c 64M /dev/urandom | dd of="$WIN" bs=1M seek=4096 conv=notrunc status=none     # something to recognize "Windows" by
mount "$ESPDEV" "$W/m"
if [[ "$KIND" == clean ]]; then
  cp "$W/m/EFI/Microsoft/Boot/bootmgfw.efi" "$W/m/EFI/Boot/BOOTX64.EFI"
  rm -rf "$W/m/EFI/fedora" "$W/m/mach_kernel" "$W/m/System" "$W"/m/EFI/Boot/{fbx64.efi,mmx64.efi,BOOTIA32.EFI,fbia32.efi}
fi
echo "EFI folders: $(ls "$W/m/EFI" | tr '\n' ' ')| grub.cfg of another Linux: $(find "$W/m/EFI" -name grub.cfg | wc -l) | $(df -m --output=avail "$W/m" | tail -1 | tr -d ' ') MB free"
esp_list "$W/m" | grep -i '/EFI/Microsoft/' | grep -vE 'BCD|BOOTSTAT' >"$W/windows-files.before"; umount "$W/m"
sync; for p in "$WIN" "$REC"; do sha256sum <"$p" | cut -c1-16; done >"$W/windows-partitions.before"
sgdisk -p "$W/disk.raw" | tail -4; for l in "${LOOPS[@]}"; do losetup -d "$l"; done; LOOPS=()

step "the installer: $(basename "$ISO"), changed to keep all partitions and use the free space${FRAG:+, plus $(basename "$FRAG")}"
xorriso -osirrox on -indev "$ISO" -extract /osbuild.ks "$W/osbuild.ks" 2>/dev/null; chmod u+w "$W/osbuild.ks"
sed -i -e '/^zerombr$/d' -e 's/^clearpart .*/clearpart --none/' "$W/osbuild.ks"
grep -q '^clearpart --none$' "$W/osbuild.ks" && ! grep -q '^zerombr' "$W/osbuild.ks" || die "unexpected kickstart in $ISO"
{ [[ -z "$FRAG" ]] || cat "$FRAG"
  cat <<'KS'
%pre
( tail -n +1 -F /tmp/program.log /tmp/anaconda.log /tmp/tgos-ks-pre-install.log >/dev/ttyS0 2>/dev/null & )
%end
%onerror
{ echo; echo "LAB-ONERROR"; lsblk -o NAME,SIZE,FSTYPE,PARTLABEL,MOUNTPOINTS; grep -iE 'error|grub2-mkconfig' /tmp/program.log /tmp/anaconda.log | tail -20; echo "LAB-ONERROR-END"; } >/dev/ttyS0 2>&1
sleep 2; poweroff -f
%end
KS
} >>"$W/osbuild.ks"
xorriso -indev "$ISO" -outdev "$W/test.iso" -boot_image any replay -map "$W/osbuild.ks" /osbuild.ks >"$W/xorriso.log" 2>&1 || { tail "$W/xorriso.log"; die "ISO"; }
implantisomd5 --force "$W/test.iso" >/dev/null
running && "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1; rm -rf "$(vm_dir "$VM")"
"$REPO/lab/vm-create.sh" "$VM" --size 1G --mem "${MEM_MB:-3072}" --cpus 4
qemu-img convert -f raw -O qcow2 "$W/disk.raw" "$(vm_dir "$VM")/disk.qcow2"; rm -f "$W/disk.raw"

step "installation"
t0=$SECONDS; S="$(vm_dir "$VM")/logs/serial.log"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --cdrom "$W/test.iso" --boot cdrom
while running && (( SECONDS - t0 < 2400 )); do sleep 5; done
running && { echo "still running after 40 minutes: stopped"; "$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1; }
echo "the installer ended after $((SECONDS - t0))s"
sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' "$S" | tr -d '\r' >"$W/serial.txt"
grep -aE 'reusing|skipping unneeded stage1|exited with the code|Bootloader write config|bootupctl|sysroot.bootloader|TGOS:|Deployment complete|TGOS is on the disk' "$W/serial.txt" | cut -c1-220 | awk '!s[$0]++' | tail -25 || true   # grep finds nothing: not an error
sed -n '/^LAB-ONERROR$/,/^LAB-ONERROR-END$/p' "$W/serial.txt" | cut -c1-200 | head -40
rm -f "$W/test.iso"
if grep -aq '^LAB-ONERROR$' "$W/serial.txt"; then echo "INSTALLATION: FAILED"; exit 1; fi
grep -aqE 'Install finished|Deployment complete|TGOS is on the disk' "$W/serial.txt" || { echo "INSTALLATION: no end seen in the log"; tail -15 "$W/serial.txt"; exit 1; }
echo "INSTALLATION: finished"

fi   # FIRST_START_ONLY

step "first start: the blue screen (key), then TGOS"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on
python3 "$REPO/lab/mokmanager-enroll.py" "$VM" --timeout 600 --transcript "$W/mokmanager.serial" | tail -1 || echo "MokManager step failed"
for _ in $(seq 120); do gssh true >/dev/null 2>&1 && break; sleep 5; done
o=$(gssh 'set +e; . /etc/os-release; echo "system: $PRETTY_NAME $IMAGE_VERSION"; mokutil --sb-state
  findmnt -no TARGET,SOURCE,FSTYPE /boot /boot/efi; findmnt -no TARGET,SOURCE,FSTYPE /sysroot | head -1; lsblk -o NAME,SIZE,FSTYPE /dev/vda
  echo "ostree boot loader setting: [$(sudo ostree config --repo=/sysroot/ostree/repo get sysroot.bootloader 2>&1)]"; sudo efibootmgr | grep -E "BootCurrent|BootOrder|^Boot0"
  sudo tgos status >/dev/null 2>&1; echo "tgos status exit: $? (3 = met on a virtual TPM)"; systemctl --failed --no-legend | head -5
  cd /tmp && sudo sh -c "cd /boot/efi && find . -type f | LC_ALL=C sort | while IFS= read -r f; do printf \"%s %s\\n\" \"\$(sha256sum <\"\$f\" | cut -c1-16)\" \"\$f\"; done" >/tmp/esp.after; echo "EFI folders now: $(sudo ls /boot/efi/EFI | tr "\n" " ")"; df -m --output=avail /boot/efi | tail -1
  for p in 3 4; do sudo sh -c "sha256sum </dev/vda$p" | cut -c1-16; done >/tmp/parts.after' 2>&1); echo "$o"
gssh cat /tmp/esp.after | grep -i '/EFI/Microsoft/' | grep -vE 'BCD|BOOTSTAT' >"$W/windows-files.after"; gssh cat /tmp/parts.after >"$W/windows-partitions.after"
cmp -s "$W/windows-files.before" "$W/windows-files.after" && echo "Windows' boot files: all $(wc -l <"$W/windows-files.before") unchanged" || echo "Windows' boot files: CHANGED"
cmp -s "$W/windows-partitions.before" "$W/windows-partitions.after" && echo "Windows and recovery partitions: unchanged" || echo "Windows or recovery partition: CHANGED"
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
grep -q 'tgos status exit: 3' <<<"$o" && cmp -s "$W/windows-files.before" "$W/windows-files.after" && cmp -s "$W/windows-partitions.before" "$W/windows-partitions.after" \
  && echo "RESULT: installed next to Windows, starts, Windows untouched" || { echo "RESULT: FAIL"; exit 1; }
