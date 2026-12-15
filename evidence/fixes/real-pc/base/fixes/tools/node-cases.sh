#!/bin/bash
# node-cases.sh CASES CHECKER: each tmpfiles line of CASES judged by udev-check.py CHECKER and by the real systemd-tmpfiles, on real device nodes in a scratch folder;
# then every character device in that folder with its rights and number (a:ef is 10:239, /dev/uhid; a:df is 10:223, /dev/uinput; d:72 is 13:114, an event node).
CASES=$1; CHECK=$2
grep -v '^#' "$CASES" | while IFS='|' read -r id kind line; do
  R=$(mktemp -d); T=$(mktemp -d); text=$(printf '%b' "$line")
  mkdir -p $R/usr/lib/tmpfiles.d; printf '%s\n' "$text" > $R/usr/lib/tmpfiles.d/90-case.conf
  echo "##### $id: $text"; echo "--- udev-check.py"; PYTHONDONTWRITEBYTECODE=1 python3 -I "$CHECK" --root "$R" 2>&1; echo "exit $?"
  mkdir -p $T/dev/input $T/run/x $T/etc; mknod -m 0600 $T/dev/uhid c 10 239; mknod -m 0600 $T/dev/uinput c 10 223; mknod -m 0600 $T/dev/input/event50 c 13 114
  printf 'root:x:0:0::/root:/bin/sh\n' > $T/etc/passwd; printf 'root:x:0:\nusers:x:100:\n' > $T/etc/group
  echo "--- real systemd-tmpfiles"; systemd-tmpfiles --root=$T --create $R/usr/lib/tmpfiles.d/90-case.conf 2>&1; echo "exit $?"
  (cd $T && find . -type c -printf '%M %m %U %G ' -exec stat -c '%t:%T %n' {} \; | sort -k5)
  rm -rf $R $T
done
