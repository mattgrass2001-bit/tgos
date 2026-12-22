#!/bin/sh
# bxw.sh DIR: build only Xwayland in DIR
cd /w/$1 && meson setup b --reconfigure -Dprefix=/usr -Dbuildtype=debugoptimized -Dwerror=false $(grep -q "option('xwayland'" meson_options.txt && echo -Dxwayland=true) $(for o in docs devel-docs xorg xnest xvfb xephyr xf86bigfont; do grep -q "option('$o'" meson_options.txt meson.options 2>/dev/null && echo -D$o=false; done) >b.log 2>&1 || { tail -20 b.log; exit 1; }
ninja -C b hw/xwayland/Xwayland >>b.log 2>&1 || { tail -20 b.log; exit 1; }; echo $1 ok; grep -A6 "xwayland-cvt.c:.*warning" b.log
