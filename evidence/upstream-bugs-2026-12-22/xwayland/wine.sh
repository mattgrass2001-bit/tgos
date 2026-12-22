#!/bin/bash
# wine.sh: the same Windows program (winmodes.c) under Wine, on the unpatched and the patched Xwayland. $WINEPREFIX must exist.
export WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" HOME=/root WINEPREFIX=${WINEPREFIX:-/tmp/wp}
for m in "3840 2160 240000" "5120 2160 240084" "3840 2160 360000" "3840 2160 480000"; do for v in old new; do
echo "$m mHz, Xwayland $v: $(XWAYLAND=/w/xs-$v/b/hw/xwayland/Xwayland timeout 40 /w/t/xw.sh $m sh -c 'timeout 18 wine /w/t/winmodes.exe 2>/dev/null; timeout 3 wineserver -k' 2>/dev/null | tr -d '\r' | grep current)"; done; done
