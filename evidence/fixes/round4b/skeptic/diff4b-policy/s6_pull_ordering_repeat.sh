#!/bin/bash
# Skeptic D4BP-6: systemd breaks an ordering cycle at a job that depends on hash order, so repeat the image's own simulation of its boot
# transaction (systemd-analyze verify graphical.target) 25 times per form and count which jobs it deletes. Read-only container, no network.
IMG=localhost/tgos:dev2
for W in 'systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar' 'systemd.pull=tar,sysext,verify=no:x:http://192.0.2.1/x.tar' \
         'systemd.pull=tar,confext,verify=no:y:http://192.0.2.1/y.tar' 'systemd.pull=tar,sysext,verify=no:x:file:///var/tmp/x.tar'; do
  echo "== $W"
  podman run --rm --pull=never --network=none --read-only --tmpfs /tmp --tmpfs /run -e SYSTEMD_LOG_TARGET=console \
    -e SYSTEMD_PROC_CMDLINE="$(sed -n 2p /srv/tgos-lab/repo/tests/vectors/tgos-dev-protected/runtime.txt) $W" $IMG bash -c '
    mkdir -p /run/systemd/system /tmp/e /tmp/l
    /usr/lib/systemd/system-generators/systemd-import-generator /run/systemd/system /tmp/e /tmp/l >/dev/null 2>&1
    unset SYSTEMD_PROC_CMDLINE
    for i in $(seq 25); do
      systemd-analyze verify --man=no graphical.target 2>&1 | sed -nE "s/.*: Job ([^ ]+) deleted to break ordering cycle.*/\1/p" | sort | paste -sd" "
    done | sed "s/^$/(no cycle, nothing deleted)/" | sort | uniq -c | sort -rn | sed "s/^/   /"'
done
