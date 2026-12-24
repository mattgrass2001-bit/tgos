#!/usr/bin/bash
# How long a network without a password is open to others: the real NetworkManager and firewalld in namespaces of their own, with a veth pair in place of the radio (E-742, ../README.md). As root:
#   unshare -mnp --fork bash start.sh ROOT [memory] [word]
# ROOT is a folder with Fedora 45, NetworkManager, firewalld, nftables, iproute and dbus-daemon. "memory": the zone goes into the saved network, in memory (tried, not taken).
# "word": the misspelled name in firewalld's core/fw_nm.py is corrected. It writes a few files into ROOT (the script, the zone, the two programs' settings).
set -eu
R=$(realpath "$1"); shift
HERE=$(dirname "$(realpath "$0")")
mount --make-rprivate /; mount --bind "$R" "$R"
mount -t proc proc "$R/proc"; mount --rbind /dev "$R/dev"; mount -r -t sysfs sysfs "$R/sys"
for x in run tmp var/lib/NetworkManager etc/NetworkManager/system-connections; do mkdir -p "$R/$x"; mount -t tmpfs t "$R/$x"; done
mkdir -p "$R/run/dbus" "$R/tmp/svc"
cp "$HERE/bus.conf" "$HERE/inner.sh" "$R/tmp/"
sed 's/== 802-11-wireless \]\]/== 802-3-ethernet ]]/' "$HERE/../../../../image/files/usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi" > "$R/tmp/script"     # its only change: there is no radio here
[[ " $* " != *" memory "* ]] || sed -i 's/^nmcli --wait 10 device modify "$1" connection.zone public/nmcli connection modify --temporary uuid "$CONNECTION_UUID" connection.zone public/' "$R/tmp/script"
[[ " $* " != *" word "* ]] || for f in "$R"/usr/lib/python3*/site-packages/firewall/core/fw_nm.py; do sed 's/SettingsConnectionFlags.NM_VOLATILE/SettingsConnectionFlags.VOLATILE/' "$f" > "$R/tmp/fw_nm.py"; mount --bind "$R/tmp/fw_nm.py" "$f"; done
echo "=== $(grep -c -- --temporary "$R/tmp/script") line that tells it in memory, $(cat "$R"/usr/lib/python3*/site-packages/firewall/core/fw_nm.py | grep -c 'Flags\.VOLATILE') corrected words"
exec chroot "$R" /usr/bin/bash /tmp/inner.sh
