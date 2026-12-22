#!/bin/bash
# runs modules-check.py with --root / in a private mount namespace whose modules and modprobe.d are the image's
R=$1; shift
mkdir -p /usr/lib/modules /usr/lib/modprobe.d /etc/modprobe.d
mount --make-rprivate /
mount --bind $R/usr/lib/modules /usr/lib/modules; mount --bind $R/usr/lib/modprobe.d /usr/lib/modprobe.d; mount --bind $R/etc/modprobe.d /etc/modprobe.d
"$@"
