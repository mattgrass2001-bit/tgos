#!/bin/bash
# cvt.sh XWAYLAND-CVT.C...: compiles the real file with stubs (cvt-harness.c) and runs it over 21 sizes and 56,028 modes from 1 to 2500 Hz,
# then over sizes whose refresh rate is not known (0). The second build stops at the first conversion that C does not define.
D=$(dirname "$(readlink -f "$0")"); for f; do t=$(mktemp -d); touch $t/randrstr.h $t/xwayland-cvt.h $t/xwayland-config.h; cp "$f" $t/cvt.c
for o in "" "-fsanitize=undefined,float-cast-overflow -fsanitize-trap=all"; do gcc -O1 -w $o -I$t -DSRC="\"$t/cvt.c\"" -o $t/h$((n++%2)) $D/cvt-harness.c $(pkg-config --cflags --libs libxcvt) -lm || exit 1; done
echo "== $f"; $t/h0 | grep -v "^ZERO\|^WRONG"; $t/h1 >/dev/null 2>&1 && echo "undefined conversions: none" || echo "undefined conversions: yes, the checking build stops"; rm -rf $t; done
