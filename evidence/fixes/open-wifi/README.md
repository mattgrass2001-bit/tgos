# A Wi-Fi network without a password (E-389; D-262; KI-310)

2026-12-22, for the version after 0.1.10.

## What was found

The firewall's usual zone is Fedora's `FedoraWorkstation`. It lets every other computer in from port 1025 up, over TCP and UDP, on every network the PC joins. At home that is right for a gaming PC. In a hotel, a café or a train the Wi-Fi often has no password, and strangers
reach whatever waits on the PC: a game that hosts, Steam, KDE Connect, a program under development. [E-384](../open-ports/README.md) had closed the one program of the base that answered them, and left this open.

## What was done

`image/files/usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi`. NetworkManager runs it as root when a network has its address, and waits for it before it calls the network ready. The script changes the zone at the firewall, and then tells NetworkManager (`nmcli device modify`), which gives a connection's zone out again whenever firewalld loads its settings again. The saved network stays as it is.

| The network | The firewall's zone |
|---|---|
| Wi-Fi without a password (no key at all) | `public`: nobody gets in but to `sshd` (off in the base), names of devices (mDNS) and DHCPv6 |
| Wi-Fi with encryption and without a password (OWE, "Enhanced Open") | `public` |
| Wi-Fi with a password, WEP's old one too, or a company's sign-in | as before |
| A network whose zone the PC's owner has set | the PC owner's |
| The PC as a hotspot | NetworkManager's own, `nm-shared` |
| Every network, if the PC's owner has changed the firewall's usual zone, or uses another firewall | as before |

`image/build/build.sh`, step 6g, stops when the base has another usual zone, no zone `public`, or does not start NetworkManager's scripts.

## Seen

| What | Level | How |
|---|---|---|
| The script with stand-ins for `nmcli` and `busctl`: each row of the table, other events, a network that is gone, a firewall and a NetworkManager that say no, a PC without firewalld; and the build's step | UNIT | `tests/test_open_wifi.py` |
| What `nmcli` says about such networks when a setting is not there; `nmcli device modify` changes the zone of the connection and not of the saved network | UNIT, NetworkManager 1.46 of Ubuntu, not the base's | by hand |
| That a zone given in this way is asked for again after a reload, that DHCP is not started again by it, and that it is allowed while the script runs | read, not run | `src/core/devices/nm-device.c` of 1.58.1, the base's version |
| A whole PC with two simulated radios (`mac80211_hwsim`), one of them an access point in a network namespace of its own | VIRTUAL: 14 of 14 checks with a developer build ([output](vm/this-build.txt)); the published 0.1.9 fails 4 of them ([output](vm/published-0.1.9.txt)) | the VM case `a-wifi-network-without-a-password` |
| The same PC with a saved network at home and an open one with the same name (E-740) | VIRTUAL: [output](../../together/vm/an-open-network-with-the-name-of-the-one-at-home.txt) | the VM case `an-open-network-with-the-name-of-the-one-at-home` |

Not shown: a real Wi-Fi card and a real access point; a hotel's sign-in page; IPv6 and UDP from the other computer; how System Settings shows the zone.

## What stays open

- From the moment the PC joins the network until it has an address and the script has run, the usual zone holds. This is the whole wait for the network's DHCP, seconds as a rule. NetworkManager runs no script earlier. A computer nearby can use IPv6's own local addresses in that time. If the script fails, the usual zone stays; the journal then
  has a line of `nm-dispatcher`.
- Each time `firewalld` loads its settings again (`firewall-cmd --reload`), the usual zone holds for a moment: about 30 to 75 ms in a VM. While `firewalld` itself is started again there is no firewall at all for a part of a second, on every network and with every zone, and then the usual zone for a moment. A connection that somebody makes in such a moment stays. Nothing in TGOS does either by itself. [More](#later-the-moment-while-the-firewall-loads-its-settings-again-e-742).
- `firewall-cmd --runtime-to-permanent` writes the zone `public` into the network's file (reported by a review that ran it with Fedora's NetworkManager and firewalld; no log was kept).
- When the PC goes from such a network to another one on the same card while the script is still busy, the other network can get `public` until the next connection: games at home are not found then. Nothing is opened by it (UNIT, with stand-ins; not seen with the real NetworkManager).
- Whoever changes the zone or "metered connection" of the network in its settings while connected gives it the usual zone again until the next connection, unless they chose another one (tried with 1.46).
- A Wi-Fi with one password for all guests, a cable in a hotel, and a phone network keep the usual zone. The PC cannot tell them from home.
- A program of the PC's owner can choose a zone for a network by itself: NetworkManager asks for no password for that ([D-239](../../../docs/decisions.md#d-239)).

## Later: the firewall starts again while the PC joins (E-725)

The script asked `firewalld` for the usual zone and ended without an answer. When `firewalld` was starting again or was off for a moment, NetworkManager was never told, and gave the network the usual zone for the whole connection once `firewalld` was back. Now the script reads the usual zone in `/etc/firewalld/firewalld.conf` when it gets no answer,
and tells NetworkManager also when the firewall does not take the change. UNIT, with stand-ins (`tests/test_open_wifi.py`). Not shown: the real NetworkManager at a restart of `firewalld`, and whether SELinux lets a script of NetworkManager read that file.

## Later: the moment while the firewall loads its settings again (E-742)

Until 2026-12-24 this page and [D-262](../../../docs/decisions.md#d-262) said that the zone holds also when `firewalld` loads its settings again. It does afterwards. The older VM case looked three seconds later. A new one, in which another computer knocks a hundred times a second all the while,
found the moment in between: at each of three reloads five or six knocks in a row reached port 5000, the last one 10 ms before `firewall-cmd --reload` ended ([output](vm/two-networks.txt), VIRTUAL; the case asked for no such moment at all then, so it ends with "FAIL"). In its later runs it was three to seven knocks.

**Why.** While `firewalld` loads its settings, it asks NetworkManager for the zone in the *saved* network, finds none there, and lets the traffic in (`reload` in its `core/fw.py`). TGOS had told NetworkManager the zone for the connection alone. NetworkManager gives it out again when `firewalld` says that it is done.

**What we tried.** To tell NetworkManager the zone in the saved network, in memory and not in its file (`nmcli connection modify --temporary`). A review ran that with the real NetworkManager 1.58.1 and `firewalld` 2.5.2 before it went anywhere, and it does not close the moment: `firewalld` 2.5.2 looks for a name that does not exist (`NM_VOLATILE` in `core/fw_nm.py`; it is
`VOLATILE`), takes the way for a NetworkManager from before 1.12, and passes over every network that has a change in memory. A whole PC said the same ([output](vm/two-networks-zone-in-memory.txt), VIRTUAL; the build `dev-g93a2fdd` with the changed script over it, which the output does not say). We repeated the measurement in [namespaces](bench/start.sh), with a cable in place of the radio, a fixed address and a packet every millisecond ([output](bench/moments.txt), UNIT):

| How long port 5000 was open, in ms | At the first connection | At 5 reloads | At 3 later connections | While `firewalld` is started again (port 100 too, which no zone opens) |
|---|---|---|---|---|
| As it is | 123 | 169 to 200 each | 108 to 117 each | 647 (445) |
| The zone in memory | 108 | 147 to 183 each | never | 600 (408) |
| The zone in memory, and `firewalld`'s word corrected | 111 | never | never | 481 (317) |
| As it is, and `firewalld`'s word corrected | 106 | 130 to 200 each | 108 to 116 each | 532 (380) |

The last column is not about the zone: `firewalld` takes all its rules back when it ends (`stop` in `core/fw.py`), so until it is back nothing is closed.

**What we decided:** the script stays as it is ([D-262](../../../docs/decisions.md#d-262)). The first connection has such a moment in every variant, so whoever waits for one gets one. A change in memory brings trouble of its own: when the network at home had no password and its owner gives it one, as our own help page advises, the zone `public` is saved with it for good
(the line `its file:` in the second and third part of the output). And the third row needs a changed file of the base. The moments at a connection and at a reload would be gone if the usual zone were `public` and the script gave `FedoraWorkstation` to every other network; the one while `firewalld` is started again would stay. That is another design, with other faults to look for.

## Review

A reviewer who did not write the change read it, NetworkManager's source of the same version, and the tests, and planted faults. What it found, and what was done:

- **`firewall-cmd --reload` gave the network the usual zone again**, because NetworkManager hands out the zones that it knows. The script tells NetworkManager now, and the VM case reloads the firewall. (It looks three seconds later; [what happens before that](#later-the-moment-while-the-firewall-loads-its-settings-again-e-742).)
- The usual zone holds during the whole wait for an address, not "a moment". The text above says so.
- Three planted faults went unnoticed (another card than `wlan0`, the language of `nmcli`'s words, the zone in the message). The tests notice them now, and so for the new line.

Later the whole test suite found what the review had not: `build.sh` would have installed the script without the right to run, and NetworkManager passes over such a script. It gives `dispatcher.d` that right now, and step 6g stops a build without it.
