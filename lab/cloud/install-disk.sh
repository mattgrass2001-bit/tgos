#!/usr/bin/env bash
# A VM disk with TGOS on it, made on this machine without a VM: in a cloud container without KVM an installation inside QEMU takes hours, this takes 8 minutes. LAB ONLY.
#
#   lab/cloud/install-disk.sh STORE NAME ROOT DISK [SIZE]
#
#   STORE  the folder of lab/cloud/images.py; NAME an image in it; ROOT its unpacked files (podman image mount), whose own bootc installs it
#
# The partitions are those of TGOS's installer: an EFI partition, /boot (ext4), btrfs with the subvolumes root and home. Three things differ from a real installation,
# because this machine's kernel has no vfat, no SELinux and reads no partition table: the files of the EFI partition are copied with mtools (bootupd's own
# files and GRUB configuration, laid out as bootupd does it), the labels outside the deployment are written by setfiles and setfattr, and nothing is written into a firmware's
# variables (shim's fallback makes the boot entry at the first start). bootupd's own state file is missing, so `bootupctl` knows of no installation.
#
# For the lab: user tgos (wheel, sudo without a password) and root with the lab's SSH key, the names ghcr.io and registry.tgos.lab for 10.0.2.2 with the CA of lab/cloud/registry.py,
# time limits ten times as long, and no desktop, no man-page and app-catalogue jobs, which take minutes here.
set -euo pipefail
STORE=$(realpath "$1") NAME=$2 IMG=$(realpath "$3") DISK=$(realpath -m "$4") SIZE=${5:-44G}
REF=ghcr.io/mattgrass2001-bit/tgos:stable
LAB_ROOT="${LAB_ROOT:-/srv/tgos-lab}"; PUB="$LAB_ROOT/keys/lab_ed25519.pub"
W=$(mktemp -d "$STORE/install.XXXX"); M=$W/mnt; mkdir "$M" "$W/oci" "$W/oci/blobs"

inside() {  # inside COMMAND...: in the image's files, with a writable layer that is thrown away; $W is /run/w there and $STORE /run/store
  env R="$IMG" W="$W" STORE="$STORE" unshare -m -p -f --propagation private bash -c '
    O=$(mktemp -d "$W/o.XXXX"); mount -t tmpfs t $O; mkdir $O/{u,w,m}; mount -t overlay -o lowerdir=$R,upperdir=$O/u,workdir=$O/w o $O/m; cd $O/m
    mount -t proc p proc; mount --rbind /sys sys; mount -t cgroup2 c sys/fs/cgroup; mount --rbind /dev dev
    for d in run tmp var/tmp; do mount -t tmpfs t $d; done; mkdir run/w run/store; mount --rbind "$W" run/w; mount --rbind "$STORE" run/store
    exec env -i PATH=/usr/bin:/usr/sbin HOME=/root LANG=C.UTF-8 chroot . "$@"' x "$@"
}

rm -f "$DISK"; truncate -s "$SIZE" "$DISK"
sgdisk -n1:0:+600M -t1:ef00 -c1:EFI -n2:0:+2G -t2:8300 -c2:boot -n3:0:0 -t3:8300 -c3:root "$DISK" >/dev/null
L=$(losetup -f --show "$DISK")
trap 'umount -R "$M" 2>/dev/null || true; for i in 1 2 3; do delpart $L $i 2>/dev/null || true; done; losetup -d $L; rm -rf --one-file-system "$W"' EXIT
for i in 1 2 3; do read -r a b < <(sgdisk -i$i "$DISK" | awk '/First sector/{a=$3}/Last sector/{b=$3}END{print a, b-a+1}'); addpart "$L" $i "$a" "$b"; done
mkfs.vfat -F32 -n EFI "${L}p1" >/dev/null; mkfs.ext4 -q -L boot "${L}p2"; mkfs.btrfs -q -f -L tgos "${L}p3"
mount "${L}p3" "$M"; btrfs subvolume create "$M/root" >/dev/null; btrfs subvolume create "$M/home" >/dev/null; umount "$M"
mount -o subvol=root,compress=zstd:1,noatime "${L}p3" "$M"; mkdir "$M/boot"; mount "${L}p2" "$M/boot"
RU=$(blkid -s UUID -o value "${L}p3") BU=$(blkid -s UUID -o value "${L}p2")

digest=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$STORE/names.json" "$NAME")
ln -s /run/store/blobs/sha256 "$W/oci/blobs/sha256"; echo '{"imageLayoutVersion": "1.0.0"}' >"$W/oci/oci-layout"
printf '{"schemaVersion":2,"manifests":[{"mediaType":"application/vnd.oci.image.manifest.v1+json","digest":"%s","size":%s,"annotations":{"org.opencontainers.image.ref.name":"x"}}]}' \
  "$digest" "$(stat -c %s "$STORE/blobs/sha256/${digest#sha256:}")" >"$W/oci/index.json"
# The two last parameters are what Bazzite's hardware setup adds at a first start, with a restart; TGOS's installer sets the first one itself (protected-kargs.ks).
# This kernel has no fs-verity, which the image asks for since D-115 (ISO installations by 0.1.8 have none either: tgos-verity-migrate sets it later). So bootc's own copy of the
# configuration says "yes" here; the deployment's is not touched.
# shellcheck disable=SC2016
inside bash -c 'sed -i "s/^enabled = verity/enabled = yes/" /usr/lib/ostree/prepare-root.conf; exec "$@"' x \
bootc install to-filesystem --source-imgref oci:/run/w/oci:x --target-imgref $REF --root-mount-spec UUID="$RU" --boot-mount-spec UUID="$BU" \
  --karg rootflags=subvol=root --karg rw --karg console=tty0 --karg console=ttyS0 --karg bluetooth.disable_ertm=1 --karg tsc=directsync \
  --skip-fetch-check --generic-image --bootloader none --skip-finalize --disable-selinux /run/w/mnt
sed -i 's/ selinux=0//' "$M"/boot/loader/entries/*.conf

# --- bootupd's part
I=$IMG/usr/lib; B=$M/boot; mkdir -p "$B/efi" "$B/grub2"
{ cat "$I/bootupd/grub2-static/grub-static-pre.cfg"; for f in "$I"/bootupd/grub2-static/configs.d/*.cfg; do cat "$f"; echo; done; } >"$B/grub2/grub.cfg"
echo "set BOOT_UUID=\"$BU\"" >"$B/grub2/bootuuid.cfg"
[[ -f "$B/grub2/grubenv" ]] || inside grub2-editenv /run/w/mnt/boot/grub2/grubenv create
mkdir "$W/efi"; cp -r "$I"/efi/grub2/*/EFI "$I"/efi/shim/*/EFI "$W/efi/"; cp "$I/bootupd/grub2-static/grub-static-efi.cfg" "$W/efi/EFI/fedora/grub.cfg"; cp "$B/grub2/bootuuid.cfg" "$W/efi/EFI/fedora/"
mcopy -s -i "${L}p1" "$W/efi/EFI" ::/ 2>/dev/null; mdir -i "${L}p1" ::/EFI/fedora/shimx64.efi >/dev/null

# --- the lab's login, and the labels
cp "$PUB" "$W/lab.pub"; cp "$STORE/ca/ca.crt" "$W/"
inside bash -euc '
cd /run/w/mnt; D=$(ls -d ostree/deploy/default/deploy/*.0); V=ostree/deploy/default/var; E=$D/etc
echo "tgos:x:1000:1000:TGOS lab:/var/home/tgos:/bin/bash" >>$E/passwd; echo "tgos:x:1000:" >>$E/group; echo "tgos:524288:65536" | tee -a $E/subuid >>$E/subgid; echo "tgos:!::" >>$E/gshadow; echo "tgos:*:20000:0:99999:7:::" >>$E/shadow
if grep -q ^wheel: $E/group; then sed -i -E "s/^(wheel:.*:)(.*)$/\1\2,tgos/; s/:,tgos/:tgos/" $E/group; else echo "wheel:x:10:tgos" >>$E/group; fi
echo "tgos ALL=(ALL) NOPASSWD: ALL" >$E/sudoers.d/90-tgos-lab; chmod 440 $E/sudoers.d/90-tgos-lab
echo "PasswordAuthentication no" >$E/ssh/sshd_config.d/40-tgos-lab.conf
for h in home/tgos roothome; do mkdir -p $V/$h/.ssh; cp /run/w/lab.pub $V/$h/.ssh/authorized_keys; chmod 700 $V/$h $V/$h/.ssh; chmod 600 $V/$h/.ssh/authorized_keys; done; chmod 755 $V/home; chown -R 1000:1000 $V/home/tgos
S=$E/systemd/system; ln -sf /usr/lib/systemd/system/sshd.service $S/multi-user.target.wants/sshd.service
for u in plasmalogin fedora-atomic-desktop-appstream-cache-refresh fedora-atomic-desktop-mandb-update bazzite-flatpak-manager flatpak-add-fedora-repos brew-setup; do ln -sfn /dev/null $S/$u.service; done
if [ "$1" != 1 ]; then mkdir -p $E/systemd/system.conf.d; printf "[Manager]\nDefaultDeviceTimeoutSec=900s\nDefaultTimeoutStartSec=900s\nDefaultTimeoutStopSec=600s\n" >$E/systemd/system.conf.d/90-tgos-lab-slow.conf; fi
printf "10.0.2.2 ghcr.io registry.tgos.lab\n" >>$E/hosts; echo tgos-lab >$E/hostname
cp /run/w/ca.crt $E/pki/ca-trust/source/anchors/tgos-lab.crt; mount --bind $E /etc; update-ca-trust; umount -l /etc
C=/usr/etc/selinux/targeted/contexts/files/file_contexts; [ -f $C ] || C=/etc/selinux/targeted/contexts/files/file_contexts
mount --bind $D $D; mount --bind $V $D/var; setfiles -F -r /run/w/mnt/$D $C /run/w/mnt/$D/etc /run/w/mnt/$D/var; umount $D/var $D
setfiles -F -r /run/w/mnt $C /run/w/mnt/boot
l() { setfattr -n security.selinux -v "system_u:object_r:$1:s0" "${@:2}"; }; l root_t .; l usr_t ostree ostree/repo ostree/deploy' - "${LAB_SLOWER:-10}"
sync
echo "installed: $NAME ($digest) on $DISK"
