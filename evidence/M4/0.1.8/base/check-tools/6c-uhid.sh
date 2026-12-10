#!/bin/bash
# Check 6c: /dev/uhid and /dev/uinput access in the old and new bases (the new logitech-trueforce rules), and the new
# user-space key virtio_mmio.device in systemd 262.2.
source "$(dirname "$0")/common.sh"
mount_all; trap umount_all EXIT
legend
for n in "${NAMES[@]}"; do
  echo "--- $n: udev rules that name uhid or uinput (usr/lib/udev/rules.d, etc/udev/rules.d)"
  ( cd "${MNT[$n]}" && grep -rnE 'uhid|uinput' usr/lib/udev/rules.d etc/udev/rules.d 2>/dev/null | grep -vE ':[0-9]+:\s*#' || echo "(none)" ) | sed 's/^/    /'
  echo "    static device nodes / modules: $(cd "${MNT[$n]}" && { grep -rlE '^\s*(uhid|uinput)\b' usr/lib/modules-load.d etc/modules-load.d 2>/dev/null || true; } | tr '\n' ' ') $(grep -E '^CONFIG_(UHID|INPUT_UINPUT)=' "${MNT[$n]}/usr/lib/modules/$(kver "$n")/config" | tr '\n' ' ')"
done
echo "--- 71-logi-ffb-uhid.rules in full (new desktop)"
sed 's/^/    | /' "${MNT[new-desktop]}/usr/lib/udev/rules.d/71-logi-ffb-uhid.rules"
echo "--- the package that ships it, and what else it ships (new desktop rpm database)"
podman run --rm --pull=never --network=none --entrypoint /bin/bash "$NEW_DESKTOP" -c 'rpm -qi logitech-trueforce | grep -E "^(Name|Version|Release|URL|Summary|Packager|Vendor|Source RPM|Build Date)"; rpm -ql logitech-trueforce kmod-logitech-trueforce; rpm -q --whatrequires logitech-trueforce kmod-logitech-trueforce; true' | sed 's/^/    /'
echo "--- logi-ffb or uhid users among the new files: who opens /dev/uhid? (strings of the shipped programs)"
for b in $(podman run --rm --pull=never --network=none --entrypoint /bin/bash "$NEW_DESKTOP" -c 'rpm -ql logitech-trueforce | grep -E "^/usr/(bin|libexec|sbin)/"; true'); do
  echo "    $b: $(strings -n 5 "${MNT[new-desktop]}$b" 2>/dev/null | grep -E '/dev/uhid|uhid' | sort -u | head -3 | tr '\n' ';')"
done
echo "--- units the package adds (new desktop)"
podman run --rm --pull=never --network=none --entrypoint /bin/bash "$NEW_DESKTOP" -c 'rpm -ql logitech-trueforce | grep -E "systemd|\.service|\.socket"; true' | sed 's/^/    /'
echo
echo "--- the string virtio_mmio.device in systemd's PID 1 binary (new desktop), with its neighbours"
strings -n 4 "${MNT[new-desktop]}/usr/lib/systemd/systemd" | grep -n -B3 -A3 'virtio_mmio' | sed 's/^/    /'
echo "--- and in the old one: $(strings -n 4 "${MNT[old-desktop]}/usr/lib/systemd/systemd" | grep -c 'virtio_mmio' || true) occurrence(s)"
echo "--- systemd 262.2 changelog lines that name virtio or vsock (rpm -q --changelog systemd, new desktop)"
podman run --rm --pull=never --network=none --entrypoint /bin/bash "$NEW_DESKTOP" -c 'rpm -q --changelog systemd | sed -n "1,60p" | grep -inE "virtio|vsock|mmio|^\*" | head -12; true' | sed 's/^/    /'
echo "=== done $(date -u +%H:%M:%SZ)"
