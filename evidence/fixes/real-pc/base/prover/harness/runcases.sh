#!/bin/bash
# runcases.sh CASES CHECKER OUT: judge each line with the build check CHECKER (udev-check.py) and with the real udev or systemd-tmpfiles.
CASES=$1; CHECK=$2; OUT=$3; mkdir -p "$OUT"
SYS="/sys/devices/virtual/misc/uhid /sys/devices/virtual/misc/uinput /sys/devices/virtual/input/input50/event50 /sys/devices/virtual/misc/uhid/0003:046D:C31C.0007/input/input51/event51 /sys/devices/pci0000:00/0000:00:14.0/usb1/1-1/1-1:1.0/0003:046D:C31C.0008/input/input52/event52 /sys/devices/virtual/misc/uhid/0003:046D:C31C.0007/hidraw/hidraw7 /sys/devices/pci0000:00/0000:00:14.0/usb1/1-1/1-1:1.0/0003:046D:C31C.0008/hidraw/hidraw8"
grep -v '^#' "$CASES" | while IFS='|' read -r id kind line; do
  R=$(mktemp -d); text=$(printf '%b' "$line")
  if [[ $kind == tmpfiles ]]; then mkdir -p $R/usr/lib/tmpfiles.d; printf '%s\n' "$text" > $R/usr/lib/tmpfiles.d/90-case.conf
  else mkdir -p $R/usr/lib/udev/rules.d; printf '%s\n' "$text" > $R/usr/lib/udev/rules.d/90-case.rules; fi
  ck=$(PYTHONDONTWRITEBYTECODE=1 python3 -I "$CHECK" --root "$R" 2>&1); rc=$?
  { echo "##### $id ($kind): $text"; echo "--- udev-check.py exit $rc"; echo "$ck"; echo "--- real"; } > "$OUT/$id.txt"
  if [[ $kind == tmpfiles ]]; then
    T=$(mktemp -d); mkdir -p $T/dev/input $T/etc; mknod -m 0600 $T/dev/uhid c 10 239; mknod -m 0600 $T/dev/uinput c 10 223; mknod -m 0600 $T/dev/input/event50 c 13 114
    printf 'root:x:0:0::/root:/bin/sh\nowner:x:1000:1000::/home/owner:/bin/sh\n' > $T/etc/passwd; printf 'root:x:0:\nwheel:x:10:owner\nusers:x:100:\n' > $T/etc/group
    systemd-tmpfiles --root=$T --create $R/usr/lib/tmpfiles.d/90-case.conf >> "$OUT/$id.txt" 2>&1; echo "systemd-tmpfiles exit $?" >> "$OUT/$id.txt"
    (cd $T && stat -c "%a %u %g %n" dev/uhid dev/uinput dev/input/event50; getfacl -p dev/uhid 2>/dev/null | grep -E "^user:[0-9]|^group:[a-z0-9]" ) >> "$OUT/$id.txt" 2>&1
    rm -rf $T
  else
    d=(); [[ $kind == udevd ]] && d=(--daemon)
    harness/udevtest.sh $R/usr/lib/udev/rules.d "${d[@]}" $SYS >> "$OUT/$id.txt" 2>&1
  fi
  rm -rf $R
done
