# What another computer on the network reaches (E-384; D-242; KI-269)

2026-12-22, for the version after 0.1.10.

A gaming PC is often in a network with computers that its owner does not know: a hotel, a dormitory, a LAN party. This looked for what waits for them on a TGOS PC. The firewall helps little here. Its default zone is Fedora's `FedoraWorkstation`, which lets
everything in from port 1025 up, because games and programs that play or share over the network need it. So what counts is which programs wait.

## What was found

| What waits | Why | What becomes of it |
|---|---|---|
| **Passim**, port 27500 on every network | It shares files with the other computers of a network, by their hash. fwupd's default (`P2pPolicy=metadata`) hands it the lists of new firmware, so that ten computers in an office load them once. **Any program may start it**, by a call on the system bus | Closed here |
| `sshd` | Off in the base (its preset). The lab switches it on for itself | nothing to do |
| `avahi-daemon` (UDP 5353) | Finds printers and other devices by name | stays: printing and streaming in the home network need it |
| `systemd-resolved`, port 5355 on every network | It asks for the names of other computers by LLMNR, the way of older Windows PCs. It does not answer such questions (`LLMNR=resolve`), but it waits there, and the second computer reached it over TCP. mDNS is off | stayed at first, so that the PC finds a Windows PC by its bare name. Off since [E-545](#e-545-names-that-every-computer-may-answer) |
| `chronyd` | Asks for the time; its port for commands listens on the PC itself only | nothing to do |
| `kdeconnectd` (from port 1716) | The PC owner's phone. It starts with the desktop and takes commands only from devices that the PC's owner paired | stays: Bazzite's users expect it |

Nobody has reported a flaw of Passim that is open, as far as was looked. Its service is well shut in (an account of its own, no devices, few system calls). It is closed because a PC at home gains nothing from it, and one more program answers strangers.

## What was done

`image/build/build.sh`, step 6e, when the base has Passim:

- `P2pPolicy=nothing` in `/etc/fwupd/fwupd.conf`: fwupd neither hands its lists to other computers nor asks them. It still loads them from the internet, with their signatures, as before.
- `passim.service` is masked (`/etc/systemd/system/passim.service` leads to `/dev/null`), so that no program starts it by a call.
- A base that sets something for fwupd or Passim itself stops the build, so that a person reads it.

## Seen

| What | Level | How |
|---|---|---|
| The step on a made-up base: the word and the mask are there, a base without Passim is left alone, and one with a setting of its own stops the build | UNIT | `tests/test_open_ports.py` |
| A whole PC | VIRTUAL, 2026-12-22: 5 of 5 checks on a build with the new base ([output](vm/new-base.txt)). fwupd got its lists, Passim did not run, and a program that asked for it heard "unit is masked". With 0.1.8 it ran after fwupd's look, and the second computer reached it on port 27500 ([output](vm/0.1.8.txt)) | the VM case `what-another-computer-reaches`: a PC with an open desktop, after fwupd's look for new lists. A second network with a computer of its own tries every TCP port |

Not shown: which UDP ports the firewall lets through (they are only listed), IPv6 from the second computer, a PC with Steam, a game or a printer, and another computer with Passim.

## What it costs

In a network with several such PCs each loads fwupd's lists from the internet itself. Who wants the sharing back: `sudo systemctl unmask passim.service`, and take the line out of `/etc/fwupd/fwupd.conf`. **[UNTESTED]**

## What stays open

- The firewall's zone lets everything in from port 1025 up. A program that waits there is reached from every network that the PC is in, a hotel's too. For Wi-Fi networks without a password that has changed since ([E-389](../open-wifi/README.md)).
- Steam waits for other computers while it runs (Remote Play, downloads from another PC of the house). That is its own setting.

## Review

An independent reviewer checked the change on 2026-12-22. It found nothing else in the base's files that uses Passim, and the value `nothing` right by fwupd's source. The case's text had promised more than it does: it tries TCP over IPv4 only. Two faults planted in the case, a wrong
last line and forgotten UDP ports, had passed its tests. Both were changed.

## E-545: names that every computer may answer

2026-12-23, for the version after 0.1.10 ([D-267](../../../docs/decisions.md#d-267), [KI-315](../../../docs/known-issues.md)).

**What was found.** With `LLMNR=resolve`, the default of Fedora's systemd, a program that looks for a name without a dot makes `systemd-resolved` ask every computer of the network. The first answer counts, and nothing in it can be checked. `systemd-resolved` also opens port 5355 on every
network, over TCP and UDP, to hear the answers. The first look at this port (above) had weighed only that the PC answers nobody there.

**What needs it.** Read in the base's files:

- Samba's client, which the file manager uses for network drives, has a way of its own: with the manual's default `name resolve order = lmhosts wins host bcast` it asks all computers by NetBIOS when nothing else knows a name. That way believes the first answer too. It is not closed here
  ([D-267](../../../docs/decisions.md#d-267), alternative 3), and nobody has tried it.
- The file manager's list of Windows PCs is made with WS-Discovery (`libKDSoapWSDiscoveryClient`). A PC that gives its bare name there and no address may be missing from the list now **[UNTESTED]**.
- Names that end in `.local` go through Avahi (`mdns4_minimal` in `nsswitch.conf`).
- A name that the router knows is found when the router also gives the network's domain.

What is lost is the bare name of a computer that only LLMNR knew.

**What was done.** `/usr/lib/systemd/resolved.conf.d/90-tgos-no-llmnr.conf` says `LLMNR=no`. In systemd's source (`link_get_llmnr_support`) the stricter of this value and a connection's own counts, and with `no` the four sockets on port 5355 are never opened (`manager_llmnr_start`).

**Seen.**

| What | Level | How |
|---|---|---|
| systemd reads the file, it comes after a setting of the base, and an empty file of the same name in `/etc` takes it away | UNIT | `tests/test_bare_names.py` |
| A whole PC | VIRTUAL: 7 of 7 checks with a developer build ([output](vm/names-this-build.txt)); the published 0.1.9 fails 2 of them ([output](vm/names-published-0.1.9.txt)) | the VM case `what-another-computer-reaches`: a second computer writes down what it is asked for, while the PC looks for `lab-other-pc`. A question of the lab's own shows that it hears. Then an empty file in `/etc` takes the setting away, and the PC must ask |

**Not shown:** a network drive, a printer and a Windows PC in a real network; IPv6; how many people use bare names without a router that knows them.

**Review.** A second reader, who did not write the change, found the setting right: nothing in the base undoes it, and a connection cannot be less strict. Three things were changed after it. The texts had said that no computer is asked any more, which is not true for Samba. They had said that
every name that the router knows stays, which needs the network's domain. And the VM case would have passed on a PC that is silent for another reason; it now also takes the setting away and expects the question.
