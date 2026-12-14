#!/usr/bin/env bash
# cases.sh [CASE...]: every case of the README, one after the other, in the small VM (about 20 minutes). What the boot programs wrote goes to $M/cases/CASE.txt (the serial console shows
# the firmware's text screen), the pictures go to $M/pic/CASE. Needs boot-files.sh first, and for "old" the source of 0.1.7.
set -u
export M=${M:-/srv/tgos-lab/work/menu} REPO=${REPO:-/work/tgos}; HERE=$(cd "$(dirname "$0")" && pwd); OLD=${OLD:-/srv/tgos-lab/src/v0.1.7/src}; V=/srv/tgos-lab/vms/menu-mini; mkdir -p "$M/cases"
one() {          # NAME SB EXTRA DISK-OPTIONS... -- DISPLAY-COMMANDS
  local n=$1 r=0 t=$SECONDS; timeout 400 bash "$HERE/case.sh" "$@" >"$M/cases/$n.log" 2>&1 || r=$?
  sleep 1; python3 "$HERE/serial.py" "$V/logs/serial.log" "$(cat "$M/serial-from")" >"$M/cases/$n.txt"; echo "$n: exit $r after $((SECONDS - t)) s, $(wc -l <"$M/cases/$n.txt") lines"
}
env_after() {    # what GRUB left in /boot/grub2/grubenv
  (cd "$REPO/lab" && ./vm-stop.sh menu-mini --force >/dev/null 2>&1); qemu-img convert -f qcow2 -O raw "$V/disk.qcow2" "$M/disk.raw"; dd if="$M/disk.raw" of="$M/boot.raw" bs=1M skip=202 count=490 status=none
  echo "(afterwards in grubenv: $(debugfs -R 'cat grub2/grubenv' "$M/boot.raw" 2>/dev/null | tr -d '#' | tail -n +2 | tr '\n' ' '))" | tee -a "$M/cases/$1.txt"
}
L=label=EFI-SYSTEM
ENROLL="key esc wait 4 key ret wait 2 key down wait 1 key ret wait 5 key ret wait 3 key down wait 1 key ret wait 3 key down wait 1 key ret wait 3 key down wait 1 key ret wait 3 key ret wait 24"
ALL="old missed-request by-hand boot-password not-secure no-key-file no-mokmanager time-over missed-countdown esc-three-times general-next own-fallback damaged-kernel no-name nvme-no-name two-disks counter-2 counter-0 screen-80x25"
for c in ${*:-$ALL}; do case $c in
  old) one $c on "" $L "code=$OLD" -- wait 9 shot @P/1.png wait 25 shot @P/2.png wait 12 shot @P/3.png ;;
  missed-request) PENDING=1 one $c on "" $L -- wait 4 shot @P/1.png wait 13 shot @P/2.png wait 24 shot @P/3.png $ENROLL shot @P/4.png ;;
  by-hand) one $c on "" $L -- wait 9 key down key up wait 1 key ret wait 24 shot @P/1.png key down key down key down key down key down wait 1 shot @P/2.png key ret wait 3 shot @P/3.png $ENROLL shot @P/4.png ;;
  boot-password) python3 - "$M" <<'PY'
import hashlib, os, sys
pw, salt = os.urandom(6).hex(), os.urandom(64)          # made here, for this one run; the hash has the form that grub2-setpassword writes
os.umask(0o077)
open(sys.argv[1] + "/pw", "w").write(pw + "\n")
open(sys.argv[1] + "/pw.hash", "w").write(f"grub.pbkdf2.sha512.10000.{salt.hex().upper()}.{hashlib.pbkdf2_hmac('sha512', pw.encode(), salt, 10000, 64).hex().upper()}")
PY
    one $c on "" $L "password=$(cat "$M/pw.hash")" -- wait 32 shot @P/1.png type root key ret type wrong key ret wait 6 shot @P/2.png wait 14 key down key down key down key down key down wait 1 key ret wait 2 shot @P/3.png \
      type root key ret typefile "$M/pw" key ret wait 4 shot @P/4.png ;;
  not-secure) one $c off "" $L -- wait 9 shot @P/1.png wait 20 shot @P/2.png ;;
  no-key-file) one $c on "" $L key=no -- wait 9 shot @P/1.png wait 25 shot @P/2.png wait 10 shot @P/3.png ;;
  no-mokmanager) one $c on "" $L mm=no -- wait 9 shot @P/1.png wait 25 shot @P/2.png wait 10 shot @P/3.png ;;
  time-over) one $c on "" $L limit=6 -- wait 32 shot @P/1.png wait 10 shot @P/2.png wait 15 shot @P/3.png ;;
  missed-countdown) one $c on "" $L -- wait 34 shot @P/1.png key esc wait 4 shot @P/2.png wait 10 shot @P/3.png wait 29 shot @P/4.png ;;
  esc-three-times) one $c on "" $L -- wait 34 key esc key esc key esc wait 5 shot @P/1.png key ret wait 2 shot @P/2.png ;;
  general-next) one $c on "" $L env=next_entry=tgos-general-0 -- wait 9 shot @P/1.png wait 25 shot @P/2.png; env_after $c ;;
  own-fallback) one $c on "" $L "custom=set fallback=1" -- wait 34 shot @P/1.png wait 12 shot @P/2.png ;;
  damaged-kernel) one $c on "" $L damage=kernel -- wait 34 shot @P/1.png ;;
  no-name) one $c on "" -- wait 34 key esc wait 4 key ret wait 2 key down key ret wait 5 shot @P/1.png key ret wait 3 shot @P/2.png ;;
  nvme-no-name) truncate -s 80M "$M/nvme.img"; printf 'label: gpt\nstart=1MiB,size=70MiB,type=U,uuid=33333333-2222-4333-8444-555555555555\n' | sfdisk -q "$M/nvme.img"      # a second disk
    mkfs.vfat -F 32 --offset 2048 "$M/nvme.img" 71680 >/dev/null; mcopy -i "$M/nvme.img@@1M" "$M/bootfiles/akmods-ublue.der" ::/TGOS-KERNEL-KEY.cer; mmd -i "$M/nvme.img@@1M" ::/EFI
    one $c on "-drive file=$M/nvme.img,if=none,id=nv,format=raw -device nvme,serial=TEST,drive=nv,bootindex=3" $L -- wait 36 key esc wait 4 key ret wait 2 key down key ret wait 5 key down wait 1 shot @P/1.png \
      key ret wait 4 shot @P/2.png key ret wait 3 key down wait 1 key ret wait 3 key down wait 1 key ret wait 3 key ret wait 24 shot @P/3.png ;;
  two-disks) truncate -s 64M "$M/second.img"; mkfs.vfat -F 32 -n WINDOWS "$M/second.img" >/dev/null; mmd -D o -i "$M/second.img" ::/EFI ::/EFI/Microsoft
    one $c on "-drive file=$M/second.img,if=none,id=second,format=raw -device usb-ehci,id=ehci -device usb-storage,bus=ehci.0,drive=second,bootindex=3" $L -- wait 36 key esc wait 4 key ret wait 2 key down key ret wait 5 \
      key down wait 1 shot @P/1.png key ret wait 4 shot @P/2.png key esc wait 3 shot @P/3.png key down key ret wait 5 key ret wait 4 shot @P/4.png ;;
  counter-2) one $c on "" $L env=boot_counter=2,boot_success=0 -- wait 34 $ENROLL shot @P/1.png; env_after $c ;;
  counter-0) one $c on "" $L env=boot_counter=0,boot_success=0 -- wait 9 shot @P/1.png wait 25 shot @P/2.png $ENROLL shot @P/3.png; env_after $c ;;
  screen-80x25) SCREEN=640x480 one $c on "" $L -- wait 9 shot @P/1.png wait 25 shot @P/2.png ;;
  *) echo "unknown case $c"; exit 1 ;;
esac; done
(cd "$REPO/lab" && ./vm-stop.sh menu-mini --force >/dev/null 2>&1)
echo finished
