# What a PC does when the project takes a version back (2026-12-10, VIRTUAL, DEVELOPMENT.md E-055 c)

The project can take a bad version back by moving the tag `stable` to an older version (`.github/workflows/image.yml`, the manual run with a version). These outputs
show what the real programs of the 0.1.6 image do then: bootc 1.17.1, ostree 2026.4 and the rpm-ostree 2026.3 daemon, in a container of the image, with small test
images that have a fake kernel and a test registry. It is not a test of a whole PC, and not of GitHub's registry.

The harness is a copy of the developer branch's `lab/helper-harness.sh` with dated test images and three scenarios at its end ([harness.sh](harness.sh); the same with
every image on one date: [harness-same-date.sh](harness-same-date.sh)). Run in the lab with `podman run --rm -i --network=none --memory=300m --cap-add=SYS_ADMIN
--tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp localhost/tgos:0.1.6 bash -s SCENARIO < harness.sh`.

| File | `stable` moves | The PC updates with | Result |
|---|---|---|---|
| [back.txt](back.txt) | from 0.1.8 (dated 20 Dec) back to 0.1.7 (dated 10 Dec) | `bootc upgrade` (TGOS's daily update) | 0.1.7 is loaded, and runs after the restart |
| [same-date-back.txt](same-date-back.txt) | the same, both versions with one date | `bootc upgrade` | the same |
| [backrpm.txt](backrpm.txt) | from 0.1.8 back to the OLDER-dated 0.1.7 | `rpm-ostree upgrade` (what Bazzite's updater runs on a PC with local rpm-ostree changes) | refused: "chronologically older than current revision"; `rpm-ostree upgrade --allow-downgrade` loads it |
| [same-date-backrpm.txt](same-date-backrpm.txt) | the same, both versions with one date | `rpm-ostree upgrade` | loaded |
| [fwdrpm.txt](fwdrpm.txt) | forwards, 0.1.7 to 0.1.8 | `rpm-ostree upgrade` | loaded (the control) |

Each rpm-ostree run here that loads a version ends with an error of rpm-ostree's last check ("Sanity-checking final rootfs: bwrap(/usr/bin/true)"), which cannot
pass in this container with these test images (they have no `/usr/bin/true`); the version was loaded before that, and the entries printed after it show it.

**What follows for TGOS.** The image's date field is the date of its Bazzite base, so every version on one base has the same date. A PC with local rpm-ostree changes
therefore follows a version that is taken back within one base, and needs `sudo rpm-ostree upgrade --allow-downgrade` (or the boot menu and `ujust tgos-updates hold`)
across bases. This is why the date stays the base's, although Bazzite's updater app then shows the base's date as the "Last Update" (DEVELOPMENT.md section 5a).
