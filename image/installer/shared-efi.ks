# TGOS installer fragment (both ISO variants): another system's GRUB file on a shared EFI partition must not stop the installation.
#
# Installed into free space, TGOS shares the EFI partition of that disk. As soon as any folder in EFI (except BOOT) holds a grub.cfg, ostree takes
# GRUB for the active boot loader and runs grub2-mkconfig, which cannot work in the installer: "Bootloader write config: grub2-mkconfig: Child process
# exited with code 1", after everything has been copied. It stopped the first installation on a real PC (2026-12-10, DEVELOPMENT.md E-062): the folder
# EFI/fedora of a Linux that was long gone. TGOS's boot loader configuration is written by bootupd, not by ostree, so ostree gets the setting that
# `bootc install` uses too: sysroot.bootloader=none. Anaconda runs this section when the partitions are mounted and before it installs the image; its own
# "init-fs" (the same command) and "config set" afterwards keep the setting.
#
# The installation replaces the folder EFI/fedora. If a Linux that is still on this PC starts from it, stop here, before anything of it is touched.
#
# TGOS's boot files take 14 MB on that partition, and an update of them needs as much again while it writes: bootupd puts the new ones beside the old
# ones and exchanges them. It does not look whether they fit. So look here, before anything on the partition is touched (KI-230, D-179). 2 MB more, because
# tgos-boot-loader-room leaves 1 MB free too; lab/image-iso.sh checks that the boot files still fit into NEEDS_MB by that sum. Files of an old EFI/fedora
# with the names of TGOS's own are written over, so their room counts; others stay there.
%pre-install --erroronfail --log=/tmp/tgos-ks-pre-install.log
set -eu
for u in $(cat /mnt/sysimage/boot/efi/EFI/fedora/*.cfg 2>/dev/null | grep -oE '[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}' | sort -u); do
  if dev=$(blkid -U "$u"); then
    echo "TGOS: another Linux on this PC ($dev) starts from the same boot partition, and TGOS would replace its boot files."
    echo "TGOS: nothing of it was changed. Give TGOS a disk of its own (installation guide, section 1), or remove the other Linux first."
    exit 1
  fi
  echo "TGOS: the boot partition has files of a Linux that is no longer on this PC ($u); TGOS replaces them"
done
NEEDS_MB=30
if mountpoint -q /mnt/sysimage/boot/efi; then
  free=$(df --output=avail -k /mnt/sysimage/boot/efi | tail -n 1)
  old=/mnt/sysimage/boot/efi/EFI/fedora
  ours=$(du -skc $old/shim*.efi $old/mm*.efi $old/grub*.efi 2>/dev/null | tail -n 1 | cut -f1) || true
  if [ $((free + ${ours:-0})) -lt $((NEEDS_MB * 1024)) ]; then
    echo "TGOS: the boot partition (EFI) of this disk has only $((free / 1024)) MB free, and TGOS needs $NEEDS_MB MB there: its boot files, and the same again while an update replaces them."
    echo "TGOS: no file on it was changed. Give TGOS a disk of its own (installation guide, section 1), or make room on that partition first."
    exit 1
  fi
fi
ostree admin --sysroot=/mnt/sysimage init-fs /mnt/sysimage
ostree config --repo=/mnt/sysimage/ostree/repo set sysroot.bootloader none
echo "TGOS: ostree leaves the boot loader configuration to bootupd (sysroot.bootloader=$(ostree config --repo=/mnt/sysimage/ostree/repo get sysroot.bootloader))"
%end
