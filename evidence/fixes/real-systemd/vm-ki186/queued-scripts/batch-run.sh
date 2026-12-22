#!/usr/bin/bash
# Cases A, C, E, D and B on dev's c0e5c10, one after the other (each its own log); the VM snapshot c0e-ready from dev-base.sh.
L=/srv/tgos-lab/logs; R=/srv/tgos-lab/run; export SHA=c0e5c108132d308fe13e95c2cfae3f00226c7358 SNAP=c0e-ready HOME=/root
for c in A C E D B; do
  pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a VM runs before case $c"; break; }
  echo "[$(date -u +%T)] case $c begins"; $R/case$c.sh >$L/case$c.log 2>&1; echo "[$(date -u +%T)] case $c exit $?"
done
echo "##### batch done $(date -u +%T)"
