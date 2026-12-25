#!/usr/bin/bash
# The program of the VM of run.py: waits until the base's scripts have ended, and says what they did.
exec 2>&1
for m in sdhci-pci mmc_block sd_mod ahci exfat vfat; do modprobe "$m"; done
udevadm settle -t 900
slots=$(cat /sys/bus/pci/devices/*/class | grep -c ^0x0805)
for i in $(seq 120); do (($(lsblk -nro NAME | grep -cE '^mmcblk[0-9]+p1$') == slots)) && break; sleep 1; done
udevadm settle -t 900
# udev starts one script for each card on which it knows a file system, and without KVM that takes minutes
cards=$(lsblk -nro NAME,FSTYPE | grep -cE '^mmcblk[0-9]+p1 .')
began() { journalctl -b --no-pager -o cat | grep -oE '^Started .*block-device-event[.]sh add mmcblk[0-9]+p1' | sort -u | wc -l; }
for i in $(seq 300); do (($(began) >= cards)) && break; sleep 2; done
for i in $(seq 450); do pgrep -f 'block-device-event[.]sh' >/dev/null || break; sleep 2; done
echo "=== the base's script has started for $(began) of $cards cards, and $slots are plugged in$(pgrep -f 'block-device-event[.]sh' >/dev/null && echo ", AND NOT ALL HAVE ENDED")"
echo "=== where the cards and the disk are, how they are mounted, and who may write in their top folder"
findmnt -rno LABEL,TARGET,FSTYPE,OPTIONS | grep -E ' /run/media/' | while read -r label target type options; do
  setpriv --clear-groups --reuid 1000 --regid 1000 test -w "$target" && who="the person may write" || who="the person may only read"
  echo "$label $target $type ${options%%,*}, $(stat -c 'top folder %a of %U' "$target"): $who: $(ls "$target" | xargs)"
done
echo "=== the files on the cards: name, size, and which byte they are full of"
for f in /run/media/player/[XF]-*/*; do echo "$f $(stat -c %s "$f") $(od -An -v -tu1 -w1 "$f" 2>/dev/null | sort | uniq -c | xargs)"; done
echo "=== the scripts' words"
journalctl -b --no-pager -o cat -u 'run-*' | grep -vE 'Started|Running as unit|Deactivated|Consumed' | grep -iE 'mmcblk|/dev/sd|JPG|checksum|corrupt|cluster|Mounted|chmod|Error|not an SD|steamgames' | cut -c1-200 | head -120
echo "=== notices for the person"
journalctl -b --no-pager -o cat | grep '^Started .*tgos-show-notice' | grep -oE '"?The card .*'
for label in F-REPAIR F-TABLE; do
  [[ -e /dev/disk/by-label/$label ]] || continue
  echo "=== the repair of the app Disks (udisks' own Repair), for the card $label"
  d=$(basename "$(readlink -f "/dev/disk/by-label/$label")"); o=/org/freedesktop/UDisks2/block_devices/$d
  umount "/dev/$d"; busctl call org.freedesktop.UDisks2 $o org.freedesktop.UDisks2.Filesystem Repair 'a{sv}' 0 --timeout=600
  mkdir -p /run/after; mount -o ro "/dev/$d" /run/after && for f in /run/after/*; do echo "$f $(stat -c %s "$f")"; done; umount /run/after
done
umount -a -t ext4,vfat,exfat; sync
systemctl poweroff --force --force
