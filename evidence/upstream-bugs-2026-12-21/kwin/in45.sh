#!/bin/bash
# run a command inside the Fedora 45 tree, with /proc, /dev, /sys and a private mount namespace
W=$(dirname "$(readlink -f "$0")"); R=$W/f45
exec unshare -m bash -c '
W=$1; R=$W/f45; shift
mount --make-rprivate /
mount -t proc proc $R/proc; mount --rbind /dev $R/dev; mount -t tmpfs tmpfs $R/run; mount -t tmpfs tmpfs $R/tmp; mount -t sysfs sysfs $R/sys 2>/dev/null
mkdir -p $R/work; mount --bind $W $R/work
exec chroot $R /usr/bin/env -i HOME=/root PATH=/usr/bin:/usr/sbin TERM=dumb LANG=C.UTF-8 https_proxy=$HTTPS_PROXY HTTPS_PROXY=$HTTPS_PROXY SSL_CERT_FILE=/root/ca.pem CURL_CA_BUNDLE=/root/ca.pem '"\"\$@\""' ' _ "$W" "$@"
