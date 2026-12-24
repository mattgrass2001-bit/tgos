#!/usr/bin/bash
# The program of the VM of run.py: waits until the base's scripts have ended, and says what they did.
exec 2>&1
for m in sdhci-pci mmc_block sd_mod ahci uas usb-storage xhci-pci fuse; do modprobe "$m"; done
udevadm settle
for i in $(seq 120); do [[ $(lsblk -nro NAME | grep -cE '^(mmcblk[0-9]p|sd[a-z][0-9])') -ge 9 ]] && break; sleep 1; done
sleep 5
for i in $(seq 150); do pgrep -f 'block-device-event[.]sh' >/dev/null || break; sleep 2; done
echo "=== the disks, what the kernel calls them, and where they are mounted"
lsblk -o NAME,HOTPLUG,FSTYPE,LABEL,FSVER,MOUNTPOINTS
grep . /sys/block/mmcblk*/device/type
for d in /sys/block/sd?; do echo "$d: $(readlink -f $d)"; lsblk -ndo NAME,HOTPLUG,RM,TRAN,SUBSYSTEMS /dev/${d##*/}; done
echo "=== mounts"
findmnt -rno SOURCE,TARGET,FSTYPE,OPTIONS | grep -E '^/dev/(mmcblk|sd)' | while read -r source target type options; do
  setpriv --clear-groups --reuid 1000 --regid 1000 test -w "$target" && who="any program of the person writes there" || who="read-only for the person"
  echo "$source $target $type ${options%%,*}: $who"
done
echo "=== the scripts' words"
journalctl -b --no-pager -o cat | grep -vE 'Started|Running as unit|Deactivated|Consumed' | grep -iE 'mmcblk|/dev/sd|ntfs|hibern|journal\)|metadata|fsck|clean,|correct|unsafe|empty the|dirty|Skipping|not an SD|lock for|steamgames' | head -90
umount -a -t fuseblk,ext4,vfat,exfat; sync
systemctl poweroff --force --force
