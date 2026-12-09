#!/usr/bin/bash
# Skeptic (image lens, round 3): extra read-only facts from the REAL 0.1.1 images for IMG-1/IMG-2/IMG-3.
#   podman run --rm --pull=never --network=none -v <this dir>:/ev:ro <image> bash /ev/sk_image_facts.sh
set -u
echo "== image: $(. /usr/lib/os-release; echo "$PRETTY_NAME / VERSION=$VERSION"); systemd $(rpm -q --qf '%{VERSION}-%{RELEASE}' systemd)"
echo
echo "== sha256 of the TGOS protected-mode files in the image (compare with the repo's image/files/...)"
sha256sum /usr/libexec/tgos/tgos-protected-hardening /usr/libexec/tgos/tgos-protected-sysctl \
  /usr/lib/systemd/system/tgos-protected-hardening.service /usr/lib/systemd/system/tgos-protected-sysctl.service \
  /usr/lib/systemd/system/tgos-protected-selftest.service | sed 's|  | |' | cut -c1-16,65-
echo "== sha256 of the tgos package code the image runs (/usr/lib/tgos/src)"
for f in tgos/__init__.py tgos/policy/cmdline.py tgos/policy/checks.py tgos/status/collectors.py tgos/cli.py tgos/agent/agent.py; do
  printf '%s %s\n' "$(sha256sum /usr/lib/tgos/src/$f 2>/dev/null | cut -c1-16)" "$f"; done
grep -h '__version__' /usr/lib/tgos/src/tgos/__init__.py
echo
echo "== IMG-1: does anything outside the hardening unit give PID 1 a reduced bounding set? (CapabilityBoundingSet= in system.conf[.d])"
grep -rnsH 'CapabilityBoundingSet' /usr/lib/systemd/system.conf /usr/lib/systemd/system.conf.d /etc/systemd/system.conf /etc/systemd/system.conf.d \
  /usr/local/lib/systemd/system.conf.d 2>/dev/null || echo "(none: without tgos-protected-hardening, PID 1 keeps its full bounding set incl. CAP_SYS_RAWIO)"
echo "== IMG-1: other units that start the hardening script or the selftest"
grep -rlsE 'tgos-protected-hardening|tgos-protected-selftest' /usr/lib/systemd /etc/systemd 2>/dev/null | sort
echo
echo "== IMG-2: owner of the sysctl.d file that lowers ptrace_scope, and its content"
rpm -qf /usr/lib/sysctl.d/10-default-yama-scope.conf 2>&1; grep -v '^#' /usr/lib/sysctl.d/10-default-yama-scope.conf | grep -v '^$'
echo "== IMG-2: systemd-sysctl.service as shipped (ExecStart, conditions)"
grep -vE '^#|^$' /usr/lib/systemd/system/systemd-sysctl.service
echo "== IMG-2: other just recipes around the 99-panic sysctl (do they restart systemd-sysctl?)"
sed -n '488,512p' /usr/share/ublue-os/just/80-bazzite.just
echo "== IMG-2: anything that re-runs tgos-protected-sysctl (PartOf/BindsTo/Upholds/OnSuccess/path units)?"
grep -rlsE 'tgos-protected-sysctl' /usr/lib/systemd /etc/systemd /usr/lib/udev 2>/dev/null | sort
echo
echo "== IMG-3: the protected-sysctl unit's sandbox (what stays writable)"
grep -nE '^(ProtectSystem|ProtectHome|PrivateTmp|PrivateDevices|ProtectKernelTunables|ProtectKernelModules|ProtectControlGroups|ReadWritePaths|ReadOnlyPaths|InaccessiblePaths|CapabilityBoundingSet|NoNewPrivileges|User)=' /usr/lib/systemd/system/tgos-protected-sysctl.service
