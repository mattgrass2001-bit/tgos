# wpa_supplicant and avahi-daemon keep only the rights they use (E-607, D-306, KI-352)

2026-12-23, for the version after 0.1.10.

## Why

Two programs of root run at every start and read what strangers send.

- `wpa_supplicant` reads the frames of every radio nearby, before any password was checked. It ran as root with all 41 rights. In June 2026 its makers [published](https://w1.fi/security/2026-1/) that such frames could damage the memory of version 2.11, without a password and without anything that the person does. The base has 2.12.1, where that is repaired. A flaw of this kind can be found again.
- `avahi-daemon` finds printers and other devices, and reads what every computer of the network sends. It gives root's rights up itself after its start. Nothing else limited it.

SELinux keeps both in domains of their own, which stay as they are. The domain of `wpa_supplicant` is that of NetworkManager, and allows much that `wpa_supplicant` never does. The makers of NetworkManager and BlueZ set limits in their units; those of these two do not, and neither does Fedora.

## What was done

A file `20-tgos-sandbox.conf` beside each unit. What each program needs was read in its source ([wpa_supplicant 2.12.1](https://w1.fi/releases/), [avahi 0.8](https://github.com/avahi/avahi)) and in the names that the base's binary holds, and compared with what NixOS sets for them. [D-306](../../../docs/decisions.md#d-306) says what they keep, and why two of NixOS's settings are left out.

## Seen

| What | Level | How |
|---|---|---|
| The PC joins Wi-Fi networks: without a password, WPA2, WPA3, encryption without a password (OWE), and a company's (PEAP, TTLS, and TLS with a key in a home folder that only its person may read). It is a hotspot. It joins without NetworkManager, with `wpa_cli` and a list that it saves itself. The radio goes off and on. Another computer finds the PC by its name, and the PC finds another computer and its service; files in `/etc/avahi/services`, programs that announce something, and a restart of the service work | VIRTUAL, in a [small VM](small-vm/run.py) with the base's own kernel, systemd and programs, and the kernel's two simulated radios. All 30 checks passed with the limits, and the 24 that apply passed without them | [with the limits](small-vm/tgos.txt), [without](small-vm/plain.txt) |
| What a program in the place of each may still do | the same VM; the table below | the same |
| The same with the whole image, where SELinux runs too | @@VM607@@ | |
| The build's check | UNIT, 59 tests | `tests/test_network_services.py` |

**[UNTESTED]** on a PC, with a real Wi-Fi card, with a smart card, and with Hotspot 2.0 and Wi-Fi Direct.

## What a program in the place of each may still do

The VM starts a small program as root with the limits of the unit, which tries 30 things. "yes": it worked. Otherwise the kernel's answer. The last column is the same without the limits, for `wpa_supplicant`; for `avahi-daemon` it is the same, line by line.

| What it tries | `wpa_supplicant` | `avahi-daemon` | without the limits |
|---|---|---|---|
| write in /usr | `EROFS` | `EROFS` | yes |
| write in /etc | `EROFS` | `EROFS` | yes |
| write in /var/lib | `EROFS` | `EROFS` | yes |
| write in a home folder | `EROFS` | `ENOENT` | yes |
| read a key that only its person may read | yes | `ENOENT` | yes |
| change a kernel setting | `EROFS` | `EROFS` | yes |
| change a network card's setting | yes | `EROFS` | yes |
| mount a file system | `EPERM` | `EPERM` | yes |
| make a user namespace | `EPERM` | `EPERM` | yes |
| make a mount namespace | `EPERM` | `EPERM` | yes |
| load a kernel module | `EPERM` | `EPERM` | `ENOEXEC` |
| load a BPF program | `EPERM` | `EPERM` | `EINVAL` |
| open performance counters | `EPERM` | `EPERM` | `ENOENT` |
| use io_uring | `EPERM` | `EPERM` | yes |
| use userfaultfd | `EPERM` | `EPERM` | yes |
| use the kernel's keyring | `EPERM` | `EPERM` | yes |
| open the encryption service | `EAFNOSUPPORT` | `EAFNOSUPPORT` | yes |
| open a socket to a virtual machine's host | `EAFNOSUPPORT` | `EAFNOSUPPORT` | yes |
| open a packet socket | yes | `EAFNOSUPPORT` | yes |
| open an internet socket | yes | yes | yes |
| open the kernel's log | `EACCES` | `ENOENT` | yes |
| open the keyboard | `EPERM` | `ENOENT` | yes |
| open the radio switch | yes | `ENOENT` | yes |
| make a device | `EROFS` | `EPERM` | yes |
| memory both to write and to run | `EACCES` | `EACCES` | yes |
| stop another program | yes | yes | yes |
| see another program | yes | yes | yes |
| read another program's surroundings | `EACCES` | `EACCES` | yes |
| change the PC's name | `EPERM` | `EPERM` | yes |
| act as another account | `EPERM` | yes | yes |

Without the limits 27 of the 30 worked. The other three failed because of what they tried, not for want of a right: the module and the BPF program were empty, and QEMU gives no performance counters. `avahi-daemon` gives root's account up after its start and can do less from then on; the table shows the moment before that.

`systemd-analyze security` gives `wpa_supplicant` 3.4 with the limits and 9.6 without them, `avahi-daemon` 2.9 and 9.6 (0: nothing allowed, 10: everything).

## Three traps

- **A start that works says little.** The first version left `avahi-daemon` without `CAP_DAC_OVERRIDE`. It started, and all checks but one passed. It leaves its pid file behind when it ends, in a folder that belongs to the account `avahi` by then. At the next start it could not delete that file, and stopped. After any restart of the service nothing on the network would have been found by name until the next start of the PC.
- **`wpa_cli` got no answer.** `wpa_supplicant` answers into a socket that `wpa_cli` makes in `/tmp`. A `/tmp` of its own (`PrivateTmp=`) hid that socket, and without `CAP_DAC_OVERRIDE` it may not write to the socket of somebody who is not root. NetworkManager talks to it over D-Bus, so Wi-Fi worked, and only the check without NetworkManager showed it.
- **`NoNewPrivileges=` would have made it worse.** With it Fedora's policy does not let systemd change to the program's own SELinux domain (`sesearch` finds no `nnp_transition` for `NetworkManager_t` and `avahi_t`, but one for `bluetooth_t`). The kernel then keeps the old domain, `init_t`, and says nothing. The small VM has no SELinux, so only the whole image shows the domain.

## What stays

- `wpa_supplicant` is still root's program. It may change the network, read files that only their person may read where SELinux allows it, and send signals to other programs of root where SELinux allows it.
- The kernel's own Wi-Fi code and the cards' firmware read the same frames, and `NetworkManager` reads the network's answers for the PC's address.
