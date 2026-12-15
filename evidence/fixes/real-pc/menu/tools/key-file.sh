#!/usr/bin/env bash
# key-file.sh: the boot unit and the key file under good and bad conditions. Run it in a disposable VM with TGOS 0.1.8 (it fills, unmounts and masks the EFI partition).
F=/boot/efi/TGOS-KERNEL-KEY.cer; C=/usr/etc/pki/akmods/certs/akmods-ublue.der; U=/etc/systemd/system/boot-efi.mount
run() { sudo systemctl reset-failed tgos-bootentries.service 2>/dev/null; T=$(date +%s.%N); sudo systemctl start tgos-bootentries.service; r=$(systemctl show -p Result --value tgos-bootentries.service); sudo journalctl --sync; echo "unit: $r; says: $(sudo journalctl -u tgos-bootentries.service --since "@$T" --no-pager -o cat | grep -vE "^(Starting|Finished|tgos-bootentries.service: )" | cut -c1-200 | tr '\n' '|')"; }
others() { sudo find /boot/efi -type f ! -name "TGOS-KERNEL-KEY*" ! -name fill.bin -exec sha256sum {} + | sort -k2 | sha256sum | cut -c1-16; }
state() { if sudo test -e $F; then sudo cmp -s $F $C && echo "file: equal to the image's certificate" || echo "file: another content ($(sudo stat -c %s $F) bytes)"; else echo "file: not there"; fi; echo "on the partition: $(sudo ls /boot/efi | tr '\n' ' ') checksum over all other files: $(others)"; }
echo "== 1 nothing to do: silent"; run; state
echo "== 2 the file has another content"; echo junk | sudo tee $F >/dev/null; run; state
echo "== 3 the partition is read-only, the file is missing"; sudo rm $F; sudo mount -o remount,ro /boot/efi; run; state; sudo mount -o remount,rw /boot/efi
echo "== 4 the partition is full, an old file is there"; echo "an older file" | sudo tee $F >/dev/null; sudo dd if=/dev/zero of=/boot/efi/fill.bin bs=1M 2>&1 | grep -o "No space left on device"; sudo dd if=/dev/zero of=/boot/efi/fill.bin bs=512 oflag=append conv=notrunc 2>/dev/null; sync; echo "free: $(df --output=avail /boot/efi | tail -1)"; run; state; echo "the old file still says: $(sudo cat $F)"
echo "== 5 there is room again"; sudo rm /boot/efi/fill.bin; sync; run; state
echo "== 6 somebody has unmounted the partition, and the file is wrong: WantsMountsFor= mounts it again"; echo junk | sudo tee $F >/dev/null; sudo umount /boot/efi; findmnt /boot/efi || echo "not mounted"; run; findmnt -n -o TARGET,SOURCE,FSTYPE /boot/efi; state
echo "== 7 a PC without an EFI partition: no mount unit"; sudo umount /boot/efi; sudo mv $U /root/boot-efi.mount.off; sudo ln -s /dev/null $U; sudo systemctl daemon-reload; run; findmnt /boot/efi || echo "not mounted"; echo "in the empty folder /boot/efi: '$(sudo ls -A /boot/efi)'"; echo "by hand: $(sudo tgos bootentries regenerate | tr '\n' '|') exit ${PIPESTATUS[0]}"; sudo tgos bootentries status | tail -1
sudo rm $U; sudo mv /root/boot-efi.mount.off $U; sudo restorecon $U; sudo systemctl daemon-reload; sudo systemctl start boot-efi.mount; echo "back:"; state
echo "== how long the unit takes at a start"; systemd-analyze blame --no-pager | grep tgos-bootentries
