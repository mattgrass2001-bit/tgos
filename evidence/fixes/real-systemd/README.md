# The image's own systemd, greenboot and chronyd without a PC (E-325 to E-329)

**Level: UNIT.** No PC and no VM was started. The published developer image `dev-gcb3eb86` (Bazzite 45.20261207, systemd 262.2, greenboot 0.16.6, rpm-ostree 2026.3,
chrony 4.9, uupd 1.5.10) was unpacked in a cloud container on 2026-12-22, and the changed files were copied over it. [`boot.sh`](boot.sh) then runs the image's systemd as
PID 1 in namespaces of its own, with an empty target, and a script next to it:

The KI-186 fix was later also run in a lab VM, with a real update, layered package and restarts (VIRTUAL): [vm-ki186/](vm-ki186/README.md).

| Script | Shows | What is not real in it |
|---|---|---|
| [`trigger.sh`](trigger.sh) | The shutdown step before an update is written, on a PC with layered packages. greenboot says "Error parsing rpm-ostree status" and "No staged deployment found; nothing to do.", word for word as in the real PC's journal of 2026-12-18. Before E-325 GRUB's environment then held nothing about the update; with it, it holds greenboot's trigger, `fallback=1` and the count. | bootc's answer, the marks of a loaded update, the note of a passed check, and `systemd-detect-virt`, which says "none" because greenboot does nothing in a container |
| [`limits.sh`](limits.sh) | The time that systemd gives `usbmuxd` (5 s) and KDE's `plasmashell` (15 s, without TGOS's file 40 s) to end, and the 15 s of any other unit. | nothing hung and nothing was stopped; `plasmashell`'s unit was read as a system unit, because no user's session ran |
| [`retry.sh`](retry.sh) | A daily update that `uupd` refuses to run is tried again after the timer, again if that is refused too, not after a success, not after a part of it failed, and not while the daily update is switched off. | the update command (it prints the line that `uupd` 1.5.10 writes at a refusal), and the times: 1 s for 60 s, 10 s for 1 h |
| [`once.sh`](once.sh) | Without `RemainAfterExit=yes` the disk check runs again for each unit that is started while `sysinit.target` still waits. | the program, and the targets around it |
| [`clock.sh`](clock.sh) | With the installer's `/etc/chrony.conf` that names only the router, chronyd also reads Fedora's servers from the helper's file. | the `/etc/chrony.conf`, made with the pattern of Anaconda's code; no network, so no server answered |

The output is in [`runs.txt`](runs.txt). The other half of the findings, what the real PC's journal said, is described in DEVELOPMENT.md (E-325 to E-329); the journal
itself is not published, because it names the programs of the development PC.

**How to repeat it.** Unpack an image into a folder on a throwaway Linux machine with cgroup2, copy the files of `image/files/` over it, and as root run
`bash boot.sh FOLDER retry.sh`. For `trigger.sh` make an ext4 file first: `truncate -s 64M FOLDER/tmp-boot.img; mkfs.ext4 -q FOLDER/tmp-boot.img`.
(`grub2-editenv` refuses a `/boot` on tmpfs.)
