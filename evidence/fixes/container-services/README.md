# systemd's services for containers, virtual machines, images and disks (E-540; D-263; KI-311)

2026-12-22, for the version after 0.1.10.

## What was found

systemd starts many of its services when a program connects to their socket. This looked at every `.socket` unit of the base of 0.1.10 (Bazzite 45.20261221, systemd 262.2) and, for systemd's own services behind the open ones, at their source: which questions go to polkit, and what its files answer. Nine of them look after containers, virtual machines, images and disks, as root:

| Service | What it does | What a program at the screen gets without a password |
|---|---|---|
| `systemd-machined` | keeps the list of containers and virtual machines | adds one; also on the system bus |
| `systemd-nsresourced` | gives numbers of accounts to containers | a range of numbers, mounts, a group for limits and a network card for a container of its own |
| `systemd-mountfsd` | mounts images | closed before, by [D-236](../../../docs/decisions.md#d-236) |
| `systemd-importd` | loads images from the internet | the list of what is being loaded |
| `systemd-sysinstall` | installs a system onto a disk | nothing |
| `systemd-storage-block`, `systemd-storage-fs` | open disks and folders as storage | lists |
| `systemd-sysext` | lays extensions over `/usr` | the list of them |
| `systemd-sysupdate` | updates that TGOS does not use | a look for updates; the image has nothing set up for it |

"Nothing" and "lists" are what is given. The service still reads what the program sends, as root, before it asks polkit.

That this is a way for flaws is on record. In 2026 `systemd-machined` had three, all for a program of the person at the screen: [CVE-2026-4105](https://access.redhat.com/security/cve/CVE-2026-4105) (root, over the system bus), [CVE-2026-40224](https://security-tracker.debian.org/tracker/CVE-2026-40224) (root, over the socket)
and [CVE-2026-15060](https://security-tracker.debian.org/tracker/CVE-2026-15060) (ends any program). By Debian's list the last one was repaired in 261.2. TGOS 0.1.8 and 0.1.9 have 262.1, and 0.1.10 has 262.2, so none of them is open there.

Who uses the services without root: `machinectl`, `importctl`, `storagectl`, `systemd-nspawn`, `systemd-vmspawn`, and services with `PrivateUsers=managed`; no unit of the base has that. No other program of the base names `org.freedesktop.machine1` or the socket of `systemd-nsresourced`. Podman, Distrobox, Flatpak and Waydroid do not.

## What was done

- `image/files/usr/lib/systemd/system/<unit>.socket.d/50-tgos-root-only.conf`, `SocketMode=0600`, for the eight that were open. Each names the owner's way back.
- `image/files/usr/share/dbus-1/system.d/org.freedesktop.machine1.conf` replaces systemd's file: only root calls `systemd-machined`. `image/build/dbus-check.py` checks it, for the group `wheel` too.
- `image/build/sockets-check.py` reads every `.socket` unit with its drop-ins, as systemd does. It stops the build when one of the nine is open or listens elsewhere, and when another open one does not stand in `image/build/open-sockets.txt`. 39 stand there, with what answers behind each. The check replaces three lines of `build.sh` that did this for
  `systemd-mountfsd` alone.

## Seen

| What | Level | How |
|---|---|---|
| Both checks on the unpacked base with TGOS's files pass; on made-up bases each kind of open socket stops the build | UNIT | `tests/test_sockets_check.py`, `tests/test_open_services.py` |
| A whole PC | @@SEEN540@@ | the VM case `systemds-services-for-containers` |

Not shown: libvirt and virt-manager with these files; the Nvidia edition's sockets, which its first build will show.

## What stays open

- Sockets that a service makes for itself when it runs. A [look in a VM](../open-services/README.md) listed those of an ordinary start; the build does not check them.
- `systemd-logind`, `-hostnamed`, `-resolved`, `-userdbd`, `-journald`, `-oomd` and `-creds` answer programs, because the desktop needs them. `systemd-oomd` had a flaw of this kind too in 2026 ([CVE-2026-15059](https://security-tracker.debian.org/tracker/CVE-2026-15059), repaired in 261).

## Review

@@REVIEW540@@
