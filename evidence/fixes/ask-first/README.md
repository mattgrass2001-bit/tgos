# What root does for a program without a password (E-488; D-239; KI-266)

polkit decides when a program without root asks a service of root for something. An action's own `.policy` file says who gets a yes, who has to give a password and who gets a no, and a file in `/usr/share/polkit-1/rules.d` can say something
else. In E-152 one such file was read, the one for rpm-ostree ([D-071](../../../docs/decisions.md#d-071)). Here all of them were read, on Bazzite 45.20261221: 18 rules files with a yes in them, and 163 actions whose `.policy` files give a yes
to somebody, directly or because another action with a yes brings them along.

## What was found

Read in the files of the base; what was tried in a VM is under [Seen](#seen).

| Who gets it without a password | What | Why it matters |
|---|---|---|
| every program of the person at the screen | raw access to any USB device: a helper of the SPICE library, `spice-client-glib-usb-acl-helper`, runs as root and gives the caller the device's node | TGOS takes the nodes of keyboards and mice from programs, so that none reads or types along ([D-075](../../../docs/decisions.md#d-075)). This helper gives them back on request. No program of the image was found that calls it: the library is there for KDE's Remote Desktop, whose plugin names none of its USB functions, and virt-manager is a Flatpak with a copy of its own. **0.1.8 does not have the helper**; it came with the newer base. [D-231](../../../docs/decisions.md#d-231) also takes its setuid bit, so that it can do nothing for anybody |
| every program of the logged-in administrator | every change of the firewall ([rule](base/org.fedoraproject.FirewallD1.rules)) | A program that talks to firewalld itself can open the PC to the network. `firewall-cmd --add-port` and `firewall-config` do not show this: they first ask polkit for the action `all`, which needed the password before too. firewalld's `direct` interface also hands the caller's own words to `iptables`, which then runs as root |
| the same | firmware for the PC without its maker's signature ([rule](base/org.freedesktop.fwupd.rules)) | fwupd refuses such firmware as long as its setting `OnlyTrusted` is on, and the base leaves it on. The yes counts on a PC whose owner switched it off once |
| everybody, a service without a login too | everything that systemd can do to `uupd.service` and `uupd-manual.service`, the daily update ([rule](base/uupd.rules)) | The rule names the units and not the verb. A program can stop every update, or set a property such as `IPAddressDeny=any`, which systemd keeps across restarts: then no update comes any more. That is what D-071 closed for rpm-ostree |
| every program of the person at the screen | a new entry in systemd's list of virtual machines and containers | no program of the image was found that needs it without root, except `systemd-vmspawn` in a user's hands, and `systemd-machined` is one more service of root that reads what a program tells it |
| the same | the entry of the boot menu that the next start takes | does nothing today: the GRUB of the base does not offer it to systemd. One that does would let a program start an older TGOS |

**A second opinion.** openSUSE's security team reads every action before it lets one into the distribution, and ships the answers as a list (`polkit-default-privs` 1550+20261208). Compared with its profile "standard", 123 of the 163 actions are
open there to at least the same people. openSUSE asks for the password for all firewall changes, unsigned firmware, `register-machine` and the boot menu's entry. For the USB helper only its strictest profile asks. It has no rule for `uupd`.

## What was done

`49-tgos-ask-first.rules` is read before the base's files and asks for an administrator's password for these. For all but the USB helper it gives back what the programs' own `.policy` files say. The USB helper asks again for every
device. Starting an update still needs no password, because the updater app and `ujust update` start `uupd-manual.service` as the user. They do it with `systemctl start --wait`, which asks systemd for two things, `start` and `ref` (remember the unit until its end
was seen), so both stay free. (On 2026-12-23 the file got a part for [input-remapper](../remapper-pipes/README.md), the only one that says no.) Root is never asked, so NetworkManager, Podman, libvirt and `sudo firewall-cmd` work as before.

`image/build/polkit-check.py` now reads the image's polkit files and stops a build in which

- one of TGOS's two rules files is missing, or a file that is read before it names what it decides on;
- a rules file that says yes, or that names the administrators, is new or has changed, or lies in `/etc` instead of `/usr/share`;
- a `.policy` file gives a yes to an action, or to more people, or is content with somebody's own password, and that is not in `image/build/polkit-asks-nobody.txt`;
- a rules file decides on a unit that the image does not have. polkit sees only the unit's name, and a program may ask systemd for a new unit under any name that is free. Both units of the update are in the image.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own rules beside it: the password for each of these, for five kinds of callers; the start of an update, signed firmware and reading the firewall as before | UNIT, the rules run by node in place of polkitd | `tests/test_polkit_check.py` |
| The build's check stops 19 changes of a small made-up image, and passes six harmless ones | UNIT | the same |
| The build's check passes the real polkit files of Bazzite 45.20261221 with TGOS's two rules beside them | by hand, 2026-12-22 | `polkit-check.py --root` on the unpacked base |
| A whole PC | VIRTUAL: 24 of 24 checks on Bazzite 45.20261221 with this change ([output](vm/asks.txt)), the updater app's own way to start an update among them. 0.1.8 passes 12 of 24 ([output](vm/asks-0.1.8.txt)): there the program opened a port, had `iptables` run as root and stopped the update; one of the 12 is only the port that was open already when root opened it, and two are the USB helper that 0.1.8 does not have | the VM case `what-root-does-without-a-password` |

Not shown: the window that asks for the password on the desktop, `firewall-config`, a real firmware file, a USB device in a virtual machine's window.

## What it costs

- `firewall-config` and `firewall-cmd --add-port` asked for the password before. New are the programs that talk to firewalld themselves, for example "Adjust Firewall" in the printer settings (`system-config-printer`), and `firewall-cmd --direct --passthrough`.
- While firewalld waits for the password it answers nobody else, up to a minute: NetworkManager, Podman and libvirt wait as long. So a program can hold them up by asking. That is so in every distribution that asks, and was so before with the action `all`.
- `systemd-vmspawn` of a user may ask before it adds its machine to the list. `run0 --empower`, whose programs get a yes to everything, gets the question for these too.

Whoever wants the old answer back writes a rules file
of their own with a name that sorts before `49`, for example `/etc/polkit-1/rules.d/10-mine.rules`.

## What stays open

- NetworkManager lets a program of the administrator change the networks of the whole PC, and with them the firewall's zone of a connection. Wi-Fi in the desktop's menu needs that.
- Services of root that do not know polkit answer without asking it. The check does not see them; E-489 [read those on the system bus](../open-services/README.md) and closed three. It does not see the base's 22 setuid programs either.
- Three actions are content with the password of one's own account: a new fingerprint, one's own networks, and KDE's wallet at login.
- Tailscale is off. Once its owner switches it on, the script of Bazzite's first login lets a program give the control of it to any user name.
- Thunderbolt devices are let in without a password for the administrator. Somebody has to plug one in for that. openSUSE asks.
- Programs from Flathub can be put on the whole PC without a password; Bazaar and Discover need it.
- KDE's helpers for the "About this System" page and for the health of disks show the serial numbers of the mainboard and the disks to every program of the person at the screen.
- The list says that an answer was read, not that each program behind it was.
- The rules for firewalld and fwupd come from Fedora and from those projects, the one for `uupd` from Bazzite. Nothing was reported to them.

## Review

An independent review of the first version found, and this version has changed:

- **"Start update" would have opened a password window.** `systemctl start --wait` asks polkit for `ref` too, and the rule let only `start` through. The test had `ref` on the wrong side. The advice for older versions in KI-266 had the same mistake.
- The VM case asked `firewall-cmd`, which needed the password in 0.1.8 too, so it showed nothing about the firewall. It now talks to firewalld itself, runs the updater app's own program, and looks for the USB helper before it says that the helper gave
  nothing.
- For somebody who logged in over the network, the rule was stricter than firewalld's and logind's own files. It now gives back what they say.
- The build's check could be led past a yes by a comment that begins inside quotes, did not read who counts as an administrator, did not follow what an action brings along when a rules file opens it, and did not count one's own password.
- This record said too much about `firewall-config`, about the SPICE library, about openSUSE's list and about 0.1.8. What the check does not see was missing.
