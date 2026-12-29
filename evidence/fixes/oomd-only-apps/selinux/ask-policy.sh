#!/bin/bash
# What the base's compiled SELinux policy allows systemd-oomd, asked with the base's own checkpolicy. usage: ask-policy.sh ROOT (an unpacked base image, tools/unpack-base.py)
R=$1; run() { "$R/usr/lib64/ld-linux-x86-64.so.2" --library-path "$R/usr/lib64" "$R/usr/bin/checkpolicy" -M -b -d "$R"/etc/selinux/targeted/policy/policy.*; }
OOMD=system_u:system_r:systemd_oomd_t:s0; GROUP=system_u:object_r:cgroup_t:s0; APP=unconfined_u:unconfined_r:unconfined_t:s0-s0:c0.c1023
first=$(printf '2\n%s\nq\n' "$OOMD" | run 2>/dev/null | grep -oE 'sid [0-9]+' | grep -oE '[0-9]+')      # the numbers that it gives the three, one after the other
ask() { printf '2\n%s\n2\n%s\n2\n%s\n0\n%s\n%s\n%s\nq\n' "$OOMD" "$GROUP" "$APP" "$first" "$1" "$2" | run 2>/dev/null | grep '^allowed'; }
echo "systemd_oomd_t, its own capabilities:      $(ask "$first" capability)"
echo "systemd_oomd_t, a file of a control group: $(ask $((first + 1)) file)"
echo "systemd_oomd_t, a program of a person:     $(ask $((first + 2)) process)"
