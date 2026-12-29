# Reports for other projects (drafts, not filed)

**Status: nothing here has been filed or sent.** These are drafts of bug reports, comments and patches for projects
that TGOS builds on, also for faults that every Linux gamer can meet.
The maintainer decides whether to file each one, from which account, and under whose name. Filing needs an account on the
other project's tracker, which no AI tool creates (CONTRIBUTING.md, rule 6). Each draft says where it would go, what was
already reported there, and which TGOS record holds the evidence.

The drafts contain no personal data. Where a vendor's form asks for something personal (a serial number, a contact),
the draft has a placeholder in angle brackets, to be filled in only in the form and never in this repository.

| Draft | For | Where it would go | TGOS record |
|---|---|---|---|
| [ki-82-xwayland-abort.md](ki-82-xwayland-abort.md) | A rejected command submission (`-ENOMEM`, most likely the card's memory full) makes Mesa's radeonsi abort Xwayland, which ends Steam and the game | A comment on [Mesa #16098](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/16098) (first), and a comment on [xserver #1612](https://gitlab.freedesktop.org/xorg/xserver/-/work_items/1612) | KI-82, E-123, E-125, [record](../../evidence/physical/ki-82-screen-failure-2026-12-14.md) |
| [ki-80-atpx-z890.md](ki-80-atpx-z890.md) | A desktop board's BIOS offers ATPX, whose power method calls a missing ACPI object, so amdgpu powers the card down and it never comes back | A comment on [drm/amd #4591](https://gitlab.freedesktop.org/drm/amd/-/work_items/4591), and a report to the board maker's support | KI-80, E-120, D-055, [record](../../evidence/fixes/real-pc/display-wake/README.md) |
| [iommu-lockdown-and-measurement.md](iommu-lockdown-and-measurement.md) | Three kernel patches (RFC): a fix for a crash when the type of a group is written while its last device is removed, lockdown refuses switching an IOMMU group to identity, and IMA records which PCI devices the IOMMU translates (roadmap task 8) | The `iommu` list and `linux-security-module`, with `linux-integrity` and the VFIO maintainer in Cc; the patches carry no sign-off, which only the sender may add | E-109, [D-097](../decisions.md#d-097) |
| [openrgb-uaccess.md](../../evidence/input-devices-2026-12-15/upstream-drafts/openrgb-uaccess.md) | OpenRGB's udev rules (`SUBSYSTEMS=="usb\|hidraw"`) give every node of a keyboard or mouse, its input events included, to the person at the screen; where a mouse's lighting interface also declares keys (Logitech's G mice), no rule can give one without the other | A new OpenRGB issue | KI-83, E-154, D-075, [record](../../evidence/input-devices-2026-12-15/README.md) |
| [input-remapper-dbus.md](../../evidence/input-devices-2026-12-15/upstream-drafts/input-remapper-dbus.md) | Who may call input-remapper's service. The text is private until its makers have answered | input-remapper, as a private security report | KI-84, KI-110, E-154, D-076, [record](../../evidence/input-devices-2026-12-15/README.md) |
| [input-remapper-pipes.md](input-remapper-pipes.md) | How input-remapper's helper of root treats folders of the person. The text and the patch are private until its makers have answered | input-remapper, as a private security report | KI-110, D-277, E-557 |
| [homebrew-other-accounts.md](homebrew-other-accounts.md) | How the package treats other accounts than the first one. The text is private until its makers have answered | Universal Blue's `brew` package, as a private security report | KI-324, D-278, E-558 |
| [mesa-enomem-retry.md](mesa-enomem-retry.md) | The cause of the row above, and a fix: since Mesa 26.0 radeonsi gives up after one `-ENOMEM` instead of trying again. Change of a few lines, notes; **no text to paste** | Mesa: a comment on #16098, or a merge request, in the sender's own words | KI-82, E-330, [D-165](../decisions.md#d-165), [record](../../evidence/upstream-bugs-2026-12-21/README.md#mesa) |
| [amdgpu-pin-full-card.md](amdgpu-pin-full-card.md) | Since Linux 7.3 a game that fills the Radeon's memory pushes the desktop's pictures out, because Bazzite's game boost leaves them without protection. amdgpu then refuses the next picture instead of waiting for room, and programs' own submissions are refused because of a lock, not for lack of memory. Read in the source, shown in a user-mode kernel, and the first one measured on a Radeon; no patch | The boost: the project `dmemcg-booster`, with a hint to [Bazzite 6388](https://github.com/ublue-os/bazzite/issues/6388); the kernel: a comment on [drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239), later `amd-gfx`; the refused submissions: nothing to send, upstream has a series | KI-82, KI-245, KI-248, KI-249, E-441, E-443, E-444, E-447, E-448, [D-206](../decisions.md#d-206), [D-205](../decisions.md#d-205), [record](../../evidence/fixes/vram-full/README.md) |
| [amdgpu-async-flip-full-card.md](amdgpu-async-flip-full-card.md) | With tearing on, amdgpu refuses a picture that was pushed off a full card ("Invalid argument"), although the next step would bring it back. Mainline from 7.2 on, and in an older form from 2023 until 6.13. The refusal was seen once on a card. A patch with KUnit cases, not tried on a card, not ready to send | `amd-gfx`, with the display maintainers | KI-82, KI-247, E-446 ([record](../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md), [readings of the raw traces](../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md)), E-447, E-449, [patch and tests](patches/amdgpu-async-flip-2026-12-22/README.md) |
| [kwin-x11-desktop-size.md](kwin-x11-desktop-size.md) | At many scale settings (220 % at 4K, 150 % at 1440p) KWin makes the fullscreen window of a Proton game one pixel too small or large, and the game jumps in and out of fullscreen. Change with a test, notes; **no text to paste** | KDE: a merge request for [bug 530267](https://bugs.kde.org/show_bug.cgi?id=530267), in the sender's own words | KI-190, E-331, [D-165](../decisions.md#d-165), [record](../../evidence/upstream-bugs-2026-12-21/README.md#kwin) |
| [hidp-short-reports.md](hidp-short-reports.md) | Bluetooth gamepads that send a byte less than they declare connect, but no input arrives, where the kernel handles the connection (BlueZ up to 5.72). A patch of one call, ready for a sign-off | `linux-bluetooth` | E-332, [record](../../evidence/upstream-bugs-2026-12-21/README.md#hidp) |
| [greenboot-rollback-trigger.md](greenboot-rollback-trigger.md) | On systems with layered packages greenboot often cannot take a bad update back, because it asks rpm-ostree's service, which has ended by then; and it never can for the first added package. A patch, tested without a real restart | greenboot-rs: a pull request for [issue 261](https://github.com/fedora-iot/greenboot-rs/issues/261), which somebody else opened | KI-186, KI-192, E-334, [record](../../evidence/upstream-greenboot-2026-12-22/README.md) |
| [greenboot-full-disk.md](greenboot-full-disk.md) | On a full disk greenboot ends before its checks because it cannot write its line for the login, so no start passes and a good version is left after a few starts. A change of two lines, not built | greenboot-rs: an issue or a pull request; none about it was found on 2026-12-22 | KI-252, E-454, [D-212](../decisions.md#d-212), [record](../../evidence/update-recovery-edges/README.md) |
| [btrfs-full-disk-mapped-writes.md](btrfs-full-disk-mapped-writes.md) | On a full btrfs each page of a mapped, preallocated file waits for the kernel's search for room before it is written in place. systemd's journal service hung for minutes that way, and the login screen with it. A report without a patch or a small reproducer, not ready to send | `linux-btrfs`; no report found by a web search on 2026-12-22 | KI-235, E-424, [D-198](../decisions.md#d-198) |
| [btrfs-verity-rollback-killed.md](btrfs-verity-rollback-killed.md) | A program that is killed while it enables fs-verity can make the whole btrfs read-only: the cleanup waits for room in a way that ends at once in a task that is being killed. A reproducer that shows it within a few minutes on a plain upstream kernel in a VM, and a trial patch that was tried only there | `linux-btrfs`, with `fsverity@lists.linux.dev` in Cc; no report found by two web searches on 2026-12-23 | KI-284, KI-285, E-508, [record](../../evidence/M4/0.1.10/lost-update/README.md); E-620, whole PCs in VMs, [record](../../evidence/fixes/update-stopped/README.md) |
| [xwayland-refresh-rate.md](xwayland-refresh-rate.md) | On very fast, large monitors (5120x2160 at 240 Hz, 4K at 360 Hz and more) Xwayland tells X11 programs and Proton games a refresh rate of a few Hz. A patch, tested without a monitor | xserver: a merge request for [#1936](https://gitlab.freedesktop.org/xorg/xserver/-/issues/1936), which somebody else opened | KI-221, E-400, [record](../../evidence/upstream-bugs-2026-12-22/README.md#xwayland) |
| [radv-cache-out-of-memory.md](radv-cache-out-of-memory.md) | If the graphics memory is full at the moment when a game creates a shader pipeline, RADV writes a broken entry to its shader cache, and the game crashes at every later start. Change for main, tested without a card, notes; **no text to paste** | Mesa: a merge request for [#17329](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/17329), in the sender's own words | KI-222, E-401, [record](../../evidence/upstream-bugs-2026-12-22/README.md#radv) |
| [universal-blue-bootupd-record.md](universal-blue-bootupd-record.md) | An image can carry a newer GRUB than its boot loader updater knows of, so PCs never get it. One line in the build script, tried in a container | Universal Blue: an issue or a pull request for [ublue-os/main](https://github.com/ublue-os/main) | KI-275, E-500, [D-230](../decisions.md#d-230), [record](../../evidence/M4/0.1.10/base/bootupd-record.txt) |
| [graphics-hangs.md](graphics-hangs.md) | Found while reading what happens when a graphics card hangs. A patch of two lines for the kernel: keys of `sysrq.reset_seq` that are written twice never work again. Notes: two places in amdgpu that can leave a card unusable after a restart, KWin's message that could name the program, and a udev rule of Bazzite's that cannot match; **notes only, no text to paste** | `linux-input`; for the notes a person in their own words, after a look into each tracker | KI-336, KI-339, E-580, E-581, [record](../../evidence/fixes/graphics-hangs/README.md) |
| [services-that-ask-nobody.md](services-that-ask-nobody.md) | Six short reports: services and rules of Waydroid, libratbag, Cardwire, uupd, OpenRGB and Bazzite that do something with root's rights for any program without asking | Private security reports to each project, otherwise issues | KI-212, KI-265, KI-266, KI-267, E-385, E-486, E-488, E-489 |
| [bazzite-locked-pc.md](bazzite-locked-pc.md) | Two reports: SD cards at a locked PC, and the program that opens an encrypted disk with the TPM. The texts are private until Bazzite has answered | Bazzite: the first as a private security report, the second as an issue | KI-318, KI-316, E-550, E-547 |
| [tpm2-tools-declared-digest-sizes.md](tpm2-tools-declared-digest-sizes.md) | How `tpm2_eventlog` treats the digest sizes that a log declares. The text and the patch are private until the project has answered | tpm2-tools, as a private security report | D-218, E-556 |
| [systemd-image-mounter-and-tmpfiles.md](systemd-image-mounter-and-tmpfiles.md) | Facts, not texts: `systemd-mountfsd` has the kernel read the partition table of a program's image before it asks for the password, and the manual of `tmpfiles.d` says the wrong order for lines of the type `z` | systemd, as two issues in the sender's own words; its rules forbid a text by an AI | KI-264, D-236, D-260 |
| [terra-hid-fanatecff.md](terra-hid-fanatecff.md) | The driver for Fanatec wheels cannot be installed from Terra anymore, because its package asks for a file that was renamed. Facts and what to change; **no text to paste** | Terra: an issue or a pull request for [terrapkg/packages](https://github.com/terrapkg/packages), in the sender's own words | KI-277, E-500, [record](../../evidence/M4/0.1.10/base/reviews.md) |
| [terra-xwayland-version.md](terra-xwayland-version.md) | Terra's repository for Fedora 45 still offers a release candidate of Xwayland without the repairs of November 2026, beside the repaired 24.1.15. Its number is higher, so Bazzite installs it. Facts and what would repair it; **no text to paste** | Terra: an issue for [terrapkg/packages](https://github.com/terrapkg/packages), or one for [Bazzite](https://github.com/ublue-os/bazzite), in the sender's own words | KI-735, E-1120, [D-585](../decisions.md#d-585), [record](../../evidence/fixes/xwayland/README.md) |
| [kwin-mixed-scales.md](kwin-mixed-scales.md) | Beside a screen with a larger scale KDE tells X11 programs and Proton games that a screen is larger than it is, and sometimes a refresh rate of a few Hz. The size is reported already; the numbers, the rate, and that Xwayland 26 does not repair it for Proton are new. **Notes only, no text to paste** | KDE: a comment on [bug 502390](https://bugs.kde.org/show_bug.cgi?id=502390), in the sender's own words | KI-736, E-1120, [record](../../evidence/fixes/xwayland/README.md) |
| [pipewire-fmod-no-microphone.md](pipewire-fmod-no-microphone.md) | A Linux game with the FMOD sound library (Project Zomboid) is reported to crash at start with PipeWire 1.6.12 on a PC without a microphone. Notes from reading; not reproduced, no fix; **no text to paste** | PipeWire: at most a comment on [#5624](https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/5624), in the sender's own words | KI-220, E-402, [D-190](../decisions.md#d-190) |
| [kscreenlocker-lost-answer.md](kscreenlocker-lost-answer.md) | The page that is built into the lock, for the case that the desktop's lock page can't be loaded, never opens the PC: its answer comes before the question is kept. What to change; **no text to paste** | KDE's kscreenlocker: an issue or a merge request in a person's own words | KI-630, E-1020 |
| [plasma-login-late-signal.md](plasma-login-late-signal.md) | The right password and then a black screen: a signal of the console ends the session's script, and the next sign-in screen is refused while the last one is ending. What to change; **no text to paste** | KDE's plasma-login-manager: an issue |

## What each project says about AI

Read on 2026-12-21 in each project's own repository, where no other date is given. These drafts are written by an AI, so the rules decide in what form
they can be used. Read them again before filing: they are new and change.

| Project | Rule | What follows for the drafts here |
|---|---|---|
| Mesa ([submittingpatches.rst](https://gitlab.freedesktop.org/mesa/mesa/-/blob/main/docs/submittingpatches.rst)) | An AI should not write code comments, commit messages or GitLab comments: "all text should be their own words". No tool may submit anything on its own. Code made with an AI is accepted if that is disclosed (`Assisted-by: LLM` or `Generated-by: LLM`, without the model's name and without `Co-authored-by`), and the sender must understand it. | The code can be used. The text of [ki-82-xwayland-abort.md](ki-82-xwayland-abort.md) for #16098 **must not be pasted**; it is material for a comment that a person writes by hand |
| KWin (`AGENTS.md` in [its repository](https://invent.kde.org/plasma/kwin/-/blob/master/AGENTS.md)) | An AI must never submit a bug report or a merge request, and must not write commit messages, descriptions of merge requests, analyses for bug reports, or answers in a review. | The code is a plain diff without a message. A person writes everything else by hand, and answers the reviewers |
| Linux kernel (`Documentation/process/coding-assistants.rst` and `generated-content.rst`) | An AI may help, with a reproducer, a fix, a `Fixes:` tag and a detailed message. It must not add `Signed-off-by` and must never send anything. The use of a tool is to be named. | The patches are complete except for the sender's `Signed-off-by` |
| greenboot-rs ([its repository](https://github.com/fedora-iot/greenboot-rs), read on 2026-12-22) | No rule found. Its own commits name an AI's help with `Assisted-by:` and the model's name. | The patch is complete except for the sender's `Signed-off-by` |
| xserver with Xwayland ([its repository](https://gitlab.freedesktop.org/xorg/xserver), read on 2026-12-22) | No rule found in its documents. Commits in its history name an AI's help with `Assisted-by:`. | The patch is complete except for the sender's name and `Signed-off-by`. |
| PipeWire (`AGENTS.md` in [its repository](https://gitlab.freedesktop.org/pipewire/pipewire), read on 2026-12-22) | An AI must not post anything on GitLab. Commits made with one are allowed, but a person must open the merge request, write issue texts and comments, and answer the reviewers. An AI is not to speculate about causes in an issue. | Notes only |
| Terra ([policies](https://docs.terrapkg.com/contributing/policies/), read on 2026-12-22) | An AI must not write the text of an issue, a pull request or a comment. A spec file must not come from one entirely; help with it is allowed and must be named. | Facts only |
| Universal Blue's `main` (its `CONTRIBUTING.md`, read on 2026-12-22) | No rule found. | Say that an AI helped |
| Others (OpenRGB, input-remapper, drm/amd's tracker, board makers) | Not looked up yet. | Look before filing |

**A rule for reading, too:** the `robots.txt` of gitlab.freedesktop.org (Mesa, xserver, drm/amd, PipeWire) shuts out automated
readers, AI agents by name. This was noticed on 2026-12-22, after AI tools had read its trackers through the public API for
the searches of 2026-12-15 to 2026-12-22. They use a web search and git instead, and link the issue for a person to open. It happened once more on 2026-12-22 and 2026-12-23, for E-580: 298 reports of drm/amd were read through the API.

## What was already reported upstream (checked on 2026-12-15, E-126)

Read through GitLab's public API and `gh`, without signing in. Other people's comments are summarized, not copied.

- **[Mesa #16098](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/16098)** "amdgpu winsys aborts non-robust
  processes when CS submission returns transient -ENOMEM" (opened 2026-08-15, open, label `radeonsi`). The same fault on
  an RX 9070 XT, where the process that died was GNOME Shell. It asks Mesa not to treat `-ENOMEM` as a lost context. One
  comment (2026-12-03) adds the same abort with Mesa 26.3.1 on a Bazzite 7.3.5 kernel, with one game and the desktop, and
  links Bazzite's [issue 6487](https://github.com/ublue-os/bazzite/issues/6487) (open, no replies). No answer from a
  Mesa developer yet. Nobody there has reported the case where the process that dies is Xwayland.
- **[xserver #1612](https://gitlab.freedesktop.org/xorg/xserver/-/work_items/1612)** "Xwayland crashes when a GPU
  reset happens" (opened 2023-12-18 by a KWin developer, open, label `glamor`, last activity 2024-10-23). Glamor would
  need a robust context and a way to recreate it. An Xwayland developer replied that restoring the X clients' pixmaps in
  a new context would be hard, and that he considers radeonsi's killing of Xwayland a radeonsi bug. No merge request
  for a robust glamor context was found (searched for "robust", "GPU reset", "reset notification", "context loss").
- **[drm/amd #4591](https://gitlab.freedesktop.org/drm/amd/-/work_items/4591)** (opened 2025-09-21, open, ASUS ROG
  STRIX Z890-F, RX 9070 XT, card without a monitor). An AMD kernel maintainer called it a BIOS bug, said he would not
  expect ATPX on a desktop, and attached a patch that filters ATPX methods (2025-09-22). The reporter wrote on
  2025-09-24 that with the patch the card no longer dropped out; his log of the next day shows `Using BOCO for runtime
  pm`. In D3cold the card's fans then spun, which the maintainers put down to the platform. On 2025-11-08 the reporter
  linked a disassembly of the table (`SSDT` `AmdRef`/`AmdPeg`, length 0x0CBD), in which ATPX function 2 calls
  `\_SB.PC00.PEG0.PEGP._OFF` and `_ON`. The development PC's table has the same header (E-126). No commit with
  that change was found in mainline or in AMD's `amd-staging-drm-next` (the history of `amdgpu_atpx_handler.c`, and a
  search of mainline commits for "ATPX"). The patch itself could not be downloaded without signing in, so it was not
  read.
- **[drm/amd #6221](https://gitlab.freedesktop.org/drm/amd/-/work_items/6221)** (opened 2026-11-30, open, ASUS TUF
  GAMING Z890-PRO WIFI, RX 9070 XT). The same BIOS table, `SSDT` with OEM id `AmdRef` and table id `AmdPeg`, calls the
  missing `\_SB.PC00.PEG0.PEGP._OFF` and `_ON`. No replies.
- **[Mesa MR 45949](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/45949)** (closed 2026-11-06, not
  merged) tried to make video contexts robust so that a rejected submission would not abort the process. A reviewer
  noted that a context which has had a reset rejects later submissions, so going on needs a new context: the same
  limit as for a robust Xwayland (see the KI-82 draft).
- **[drm/amd #5980](https://gitlab.freedesktop.org/drm/amd/-/work_items/5980)** (closed) is a different case: a hybrid
  ATPX and an external card without `_PR3`. Its fix, mainline commit `28f3d169f162` ("drm/amdgpu: require _PR3 for
  BOCO", now in mainline), does not change the choice of ATPX on the development PC, where amdgpu logs no hybrid ATPX.

**Added on 2026-12-22 (E-447), from public mailing list archives:**

- **TTM: submissions refused with `-ENOMEM` because of a lock.** A series that lets TTM lock through the submission's `drm_exec` was posted by Christian König in July 2024, taken up again by Natalie Vock on 2026-07-03, with a second version on
  2026-07-06, and posted in another form by Christian König on 2026-07-10. Mainline of 2026-12-21 does not have it. The four pages and what each shows: [amdgpu-pin-full-card.md, part C](amdgpu-pin-full-card.md#c-ttm-a-programs-submission-is-refused-although-the-pcs-memory-has-room).
  A later version may exist: only these pages were opened for this entry.
- **amdgpu: tearing flips refused when the kind of memory changes.** Discussed for APUs in June 2026, without an agreed patch: [amdgpu-async-flip-full-card.md](amdgpu-async-flip-full-card.md#what-upstream-already-has).

## Looked at on 2026-12-21 and left alone (E-333)

A search for faults that hit many gamers and that nobody has fixed yet. These already have somebody or something:

- **Logitech G920 and other HID++ wheels, no force feedback since Linux 7.3**
  ([kernel bug 222286](https://bugzilla.kernel.org/show_bug.cgi?id=222286), caused by `544315e40172`): fixed in the HID
  maintainers' tree as `ef8cb92017fa`, on its way to 7.4. Bazzite's kernels in 0.1.8 and later already carry a repair of this kind, read in the module's machine code; no wheel was tried (KI-191).
- **The Radeon's memory is full and the kernel refuses to pin the screen's picture**:
  [drm/amd #6239](https://gitlab.freedesktop.org/drm/amd/-/work_items/6239) (2026-12-03, RX 9070 XT, open, no answer yet) has
  the measurements that TGOS lacks for KI-82. It names 7.1.3 as affected too, which speaks against a fault that came only
  with 7.3, as [Bazzite issue 6388](https://github.com/ublue-os/bazzite/issues/6388) suggests (7.2.9 good, 7.3.4 bad).
  *Later the same night (E-441):* a change in Linux 7.3 fits Bazzite's report and TGOS's two cases, and an older one, in 5.19, fits #6239; see
  [amdgpu-pin-full-card.md](amdgpu-pin-full-card.md). *Later on 2026-12-22 (E-447):* for KI-82's second case one reading of the card's memory was found
  ([readings](../../evidence/physical/ki-82-readings-2026-12-22.md)).
- **Brook fighting board** ([kernel bug 221812](https://bugzilla.kernel.org/show_bug.cgi?id=221812)): a maintainer's test
  patch waits for the reporter.
- **KWin's pointer at the screen's edge** ([KDE bug 528076](https://bugs.kde.org/show_bug.cgi?id=528076)): fixed by a merge
  request on 2026-12-14.
- **Razer Leviathan V2 X** ([kernel bug 221728](https://bugzilla.kernel.org/show_bug.cgi?id=221728)): fixed in 7.3.

## Looked at on 2026-12-22 and left alone (E-402)

A second search, for reports from October to December 2026. These already have somebody or something:

- **KWin: the pointer jumps in SDL games** ([KDE bug 528162](https://bugs.kde.org/show_bug.cgi?id=528162)): fixed in 6.8.4, which
  the base has.
- **PipeWire: unplugging a USB sound device ends the sound of the whole session** (issue 5665): by its message, `fa192b519` on the 1.6 branch,
  after 1.6.12, cures this kind of fault (it names issue 5568). TGOS gets it with the base's next PipeWire.
- **Mesa: a game on an RX 9000 card aborts on very large draws** (#17257), **Xwayland: flicker with NVIDIA** (xserver #1953) and
  **Xwayland: a deadlock** (xserver #1924): each has an open merge request.
- **PipeWire: crackling while the clock is being set** (issue 5675) and **all sound stops after an SDL3 game reopens its stream**
  (issue 5551, seen with a special filter chain): open, not looked into.
- The many reports of a hanging Radeon in Mesa's tracker need a card.
