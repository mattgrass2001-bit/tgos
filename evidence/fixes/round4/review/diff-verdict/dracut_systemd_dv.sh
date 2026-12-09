#!/usr/bin/bash
# diff-verdict review: how the 0.1.1 images' dracut and systemd read boot words that K-6 does not list.
# Read-only: podman run --rm --pull=never --network=none <image> (nothing built, pulled or tagged).
set -uo pipefail
for IMG in localhost/tgos:dev2 localhost/tgos-nvidia:dev; do
  run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
  echo "################ $IMG ($(podman image inspect --format '{{.Id}}' "$IMG" | cut -c1-12))"
  run sh -c 'rpm -q dracut systemd 2>/dev/null'
  echo "=== dracut: deprecated aliases (getarg ... -d <old>) of rd.break / rd.shell / rd.cmdline in the modules"
  run sh -c 'grep -rn -E "rdbreak|rdshell|-d rd_|getarg .*rd\.cmdline" /usr/lib/dracut/modules.d/*/dracut-lib.sh /usr/lib/dracut/modules.d/98dracut-systemd/*.sh /usr/lib/dracut/modules.d/99base/*.sh 2>/dev/null | head -20'
  echo "=== dracut getarg(): the -d (deprecated) handling still present"
  run sh -c 'grep -n -A3 -E "^\s+-d\)" /usr/lib/dracut/modules.d/99base/dracut-lib.sh | head -12'
  echo "=== systemd PID 1 long options (argv) - strings in the systemd binary"
  run sh -c 'strings -n 4 /usr/lib/systemd/systemd | grep -x -E "unit|confirm-spawn|crash-shell|crash-action|crash-reboot|switched-root|deserialize|default-standard-output|service-watchdogs|show-status|dump-core|log-level|log-target" | sort -u'
  run sh -c 'strings -n 4 /usr/lib/systemd/systemd | grep -F -e "Falling back to" -e "Didn'"'"'t understand option" -e "Failed to set default unit" | head -6'
done
