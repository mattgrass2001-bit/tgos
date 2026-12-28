# Review of research/deployment-pinning.md (E-230, D-115)

Reviewer: independent. Checked against /tmp/pin-research (sha256 of otcore-prepare-root.c, ostree-sysroot-deploy.c,
unit.xml, sulogin.c match upstream-sources.txt), the 0.1.8 initrd (re-listed and extracted into /tmp/pin-review/out),
and extra upstream fetches in /tmp/pin-review (libcomposefs lcfs-mount.c, dracut emergency.service, dracut-util,
systemd efivars.c / kernel-command-line.xml / pcrextend.c). Nothing was booted.

## Confirmed
- C-1 Config precedence: otcore_load_config() loads usr/lib then etc; g_key_file_load_from_data() on a non-empty
  GKeyFile clears it first (glib), so the last file replaces the whole file (otcore-prepare-root.c 143-167). It reads
  the initrd's own `/` (ostree-prepare-root.c 262-269), so a file written into the initrd's /etc works.
- C-2 Karg cannot enable verity: karg handling at otcore-prepare-root.c 259-276: "signed" sets signed+verity;
  anything else goes through the tristate parser (yes/no/maybe), which refuses "verity", and forces is_signed=false.
- C-3 Keys: loaded only at line 230 (`is_signed && load_keys`), before the karg is read. Correct.
- C-4 Fact 5: ostree-repo-composefs.c 323-356 (digest set only if FS_IOC_MEASURE_VERITY succeeds on the object;
  `else if (verity == YES)` computes from content); sysroot-deploy.c 683-687 (2 only when the deployment's config
  requires verity). Correct.
- C-5 Passwordless shell: initrd etc/passwd has `root::0:0::/root:/bin/sh`. sulogin getrootpwent() (sulogin.c 546-566)
  returns the library entry as is unless the field is "x"; empty password -> `doshell++` for any answer
  (1195-1225). The shadow file is irrelevant. dracut-emergency defaults rd.shell to 1 (`getargbool 1 rd.shell`).
- C-6 `ostree-prepare-root.service` has OnFailure=emergency.target; emergency.target Requires=emergency.service; the
  shell exits to `systemctl --fail --no-block default`, so the boot goes on (dracut's emergency.service).
- C-7 `measured-os` karg: efivars.c efi_measured_os() reads `systemd.tpm2_measured_os` with proc_cmdline_get_bool
  (last occurrence wins), then falls back to measured-uki. pcrextend has `--graceful` (no TPM -> exit 0).
- C-8 Upstream line references in upstream-sources.txt are right to within 1-2 lines (e.g. unit.xml measured-os row
  is 1697-1699, sysroot-deploy block 673-693). Nits only.
- C-9 Barrier idea itself: a hash-extend chain cannot be un-extended, so root after switch-root cannot insert an
  event between enter-initrd and leave-initrd, provided the verifier replays the whole log strictly (no extra events).

## Findings
### PF-1 wrong fact: "the image itself must have fs-verity" (Option B step 2)
Claim: with `enabled = verity` "overlayfs then refuses every file of /usr ... and the image itself must have fs-verity".
Found: in verity mode ostree only passes LCFS_MOUNT_FLAGS_REQUIRE_VERITY without an expected digest
(otcore-prepare-root.c 710-713). libcomposefs lcfs-mount.c 211-224 (lcfs_validate_verity_fd) checks the image file only
when expected_fsverity_digest is set, which happens only in signed mode (otcore-prepare-root.c 696-702). REQUIRE_VERITY
becomes overlay `verity=require` (lcfs-mount.c 406-410), which applies to the backing object files, not to the
.ostree.cfs file. composefs.md 41-46 says the same ("backing OSTree object ... validated by the digest stored in
.ostree.cfs"). So a swapped or unprotected .ostree.cfs mounts without error in `verity` mode; the pin is only the
measurement, and step 3 needs the digest of the file. The same sentence in D-115 context and the question list
(attack "exchange .ostree.cfs") inherit this.
Correction: say verity mode does NOT require verity on the image. The TGOS unit must fail closed (measure
`unpinned`, or compute the digest itself) when FS_IOC_MEASURE_VERITY gives ENODATA on `.ostree.cfs`. Whether the image
has verity depends on the repo's `[ex-integrity] fsverity` at deploy time (ostree_repo_checkout_composefs ->
_ostree_tmpf_fsverity), so step 7 must require it.
### PF-2 wrong fact: drop-in on the wrong unit (Option B step 4, fact 4)
Claim: "A drop-in for dracut-emergency.service first extends PCR 11 with tgos-emergency".
Found: the failure path named in fact 4 is ostree-prepare-root.service -> emergency.target -> emergency.service
(emergency.target: `Requires=emergency.service`, extracted from the initrd). In the cpio, emergency.service and
rescue.service are hardlinks (emergency.service lists size 0, rescue.service 694; same dracut source file); its
ExecStart is /usr/bin/dracut-emergency. dracut-emergency.service is used only by dracut's emergency_shell()/die()
shell function (dracut-lib.sh 860-865, 901-933). The evidence file prints dracut-emergency.service, not
emergency.service, so it does not show the relevant unit. Other entry points: rescue.service, debug-shell.service
(karg systemd.debug_shell, present in the initrd), `rd.break` hooks, initrd-switch-root.service OnFailure=emergency.target.
Correction: put the guard in one place all share, or remove the shell on protected boots: do not ship sulogin/dracut-emergency
in the TGOS initrd for protected boots, or drop-in emergency.service, rescue.service, dracut-emergency.service and
debug-shell.service (ExecStartPre, ordered before sulogin). Add the evidence of emergency.service/rescue.service.
### PF-3 wrong fact / overclaim: `rd.shell=0` via /etc/cmdline.d (step 4)
Claim: "The module also sets rd.shell=0 for protected boots."
Found: dracut-lib.sh getcmdline() 126-157 builds `ETC_D ETC PROC RUN`, and dracut-util getarg keeps the last match,
so a karg `rd.shell=1` (or any `rd.break`) in /proc/cmdline overrides a file in /etc/cmdline.d. Also dracut-emergency
line 30: `getargbool 1 rd.shell || getarg rd.break` - with `rd.break` present (any value) a shell starts even if rd.shell=0.
Kargs are measured (GRUB), so K-6 could reject them, but then K-6, not rd.shell=0, is the control. The note should say
K-6 must refuse `rd.shell`, `rd.break`, `rd.emergency`, `systemd.debug_shell`, `rd.systemd.unit`, `systemd.unit`,
`systemd.mask`/`systemd.wants`, `systemd.tpm2_measured_os` (a later `=0` skips every measurement; fail-closed only
because K-11 then sees no events), `composefs=`/`composefs.digest=` (see PF-8).
Also: with rd.shell=0, dracut-emergency's default action is poweroff (`_emergency_action=poweroff`): a failed protected
boot powers off with no shell. See PF-7.
### PF-4 missing risk: emergency isolate already extends `leave-initrd`
ostree-prepare-root.service has `OnFailureJobMode=isolate` (initrd file). Isolating emergency.target stops
systemd-pcrphase-initrd.service (RemainAfterExit, no IgnoreOnIsolate) and its ExecStop extends `leave-initrd`
(file lines 24-25). So on the failure path the shell runs AFTER leave-initrd; on exit `systemctl default` starts
initrd.target again and pcrphase-initrd runs `enter-initrd` a second time. The log then reads
enter, leave, enter, [shell events], TGOS event, leave. The note's K-11 ("exactly enter-initrd, TGOS event,
leave-initrd") rejects this only if implemented strictly; and a root shell could forge `tgos-deployment:...` words with
systemd-pcrextend. The `tgos-emergency` marker is a second line of defense; the verifier's strict sequence is the
first. Say so, and add a test: delete .ostree.cfs, exit the shell, check the log has the duplicate enter-initrd.
### PF-5 overclaim: "ordering" of the TGOS unit and the barrier (step 3)
`systemd-pcrphase-initrd.service` has After=tpm2.target but no ordering against ostree-prepare-root.service;
only `Before=sysinit.target ... initrd-switch-root.target`. The TGOS unit needs explicit
After=systemd-pcrphase-initrd.service ostree-prepare-root.service, Before=initrd-switch-root.target, a Wants/WantedBy
that pulls it into initrd.target (nothing else does), and must NOT be conditioned in a way that skips it when
pcrphase runs. The note says this loosely; spell it out. Note that `Before=initrd-switch-root.target` and pcrphase's
ExecStop (leave-initrd, at stop) also need the TGOS unit to have RemainAfterExit and run before the stop; otherwise on
stop the order is leave-initrd then nothing, fine, but the stop order must be checked in the VM (Question 4).
### PF-6 missing risk: PC without a usable TPM, loops, and --graceful
Step 3 copies `FailureAction=reboot-force`. pcrphase-initrd uses `--graceful` (no TPM -> exit 0, no event). A TGOS unit
that calls systemd-pcrextend without `--graceful` reboots forever on a PC whose TPM is off/cleared/absent (pcrextend.c
`arg_graceful`, "Exit gracefully if no TPM2 device is found"), on the protected entry only. With `--graceful` there is
no event and K-11 gives not_met - correct, but write that. Also tpm2.target has Wants=dev-tpmrm0.device: with no TPM
the boot waits for the device job timeout (90 s default) first. Add to the lab questions.
### PF-7 missing risk: brick/lock-out of the protected entry
(a) Verity mode makes prepare-root fail hard (`composefs: failed to mount`) and, with rd.shell=0, the default action is
poweroff, with no message on screen. Any layered, rebased or new deployment whose .ostree.cfs lacks digests fails at
first file read (see PF-9, not at mount). Say what the user sees and that General mode must stay the default GRUB entry.
(b) The booted deployment's `.ostree.cfs` was made when the deployment was staged, and ostree adds a digest only for
objects that had verity then (ostree-repo-composefs.c 323-356). Turning verity on for all objects LATER (step 7) does
not rewrite any existing .ostree.cfs; each deployment must be re-created (re-deploy/rebase) with verity required, and
older deployments in the rollback slot still boot only in General mode. Step 7 and Question 3 ("Do older deployments
still boot?") should say this, since the migration as written would not make the current image bootable under verity.
(c) A TGOS update changes the digest of the .ostree.cfs; the published list and the PC must be consistent at the
moment of the update, or a protected boot is `not_met` until the list is fetched.
### PF-8 missing risk: other karg / unit paths in the 0.1.8 initrd
The initrd has bootc-root-setup.service (`ConditionKernelCommandLine=|composefs`, `|composefs.digest`, After=
ostree-prepare-root.service, `/usr/lib/bootc/initramfs-setup setup-root`). A `composefs=` karg would run bootc's native
setup after ostree's. Not in note's K-6 list. Likewise initrd.target / initrd-root-fs.target are OnFailure=
emergency.target with `replace-irreversibly`. Add `composefs=` and `composefs.digest=` to the refused kargs, and
question 5 should include them.
### PF-9 overclaim: overlayfs verity semantics
"overlayfs then refuses every file of /usr whose fs-verity digest differs". The check is lazy: overlayfs verifies a
lower data file when it is opened (EIO on mismatch), not at mount, and only for files that are metacopy redirects
carrying a `trusted.overlay.verity` digest. Files whose digest is missing in the image fail under verity=require
(EIO) rather than being skipped (kernel overlayfs doc, "verity=require"); empty files, dirs and symlinks have no data
lower and are not checked; /etc and /var are not part of it. So a tampered object is detected on first use, not at boot,
and not by the measurement; the pin is "this .ostree.cfs digest + kernel enforcement". State this, and that it
depends on the kernel (7.3.6 here) and on `CONFIG_OVERLAY_FS` verity support, [UNTESTED].
### PF-10 overclaim: "A pin through the TPM quote" on reading the digest in the initrd
Step 3 reads "the fs-verity digest of `.ostree.cfs`". In verity mode that file need not have verity (PF-1) and the
mounted image could differ from a file read later (TOCTOU is only a risk if an attacker runs in the initrd, i.e. the
shell case PF-2). Prepare-root records whether verity was used (OTCORE_RUN_BOOTED_KEY_COMPOSEFS_VERITY, journal line
"composefs: mounted successfully (verity=%s)"); the unit should check that too [UNTESTED where it is stored]. Also say the measured value is the
image digest, which covers per-file digests only because verity=2 computed them (C-4).
### PF-11 nit: transcribing `/etc/ostree/prepare-root.conf`
Because the file replaces /usr/lib's whole file (C-1), step 2's file must also carry `[sysroot] readonly = true`
(the 0.1.8 file has it). It is implied by composefs enabled (ostree-prepare-root.c 280-285) but write it out.
### PF-12 nit: "systemd v261" and "also fact 3"
Fact 3 lists `systemd-pcrphase-initrd.service` as the barrier and "other measured-os services": the initrd contains
only that one (dracut module 11systemd-pcrextend installs only pcrphase-initrd + pcrextend; no pcrosseparator, no
pcrnvdone, no pcrphase-sysinit in the initrd list). In the real root: pcrphase-sysinit (PCR 11 `sysinit`), pcrphase
(`ready`), pcrmachine and pcrfs-root (PCR 15), pcrlogin (NvPCR), all measured-os; the pcrosseparator/pcrnvdone units
(PCRs 0-7,9,12-14 and kernel-initrd) exist in the real root image but are ConditionPathExists=/etc/initrd-release, so
they do not run there. With `systemd.tpm2_measured_os=1` on GRUB, PCR 15 gets machine-id and file-system events (the
note already knows PCR 15), so Question 4's answer is mostly in the unit files and can be written down now.
### PF-13 nit: evidence scope
README says the evidence file holds "the full text of ... dracut-emergency.service" - it does, but not
emergency.service/rescue.service/emergency.target (PF-2). The 0.1.8 `ostree-prepare-root` binary contains
`rootfs_config->require_verity` and "Missing signature for fsverity in composefs image" but the literals "verity" and
"signed" are not separate strings (tail-merged), so "0.1.8's binary accepts `enabled = verity`" rests on the source of
main plus those strings; say "shown by main's source, consistent with the binary's strings", not "read from 0.1.8".
### PF-14 missing (answer to the question on `validate_signature` with NULL keys)
karg `signed` with config not `signed`: pubkeys stays NULL (230). In signed mode the code reaches
`validate_signature(commit_data, signatures, NULL)` (otcore-prepare-root.c 687, 403-407) only if the commit has
signatures; `g_assert (pubkeys)` then aborts prepare-root (SIGABRT), and without commitmeta/signatures it fails with
"No commitmeta"/"no signatures". Either way boot fails to the emergency target; it never downgrades. So the
note's "loads no keys" is right, but add "so `signed` on the command line makes the boot fail (assert), it does not pin".

## Not found wrong
- Option A rejection reasoning (config applies to every boot) is consistent with C-1.
- The statement "the command line can only switch composefs off" is right (`no`; `maybe` also lowers verity? it
  leaves require_verity set from config, see below).
- Detail worth adding to fact 2: a karg `ostree.prepare-root.composefs=yes|maybe` does NOT clear `require_verity` set
  by the config's `verity` (only is_signed is cleared, lines 270-275); so with the TGOS file `enabled = verity` a karg
  `=yes` still requires verity (only `=no` turns composefs off). The note says the karg yields `unpinned` - it
  yields a boot WITHOUT composefs (`=no`, then /usr is the plain deploy dir, nothing mounted), which is a different
  unpinned state; the measurement unit must detect "composefs not mounted" separately (check
  /run/ostree-booted `composefs` key), which the note does mention in step 3.
