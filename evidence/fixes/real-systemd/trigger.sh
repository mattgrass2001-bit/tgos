# The shutdown step that prepares the way back from an update, on a PC with layered packages: greenboot's own program, then TGOS's, both run by the image's systemd as the unit's
# two ExecStop= lines (E-325). Real: systemd, greenboot, rpm-ostree (its service cannot be started, as in a shutdown), grub2-editenv on an ext4 /boot (a 64 MiB file, $BOOT).
# Stand-ins: systemd-detect-virt (greenboot does nothing in a container), bootc's answer (no installed system here), the ostree marks and `record`'s note of a passed check.
set -u
C1=$(printf 'a%.0s' {1..64}); C2=$(printf 'b%.0s' {1..64})
mkdir -p /tmp/s /run/ostree /run/tgos; mount -o loop /tmp-boot.img /boot; mkdir -p /boot/grub2; grub2-editenv /boot/grub2/grubenv create; grub2-editenv /boot/grub2/grubenv set boot_success=1
touch /run/ostree-booted /run/ostree/staged-deployment
printf '{"format":"tgos-update-notice/1","boot_id":"%s","kind":"none"}' "$(cat /proc/sys/kernel/random/boot_id)" > /run/tgos/update-notice.json
printf '#!/bin/sh\necho none; exit 1\n' > /tmp/s/virt
printf '#!/bin/sh\necho '"'"'{"status":{"booted":{"image":null,"ostree":{"checksum":"%s"}},"staged":{"image":null,"ostree":{"checksum":"%s"}},"rollback":null}}'"'"'\n' $C1 $C2 > /tmp/s/bootc
chmod +x /tmp/s/*; mount --bind /tmp/s/virt /usr/bin/systemd-detect-virt; mount --bind /tmp/s/bootc /usr/bin/bootc
u=greenboot-set-rollback-trigger.service; D=/run/systemd/system
sed -e '/^After=/d' -e '/^RequiresMounts/d' /usr/lib/systemd/system/$u > $D/$u; mkdir -p $D/$u.d
printf '[Service]\nStandardOutput=append:/run/out\nStandardError=append:/run/out\n' > $D/$u.d/99-t.conf
systemctl daemon-reload; systemctl start $u; systemctl stop $u
echo "--- greenboot's and TGOS's words"; sed 's/\x1b\[[0-9;]*m//g' /run/out; echo "--- GRUB's environment"; grub2-editenv /boot/grub2/grubenv list
umount /usr/bin/systemd-detect-virt /usr/bin/bootc /boot
