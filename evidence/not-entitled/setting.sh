#!/usr/bin/env bash
# Does WINE_CPU_TOPOLOGY keep a Windows program on the fast cores, with the Proton that is installed here? (KI-752, E-1153)
#   tools/capped.sh bash evidence/not-entitled/setting.sh ".../steamapps/common/Proton - Experimental/files"
# Uses a new, empty prefix under /var/tmp and removes it again. No game, no launcher, no window, and no game's prefix is touched.
set -euo pipefail
wine_dir=$1
work=$(mktemp -d /var/tmp/tgos-cores.XXXXXX); trap 'rm -rf "$work"' EXIT
export WINEPREFIX=$work/pfx WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml,winemenubuilder.exe="
unset DISPLAY WAYLAND_DISPLAY WINE_CPU_TOPOLOGY
"$wine_dir/bin/wine" wineboot -i >/dev/null 2>&1; "$wine_dir/bin/wineserver" -w
for t in "" P 8 8:0,1,2,3,4,5,6,7; do
  if [[ -n "$t" ]]; then export WINE_CPU_TOPOLOGY=$t; fi
  echo "WINE_CPU_TOPOLOGY=${t:-(not set)}"
  "$wine_dir/bin/wine" cmd /c 'echo %NUMBER_OF_PROCESSORS%' 2>/dev/null | tr -d '\r' | sed 's/^/  processors that the program sees: /'
  "$wine_dir/bin/wine" cmd /c 'ping -n 5 127.0.0.1' >/dev/null 2>&1 &
  sleep 2
  for p in $(pgrep -x ping); do
    tr '\0' ' ' <"/proc/$p/environ" 2>/dev/null | grep -qF "$WINEPREFIX" || continue
    sed -n 's/^Cpus_allowed_list:\t/  cores that its threads may use: /p' "/proc/$p"/task/*/status | sort | uniq -c
  done
  wait; "$wine_dir/bin/wineserver" -w
done
