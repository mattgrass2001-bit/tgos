#!/bin/bash
# The TGOS 0.1.1 image's own systemd-import-generator with systemd.pull= on the (protected) command line. Read-only container,
# no network; SYSTEMD_PROC_CMDLINE is systemd's test hook for the /proc/cmdline text. Nothing is downloaded or started.
LINE="$(sed -n 2p /srv/tgos-lab/repo/tests/vectors/tgos-dev-protected/runtime.txt) $1"
podman run --rm --pull=never --network=none --read-only --tmpfs /tmp -e SYSTEMD_PROC_CMDLINE="$LINE" -e SYSTEMD_LOG_LEVEL=info \
  -e SYSTEMD_LOG_TARGET=console localhost/tgos:dev2 bash -c '
  mkdir -p /tmp/{n,e,l}; rpm -qf /usr/lib/systemd/system-generators/systemd-import-generator
  /usr/lib/systemd/system-generators/systemd-import-generator /tmp/n /tmp/e /tmp/l; echo "generator exit status $?"
  (cd /tmp/n && find . -type f -o -type l | sort; for f in $(find . -type f); do echo "--- $f"; cat $f; done)
  echo "--- enabled in the image:"; ls /etc/systemd/system/sysinit.target.wants | grep -E "sysext|confext"; ls /usr/lib/systemd/system/sysinit.target.wants | grep imports'
