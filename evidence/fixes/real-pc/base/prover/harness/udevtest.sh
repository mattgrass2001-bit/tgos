#!/bin/bash
# udevtest.sh RULESDIR [--daemon] SYSPATH... : in a private mount namespace, put a fake /sys (fakesys.sh) and a fresh /dev with real device nodes (mode 0600 root:root, as the
# kernel makes them) in place, replace every udev rules folder with the files of RULESDIR, and run the real `udevadm test --action=add` for each SYSPATH (it applies MODE, OWNER and
# GROUP to the node, lists RUN programs without running them). With --daemon also start the real systemd-udevd for 3 s first: it applies static_node rules at its start.
# Afterwards: mode, owner and group of each node. Nothing outside the namespace changes.
RULES=$(realpath "$1"); shift
exec unshare -m --propagation private bash -c '
  set -e
  RULES=$1; shift
  F=$(mktemp -d); mount -t tmpfs tmpfs "$F"; harness/fakesys.sh "$F"
  mount --bind "$F" /sys
  mount -t tmpfs -o mode=0755 tmpfs /dev
  mknod -m 0666 /dev/null c 1 3; mkdir -p /dev/input /dev/char /dev/usb
  mknod -m 0600 /dev/uhid c 10 239; mknod -m 0600 /dev/uinput c 10 223; mknod -m 0600 /dev/vhci c 10 137
  mknod -m 0600 /dev/input/event50 c 13 114; mknod -m 0600 /dev/hidraw7 c 240 7; mknod -m 0600 /dev/input/event51 c 13 115; mknod -m 0600 /dev/input/event52 c 13 116; mknod -m 0600 /dev/hidraw8 c 240 8; ln -s ../uhid /dev/char/10:239
  for d in /etc/udev/rules.d /run/udev/rules.d /usr/lib/udev/rules.d /usr/local/lib/udev/rules.d; do mkdir -p $d; mount -t tmpfs tmpfs $d; done
  mkdir -p /run/udev; mount -t tmpfs tmpfs /run/udev
  if [[ -d "$RULES/etc" ]]; then cp -a "$RULES"/etc/. /etc/udev/rules.d/; cp -a "$RULES"/usr/. /usr/lib/udev/rules.d/; else cp -a "$RULES"/. /etc/udev/rules.d/ 2>/dev/null || true; fi
  export LD_PRELOAD=harness/fakesysfs.so
  if [[ "${1:-}" == --daemon ]]; then shift; echo "=== systemd-udevd (3 s)"; timeout 3 /usr/lib/systemd/systemd-udevd --debug 2>&1 | grep -iE "static|/dev/|rules|error|fail" | head -20 || true; fi
  for p in "$@"; do echo "=== udevadm test $p"; udevadm test --action=add "$p" 2>&1 | grep -E "^[a-z0-9]+: |^run: |^TAGS=|^CURRENT_TAGS=|^DEVNAME=|^[A-Z_]+=.*uaccess|^ID_" | grep -vE "sd-device: Created|Successfully created symlink|Reading rules|hwdb" ; done
  echo "=== nodes afterwards"; stat -c "%a %U %G %n" /dev/uhid /dev/uinput /dev/vhci /dev/input/event50 /dev/input/event51 /dev/input/event52 /dev/hidraw7 /dev/hidraw8
  for t in /run/udev/static_node-tags/*/*; do [ -e "$t" ] || [ -L "$t" ] || continue; echo "static node tag: $t -> $(readlink "$t")"; done
' bash "$RULES" "$@"
