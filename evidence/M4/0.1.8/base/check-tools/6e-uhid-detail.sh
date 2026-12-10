#!/bin/bash
# Check 6e: what loads the uhid module, and what the new Logitech rules match and run (new desktop base).
source "$(dirname "$0")/common.sh"
mount_all; trap umount_all EXIT
legend
M=${MNT[new-desktop]}; O=${MNT[old-desktop]}
echo "--- usr/lib/modules-load.d/game-devices-udev.conf (new; old -> new: $(cmp -s "$O/usr/lib/modules-load.d/game-devices-udev.conf" "$M/usr/lib/modules-load.d/game-devices-udev.conf" && echo same || echo different))"
sed 's/^/    | /' "$M/usr/lib/modules-load.d/game-devices-udev.conf"
echo "--- what loads uhid: modules-load.d entries, and programs of the new base that name /dev/uhid"
( grep -rn uhid "$M/usr/lib/modules-load.d" "$M/etc/modules-load.d" 2>/dev/null || echo "no modules-load.d entry" ) | tidy | sed 's/^/    /'
for b in usr/libexec/bluetooth/bluetoothd usr/bin/inputplumber usr/bin/hhd; do
  [ -e "$M/$b" ] && echo "    $b: $(strings -n 6 "$M/$b" 2>/dev/null | grep -c /dev/uhid || true) string(s) /dev/uhid"
done
echo "    bluetooth.service enabled: $(cd "$M" && ls etc/systemd/system/bluetooth.target.wants/ 2>/dev/null | tr '\n' ' ')"
echo "--- 72-logitech-g923-rebind.rules: the rule lines (new)"
grep -nvE '^\s*#|^\s*$' "$M/usr/lib/udev/rules.d/72-logitech-g923-rebind.rules" | cut -c1-220 | sed 's/^/    /'
echo "--- 70-logitech-trueforce.rules: the rule lines (new)"
grep -nvE '^\s*#|^\s*$' "$M/usr/lib/udev/rules.d/70-logitech-trueforce.rules" | cut -c1-220 | sed 's/^/    /'
echo "--- the reason the package gives for its modprobe ordering (hid-logitech-dd.conf, lines that name the oops)"
grep -nE 'oops|freed|unbind' "$M/etc/modprobe.d/hid-logitech-dd.conf" | sed 's/^/    /'
H=""; for h in /usr/include/linux/uhid.h "$M/usr/include/linux/uhid.h"; do [ -f "$h" ] && { H=$h; break; }; done
echo "--- who chooses a uhid device's ids: the UHID_CREATE2 request ($( [ -n "$H" ] && echo "$H" | tidy || echo 'no uhid.h in the lab or in the new base'))"
[ -n "$H" ] && { grep -n -A14 '^struct uhid_create2_req' "$H" | sed 's/^/    /' || true; }
echo "--- how the kernel names a HID device: the format string in the new vmlinux, and whether HID core is built in"
grep -E '^CONFIG_(HID|HID_SUPPORT|UHID|HID_LOGITECH|HID_LOGITECH_HIDPP)=' "$W/kernel/new-desktop/config" | sed 's/^/    /'
strings -n 8 "$W/kernel/new-desktop/vmlinux" | grep -nF '%04X:%04X:%04X.%04X' | sed 's/^/    vmlinux strings: /'
echo "=== done $(date -u +%H:%M:%SZ)"
