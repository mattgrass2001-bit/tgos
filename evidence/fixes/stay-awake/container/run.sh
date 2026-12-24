#!/bin/bash
# As root in the overlay: a system bus with the stand-in, then a session as uid 1000 that runs $1
echo 'lab:x:1000:1000::/home/lab:/bin/bash' >>/etc/passwd; echo 'lab:x:1000:' >>/etc/group; mkdir -p /home/lab /var/home/lab 2>/dev/null; H=/tmp/home; mkdir $H; chown 1000:1000 $H
dbus-daemon --config-file=/lab/system.conf --nofork --nopidfile &
sleep 1; python3 /lab/login1.py >/tmp/login1.log 2>&1 & sleep 1
export HOME=$H XDG_RUNTIME_DIR=/run/user/1000 XDG_SESSION_ID=c1 XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_SESSION_TYPE=wayland LANG=C.UTF-8
setpriv --reuid=1000 --regid=1000 --clear-groups dbus-run-session -- bash /lab/"$1"
echo "--- logind:"; cat /tmp/login1.log
