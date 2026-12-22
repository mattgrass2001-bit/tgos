# Test harness (E-290), run inside the unpacked base: starts wireplumber-user.sh as an ordinary user with a session bus.
mkdir -p /run/user/1000 /tmp/h; chown 1000:1000 /run/user/1000 /tmp/h
exec setpriv --reuid 1000 --regid 1000 --clear-groups env -i PATH=/usr/bin HOME=/tmp/h XDG_RUNTIME_DIR=/run/user/1000 LC_ALL=C.UTF-8 dbus-run-session -- bash /wptest/wireplumber-user.sh
