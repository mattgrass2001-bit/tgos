# What root does for a program without a password (E-488; D-239; KI-266)

polkit decides when a program without root asks a service of root for something. An action's own `.policy` file says who gets a yes, who has to give a password and who gets a no, and a file in `/usr/share/polkit-1/rules.d` can say something
else. In E-152 one such file was read, the one for rpm-ostree ([D-071](../../../docs/decisions.md#d-071)). Here all of them were read, on Bazzite 45.20261221: 18 rules files with a yes in them, and 164 actions whose `.policy` files give a yes
to somebody, directly or because another action with a yes brings them along.

## What was found

Read in the files of the base; what was tried in a VM is under [Seen](#seen).

| Who gets it without a password | What | Why it matters |
|---|---|---|
| every program of the person at the screen | raw access to any USB device: a helper of the SPICE library, `spice-client-glib-usb-acl-helper`, runs as root and gives the caller the device's node | TGOS takes the nodes of keyboards and mice from programs, so that none reads or types along ([D-075](../../../docs/decisions.md#d-075)). This helper gives them back on request. Nothing in the image uses it: only the library is there, and virt-manager is a Flatpak with a copy of its own |
| every program of the logged-in administrator | every change of the firewall ([rule](base/org.fedoraproject.FirewallD1.rules)) | A program can open the PC to the network. firewalld's `direct` interface also hands the caller's own words to `iptables`, which then runs as root |
| the same | firmware for the PC without its maker's signature ([rule](base/org.freedesktop.fwupd.rules)) | fwupd refuses such firmware as long as its setting `OnlyTrusted` is on, and the base leaves it on. The yes counts on a PC whose owner switched it off once |
| everybody, a service without a login too | everything that systemd can do to `uupd.service` and `uupd-manual.service`, the daily update ([rule](base/uupd.rules)) | The rule names the units and not the verb. A program can stop every update, or set a property such as `IPAddressDeny=any`, which systemd keeps across restarts: then no update comes any more. That is what D-071 closed for rpm-ostree |
| every program of the person at the screen | a new entry in systemd's list of virtual machines and containers | nothing in the image needs it without root, and `systemd-machined` is one more service of root that reads what a program tells it |
| the same | the entry of the boot menu that the next start takes | does nothing today: the GRUB of the base does not offer it to systemd. One that does would let a program start an older TGOS |

**A second opinion.** openSUSE's security team reads every action before it lets one into the distribution, and ships the answers as a list (`polkit-default-privs` 1550+20261208). Compared with its profile "standard", 124 of the 164 yes answers are
the same there. openSUSE asks for the password for all firewall changes, unsigned firmware, `register-machine` and the boot menu's entry. For the USB helper only its strictest profile asks. It has no rule for `uupd`.

## What was done

`49-tgos-ask-first.rules` is read before the base's files and asks for an administrator's password for these. For the firewall, the firmware and the units it gives back what the programs' own `.policy` files say. The USB helper asks again for every
device. Starting an update still needs no password, because the updater app and `ujust update` start `uupd-manual.service` as the user. Root is never asked, so NetworkManager, Podman, libvirt and `sudo firewall-cmd` work as before.

`image/build/polkit-check.py` now stops a build in which

- one of TGOS's two rules files is missing, or a file that is read before it names what it decides on;
- a rules file with a yes in it is new or has changed;
- a `.policy` file gives a yes to an action, or to more people, that is not in `image/build/polkit-asks-nobody.txt`;
- a rules file decides on a unit that the image does not have. polkit sees only the unit's name, and a program may ask systemd for a new unit under any name that is free. Both units of the update are in the image.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own rules beside it: the password for each of these, for five kinds of callers; the start of an update, signed firmware and reading the firewall as before | UNIT, the rules run by node in place of polkitd | `tests/test_polkit_check.py` |
| The build's check passes the base's real files and stops 13 changes of them | UNIT | the same; the real files were read on 2026-12-22 |
| A whole PC | @@VM488@@ | the VM case `what-root-does-without-a-password` |

Not shown: the window that asks for the password on the desktop, `firewall-config`, a real firmware file, a USB device in a virtual machine's window.

## What it costs

`firewall-config` and `firewall-cmd` without `sudo` ask for the password. While firewalld waits for it, it answers nobody else, up to a minute; that is so in every distribution that asks. Whoever wants the old answer back writes a rules file
of their own with a name that sorts before `49`, for example `/etc/polkit-1/rules.d/10-mine.rules`.

## What stays open

- NetworkManager lets a program of the administrator change the networks of the whole PC, and with them the firewall's zone of a connection. Wi-Fi in the desktop's menu needs that.
- Thunderbolt devices are let in without a password for the administrator. Somebody has to plug one in for that. openSUSE asks.
- Programs from Flathub can be put on the whole PC without a password; Bazaar and Discover need it.
- KDE's helpers for the "About this System" page and for the health of disks show the serial numbers of the mainboard and the disks to every program of the person at the screen.
- The list says that an answer was read, not that each program behind it was.
- The rules for firewalld and fwupd come from Fedora and from those projects, the one for `uupd` from Bazzite. Nothing was reported to them.
