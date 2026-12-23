# E-231: the deployment-pinning prototype (D-115, PROTOTYPE) and PR 167's head in lab VMs: steps 1 to 9 with 8b, cases A to C (VIRTUAL, 2026-12-16)

The VM case of [HANDOFF-pinning-prototype.md](https://github.com/mattgrass2001-bit/tgos/blob/d1476ef4278b03dbe4253516673189795fb90612/HANDOFF-pinning-prototype.md), on the prototype exactly at
**d1476ef4278b03dbe4253516673189795fb90612** (PR 130's head when it was fetched with `git fetch origin refs/pull/130/head`; the
branch `claude/project-thread-sai1d1` had been deleted). Level: **VIRTUAL**. **Stopped at step 4, as the HANDOFF says:** the image has
no `fsverity` program, so the migration cannot run as written. Case A (below) then started the new protected entry without the
migration, as an updated PC would: **it does not start.** Case B migrated with ostree's own `ostree admin post-copy`, and case C ran
steps 5 and 7 after it, a layered package and `systemd.crash_action=reboot`. The initramfs's reproducibility: [repro/](repro/).
Step 6: a fresh install to a disk image (a lab build fact, not started) has the same `.ostree.cfs` digest as the updated VM
([step6/](step6/)).
Step 8: the protected start with `systemd.tpm2_measured_os=1` made systemd store a persistent SRK at `0x81000001` in the VM's
software TPM ([step8/](step8/)).
Step 8b: PR 167's head (systemd's measured-OS mode off) made no persistent TPM object; its first protected start before the migration
came up unpinned, and after `tgos-verity-migrate` the next one was pinned ([step8b/](step8b/)).
Step 9: an ISO install of the same build left every object without fs-verity and has the same `.ostree.cfs` as the update
([step9/](step9/)).
Step 10: on a start with the migration running no login answered until TuneD's start had failed; post-copy held the sysroot lock,
`bootc status` timed out and `ostree config` waited in the kernel; a hard reset about 35 s in and a clean reboot 10 s in both left an
unpinned start that came up; the third try took 12 min 37 s; the fourth start was pinned ([step10/](step10/)).
Step 11 (E-263's build, e921e7f): logins at 13 to 14 s, the migration two minutes in; the walk 70 to 98 s without the lock, post-copy
about 5 s with it; a power-profile switch waits for post-copy, and a remount's sync during the walk stalled one for 18.6 s ([step11/](step11/)).

## Step 1: the build (question 1)

[e231-build.sh](e231-build.sh), [e231-build.log](e231-build.log): `lab/image-build.sh --tag localhost/tgos:pin-d1476ef` from a
worktree of the lab's clone at d1476ef (that commit's own `lab/image-build.sh`), 88 s. Image `f957842770a4...`, digest
`sha256:284a0ac66917...`. `localhost/tgos:dev`, `dev-e4595a8`, `dev-bca03ec`, `dev-ca69862` and `0.1.7-lab` kept their ids (the log
shows them before and after).

- The build's reports from the image's `/usr/share/tgos/build/` are in [from-image/](from-image/):
  [initramfs-reproducible.txt](from-image/initramfs-reproducible.txt), [initramfs-tgos.txt](from-image/initramfs-tgos.txt),
  [initramfs-tgos.log](from-image/initramfs-tgos.log), [boot-files.txt](from-image/boot-files.txt),
  [initramfs-programs.txt](from-image/initramfs-programs.txt).
- **Question 1, first part, no:** the base's own dracut command, run again before any TGOS change, gives `cd7455b3223b...`; the base's
  initramfs is `25cacde12b1d...` ([initramfs-reproducible.txt](from-image/initramfs-reproducible.txt)). **Second part, yes:** TGOS's
  initramfs is `4742f54a8fe6...` in three builds of d1476ef on the lab PC, and the NVIDIA variant's is the same in two, but the images
  differ ([repro/](repro/), a lab build fact).
- TGOS's initramfs with `tgos-pin` is `4742f54a8fe6...`. The image's file and the build's record name the same digest
  ([initramfs.txt](initramfs.txt), the lab's new `initramfs.txt`), and the image's own `boot-files.json` lists it
  ([boot-files.txt](from-image/boot-files.txt): "5 entries ...; 0 problems"). `lab/image-build.sh` warned that the boot payload
  differs from the base in `/usr/lib/modules/7.3.6-ogc4.1.fc45.x86_64/initramfs.img` only.
- **`bootc container lint` passed** with `enabled = verity` in the image's `/usr/lib/ostree/prepare-root.conf`: "Checks passed: 14",
  "Checks skipped: 1" ([bootc-container-lint.txt](bootc-container-lint.txt)).
- **No `fsverity` program:** `fsverity-utils` is not installed ([initramfs-programs.txt](from-image/initramfs-programs.txt):
  "absent: fsverity"). `composefs-info`, `mkcomposefs`, `sha256sum` and `systemd-pcrextend` are there.
- The image's `kargs.d` adds `systemd.tpm2_measured_os=1` to the protected entry.

## Steps 2 to 4 in the VM ([e231-vm.sh](e231-vm.sh), [e231-vm.log](e231-vm.log))

`tgos-dev` reverted to its snapshot `m6-protected-0.1.8` (Secure Boot, a software TPM), with the lab's trust rule for
`registry.tgos.lab:5000/tgos` and without its daily timer. The image was served there as `tgos:e231` (`sha256:018f39fa74cc...`),
signed with the lab's update key, as `lab/count-starts-test.sh` does.

- **Step 2, the switch:** `bootc switch --enforce-container-sigpolicy` took **585 s** ("Deploying...done (3 minutes)").
  [before-restart.txt](before-restart.txt) (collect-boot.sh on the running 0.1.8; its heading "the booted deployment" is wrong here:
  with a deployment staged, `ostree admin --print-current-dir` prints the staged one, b015ea..., while cba976... was booted, so the
  value is the new deployment's, as step 2 wants): the new deployment's `.ostree.cfs` was written at the switch, 56,352,768 bytes, sha256 **`1072df524bf2...`** (0.1.8's were 45 MB); the repository has no `[ex-integrity]` section; the
  running 0.1.8 boot has PCR 11 all zeros.
- **Step 3, the first start in General mode** (GRUB's `next_entry=tgos-general-0`; `tgos-bootentries-finalize` had written that entry
  for the new deployment at the shutdown: "tgos-general-0 <- ostree-2.conf"): 41 s from the restart to a running system, finalization
  included. `ostree-finalize-staged` was active for 3 min 26 s, from the staging during `bootc switch` to its stop at the shutdown; the
  finalization at the shutdown fit inside the 41 s, and its own duration was not measured. [general-first-boot.txt](general-first-boot.txt):
  `tgos.mode=general`; `/` is composefs, "composefs: mounted successfully (verity=false)"; **PCR 11 all zeros** (replay and
  `tpm2_pcrread`); `tgos-measure-deployment` skipped ("unmet condition check ConditionSecurity=measured-os") and `tgos-pin-config`
  skipped (not protected). The verdict is `not_met` with K-3, K-4 and IO-1 failing, as on any General boot.
- **The new protected entry carries `systemd.tpm2_measured_os=1`** (`/boot/loader/entries/ostree-2.conf`, the deployment of the
  switch); the old 0.1.8 entry (`ostree-1.conf`) does not. So a PC that updates from 0.1.8 gets the parameter on the new protected
  entry from the image's `kargs.d` (seen in a VM; a protected boot with it was not run).
- **Step 4, the migration:** `fsverity` is absent in the running system too, and so is `fsverity-utils`. The objects have no fs-verity:
  of 500 objects read with the kernel's `FS_IOC_MEASURE_VERITY` (read-only), 0 have it; 443 answer ENODATA (`/sysroot` is btrfs, which
  supports fs-verity: ENODATA means "not enabled"), 56 ENOENT (most likely symlink objects, which `open` follows), 1 ENOTTY. collect-boot.sh's own count needs
  the program, so its "with fs-verity: 0" says nothing by itself. **Stopped here.**

## Case A: the first protected start after the update, without the migration ([a/](a/))

[e231-a.sh](a/e231-a.sh), [e231-a.log](a/e231-a.log). A first run changed nothing ([log](a/e231-a-run1-no-registry.log),
[script](a/e231-a-run1-no-registry.sh)): the lab registry was not running (it runs inside a job's systemd unit and had stopped with
E-242's), the script did not stop when the switch failed, and an answer of the shutting-down system passed as the restart. The second
run starts the registry, stops unless the switch prints "Queued for next boot", checks that the start from the snapshot is General and
runs `sha256:018f39fa74cc...`, and waits for a new boot id.

- The switch again (`tgos-dev` from `m6-protected-0.1.8` to `registry.tgos.lab:5000/tgos:e231`): 595 s. GRUB's
  `next_entry=tgos-general-0`, the shutdown, the offline snapshot `e231-switched` (cases B and later start from it).
- The start from the snapshot: General, the new image, `next_entry` used up. The new protected entry (`ostree-2.conf`, `ostree:0`)
  has `systemd.tpm2_measured_os=1`, 0.1.8's (`ostree-1.conf`) does not.
- **The ordinary restart into the default entry, the new protected one, does not come up**
  ([console](a/serial-of-the-protected-boot.txt), [picture](a/screen-1197-s-after-the-restart.png), taken 1197 s after the restart). In the initrd `ostree-prepare-root` and
  `tgos-measure-deployment` finish; after the switch of root, 3.5 s into the start:
  "systemd[1]: Failed to execute /sbin/init, giving up: Input/output error", "systemd[1]: Freezing execution."
  There was no error of `ostree-prepare-root`, no emergency target, no fallback to another entry and no restart: about 22 minutes after the restart the
  screen was the same (the [picture](a/screen-frozen-before-reset.png) taken just before the reset is byte for byte the first). greenboot never ran in that start, so it counted nothing
  there, and the start left no journal (the next start's `journalctl --list-boots` has no entry for it).
- **The way back by hand** ([commands](a/way-back-commands.txt), [console](a/serial-of-the-way-back.txt)): a reset (QMP
  `system_reset`, as a reset button would), and GRUB showed its menu, as it does at every start in this VM (a 5 s countdown); one
  arrow key stopped it. The older entry `TGOS (Bazzite-based) (ostree:1)` ([picture](a/wayback-menu.png)) started 0.1.8 in protected
  mode; ssh answered 21 s after the Enter key (polled every 5 s): `met_on_virtual_tpm`, greenboot's health check passed ([way-back-older-entry.txt](a/way-back-older-entry.txt)). Whether
  later failed starts would make GRUB choose the older entry by itself was not tried.

**Inside the failing start** ([e231-a-diag.sh](a/e231-a-diag.sh), [e231-a-diag.log](a/e231-a-diag.log); a first try waited for the
wrong text and is kept, [log](a/e231-a-diag-run1-pattern.log); its script waited for `pre-switch-root`, was overwritten before the
second run and is not kept, so how else it differed is not known). The second run reached the shell and ran every command, but its
wait for `==END` did not match (the console wrote `\r\n\r==END`): so the helper wrote no record, the file below was cut by hand from
the serial log, `exit` was not typed, and how the start ends after the breakpoint was not seen. From `e231-switched` again: the General start, then
`rd.systemd.break=pre-switch-root` added to the new protected entry's options (lab only), then the restart. systemd's breakpoint opened
a root shell on the serial console after `initrd.target` and before `initrd-cleanup`
([initrd-at-pre-switch-root.txt](a/initrd-at-pre-switch-root.txt), the whole [console](a/serial-of-the-diagnosis-start.txt)):

- `/proc/cmdline` has `tgos.mode=protected` and `systemd.tpm2_measured_os=1` (and the added breakpoint word).
- `ostree-prepare-root`: "composefs: mounted successfully (verity=true)". `/sysroot` is an overlay with `verity=require` and
  `datadir+=/sysroot/ostree/repo/objects`. The initrd's own `/usr/lib/ostree/prepare-root.conf` says `enabled = yes`, and its
  `/etc/ostree/prepare-root.conf` (written by `tgos-pin-config`) says `enabled = verity`. The image's `/usr/lib/ostree/prepare-root.conf`
  says `enabled = verity` (step 1); it was not read in this start.
- **PCR 11 gets two extensions before the switch of root:** the log has `enter-initrd` (`systemd-pcrphase-initrd`, `--graceful`), then
  `tgos-deployment:composefs-verity:cfs-sha256:1072df524bf22c626472168b65e2a8aad2cfa80dc57fdb0e679e7388f51b7225`
  (`tgos-measure-deployment` through `systemd-pcrextend`). Each record's SHA-256 is the SHA-256 of its string, and the replay from
  zeros, `D021D860C685...`, equals PCR 11 read from `/sys/class/tpm/tpm0/pcr-sha256/11` at that moment. The digest in the word is the
  SHA-256 of the switch's `.ostree.cfs` ([before-restart.txt](before-restart.txt)). The breakpoint lies before `initrd-cleanup`,
  which stops `systemd-pcrphase-initrd` (`leave-initrd`), so the word lands between `enter-initrd` and `leave-initrd`.
- Reading `/sysroot/usr/lib/systemd/systemd` and `/sysroot/usr/lib/os-release` fails: "Input/output error". The kernel says
  "overlayfs: lower file '<object>.file' has no fs-verity digest" (two objects).

What case A shows (VIRTUAL, one VM, one run): a PC updated to this prototype, whose objects have no fs-verity, does not start in the
protected entry at all. PID 1 cannot be read, systemd freezes, and nothing runs: no user space, no attestation, no greenboot. A person
gets back by resetting the PC and choosing another entry in GRUB's menu within its 5 s: the older protected entry was tried; the new
deployment's General entry starts that deployment with verity off (steps 3, B2) but was not tried after the freeze. So the real change must give every object of the
deployment fs-verity before its first protected start, or keep the initrd from requiring it until that is done. PCR 11 does get
extensions in such a start, with the word between `enter-initrd` and `leave-initrd`, but nothing runs that could report them.

## Case B: the migration with ostree's own command, and new objects ([b/](b/))

[e231-b.sh](b/e231-b.sh), [e231-b.log](b/e231-b.log), 16:51 to 17:04 UTC, from the offline snapshot `e231-switched`: **15 of 15 checks
ok.** The script was reviewed before its first run together with C's; 16 points, all acted on ([review](review-scripts-b-c.md)).
The method is ostree's, from ostree 2026.4's source ([excerpts](b/ostree-2026.4-source.txt)), not the image's man page, which names
only the section: `ex-integrity.fsverity` is read as yes, no or maybe, and `ostree admin post-copy` does nothing while it is unset;
with it set, post-copy enables fs-verity on every loose regular object (symlinks skipped, "already enabled" accepted; both quoted in
the excerpts) and then on every deployment's `.ostree.cfs` ([the man page's section](b/man-ostree.repo-config.txt)). Post-copy also exits
0 when the filesystem does not support fs-verity (its loop stops at the first unsupported object), so only the measurement shows that
it worked. The image has ostree 2026.4, bootc 1.17.1, rpm-ostree 2026.3. The Python ioctl loop
([verity.py](b/verity.py)) only measured (`FS_IOC_MEASURE_VERITY`); its fallback to enable was not needed.

| Step | Seen |
|---|---|
| B3, before (General start of the e231 deployment) | 245,935 regular loose objects (187,375 `.file`, 58,105 `.dirtree`, 90 `.dirmeta`, 365 `.commit`) and 17,714 symlinks; none with fs-verity (ENODATA), nor either deployment's `.ostree.cfs`; the repository config has no `[ex-...]` section; btrfs "Used" 15,925,669,888 bytes |
| B4, `ostree admin post-copy` without the setting | exit 0 after 0.7 s; nothing changed (still 0 of 187,375) |
| B5, `ostree config set ex-integrity.fsverity maybe`, then `ostree admin post-copy` | the setting was written on the read-only `/sysroot` (exit 0, no remount; `/sysroot` was `ro` for both post-copy runs); **post-copy: exit 0 after 454.5 s**; then every one of the 245,935 regular objects has fs-verity (algorithm 1, SHA-256), and so do both deployments' `.ostree.cfs` (e231's and 0.1.8's); btrfs "Used" 17,118,593,024 bytes: **+1.19 GB (+7.5 %)** |
| B5b, the rollback after the migration (HANDOFF step 4) | 0.1.8's General entry (`next_entry=tgos-general-1`) started, `sha256:9a5aacfd78cf...`; then e231's General entry again |
| B6, a second deploy with `maybe` (`bootc switch` to `tgos:e231b`, the prototype with one changed file) | 52 s; the 11 objects it added (1 `.file`, 8 `.dirtree`, 2 `.commit`) all have fs-verity, and so does the new deployment's `.ostree.cfs` |
| B7, the setting removed, a third deploy (`tgos:e231c`, replacing the staged e231b) | 41 s; the 11 objects it added and the new `.ostree.cfs` have **no** fs-verity (ENODATA); the setting put back to `maybe` |
| B8 | the staged deployment removed (`rpm-ostree cleanup -p`); nothing staged, the booted deployment is e231 and its protected entry is `ostree:0`, not redeployed; the VM stopped; the offline snapshot `e231-migrated` |

What case B shows (VIRTUAL, one VM, one run): on an updated PC, `ostree config set ex-integrity.fsverity maybe` and `ostree admin
post-copy` switch fs-verity on for every object and every deployment's composefs image, here in 7.6 minutes for 245,935 regular
objects (187,375 of them `.file`) and with 7.5 % more space used on the VM's disk. With the setting kept, a later deploy gives its new objects and its
`.ostree.cfs` fs-verity by itself, so the migration is needed once. Without the setting, a deploy's new objects have none, so a protected start
cannot read them (as 7a shows for one object); whether such a start comes up depends on which files changed, and a protected start
of such a deploy was not tried **[UNTESTED]**. The setting must stay. How long it takes on a real PC's disk was not
measured.

## Case C: steps 5 and 7 after the migration, a layered package, and CrashAction ([c/](c/))

[e231-c.sh](c/e231-c.sh), [e231-c.log](c/e231-c.log), 17:04 to 18:02 UTC, each case from the offline snapshot `e231-migrated` (case B's
end: every object with fs-verity, e231's protected entry the default, not redeployed); the CrashAction case from `e231-switched`. **11
of 12 checks ok;** the one that failed was a fault of its own check (7a, below). Follow-ups for 7a, 7b and 7c:
[follow-up/](c/follow-up/) ([e231-c2.sh](c/follow-up/e231-c2.sh)) and two more tries of 7c ([follow-up-3/](c/follow-up-3/), [follow-up-4/](c/follow-up-4/)).

**Step 5, the protected start after the migration, without a redeploy** ([5-collect-boot.txt](c/5-collect-boot.txt)): it came up,
48 s from the start (`systemd-analyze`: 0.5 s kernel, 2.4 s initrd, 33.8 s user space). `/` is the composefs overlay with
`verity=require`; `tgos-pin-config` says "composefs with fs-verity required on this boot"; `ostree-prepare-root`: "composefs: mounted
successfully (verity=true)". **PCR 11's log is `enter-initrd`, `tgos-deployment:composefs-verity:cfs-sha256:1072df524bf2...`,
`leave-initrd`, `sysinit`, `ready`**; each digest is the SHA-256 of its string, the replay equals `tpm2_pcrread` (`8DB6DFD9D181...`),
and the word's digest is the `sha256sum` of the booted `.ostree.cfs`. K-10 passes (the image's own list names the prototype's initrd);
the prototype has no K-11. The local verdict is `met_on_virtual_tpm`. All 172,226 `.file` objects then have fs-verity (fewer than
B's 187,375: objects were pruned after B5; the symlink count had already dropped from 17,714 to 17,475 by B6's measurement and
`rpm-ostree cleanup -p` freed only 147.6 kB, so most likely at e231b's `bootc switch`, whose output was cut; which step pruned them
was not recorded). collect-boot.sh's own line "objects
sampled: 500, with fs-verity: 0" counts with the `fsverity` program, which the image lacks; it says nothing.

**7e, the word extended by hand after `ready`** (`/usr/lib/systemd/systemd-pcrextend <the word>` as root, the same start): exit 0; the
log then ends `ready`, the word again; each digest is its string's, and the replay still equals PCR 11 (`CEFB4186040C...`). So the
word is in PCR 11 twice; a reader must take only the word between `enter-initrd` and `leave-initrd`.

**5b, the same start without a TPM** (`vm-start --tpm off`; [5b-no-tpm.txt](c/5b-no-tpm.txt)): it came up in the protected entry 42 s
from the start (`systemd-analyze`: 35.1 s), with `verity=require` still in force. It did not wait for a TPM: `systemd-pcrphase-initrd`
and `tgos-measure-deployment` both ran `systemd-pcrextend --graceful`, which said "No complete TPM2 support detected, exiting
gracefully", and the units finished; IMA: "No TPM chip found, activating TPM-bypass!". The verdict is `not_met` (TPM-1 fail; K-6, K-10
and PM-2 have no measured command line). So **a protected start without a TPM goes on with nothing measured**; the measurement's
failure does not stop it.

**7a, the object behind `/usr/bin/true` replaced by a changed copy** (the original with 23 bytes appended, a line `# changed by E-231 7a` between two newlines, moved over the object on a
read-write `/sysroot`; [7a-attack.txt](c/7a-attack.txt)): in the running start `cat` and `/usr/bin/true` still worked (exit 0). After a
protected restart: "cat: /usr/bin/true: Input/output error", running it: exit 126, and the kernel "overlayfs: lower file '<object>.file'
has no fs-verity digest". The system came up (`degraded`). After a General restart (`next_entry=tgos-general-0`): `cat` exit 0, run
exit 0, and `sha256sum /usr/bin/true` is the changed object's (`f23b44c4f273...`), not the original's (`684bc05bc973...`). The check
that failed looked for the appended text with `tail -c 22`: the follow-up ([7a-general-size.txt](c/follow-up/7a-general-size.txt))
shows that `stat` gives the size the composefs image records (36,424 bytes) while reading gives the changed file's 36,447 bytes, so a
`tail -c` that seeks by the size misses the appended bytes and a stream sees them. In General mode the changed file is read in full. The changed copy had no fs-verity at all (a new inode), so the refusal
came from the missing digest; a changed copy with fs-verity switched on, whose digest differs from the image's, was not tried
**[UNTESTED]**.

**7b, the rollback deployment's `.ostree.cfs` copied over the booted one** (0.1.8's image, `c98ad545df68...`, over e231's
`1072df524bf2...`; [7b-attack.txt](c/7b-attack.txt)): the protected restart did not come up. The initrd's units finished, then
"Failed to execute /sbin/init, giving up: Input/output error" and a freeze, as in case A ([console](c/7b-protected-console.txt)). `ostree-prepare-root` mounted
the copied image, which is not the deployment's own and has no fs-verity, without complaint. The follow-up
([7b-cfs-digests.txt](c/follow-up/7b-cfs-digests.txt)) shows the most likely reason (the kernel's message was not on the console): e231's image names an fs-verity digest for each file
(`/usr/lib/systemd/systemd`: `777ac76d01b5...`, which `composefs-info measure-file` gives for the running file), while 0.1.8's image
names none (`-`) for the same object. With `verity=require` a file without a recorded digest is not read. (The follow-up's read of the object's own fs-verity
digest failed: its awk took the xattr field instead of the object path, so `FS_IOC_MEASURE_VERITY` never ran.) A swap with another
deployment's image that does record digests, where the start would be expected to come up with another word (the HANDOFF's 7b
expectation), was not tried **[UNTESTED]**. What the word in PCR 11
named in that start was not seen (nothing ran to read it).

**7c, `.ostree.cfs` renamed away, then a protected restart.** `ostree-prepare-root` fails: "Failed to mount composefs: composefs:
failed to mount: No such file or directory"; the initrd extends PCR 11 with `tgos-emergency` and opens dracut's emergency shell. The
first run waited for the wrong prompt text and did not enter it; the second and third (e231-c2.sh, e231-c3.sh) entered it, but the helper's
wait for the end marker never matched although the marker was printed (a carriage return between the newline and the marker, which
sx.py strips only when it prints), so `exit` was not typed, and the third try's longer wait could not help; the fourth ([e231-c4.sh](c/follow-up-4/e231-c4.sh),
[7c-dialogue.txt](c/follow-up-4/7c-dialogue.txt)) used fixed pauses. In the second to fourth runs **the shell is password-less**: the serial
console printed "Press Enter for system maintenance (or press Control-D to continue):", and Enter gave a root shell (`dracut:/root#`); the first run saw the same prompt but sent nothing (its log's note naming "Give root
password" matched sx.py's own error line, which repeats the pattern; the console never printed that prompt). In it,
PCR 11's log is `enter-initrd`, `leave-initrd`, `tgos-emergency` (the isolate to the emergency target stopped the phase unit), each
digest its string's, the replay equal to PCR 11 (`3D671F513620...`). After `exit`, the initrd tried its target again:
"ostree-prepare-root: Failed to create /run/ostree: File exists", `tgos-emergency` again, and a second emergency shell; there the log
is `enter-initrd`, `leave-initrd`, `tgos-emergency`, `enter-initrd`, `leave-initrd`, `tgos-emergency`, the replay again equal
(`58D3A0963645...`). No TGOS deployment word in either, and the start never left the initrd. So the HANDOFF's expectation holds
(`tgos-emergency`, then a second `enter-initrd`), and anyone at the console gets a root shell in the initrd without a password; PCR 11
shows that it happened.

**7d, `rd.systemd.mask=tgos-measure-deployment.service` on the protected entry** (written into the entry; the same command line as one
start from GRUB's editor; [7d-protected.txt](c/7d-protected.txt)): the start came up; PCR 11's log is `enter-initrd`, `leave-initrd`,
`sysinit`, `ready`, with no TGOS word, and the replay equals PCR 11. **K-6 fails**: "rd.systemd.mask=tgos-measure-deployment.service:
masks a unit for this boot ... (initrd form) - not allowed on the protected entry"; the verdict is `not_met`.

**A layered package after the migration** (`rpm-ostree install -y cowsay`, as in E-200, from the protected start;
[layered-install.txt](c/layered-install.txt)): it worked, exit 0 after 649 s, "Staging deployment...done"; no "Operation not
permitted". The layered deployment's `.ostree.cfs` has fs-verity, and so does every object afterwards (172,289 `.file`). Its protected
start ([layered-protected.txt](c/layered-protected.txt), [layered-collect-boot.txt](c/layered-collect-boot.txt)) mounts `/` with
`verity=require`, `cowsay-3.8.4-6.fc45` is installed, and PCR 11's word names the layered deployment's own image
(`cfs-sha256:d37295b108c1...`, the booted `.ostree.cfs`), between `enter-initrd` and `leave-initrd`; the replay equals PCR 11. `dev`'s
K-11 at d9236014, run in the VM from a copy of its `src` and `data` ([layered-k11-dev-d9236014.txt](c/layered-k11-dev-d9236014.txt)):
"no published list names the deployment d37295b108c1...", and the initrd is not marked `pins_deployment`, so K-11 fails, shown and
not counted. At d9236014 it fails here for every deployment (`deployments.json` is empty and no initrd is marked), so it does not tell
a layered deployment from a released one in this run; what was seen is that the word names the layered deployment's own image
(`d37295b108c1...`), not e231's (`1072df524bf2...`).

**CrashAction, from `e231-switched` (objects without fs-verity, as in case A), with `systemd.crash_action=reboot` added to the new
protected entry** ([crash-console.txt](c/crash-console.txt)): the freeze became a restart. In the 181 s after the planned restart, 7
starts gave up at `/sbin/init` ("Failed to execute /sbin/init, giving up: Input/output error" at about 3.5 s, "reboot: Restarting
system" at about 13.5 s); each time GRUB showed its menu with `TGOS (Bazzite-based) (ostree:0)`, the same protected entry, chosen, and
started it again. **It did not fall back to the other entry**: a restart loop, about 25 s per round.

## What this means for the open questions

An independent review of these records found 25 points, all confirmed and changed ([review-records.md](review-records.md)).
All VIRTUAL, one VM (`tgos-dev`; step 9 a new VM, `e231-iso`), one run of each case unless said otherwise; repro/ and step 6's fresh side are lab build facts.

- **Question 3 (migration):** the image has no `fsverity` program and the repository does not do it by itself, but ostree's own
  `ex-integrity.fsverity=maybe` and `ostree admin post-copy` do it (case B), once if the setting is kept. Without the migration the
  first protected start does not come up (case A); with it, it does (step 5). A layered package works afterwards (case C).
- **Question 2 (one digest per image):** for the prototype d1476ef, a fresh `bootc install-to-filesystem` (not started) and the updated
  VM have the same `.ostree.cfs` (step 6); for PR 167's head c4ebea4, an ISO install (step 9, VIRTUAL, one run) and the update from
  0.1.8 (step 8b) have the same `.ostree.cfs` (`c7268343...`), although their commits differ. CI computing the digest was not tried.
- **Question 4 (a protected start):** after the migration, `/` is mounted with `verity=require`, and PCR 11 reads `enter-initrd`,
  `tgos-deployment:composefs-verity:cfs-sha256:<D>`, `leave-initrd`, `sysinit`, `ready`, with `<D>` the booted `.ostree.cfs`'s
  SHA-256 and the replay equal to PCR 11 (step 5). A locally layered deployment's word names its own image, not the image's
  release (K-11 at d9236014 fails for every deployment here, so it tells nothing more).
- **The security audit's questions:** the word lands between `enter-initrd` and `leave-initrd` (case A's breakpoint, step 5). Without a
  TPM the protected start does not wait and comes up with nothing measured (5b: `systemd-pcrextend --graceful`, "exiting
  gracefully"; 42 s to a running system against 48 s with the TPM). With the measuring unit masked (7d) it comes up without the word,
  and K-6 fails on the mask (the other checks' results and the verdict's failing list were not recorded). A word extended by hand after `ready` (7e) appears a second time; only the one between `enter-initrd`
  and `leave-initrd` may count.
- **PR 138's condition for `pins_deployment`:** the word lands in the initrd: **yes**. The initrd stops a protected start when it
  cannot measure: **not met by this prototype** in the two cases tried: without a TPM the measurement ends "gracefully" and the start
  goes on (5b), and a masked unit is not run at all (7d); both are left to the verifier (TPM-1, K-6). A measurement that fails with a
  TPM present, where the unit's `FailureAction=reboot-force` should restart the PC, was not tried **[UNTESTED]**.
- **Question 5 (attacks):** a changed object without fs-verity is not read on a protected start (EIO, "has no fs-verity digest") and is read in General
  mode (7a); another
  deployment's composefs image (0.1.8's, which records no fs-verity digests) stops the start at `/sbin/init` (7b); a missing image
  opens a password-less root shell in the initrd, with `tgos-emergency` in PCR 11 (7c).
- **A start that freezes:** with `systemd.crash_action=reboot` it becomes a restart loop of the same entry, about 25 s a round, with no
  fallback to the older entry within 7 rounds (case C); without it, the PC stays frozen until someone resets it and chooses another
  entry (case A).

## Not shown

A PC; how long post-copy takes on a real disk; what GRUB or TGOS's
start counting does after more failed protected starts than the 7 seen; what PCR 11 held in 7b's frozen start.

Also not tried **[UNTESTED]**: question 5's attack of adding `composefs=` or `ostree.prepare-root.composefs=no` to the protected entry
(not in the HANDOFF's step 7); a measurement that fails with a TPM present; a changed object with fs-verity switched on; a swap with
another deployment's image that records digests; a protected start of a deploy made without `ex-integrity.fsverity`.
