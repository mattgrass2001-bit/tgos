# systemd's services for containers, virtual machines, images and disks (E-540; D-263; KI-311)

2026-12-22, for the version after 0.1.10.

## What was found

systemd starts many of its services when a program connects to their socket. This looked at every `.socket` unit of the base of 0.1.10 (Bazzite 45.20261221, systemd 262.2) and, for systemd's own services behind the open ones, at their source: which questions go to polkit, and what its files answer. Nine of them look after containers, virtual machines, images and disks, as root:

| Service | What it does | What a program at the screen gets without a password |
|---|---|---|
| `systemd-machined` | keeps the list of containers and virtual machines | adds one; on the system bus, too |
| `systemd-nsresourced` | gives numbers of accounts to containers | a range of numbers, mounts, a group for limits and a network card for a container of its own |
| `systemd-mountfsd` | mounts images | closed before, by [D-236](../../../docs/decisions.md#d-236) |
| `systemd-importd` | loads images from the internet | the list of what is being loaded; on the system bus, too |
| `systemd-sysinstall` | installs a system onto a disk | nothing |
| `systemd-storage-block`, `systemd-storage-fs` | open disks and folders as storage | lists |
| `systemd-sysext` | lays extensions over `/usr` | the list of them |
| `systemd-sysupdate` | updates that TGOS does not use | a look for updates; on the system bus (`systemd-sysupdated`) their installation too. The image has nothing set up for it |
| `systemd-portabled`, on the system bus only | adds services to the system that come as an image | the list of them |

"Nothing" and "lists" are what is given. The service still reads what the program sends, as root, before it asks polkit.

One more open socket stands in no file of the base, and the review found it: `systemd-ssh-generator` writes `sshd-unix-local.socket` (`/run/ssh-unix-local/socket`, mode 0666) at each start, for `ssh .host`. Behind it `sshd` runs as root for any program that connects, also while `sshd.service` is off; whoever asks still needs a password or a key. It is in every version of
TGOS ([0.1.9's start](../../M5/0.1.9/p04-alone/phases/protected/serial-console.txt) names it, "Listening on sshd-unix-local.socke…"). No other generator of the base writes a socket, by the words in the programs.

That this is a way for flaws is on record. In 2026 `systemd-machined` had three, all for a program of the person at the screen: [CVE-2026-4105](https://access.redhat.com/security/cve/CVE-2026-4105) (root, over the system bus), [CVE-2026-40224](https://security-tracker.debian.org/tracker/CVE-2026-40224) (root, over the socket)
and [CVE-2026-15060](https://security-tracker.debian.org/tracker/CVE-2026-15060) (ends any program). By Debian's list the last one was repaired in 261.2. TGOS 0.1.8 and 0.1.9 have 262.1, and 0.1.10 has 262.2, so none of them is open there.

Who uses the services without root: `machinectl`, `importctl`, `storagectl`, `systemd-nspawn`, `portablectl`, `updatectl`, `systemd-vmspawn`, `ssh .host` and `ssh machine/NAME`, and services with `PrivateUsers=managed`; no unit of the base has that. No other program of the base names one of the four on the bus, but for systemd's library, or the socket of `systemd-nsresourced`. Podman, Distrobox, Flatpak and Waydroid do not.

## What was done

- `image/files/usr/lib/systemd/system/<unit>.socket.d/50-tgos-root-only.conf`, `SocketMode=0600`, for the eight that were open and for `sshd-unix-local.socket`. Each names the PC owner's way back.
- `image/files/usr/share/dbus-1/system.d/org.freedesktop.{machine1,import1,portable1,sysupdate1}.conf` replace systemd's files: only root calls the four. `image/build/dbus-check.py` checks it, for the group `wheel` too. The same names on a person's own bus are other programs, without root, and stay as they are.
- `image/build/sockets-check.py` reads every `.socket` unit with its drop-ins, as systemd does. It stops the build when one of the ten is open or listens elsewhere, and when another open one does not stand in `image/build/open-sockets.txt`. 39 stand there, with what answers behind each. The check replaces three lines of `build.sh` that did this for
  `systemd-mountfsd` alone.

## Seen

| What | Level | How |
|---|---|---|
| Both checks on the unpacked base with TGOS's files pass; on made-up bases each kind of open socket stops the build | UNIT | `tests/test_sockets_check.py`, `tests/test_open_services.py` |
| A whole PC | VIRTUAL: 13 of 13 checks with a developer build ([output](vm/this-build.txt)); the published 0.1.9 fails 8 of them ([output](vm/published-0.1.9.txt)) | the VM case `systemds-services-for-containers` |

Not shown: libvirt and virt-manager with these files; the Nvidia edition's sockets, which its first build will show.

## What stays open

- Sockets that a service makes for itself when it runs. Neither the build nor the VM case looks for them. `systemd-machined` makes two while it runs (`/run/systemd/userdb/io.systemd.Machine` and `/run/systemd/resolve.hook/io.systemd.Machine`, by its source), for looking up the accounts and the addresses of machines. They answer every program, with less than its other doors: no one can add or change a machine there. Taking the two away from programs was not tried, because every look-up of an account goes through that folder.
- A program without root can still get the four services started, by a call on the bus that is then refused: the bus wakes a service before it looks at its rules. The first run in a VM showed it for `systemd-machined`. The refused call does not reach the service.
- A socket of a group counts as closed, but for the groups `wheel` and `users`. Whoever puts their account into another group (`docker`, for example) opens its sockets to all their programs.
- Inside a virtual machine systemd opens one more door to `sshd`, for the machine's host (`sshd-vsock.socket`).
- `systemd-logind`, `-hostnamed`, `-resolved`, `-userdbd`, `-journald`, `-oomd` and `-creds` answer programs, because the desktop needs them. `systemd-oomd` had a flaw of this kind too in 2026 ([CVE-2026-15059](https://security-tracker.debian.org/tracker/CVE-2026-15059), repaired in 261).

## Review

A reviewer who did not write the change read it, systemd's source of this version, and the base's units, and planted faults. The counts, the state of each unit and the statements about the CVEs were right. What it found, and what was done:

- **`systemd-importd` was still open on the system bus.** So were `systemd-portabled` and `systemd-sysupdated`. All three are closed now, as `systemd-machined` is.
- **`sshd-unix-local.socket` had been missed**, because no file of the image holds it. It is closed, the check looks at its drop-in, and the VM case compares the list with the sockets of a running PC.
- `sockets-check.py` read some units differently from systemd: comments that end in a backslash, a drop-in without its section, the order of folders, modes that systemd passes over, instances of templates, sockets that another unit starts, groups and owners. It follows systemd's own code now (`config_parse()`, `unit_file_find_dropin_paths()`), and finds what a start brings by
  following the links and lines from the desktop's target on. For the base of 0.1.10 it finds the same as the list, which was made by hand.
- `systemd-machined` opens two sockets of its own while it runs, and `ssh machine/NAME` belongs to those who use the services. Both stand above.
- Twelve of its 31 planted faults, here and in the change for Wi-Fi, went unnoticed. Tests were added; of 33 faults planted afterwards in the two changes, their checks and their VM cases, all were noticed.
