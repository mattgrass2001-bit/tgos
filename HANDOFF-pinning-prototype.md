# Hand-off: the deployment-pinning prototype (D-115), VM case E-231

**PROTOTYPE. Do not merge into `dev`.** The prototype lives on branch `claude/project-thread-sai1d1` in a draft pull
request. It answers the five questions of [research/deployment-pinning.md](research/deployment-pinning.md) in the lab VM.
The lab runs on the owner's PC: one VM at a time, 8 GB in total. The release thread queues the runs.

## What the branch changes

| File | Change |
|---|---|
| `image/files/usr/lib/dracut/modules.d/99tgos-pin/` | A new dracut module, added only by `--add tgos-pin`. It contains:<br>- `tgos-pin-config.service`: on `tgos.mode=protected` boots it writes the initrd's `/etc/ostree/prepare-root.conf` with `enabled = verity`.<br>- `tgos-measure-deployment.service`: measures `tgos-deployment:<mode>:cfs-sha256:<SHA-256 of .ostree.cfs>` into PCR 11 under `measured-os` (the image has no `fsverity` program: `fsverity-utils` is not installed, seen in CI).<br>- `tgos-pcr-cap.conf`: a drop-in for `emergency.service`, `rescue.service` and `dracut-emergency.service` that extends `tgos-emergency` first.<br>- The initrd's own `prepare-root.conf` stays `enabled = yes`. |
| `image/files/usr/lib/ostree/prepare-root.conf` | The image's file asks for `verity`, so that ostree writes every file's digest into `.ostree.cfs` at deploy time. |
| `image/build/build-initramfs.sh`, `image/build/build.sh` | Section 0 runs the base's own dracut command again and records whether it reproduces the base's initramfs (question 1). Section 7c builds TGOS's initramfs with `tgos-pin`. The boot-payload fingerprint leaves out `initramfs.img`. Section 8b adds this build's kernel and initrd to the image's own `boot-files.json` (release `prototype`). |
| `data/protected-kargs.conf` | The protected entry gets `systemd.tpm2_measured_os=1`. |
| `tests/test_update_kargs.py`, `tests/test_honest_machines.py` | Count the extra parameter (16). |
| `evidence/pinning/tools/collect-boot.sh` | A read-only report of one boot, run as root in the VM. |
| `lab/image-build.sh`, `lab/release_judge.py`, `tests/test_release_judge.py` | The release thread's requirement (a), as a prototype: the build evidence gains `initramfs.txt` (the image's initramfs digest and the build's record of it), and `judge_build` accepts a change below `/usr/lib/modules` only for that one kernel's `initramfs.img` and its directory, and only when the two digests agree. Kernel, modules, shim and GRUB must still be the base's. INV-17's text changes in the real pull request, with D-115. |

## The VM case (E-231)

Start from a lab VM on 0.1.8 (or the current dev build), with a software TPM and Secure Boot as usual.

1. **Build** the branch's image like a dev build (`tgos` variant).
   - Keep `/usr/share/tgos/build/initramfs-reproducible.txt`, `initramfs-tgos.txt`, `initramfs-tgos.log` and
     `boot-files.txt`.
   - Note whether `bootc container lint` passes with `enabled = verity` in the image.
   - Answers question 1.
2. **Switch** the VM to it (`bootc switch` or `rpm-ostree rebase` to the local image), as the lab does for dev builds.
   Before restarting, run `collect-boot.sh` once: it shows the new deployment's `.ostree.cfs` digest, the repository
   config and how many objects have fs-verity.
3. **First boot, General mode** (the boot entry without `tgos.mode=protected`).
   - `collect-boot.sh`: `/` must be composefs without `verity=require`, and PCR 11 should be all zeros (no
     `measured-os`).
   - Note how long the deploy took.
4. **Migration (question 3).** As root:
   ```
   mount -o remount,rw /sysroot
   time find /ostree/repo/objects -type f -name '*.file' -exec fsverity enable {} \; 2>&1 | grep -v 'File exists' | tail
   ostree config --repo=/ostree/repo set ex-integrity.fsverity yes
   ```
   Then run `collect-boot.sh` again: all sampled objects should have fs-verity. Check that the rollback deployment still
   boots in General mode. The image build records in `/usr/share/tgos/build/initramfs-programs.txt` whether the image
   has the `fsverity` program. If it does not, stop at this step and report that: the migration then needs another way to
   switch fs-verity on (an answer to question 3 in itself).
5. **Protected boot** (the default entry). `collect-boot.sh`. Expected:
   - `/` mounted with `verity=require`;
   - the PCR 11 log reads `enter-initrd`, `tgos-deployment:composefs-verity:cfs-sha256:<D>`, `leave-initrd`, `sysinit`,
     `ready`;
   - the replay equals `tpm2_pcrread`;
   - `<D>` equals the `sha256sum` of the booted `.ostree.cfs` (the initrd measures its SHA-256; the module needs no `fsverity` program);
   - K-10 passes, because the image's own list names the prototype initrd.
   - This answers question 4. Also note how long a boot without a TPM waits, if the lab can start one.
6. **Reproducibility (question 2).** Switch a second VM to the same image, and compare its `.ostree.cfs` digest with the
   first VM's. One VM at a time: keep the first VM's report, then reuse the VM slot.
7. **Attacks (question 5).** Each in the first VM, on a protected boot unless said otherwise. Restore after each.
   - a. Replace the object behind `/usr/bin/true` with a changed copy:
     `ostree ls -C <commit> /usr/bin/true` gives the checksum, the object is `objects/<2>/<rest>.file`. Remount
     `/sysroot` read-write and `mv` a copy over it. Expected: reading `/usr/bin/true` fails (EIO) on a protected boot and
     works in General mode.
   - b. Copy the rollback deployment's `.ostree.cfs` over the booted one. Expected: the measured digest changes (and file
     reads may fail).
   - c. Rename `.ostree.cfs` away. Expected: `ostree-prepare-root` fails and the password-less emergency shell opens on
     the serial console. Type `exit`. Then expect `tgos-emergency` and a second `enter-initrd` in the PCR 11 log.
     This also tries fact 4 of the note: is the shell really password-less?
   - d. Add `rd.systemd.mask=tgos-measure-deployment.service` once from the GRUB menu. Expected: no TGOS word in the log,
     and K-6 fails.
   - e. After a good protected boot, `systemd-pcrextend tgos-deployment:composefs-verity:cfs-sha256:<D>` as root.
     Expected: the word appears after `ready` and the replay still matches.

Send the reports (the `collect-boot.sh` outputs, the build reports and the serial log of 7c) to the audit thread. Record
nothing about the owner's PC: these are lab VMs.
