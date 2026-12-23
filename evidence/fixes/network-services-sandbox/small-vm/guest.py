"""Wi-Fi networks of every usual kind, a hotspot, the radio switch, names and services on the network, and what is still open to a program in the place of wpa_supplicant and avahi-daemon.

    sudo python3 -I guest.py [WORD ...]          in a VM only: it loads the kernel's simulated radios and changes the network's settings

It runs in the small VM of run.py and in a whole PC of the lab (lab/edge-cases.py), with probe.py and the program `hostapd` beside it. Words, also on the kernel line as `lab.WORD`: `plain` leaves TGOS's limits
out, as in the base: the control. `no-radio` leaves the Wi-Fi networks out, `no-network` the names and services."""
import base64
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORDS = set(sys.argv[1:]) | {word[4:] for word in Path("/proc/cmdline").read_text().split() if word.startswith("lab.")}
PLAIN, SELINUX = "plain" in WORDS, Path("/sys/fs/selinux/enforce").exists()
UNITS = {"wpa_supplicant": "NetworkManager_t", "avahi-daemon": "avahi_t"}      # with the SELinux domain of each
CERTS = "/var/home/lab/.cert"                                                    # the folder in a home that Fedora's policy lets the network's programs read
PSK, SAE, OWE, EAP = "wpa_key_mgmt=WPA-PSK wpa_passphrase=lab-password", "wpa_key_mgmt=SAE wpa_passphrase=lab-password ieee80211w=2", "wpa_key_mgmt=OWE ieee80211w=2", \
    "wpa_key_mgmt=WPA-EAP ieee8021x=1 eap_server=1 eap_user_file=/run/lab/users ca_cert=/run/lab/ca.pem server_cert=/run/lab/server.pem private_key=/run/lab/server.key"
RSN = "wpa=2 rsn_pairwise=CCMP "
COMPANY = f"wifi-sec.key-mgmt wpa-eap 802-1x.ca-cert {CERTS}/ca.pem 802-1x.identity"
NETWORKS = {"no password": ("", ""), "a password (WPA2)": (RSN + PSK, "wifi-sec.key-mgmt wpa-psk wifi-sec.psk lab-password"), "a password (WPA3)": (RSN + SAE, "wifi-sec.key-mgmt sae wifi-sec.psk lab-password"),
            "encryption without a password": (RSN + OWE, "wifi-sec.key-mgmt owe"),
            "a company's accounts (PEAP)": (RSN + EAP, f"{COMPANY} person 802-1x.eap peap 802-1x.phase2-auth mschapv2 802-1x.password lab-password"),
            "a company's accounts (TTLS)": (RSN + EAP, f"{COMPANY} person 802-1x.eap ttls 802-1x.phase2-auth mschapv2 802-1x.password lab-password"),
            "a certificate from the person's home folder (TLS)": (RSN + EAP, f"{COMPANY} person.lab 802-1x.eap tls 802-1x.client-cert {CERTS}/person.pem 802-1x.private-key {CERTS}/person.key 802-1x.private-key-password-flags 4")}
# What probe.py may still do in the place of each, and nothing else
MAY = {"wpa_supplicant": {"read a key that only its person may read", "change a network card's setting", "open a packet socket", "open an internet socket", "open the radio switch", "stop another program",
                          "see another program", "ask systemd to start a program"},
       "avahi-daemon": {"open an internet socket", "stop another program", "see another program", "act as another account", "ask systemd to start a program"}}
bad = 0


def out(command: str, limit: int = 90) -> str:
    try:
        return subprocess.run(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=limit).stdout.strip()
    except subprocess.TimeoutExpired as e:
        return f"no end after {limit} s: {(e.stdout or b'').decode()}"


def check(good: object, text: str) -> bool:
    global bad
    bad += not good
    print("ok  " if good else "BAD ", text, flush=True)
    return bool(good)


def certificates(to: Path) -> None:
    """A company network's own authority, its server's and one person's certificate, new for each run."""
    say = lambda words: subprocess.run(["openssl", *words.split(" ")], cwd=to, check=True, stderr=subprocess.DEVNULL)
    say("req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.pem -days 30 -subj /CN=lab-authority")
    for name in ("server", "person"):
        say(f"req -newkey rsa:2048 -nodes -keyout {name}.key -out {name}.csr -subj /CN={name}.lab")
        say(f"x509 -req -in {name}.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 30 -out {name}.pem")
    (to / "users").write_text('"person.lab" TLS\n"person" PEAP,TTLS\n"person" MSCHAPV2,TTLS-MSCHAPV2 "lab-password" [2]\n')


def access_point(name: str, words: str, other: str) -> None:
    lines = [f"interface={other}", "driver=nl80211", f"ssid={name}", "hw_mode=g", "channel=1", *words.split()]
    Path(f"/run/{name}.conf").write_text("\n".join(lines) + "\n")
    # Again when the card is still busy with what it did before; the check that follows says when there was no access point at all.
    print(out(f"for i in 1 2 3 4 5; do ip netns exec lab {HERE}/hostapd -B -P /run/ap.pid -f /run/ap.log /run/{name}.conf >/run/ap.out && break; sleep 2; done; grep -v 'AP-ENABLED\\|UNINITIALIZED->ENABLED' /run/ap.out"), end="", flush=True)


def by_hand(own: str, other: str) -> None:
    """For who uses wpa_supplicant without NetworkManager: a card in /etc/sysconfig/wpa_supplicant, a network in its own file, `wpa_cli`, and a list that it saves itself."""
    access_point("hand", RSN + PSK, other)
    settings, networks = Path("/etc/sysconfig/wpa_supplicant"), Path("/etc/wpa_supplicant/wpa_supplicant.conf")
    before = settings.read_text(), networks.read_text()
    settings.write_text(before[0] + f'INTERFACES="-i{own}"\nDRIVERS="-Dnl80211"\n')
    networks.write_text(before[1] + 'update_config=1\nnetwork={\nssid="hand"\npsk="lab-password"\n}\n')
    said = out(f"nmcli dev set {own} managed no; sleep 1; systemctl restart wpa_supplicant; for i in $(seq 40); do wpa_cli -i {own} status | grep -q wpa_state=COMPLETED && break; sleep 1; done; wpa_cli -i {own} status; wpa_cli -i {own} set_network 0 priority 7; wpa_cli -i {own} save_config; stat -c '%U %G' /run/wpa_supplicant")
    saved = "priority=7" in networks.read_text()
    if not check("wpa_state=COMPLETED" in said and said.endswith("root wheel"), "without NetworkManager: joined from its own file, and asked with `wpa_cli`"):
        print(said[-900:])
    check(saved != SELINUX, "it saves its own list" if not SELINUX else "it does not save its own list, which Fedora's SELinux policy refuses, with these limits and without them")
    said = out(f"setpriv --reuid 1000 --regid 1000 --groups wheel wpa_cli -i {own} status")
    check("wpa_state=COMPLETED" in said, f"somebody of the group wheel asks it without root: {'' if 'COMPLETED' in said else said[-300:]}")
    settings.write_text(before[0])
    networks.write_text(before[1])
    out(f"systemctl restart wpa_supplicant; kill $(cat /run/ap.pid); sleep 1; nmcli dev set {own} managed yes; sleep 3")


def wifi(own: str, other: str) -> None:
    for number, (kind, (there, here)) in enumerate(NETWORKS.items()):
        name = f"lab{number}"
        access_point(name, there, other)
        out(f"nmcli con add type wifi ifname {own} con-name {name} ssid {name} autoconnect no ipv4.method manual ipv4.addresses 10.88.0.1/24 ipv6.method disabled {here}")
        said = out(f"for i in 1 2 3; do nmcli dev wifi rescan ifname {own} ssid {name}; sleep 2; nmcli --wait 40 con up {name} 2>&1 && break; done")
        reached = out("ping -c 2 -W 3 10.88.0.2")
        if not check("successfully activated" in said and " 0% packet loss" in reached, f"the PC joins a network with {kind}, and packets come back"):
            print(said[-600:], reached[-300:], out("tail -n 8 /run/ap.log"), out("journalctl -b -o cat --no-pager -u NetworkManager -u wpa_supplicant | tail -12"), flush=True)
        out(f"nmcli con down {name}; nmcli con delete {name}; kill $(cat /run/ap.pid); sleep 1")
    out(f"nmcli con add type wifi ifname {own} con-name spot mode ap ssid spot autoconnect no ipv4.method manual ipv4.addresses 10.88.0.1/24 ipv6.method disabled wifi-sec.key-mgmt wpa-psk wifi-sec.psk lab-password")
    up = out("nmcli --wait 40 con up spot")
    Path("/run/guest.conf").write_text('network={\nssid="spot"\npsk="lab-password"\nkey_mgmt=WPA-PSK\n}\n')
    out(f"ip netns exec lab wpa_supplicant -B -D nl80211 -i {other} -c /run/guest.conf -P /run/guest.pid; sleep 8; ip -n lab addr add 10.88.0.2/24 dev {other}")
    check("successfully activated" in up and " 0% packet loss" in out("ping -c 2 -W 3 10.88.0.2"), f"the PC is a hotspot, and another one joins it {'' if 'success' in up else up[-300:]}")
    out("nmcli con down spot; nmcli con delete spot; kill $(cat /run/guest.pid); sleep 2")               # the next access point needs the card for itself
    by_hand(own, other)
    out("nmcli radio wifi off; sleep 2")
    off = out(f"nmcli -g GENERAL.STATE dev show {own}")
    out("nmcli radio wifi on; sleep 3")
    check("unavailable" in off and "disconnected" in (on := out(f"nmcli -g GENERAL.STATE dev show {own}")), f"the radio goes off and on again: {off}, {on}")


# A question for a name (type A) or a service (PTR) by multicast, and an answer for one service of another computer; the least of DNS that this needs.
MDNS = r'''
import socket, struct, sys, time
name = lambda n: b"".join(bytes([len(p)]) + p.encode() for p in n.split(".")) + b"\0"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("", 5353))
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton("224.0.0.251") + socket.inet_aton("10.89.0.2")); s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("10.89.0.2"))
s.settimeout(1); there = ("224.0.0.251", 5353); end = time.time() + float(sys.argv[1]); last = 0
if sys.argv[2] == "ask":
    want = name(sys.argv[3])
    while time.time() < end:
        if time.time() - last > 2:
            last = time.time(); s.sendto(struct.pack(">6H", 0, 0, 1, 0, 0, 0) + want + struct.pack(">2H", int(sys.argv[4]), 1), there)
        try: data, who = s.recvfrom(9000)
        except TimeoutError: continue
        if who[0] == "10.89.0.1" and data[2] & 0x80 and want[:-7] in data:
            found = " ".join(socket.inet_ntoa(data[i:i + 4]) for i in range(len(data) - 3) if data[i:i + 2] == b"\x0a\x59")
            if found or sys.argv[4] != "1": print("answered", found); break          # a first answer can name only the address of IPv6
else:
    rr = lambda n, t, d: name(n) + struct.pack(">2HIH", t, 1, 120, len(d)) + d
    s.settimeout(0.5)
    while time.time() < end:
        s.sendto(struct.pack(">6H", 0, 0x8400, 0, 4, 0, 0) + rr("_lab._tcp.local", 12, name("shelf._lab._tcp.local")) + rr("shelf._lab._tcp.local", 33, struct.pack(">3H", 0, 0, 4242) + name("shelf.local")) + rr("shelf._lab._tcp.local", 16, b"\0") + rr("shelf.local", 1, socket.inet_aton("10.89.0.2")), there)
        time.sleep(1)
'''


def network() -> None:
    out("ip link add lab-a type veth peer name lab-b netns lab; nmcli dev set lab-a managed no; ip addr add 10.89.0.1/24 dev lab-a; ip link set lab-a up; ip -n lab addr add 10.89.0.2/24 dev lab-b; ip -n lab link set lab-b up; sleep 4")
    Path("/run/mdns.py").write_text(MDNS)
    there = "ip netns exec lab python3 -I /run/mdns.py"
    own = out("hostname")
    check("answered 10.89.0.1" in (said := out(f"{there} 15 ask {own}.local 1")), f"another computer finds the PC by its name: {said}")
    said = out(f"{there} 25 answer & sleep 3; avahi-browse -rpt _lab._tcp; avahi-resolve -4 -n shelf.local; wait")
    check("10.89.0.2;4242" in said and "shelf.local\t10.89.0.2" in said, f"the PC finds a service and the name of another computer: {said[-400:]}")
    Path("/etc/avahi/services/lab.service").write_text('<?xml version="1.0"?><!DOCTYPE service-group SYSTEM "avahi-service.dtd"><service-group><name>lab file</name><service><type>_labfile._tcp</type><port>4343</port></service></service-group>\n')
    out(f"{'restorecon /etc/avahi/services/lab.service; ' if SELINUX else ''}systemctl reload avahi-daemon; sleep 3")
    check("answered" in (said := out(f"{there} 15 ask _labfile._tcp.local 12")), f"after `systemctl reload` it announces a service from a new file in /etc/avahi/services: {said}")
    said = out(f"(timeout 20 avahi-publish -s 'lab program' _labprogram._tcp 4444 & sleep 4; {there} 12 ask _labprogram._tcp.local 12; wait) 2>&1")
    check("answered" in said, f"a program announces a service: {said[-300:]}")
    said = out("systemctl restart avahi-daemon; sleep 3; systemctl is-active avahi-daemon")
    check("answered 10.89.0.1" in (now := out(f"{there} 15 ask {own}.local 1")), f"and after a restart of the service: {now} ({said})")


def rights(unit: str) -> None:
    pid = out(f"systemctl show -P MainPID {unit}")
    if not check(pid != "0", f"{unit} runs"):
        return
    status = dict(line.split(":\t", 1) for line in Path(f"/proc/{pid}/status").read_text().splitlines() if ":\t" in line)
    print(f"{unit}: user {status['Uid'].split()[1]}, rights {status['CapEff']} of {status['CapBnd']}, system call filters {status['Seccomp_filters']}, NoNewPrivs {status['NoNewPrivs']}; {out(f'systemd-analyze security --no-pager {unit}.service | tail -1')}")
    check(status["NoNewPrivs"] == "0", f"{unit} runs without NoNewPrivs, which would keep it from its SELinux domain")
    if SELINUX:
        check((domain := out(f"ps -o label= -p {pid}")).split(":")[2:3] == [UNITS[unit]], f"{unit} runs in its own SELinux domain: {domain}")
    if not PLAIN:
        check(int(status["Seccomp_filters"]) > 0, f"{unit} has system call filters")


def tried(unit: str) -> None:
    """The service again with another program in it, on its own rights."""
    folder = Path(f"/run/systemd/system/{unit}.service.d")
    folder.mkdir(parents=True, exist_ok=True)
    other = out("systemctl show -P MainPID NetworkManager")
    (folder / "90-try.conf").write_text(f"[Service]\nType=oneshot\nBusName=\nRestart=no\nExecStart=\nExecStart=/usr/bin/python3 -I /run/lab/probe.py {other} {CERTS}/person.key\nStandardOutput=file:/run/tried-{unit}\nStandardError=file:/run/tried-{unit}\n")
    said = out(f"systemctl daemon-reload; systemctl restart {unit}")               # in one step: NetworkManager starts wpa_supplicant again as soon as it is gone
    lines = Path(f"/run/tried-{unit}").read_text().splitlines()
    for line in lines:
        print(f"TRIED {unit}: {line}")
    if said:
        print(said)
    can = {line.removesuffix(": yes") for line in lines if line.endswith(": yes")}
    if not PLAIN:
        check(can == MAY[unit] and len(lines) == 33, f"of {len(lines)} things that a program in the place of {unit} tried, {len(can)} worked, those that it needs: more {sorted(can - MAY[unit])}, less {sorted(MAY[unit] - can)}")


def main() -> None:
    if PLAIN:
        for unit in UNITS:
            (folder := Path(f"/etc/systemd/system/{unit}.service.d")).mkdir(parents=True, exist_ok=True)
            (folder / "20-tgos-sandbox.conf").touch()
        out("systemctl daemon-reload; systemctl restart wpa_supplicant avahi-daemon")
    Path("/run/lab").mkdir(exist_ok=True)
    certificates(Path("/run/lab"))
    Path("/run/lab/probe.py").write_bytes((HERE / "probe.py").read_bytes())         # the services do not see /var/tmp, where the lab puts it
    print(out(f"mkdir -p {CERTS} && cp /run/lab/ca.pem /run/lab/person.pem /run/lab/person.key {CERTS} && chown -R 1000:1000 /var/home/lab && chmod 700 /var/home/lab {CERTS} && chmod 600 {CERTS}/*"
              + (" && restorecon -R /var/home/lab" if SELINUX else "")), end="")
    out("ip netns add lab; ip -n lab link set lo up; modprobe mac80211_hwsim radios=2; sleep 4")
    cards = sorted(p.parent.name for p in Path("/sys/class/net").glob("*/phy80211"))
    if check(len(cards) == 2, f"two simulated radios: {cards}") and "no-radio" not in WORDS:
        own, other = cards
        print(out(f"iw phy $(cat /sys/class/net/{other}/phy80211/name) set netns name lab; ip -n lab addr add 10.88.0.2/24 dev {other}; ip -n lab link set {other} up"), end="")
        wifi(own, other)
    if "no-network" not in WORDS:
        network()
    for unit in UNITS:
        rights(unit)
    seen = {}
    for line in out("journalctl -b -o cat --no-pager -u wpa_supplicant -u avahi-daemon").splitlines():
        line = re.sub(r"([0-9a-f]{2}:){5}[0-9a-f]{2}|\b\d+\.\d+\b|\b[0-9a-f]{8,}\b|\d+", "N", line)
        seen[line] = True
    for line in seen:
        print(f"JOURNAL {line}")
    for unit in UNITS:
        tried(unit)
    print(f"checks failed: {bad}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
