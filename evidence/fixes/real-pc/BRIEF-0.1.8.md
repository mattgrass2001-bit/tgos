> Kept as written on 2026-12-11 by the lead (brief) or the part's engineer (report). Paths in it are relative to the repository's root. The state and the remaining steps are in HANDOFF-0.1.8.md at the root of this branch.

# Brief: TGOS 0.1.8 (read all of "Rules" and "Lab", then your own section)

TGOS is a Bazzite-based bootc image plus a Python TPM attestation agent, a development verifier, a policy engine and a dashboard. Goal: meet Epic's published
platform requirements for Easy Anti-Cheat Linux v2 honestly. 0.1.7 is released. On 2026-12-10 it was installed and started on the first real PC
(evidence/physical/first-install-2026-12-10.md in this tree; the record of the first start is in W/tgos/evidence/physical/first-start-2026-12-10.md, read-only for you).
That showed faults that the VMs never showed. 0.1.8 = those fixes + the newer Bazzite base (evidence/M4/0.1.8/base/README.md, DEVELOPMENT.md E-060).

W = <the lead's session folder>
Work tree for everybody: W/tgos-dev (branch fix/real-pc-findings). Read DEVELOPMENT.md there: section "How we work" / house rules, and the log rows named in your section.

## Rules
- Edit ONLY the files that your section owns. Others work in the same tree at the same time. If you need a change in somebody else's file, write it into your result ("needs").
- No git commit, push, stash, checkout, branch or reset: the lead commits. No GitHub, no uploads, no sign-ins. Downloads only from Fedora, Universal Blue/ghcr.io, kernel.org/GitHub sources.
- This PC is the project lead's own PC, in use. Never change it: no rpm-ostree/bootc/kargs, no /boot, no EFI variables, no TPM, no Secure Boot, no systemd units on it, nothing under /etc,
  nothing on its disks outside your scratch folder and the lab. `sudo` on the PC is allowed for exactly one command: `sudo -n W/tgos-dev/lab/host-container.sh run CMD...`.
- Honest results. House rule: nothing is complete without linked evidence; say VIRTUAL or PHYSICAL; never claim more than was seen. If a step failed or was skipped, say so with its output.
  A test must be able to fail: show that your new test fails on the old code (git stash is forbidden: copy the old file with `git show HEAD:path > /scratch`).
- Never weaken the security decision to make something pass. The anti-cheat is never circumvented, deceived or disabled.
- No personal data in the tree: no user names, home paths, ids, serials, addresses. Lab passwords never in evidence.
- Style of this project: plain, short English; comments say WHY; code lines up to about 180 characters; no new dependency without need. Match the file that you edit.
- Evidence of your work: evidence/fixes/real-pc/<your section name>/ (short README.md + raw logs, pictures as PNG under 200 KB each). Name files shorter than 80 characters.
- The finished text of your work for the project log goes into your result, not into DEVELOPMENT.md.

## Lab (VIRTUAL), on this PC in a container
- Run things in it: `sudo -n W/tgos-dev/lab/host-container.sh run bash -c '...'`. Inside, the work tree is /work/tgos, the lab data is /srv/tgos-lab (hard disk: big sequential files are fine,
  many small random writes are slow). You are root there; the disks and the TPM of the PC are out of reach on purpose.
- Unit tests: `... run bash -c 'cd /work/tgos && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_x.py'` (all tests: about 45 s; baseline 1737 passed, 10 skipped).
- VMs: lab/vm-create.sh, vm-start.sh, vm-ssh.sh, vm-stop.sh, vm-display.py (pictures, mouse, keyboard; add `--extra "-device qemu-xhci -device usb-tablet"` for the mouse), mokmanager-enroll.py.
  Name your VMs with your section's prefix (status-, inst-, menu-, base-, kern-). Never touch another prefix. At most ONE running VM per section, `--mem 3072` (4096 only if it fails with less and you say why).
- MEMORY: the lab container may use 22 GB for everybody together. Section kernel: at most 6 GB in all its small VMs; section base: at most one image build at a time and no VM while it builds. Look at
  `cat /sys/fs/cgroup/memory.current` (bytes, page cache included) and `free -m` before you start a VM; if an agent's VM dies without a reason in its log, look for the OOM killer there and say so. Stop a VM when you do not use it.
- State of the lab on 2026-12-11, 01:05 CST: the lab is proven equal to the old one: 0.1.7 rebuilt from its tag gave the published image bit for bit (image id fee3ac3c...). The 0.1.7 media are being built right now from the tag's source
  (/srv/tgos-lab/src/v0.1.7, read-only for you): /srv/tgos-lab/images/tgos/ will hold tgos-45.20261125-tgos.0.1.7-x86_64-LAB.qcow2 (user tgos, lab key; base image for VMs with `vm-create.sh NAME --base FILE`; never write to it),
  ...-installer.iso (interactive) and ...-LAB-unattended.iso, each with a .sha256 when finished. Both new Bazzite bases are being pulled (see `podman images --digests`). Do the reading, the code and the unit tests first and look again later.
- The disk is a hard disk: the first start of a VM takes minutes, not seconds. Use long time limits (600 s and more) before you call something "hung".
- Files that you or a script write from inside the container belong to root on the PC. At the end: `... run chown -R 1000:1000 /work/tgos/evidence/fixes/real-pc/<section>` (and any other file of yours under /work/tgos).
- Others edit the same tree while you test: a failing test in a file that is not yours and not caused by you is a note in your result, not your job.
- Long commands: start them with nohup in the container and look at their log; a single tool call ends after 10 minutes.
- Your scratch folder in the lab: /srv/tgos-lab/work/<section>/. Delete big files when you are done.

---

## Section "status" (prefix status-)
Owns: src/tgos/dashboard/helper.py, packaging/dashboard/tgos-status.service, packaging/dashboard/README.md, src/tgos/policy/measured.py (ONLY the reading of certificates, see 2),
tests/test_dashboard_helper.py, tests/test_dashboard_packaging.py, a new test file if needed.

1. **The status check during the start races with the boot splash.** tgos-status.service waits for plymouth-quit-wait.service; on the real PC that unit ended at 11.887 s, the check began at 11.898 s and
   plymouthd itself ended only at 12.078 s (closing a real graphics card takes time; in VMs about 1 ms). PM-2 counts live processes that still hold CAP_SYS_RAWIO from before the drop, so the snapshot said
   not_met and stayed on the dashboard. Design: the helper's `status` command waits for the processes themselves before it takes the snapshot: those that tgos-protected-hardening recorded in
   /run/tgos/protected-hardening.json (`rawio_holders`: pid, starttime = field 22 of /proc/PID/stat; `boot_id` must be this boot's). It waits only while the PC has just started (CLOCK_BOOTTIME under about three
   minutes), at most about 15 s in total, looks every 0.1 s or so, and takes the snapshot in any case afterwards: the verdict itself must stay exactly as strict as before (a process that stays makes PM-2 fail, as
   today). Junk in the file must never raise or make it wait. It says in the journal what it waited for and how long, also when it gave up. The unit's comment ("ends when plymouthd has quit") is wrong in
   this detail: correct it and the README.
   Also consider a zombie: /proc/PID still exists until the parent reaps it. Wait until the process is gone from /proc or is a zombie whose status the PM-2 scan would still count; say what you found.
   Tests: with a real child process, a reused pid (other starttime), another boot id, no file, junk, the time limit, uptime over the limit.
   Proof in a VM (Protected Gaming Mode): a boot in which the splash process needs longer to end than plymouth-quit-wait (find an honest way to delay it, for example a small process in the same situation, or a
   drop-in that stops plymouthd with SIGSTOP for a second and continues it), once with the 0.1.7 helper (not_met snapshot) and once with the new one (met_on_virtual_tpm). Python files of the installed system can
   be replaced for a test through a bind mount in /etc/systemd/system/*.d or `bootc usr-overlay`; see lab/deploy-tgos.sh.
2. **`tgos status` prints a CryptographyDeprecationWarning on real hardware**: src/tgos/policy/measured.py loads the firmware's db certificates with x509.load_der_x509_certificate (around lines 218-242 and
   293); one vendor certificate has a serial number that is not positive. The library announces an exception for a future release. Wanted: no warning on the user's screen or in the journal, and the future exception
   must not change a verdict or crash: look at what each place does with the certificate and make the failure harmless where the certificate is only named, and safe (fail closed) where it decides something. Silence
   only this one warning, only around this call. Test with a certificate that has such a serial (make one in the test with a hand-built DER or by patching; no vendor certificate in the repository).

## Section "installer" (prefix inst-)
Owns: image/installer/*, lab/iso-interactive-finish.sh, lab/image-iso.sh, tests/test_interactive_iso.py and other tests of the kickstarts (grep), docs/install-and-recovery.md (only the parts about the four points below).
Facts already found (Anaconda 45.30; its packages are unpacked in the lab under /srv/tgos-lab/anaconda/usr/...):
- pyanaconda/timezone.py time_initialize: not UTC if a bootable NTFS is found; startup_utils.start_chronyd starts chronyd in the installer; modules/timezone/installation.py ConfigureHardwareClockTask runs
  `hwclock --systohc --local`. Kickstart %post scripts run after that (modules/boss/installation.py), in the D-Bus module "runtime", not in the main process (so check which environment they have).
- etc/anaconda/anaconda.conf: `password_policies = root (quality 1, length 6) / user (quality 1, length 6, empty) / luks (quality 1, length 6)`; ui/gui/spokes/user.py: without `empty` the switch "Require a
  password to use this account" is on and cannot be changed.
- files in images/product.img are copied over the installer's root (the project already puts /usr/share/anaconda/interactive-defaults.ks there), so /etc/anaconda/conf.d/*.conf can come the same way.
1. **The clock.** On the real PC the installer wrote local time into the chip (Windows is there) and the kernel then wrote UTC over it: chronyd had put it into sync mode (`rtcsync`, the kernel's 11-minute mode), and
   the installer's kernel believes the chip is in UTC. Windows and the first start of TGOS were six hours ahead. Fix it for both ISOs. Preferred: a last %post --nochroot that stops chronyd, ends the kernel's
   sync mode (setting the time once does that: ntp_clear), writes the chip again as /mnt/sysroot/etc/adjtime says, reads it back and logs the result; never fatal. Or a better way if you find one. Prove it in a VM whose chip runs on
   local time (`-rtc base=localtime`; the VM's clock can be read through QMP) with a Windows-like disk, with chronyd synchronised for longer than 11 minutes: the old ISO shows the fault, the new one does not.
   If the fault cannot be reproduced in the VM, say why and what was shown instead.
2. **No administrator without a password.** Policy without `empty`, through product.img. Prove with pictures of the interactive ISO: the switch is on and grey.
3. **The kernel key.** The blue screen (MokManager) after the installation asks for a password (universalblue) that stands nowhere at that moment; the project lead did not know it and the installation did not start (E-063).
   a) The interactive installer must tell the person before the restart: what will come, which entries to choose, the password, and "write it down or take a photo". Find the best place that works: an Anaconda add-on in product.img (/usr/share/anaconda/addons, the
      supported way to add a page: its own page on the overview that must be visited or is always shown), a window at the end of the installation (the installer's environment has Python and GTK; gnome-kiosk is the compositor;
      scripts do not run in the main process), or a text that its configuration allows on its own pages. No patched copy of Anaconda's own files. It must never block an installation without a screen, in text mode, over VNC/RDP, or unattended (a time limit, and no window in the unattended ISO), must not steal the installation's result if it fails, and only
      appears if a key was really queued. Plain English, large enough to read from a chair.
   b) Put the key as a file where MokManager's file browser finds it at once: on the EFI partition, top level, name TGOS-KERNEL-KEY.cer (MokManager takes only .cer/.der/.crt), from
      /etc/pki/akmods/certs/akmods-ublue.der. "Enroll key from disk" asks for no password. The section "menu" adds the boot menu entry that leads there and keeps the file present on installed systems; agree on exactly
      this name. Copy it in a %post (both ISOs), not fatal.
4. **shared-efi.ks** (E-062) is not yet proven in the INTERACTIVE ISO, whose text is in interactive-defaults.ks: prove that its %pre-install runs there (a disk with a stale EFI/fedora/grub.cfg; lab/beside-windows-test.sh and
   lab/windows-disk.sh show how such disks are made; the real EFI image of the lead's PC is NOT available and not needed: make one with a fake Windows folder and an old grub.cfg).
Update the guide (docs/install-and-recovery.md) where it describes the password, the blue screen, the clock and the user page, for 0.1.8, marked as 0.1.8 where 0.1.7 differs.
For experiments do not rebuild the whole ISO: take the interactive ISO of 0.1.7 and run your changed lab/iso-interactive-finish.sh steps or exchange product.img/osbuild.ks in a copy with xorriso.

## Section "menu" (prefix menu-)
Owns: src/tgos/bootentries.py, image/files/usr/lib/systemd/system/tgos-bootentries*.service, tests/test_bootentries.py, and, only if the policy engine wrongly objects to the new lines, the PCR 8 grammar in
src/tgos/policy/measured.py together with a test (tell the lead before: section "status" edits the certificate reading in the same file; keep your edit small and separate).
**A way back to the key screen.** If the kernel key is not enrolled, GRUB says `bad shim signature` / `you need to load the kernel first` and returns to the menu; the only ways back to MokManager were Secure Boot off or another
system (E-063). Design:
- TGOS's block in /boot/grub2/custom.cfg (managed by `tgos bootentries regenerate`, run at boot, at shutdown and by the installer) gets one more entry, id `tgos-enroll-key`, titled so that a person in that situation picks it
  (for example "TGOS does not start: bad shim signature? Let this PC trust the TGOS kernel"). It prints in a few short lines what to do: "Enroll key from disk", the disk with TGOS-KERNEL-KEY.cer, that file, Continue, Yes, Reboot; no
  password is needed; waits for a key (with a long time limit); then starts MokManager: `chainloader $cmdpath/mmx64.efi` (same folder as the running GRUB; signed by Fedora, so shim accepts it).
- `set fallback=tgos-enroll-key`: GRUB tries the fallback entry by itself when the automatic start of the default entry fails (grub-core/normal/menu.c, grub_menu_execute_with_fallback). So a PC without the key lands on the
  explanation without choosing anything. The text must stay true when the default entry failed for another reason.
- Only under Secure Boot (GRUB 2.12 sets `lockdown=y`), only if the program and the key file are there (`[ -f ... ]` opens no file, see the module's docstring), never the default, harmless for next_entry, greenboot's
  boot_counter and the General mode entries. A GRUB password (superusers) must not be opened up by it: think about `--unrestricted`.
- The key file: `tgos bootentries regenerate` keeps /boot/efi/TGOS-KERNEL-KEY.cer equal to /etc/pki/akmods/certs/akmods-ublue.der (installations before 0.1.8 do not have it): write only when missing or different, atomically, never
  fail the service for it (no EFI partition, read-only, full), no other file touched. The installer writes the same file (section "installer").
- Measurements: every executed GRUB line goes into PCR 8, the definition of a menuentry too. Check with the policy engine (tgos.policy.measured, K-6, MB-2, K-1) that the new lines of a normal boot change no verdict: unit tests with the
  existing event log vectors plus the new lines, and a real boot in a VM (`tgos status` and an attestation against the lab verifier, lab/verifier-start.sh). A boot that went through MokManager ends in a restart, so it never attests.
- Prove in a VM with Secure Boot on and WITHOUT the key (a fresh VM from the LAB qcow2 has no key enrolled): pictures of the failure in 0.1.7, then with the new block: the fallback comes by itself, MokManager starts, the key is enrolled from
  disk with the keyboard, TGOS starts, `mokutil --list-enrolled` shows the key, `tgos status` is met_on_virtual_tpm. Also: the entry chosen by hand; Secure Boot off (no entry, no fallback); a GRUB password set; the file missing.
  Write down exactly which lines the MokManager screens show, for the guide and the installer's text.
- If some GRUB or shim behaviour makes a part impossible, say so with the evidence and build the best possible rest.

## Section "base" (prefix base-)
Owns: image/Containerfile, image/build/*, image/files/usr/share/ublue-os/just/60-custom.just, image/README.md, lab/bases.sh, lab/image-build.sh, lab/release-build.sh, .github/workflows/image.yml (only the base's pin and signature
check), src/tgos/__init__.py (version), data/protected-kargs.conf (do not change the protected words without asking), tests/test_update_source.py and the tests of the build steps (grep).
1. Version 0.1.8 (src/tgos/__init__.py and ARG TGOS_VERSION) on the new bases: Bazzite 45.20261207, desktop and NVIDIA, digests in evidence/M4/0.1.8/base/identity.txt. The desktop base's digest must stand in ONE place (today also in
   lab/image-build.sh and the Containerfile's default).
2. The base's signature is checked when it is pulled, in the lab and on GitHub: Universal Blue's key (evidence/M4/0.1.8/base/tools/verify.sh shows how; the key file belongs into the repository with its source and hash), for both bases,
   and a wrong key or a missing signature stops the build. Test the refusal.
3. `/dev/uhid`: the new base's package logitech-trueforce ships /usr/lib/udev/rules.d/71-logi-ffb-uhid.rules, which makes /dev/uhid writable for every user (any program could then create input devices with any name: classic input
   injection), and its other rules run modprobe and rebind drivers as root for devices with certain names. 0.1.7's base had no such rule. Read the package (all its rules, programs, what uses them), decide the smallest safe answer (for example: TGOS masks exactly this
   rule, or limits it to the seat's user as Steam's uinput rule does, and why) and say what a Logitech wheel owner loses. Compare with what 0.1.7 allowed (/dev/uinput through Steam's rule with uaccess).
   Then a build check that stops a base in which any udev rule opens an input-creating or input-reading device (uhid, uinput, hidraw*, input/event*, input/js*) to everybody, or that runs a program as root on a device name that anybody can fake
   through such a device, with a reviewed allow list for what is there today. It must fail on the new base without your fix and pass with it.
4. `ujust check-anticheat --unset-kargs` in the new base deletes lockdown=integrity, the IOMMU words and the kexec lock from the protected entry after one question (then not_met). TGOS's recipe must instead explain the TGOS way (General mode), and
   rollback-check.py (or a sister check) must stop a base in which any recipe or script deletes a protected word (data/protected-kargs.conf), with an allow list for reviewed places.
5. /usr/lib/bootc/kargs.d/10-bazzite-plymouth.toml adds `quiet rhgb`. An installation from the ISO has `rhgb quiet` already. Find out what `bootc upgrade` from 0.1.7 does with it (twice on the line? harmless for K-6 and for
   `tgos bootentries`?) and decide: keep it or remove the file in the build. Prove it with the bootc of the image (lab/image-helper-test.sh and lab/image-offline-tests.sh show how to run the image's own programs without booting).
6. Build both images (`lab/image-build.sh`, tags localhost/tgos:0.1.8-wip and localhost/tgos-nvidia:0.1.8-wip; the tree changes while others work, so this is only a trial), and compare what changed against 0.1.7 with your expectations.
The bases are pulled already if `podman images` in the lab shows them; otherwise pull them by digest (about 11 GB each).

## Section "kernel" (prefix kern-, up to 8 small VMs, at most 12 GB of memory together)
Owns: src/tgos/policy/cmdline.py, tests/test_cmdline_semantics.py, tests/test_policy_honesty.py, tests/fixtures/kernel/*, and the sweep tools under evidence/fixes/real-pc/kernel/.
Read DEVELOPMENT.md E-044 and E-058, evidence/fixes/round4c (param_sweep.py, make_effects_fixture.py), evidence/fixes/sweep-real-line (README.md, param_sweep.py).
1. Make the kernel tables for the new kernel 7.3.6-ogc4.1 (early words, initcalls, parameter effects: the three fixtures that exist for 7.3.5-ogc3.1), from the new base's own kernel and TGOS's REAL protected line (what
   image/build/gen-kargs.py makes for this kernel), with the sweep on emulated VT-d and AMD-Vi. Keep the old tables if tests still need them (installed 0.1.7 systems are judged by the same verifier).
   The sweep boots each word once: use the 24 CPU threads well, in parallel VMs. Trial first with 50 words.
2. Compare with 7.3.5: every word whose effect differs, every new word, and every word that loses a protection of Epic's list and still gets `met`. Each needs a reason or a K-6 rule.
3. systemd 262.2 (262.1 before) reads one more command-line key, `virtio_mmio.device`. Find out what it and the kernel do with it, and whether K-6 must count it. Also compare all command-line keys that systemd, dracut, ostree and bootc in the new base read with
   the old base's.
4. Other places in the source that name 7.3.5 as the tested kernel (grep in src, tests, data): which need the new one? Report those in files you do not own.