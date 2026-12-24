# Inside ROOT, started by start.sh.
export PATH=/usr/bin:/usr/sbin HOME=/root LANG=C
D=/usr/lib/NetworkManager/dispatcher.d/pre-up.d; mkdir -p $D
printf '#!/usr/bin/bash\nexec >>/run/script.log 2>&1\n/tmp/script "$@"; c=$?; echo "script ($1 $2) ended with $c"; exit $c\n' > $D/90-tgos-open-wifi; chmod 755 $D/90-tgos-open-wifi /tmp/script
printf '[D-BUS Service]\nName=org.freedesktop.nm_dispatcher\nExec=/usr/libexec/nm-dispatcher\n' > /tmp/svc/org.freedesktop.nm_dispatcher.service
printf '[main]\nplugins=keyfile\ndns=none\nno-auto-default=*\nauth-polkit=root-only\n[keyfile]\nunmanaged-devices=interface-name:peer*\n[device]\nmatch-device=interface-name:wl*\nmanaged=1\n' > /etc/NetworkManager/NetworkManager.conf
printf '<?xml version="1.0" encoding="utf-8"?>\n<zone><short>Fedora Workstation</short><service name="dhcpv6-client"/><service name="ssh"/><port protocol="udp" port="1025-65535"/><port protocol="tcp" port="1025-65535"/><forward/></zone>\n' > /etc/firewalld/zones/FedoraWorkstation.xml
sed -i 's/^DefaultZone=.*/DefaultZone=FedoraWorkstation/' /etc/firewalld/firewalld.conf
rpm -q NetworkManager firewalld nftables | xargs
ip link set lo up; ip link add wl0 type veth peer name peer0; ip netns add lab; ip link set peer0 netns lab
ip netns exec lab ip addr add 10.9.0.2/24 dev peer0; ip netns exec lab ip link set peer0 up
dbus-daemon --config-file=/tmp/bus.conf --nofork --nopidfile 2>/run/dbus.log & sleep 0.3
start_fw() { firewalld --nofork --nopid >>/run/firewalld.log 2>&1 & FW=$!; for i in $(seq 60); do firewall-cmd --state >/dev/null 2>&1 && break; sleep 0.2; done; }
start_fw
NetworkManager --no-daemon >>/run/nm.log 2>&1 & NM=$!; for i in $(seq 60); do nmcli -t general status >/dev/null 2>&1 && break; sleep 0.2; done; sleep 0.5
nmcli dev set wl0 managed yes; sleep 0.5
zone() { firewall-cmd --get-zone-of-interface=wl0 2>&1; }

cat >/tmp/heard.py <<'P'
import select, socket, sys, time
ports, end = {}, time.time() + float(sys.argv[1])
for port in (5000, 100):                                        # the usual zone lets everybody in at 5000, and no zone at 100
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", port)); ports[s] = port, []
while time.time() < end:
    for s in select.select(ports, [], [], 0.2)[0]:
        s.recvfrom(100); t, runs = time.time(), ports[s][1]
        if runs and t - runs[-1][1] < 0.05: runs[-1][1] = t
        else: runs.append([t, t])
for port, runs in ports.values(): print(f"  port {port} was open {len(runs)} times, in ms: {[round((b - a) * 1000) for a, b in runs]}")
P
cat >/tmp/knock.py <<'P'
import socket, sys, time
end = time.time() + float(sys.argv[1])
while time.time() < end:                                        # a new port of its own for each packet, so that the firewall judges each one
    for port in (5000, 100):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try: s.sendto(b"x", ("10.9.0.1", port))
        except OSError: pass
        s.close()
    time.sleep(0.001)
P
knocks() { python3 /tmp/heard.py $1 & HEARD=$!; sleep 0.3; ip netns exec lab python3 /tmp/knock.py $1 & sleep 0.5; }

nmcli con add type ethernet ifname wl0 con-name A autoconnect no ipv4.method manual ipv4.addresses 10.9.0.1/24 ipv6.method disabled >/dev/null
echo "joined for the first time"; knocks 3; nmcli --wait 20 con up A >/dev/null; wait $HEARD; echo "  the zone: $(zone)"
echo "the firewall loads its settings again, 5 times"; knocks 11; for i in 1 2 3 4 5; do firewall-cmd --reload >/dev/null; sleep 1.2; done; wait $HEARD
echo "left and joined again, 3 times"; knocks 8; for i in 1 2 3; do nmcli con down A >/dev/null; sleep 0.3; nmcli --wait 20 con up A >/dev/null; sleep 0.5; done; wait $HEARD
echo "firewalld itself is started again"; knocks 6; kill $FW; wait $FW 2>/dev/null; start_fw; sleep 0.5; wait $HEARD; echo "  the zone: $(zone)"
echo "the network gets a password, by hand, and is saved"; nmcli con add type wifi ifname '*' con-name W ssid W autoconnect no >/dev/null
grep -q -- --temporary /tmp/script && nmcli con mod --temporary W connection.zone public; nmcli con mod W wifi-sec.key-mgmt wpa-psk wifi-sec.psk 12345678; echo "  its file: $(grep -E '^(zone|key-mgmt)=' /etc/NetworkManager/system-connections/W.nmconnection | xargs)"
kill $NM $FW 2>/dev/null; sleep 0.3
