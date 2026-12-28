#!/usr/bin/env bash
# The boot menu of the base's own GRUB on OVMF, without a system behind it: bash menu.sh BASE WORK [WIDTH HEIGHT]. BASE as for run.py, the picture is WORK/menu.png.
# 640 480 gives the text screen of 80 by 25, 800 600 the one of 100 by 31. The titles are those of a tested version and of a developer build; what they would start is not there.
set -euo pipefail
base=$(realpath "$1"); mkdir -p "$2"; cd "$2"
tested="TGOS (Bazzite-based)" build="TGOS 0.9.0 pre-release (Bazzite-based)"
key=$(sed -n 's/^KEY_ENTRY_TITLE = "\(.*\)"$/\1/p' "$OLDPWD/src/tgos/bootentries.py"); [[ $key ]]
{ printf 'set timeout_style=menu\nset timeout=60\n'
  for title in "$build (ostree:0)" "$tested (ostree:1)" "UEFI Firmware Settings" "$build (ostree:0) - General (developer) mode" "$tested (ostree:1) - General (developer) mode" "$key"; do
    printf "menuentry '%s' { true; }\n" "$title"
  done; } > grub.cfg
grub=$(find "$base/usr/lib/efi/grub2" -name grubx64.efi | head -1)
rm -f disk.img q; truncate -s 64M disk.img; mformat -i disk.img -F ::; mmd -i disk.img ::/EFI ::/EFI/BOOT ::/EFI/fedora
mcopy -i disk.img "$grub" ::/EFI/BOOT/BOOTX64.EFI; mcopy -i disk.img grub.cfg ::/EFI/fedora/grub.cfg; mcopy -i disk.img grub.cfg ::/EFI/BOOT/grub.cfg
cp /usr/share/OVMF/OVMF_VARS_4M.fd vars.fd
timeout 90 qemu-system-x86_64 -accel tcg -m 512 -machine q35 -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file=vars.fd \
    -drive file=disk.img,format=raw,if=virtio -display none -vga none -device "VGA,xres=${3:-640},yres=${4:-480},edid=on" -net none -qmp unix:q,server,nowait >/dev/null 2>&1 &
python3 -I - "$PWD" <<'P'
import json, os, socket, sys, time
os.chdir(sys.argv[1])
while not os.path.exists("q"):
    time.sleep(.1)
time.sleep(25)
s = socket.socket(socket.AF_UNIX)
s.connect("q")
f = s.makefile("rw")
f.readline()
for command, arguments in ("qmp_capabilities", {}), ("screendump", {"filename": os.path.abspath("menu.png"), "format": "png"}), ("quit", {}):
    f.write(json.dumps({"execute": command, "arguments": arguments}) + "\n")
    f.flush()
    f.readline()
P
