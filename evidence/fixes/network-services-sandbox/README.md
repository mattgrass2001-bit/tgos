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
| The PC joins Wi-Fi networks: without a password, WPA2, WPA3, encryption without a password (OWE), and a company's (PEAP, TTLS, and TLS with a key in a home folder that only its person may read). It is a hotspot. It joins without NetworkManager, with `wpa_cli` and a list that it saves itself (without SELinux; see below). The radio goes off and on. Another computer finds the PC by its name, and the PC finds another computer and its service; files in `/etc/avahi/services`, programs that announce something, and a restart of the service work | VIRTUAL, in a [small VM](small-vm/run.py) with the base's own kernel, systemd and programs, and the kernel's two simulated radios. All 33 checks passed with the limits, and the 25 that apply passed without them | [with the limits](small-vm/tgos.txt), [without](small-vm/plain.txt) |
| What a program in the place of each may still do | the same VM; the table below | the same |
| The same with the whole image, where SELinux runs too | VIRTUAL, on a PC with KVM: all 31 checks passed. The published 0.1.9 joins the same networks and fails exactly the four checks that ask for limits. | [this build](vm/this-build.txt), [0.1.9](vm/0.1.9.txt). 28 of the 31 checks are the test's own. The build was `dev` at `825197ae` with this change and others that were not on `dev` yet |
| The files and the build's check | UNIT, 80 tests. All 73 planted faults are noticed | `tests/test_network_services.py` |

**[UNTESTED]** on a PC, with a real Wi-Fi card, with several of them, with a smart card, with Hotspot 2.0, and after a sleep of the PC.

## What a program in the place of each may still do

The VM starts a small program as root with the limits of the unit, which tries 33 things. "yes": it worked. Otherwise the kernel's answer. The last column is the same without the limits, for `wpa_supplicant`; for `avahi-daemon` it is the same, line by line.

| What it tries | `wpa_supplicant` | `avahi-daemon` | without the limits |
|---|---|---|---|
| write in /usr | `EROFS` | `EROFS` | yes |
| write in /etc | `EROFS` | `EROFS` | yes |
| write in /var/lib | `EROFS` | `EROFS` | yes |
| write in a home folder | `EROFS` | `ENOENT` | yes |
| hand systemd a unit of its own | `EROFS` | `EROFS` | yes |
| read a key that only its person may read | yes | `ENOENT` | yes |
| change a kernel setting | `EROFS` | `EROFS` | yes |
| change a network card's setting | yes | `EROFS` | yes |
| have the PC pass packets on | `EROFS` | `EROFS` | yes |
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
| open the kernel's log | `ENOENT` | `ENOENT` | yes |
| open the keyboard | `ENOENT` | `ENOENT` | yes |
| open the radio switch | yes | `ENOENT` | yes |
| make a device | `EROFS` | `EPERM` | yes |
| memory both to write and to run | `EACCES` | `EACCES` | yes |
| stop another program | yes | yes | yes |
| see another program | yes | yes | yes |
| read another program's surroundings | `EACCES` | `EACCES` | yes |
| change the PC's name | `EPERM` | `EPERM` | yes |
| act as another account | `EPERM` | yes | yes |
| ask systemd to start a program | yes | yes | yes |

Without the limits 30 of the 33 worked. The other three failed because of what they tried, not for want of a right: the module and the BPF program were empty, and QEMU gives no performance counters. `avahi-daemon` gives root's account up after its start and can do less from then on; the table shows the moment before that.

The table shows systemd's limits alone. The small program is not the service's own, so with the whole image SELinux does not put it into the service's domain either, and what SELinux would refuse on top does not show.

`systemd-analyze security` gives `wpa_supplicant` 3.2 with the limits and 9.6 without them, `avahi-daemon` 2.9 and 9.6 (0: nothing allowed, 10: everything).

## Four traps

- **`/run` stayed open.** `ProtectSystem=strict` makes the whole system read-only. But where a unit also has `ProtectControlGroups=`, `ProtectKernelTunables=` or `ProtectProc=`, systemd 262 leaves `/run` as it is, and says nothing. A program of root that can write there can hand systemd a unit of its own and is out of its limits. The first version had this gap, and nothing here had
  looked at `/run`. The review found it. `ReadOnlyPaths=/run` closes it, and the small VM tries it now.
- **A start that works says little.** The first version left `avahi-daemon` without `CAP_DAC_OVERRIDE`. It started, and all checks but one passed. It leaves its pid file behind when it ends, in a folder that belongs to the account `avahi` by then. At the next start it could not delete that file, and stopped. After any restart of the service nothing on the network would have been found by name until the next start of the PC.
- **`wpa_cli` got no answer.** `wpa_supplicant` answers into a socket that `wpa_cli` makes in `/tmp`. A `/tmp` of its own (`PrivateTmp=`) hid that socket, and without `CAP_DAC_OVERRIDE` it may not write to the socket of somebody who is not root. NetworkManager talks to it over D-Bus, so Wi-Fi worked, and only the check without NetworkManager showed it.
- **`NoNewPrivileges=` would have made it worse.** With it, or with `DynamicUser=`, Fedora's policy does not let systemd change to the program's own SELinux domain (`sesearch` finds no `nnp_transition` for `NetworkManager_t` and `avahi_t`, but one for `bluetooth_t`). The kernel then keeps the old domain, `init_t`, and says nothing. The small VM has no SELinux, so only the whole image shows the domain.

## What stays

- Root may ask systemd over the bus to start a program, and the limits of a unit do not change that. For the two services themselves only SELinux stands in the way: `NetworkManager_t` may have systemd read its units again, and neither domain may start one of its own (read in the policy with `sesearch`). The program that the VM puts in their place has no such domain, so it can.
- `wpa_supplicant` cannot save its own network list (`wpa_cli save_config`) where SELinux runs, with these limits or without them: Fedora's policy does not let it replace a file in `/etc/wpa_supplicant`. NetworkManager keeps its networks elsewhere and is not concerned.
- Somebody who gives `wpa_supplicant` a log file in `/var/log`, or a global control socket (`-g`) in `/run`, has to add a line `ReadWritePaths=` for it. Without that line the program starts and writes no log, without a word.
- `wpa_supplicant` is still root's program. It may change the network, read files that only their person may read where SELinux allows it, and send signals to other programs of root where SELinux allows it.
- The kernel's own Wi-Fi code and the cards' firmware read the same frames, and `NetworkManager` reads the network's answers for the PC's address.

## Review

A reader who had not written the change read it and tried it in copies of the small VM. The reader found:

- that `/run` was still open, the first of the four traps;
- that the whole-PC case would have failed on a healthy PC in two places: `avahi-daemon` does not see `/var/tmp`, where the test program lay, and SELinux refuses `save_config`;
- that systemd adds up lists from several files, so a new base with a wider list in its own unit would have widened ours. Each list begins with an empty line now, and the build's check also looks at files for all services and at the base's settings for `wpa_supplicant`;
- three further limits that cost nothing: `wpa_supplicant` changes settings of network cards only, sees no other device than the radios' switch, and has one right less;
- a wrong reason in D-306: another account (`User=`) would not have kept systemd's domain. It is corrected.

The reader also tried two things that nothing here had: Wi-Fi Direct (a group forms and the other side joins), and `avahi-daemon` killed, ended by its own command, and as a reflector between two networks. All of it worked with the limits (VIRTUAL).
