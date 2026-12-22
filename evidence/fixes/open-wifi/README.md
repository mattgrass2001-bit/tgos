# A Wi-Fi network without a password (E-389; D-262; KI-310)

2026-12-22, for the version after 0.1.10.

## What was found

The firewall's usual zone is Fedora's `FedoraWorkstation`. It lets every other computer in from port 1025 up, over TCP and UDP, on every network the PC joins. At home that is right for a gaming PC. In a hotel, a café or a train the Wi-Fi often has no password, and strangers
reach whatever waits on the PC: a game that hosts, Steam, KDE Connect, a program under development. [E-384](../open-ports/README.md) had closed the one program of the base that answered them, and left this open.

## What was done

`image/files/usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi`. NetworkManager runs it as root when a network has its address, and waits for it before it calls the network ready.

| The network | The firewall's zone |
|---|---|
| Wi-Fi without a password (no key at all) | `public`: nobody gets in but to `sshd` (off in the base), names of devices (mDNS) and DHCPv6 |
| Wi-Fi with encryption and without a password (OWE, "Enhanced Open") | `public` |
| Wi-Fi with a password, WEP's old one too, or a company's sign-in | as before |
| A network whose zone the owner has set | the owner's |
| The PC as a hotspot | NetworkManager's own, `nm-shared` |
| Every network, if the owner has changed the firewall's usual zone, or uses another firewall | as before |

`image/build/build.sh`, step 6g, stops when the base has another usual zone, no zone `public`, or does not start NetworkManager's scripts.

## Seen

| What | Level | How |
|---|---|---|
| The script with stand-ins for `nmcli` and `busctl`: each row of the table, other events, a network that is gone, a firewall that says no, a PC without firewalld; and the build's step | UNIT | `tests/test_open_wifi.py` |
| What `nmcli` says about such networks when a setting is not there | UNIT, NetworkManager 1.46 of Ubuntu, not the base's | by hand |
| A whole PC with two simulated radios (`mac80211_hwsim`), one of them an access point in a network namespace of its own | @@SEEN389@@ | the VM case `a-wifi-network-without-a-password` |

Not shown: a real Wi-Fi card and a real access point; a hotel's sign-in page; IPv6 and UDP from the other computer; how System Settings shows the zone.

## What stays open

- Between the address and the script's end, a moment, the usual zone holds. So it does if the script fails; the journal then has a line of `nm-dispatcher`.
- When firewalld is started again while the PC is connected, NetworkManager gives it the usual zone again, until the next connection. **[UNTESTED]**
- A Wi-Fi with one password for all guests, a cable in a hotel, and a phone network keep the usual zone. The PC cannot tell them from home.
- A program of the owner can choose a zone for a network by itself: NetworkManager asks for no password for that ([D-239](../../../docs/decisions.md#d-239)).

## Review

@@REVIEW389@@
