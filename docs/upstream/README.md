# Reports for other projects (drafts, not filed)

**Status: nothing here has been filed or sent.** These are drafts of bug reports, comments and patches for projects
that TGOS builds on.
The owner decides whether to file each one, from which account, and under whose name. Filing needs an account on the
other project's tracker, which agents do not create (CLAUDE.md, rule 6). Each draft says where it would go, what was
already reported there, and which TGOS record holds the evidence.

The drafts contain no personal data. Where a vendor's form asks for something personal (a serial number, a contact),
the draft has a placeholder in angle brackets, to be filled in only in the form and never in this repository.

| Draft | For | Where it would go | TGOS record |
|---|---|---|---|
| [ki-82-xwayland-abort.md](ki-82-xwayland-abort.md) | A rejected command submission (`-ENOMEM`, most likely the card's memory full) makes Mesa's radeonsi abort Xwayland, which ends Steam and the game | A comment on [Mesa #16098](https://gitlab.freedesktop.org/mesa/mesa/-/work_items/16098) (first), and a comment on [xserver #1612](https://gitlab.freedesktop.org/xorg/xserver/-/work_items/1612) | KI-82, E-123, E-125, [record](../../evidence/physical/ki-82-screen-failure-2026-12-14.md) |
| [ki-80-atpx-z890.md](ki-80-atpx-z890.md) | A desktop board's BIOS offers ATPX, whose power method calls a missing ACPI object, so amdgpu powers the card down and it never comes back | A comment on [drm/amd #4591](https://gitlab.freedesktop.org/drm/amd/-/work_items/4591), and a report to the board maker's support | KI-80, E-120, D-055, [record](../../evidence/fixes/real-pc/display-wake/README.md) |
| [iommu-lockdown-and-measurement.md](iommu-lockdown-and-measurement.md) | Three kernel patches (RFC): a fix for a crash when the type of a group is written while its last device is removed, lockdown refuses switching an IOMMU group to identity, and IMA records which PCI devices the IOMMU translates (roadmap task 8) | The `iommu` list and `linux-security-module`, with `linux-integrity` and the VFIO maintainer in Cc; the patches carry no sign-off, which only the sender may add | E-109, [D-097](../decisions.md#d-097) |
| [openrgb-uaccess.md](../../evidence/input-devices-2026-12-15/upstream-drafts/openrgb-uaccess.md) | OpenRGB's udev rules (`SUBSYSTEMS=="usb\|hidraw"`) give every node of a keyboard or mouse, its input events included, to the person at the screen; where a mouse's lighting interface also declares keys (Logitech's G mice), no rule can give one without the other | A new OpenRGB issue | KI-83, E-154, D-075, [record](../../evidence/input-devices-2026-12-15/README.md) |
| [input-remapper-dbus.md](../../evidence/input-devices-2026-12-15/upstream-drafts/input-remapper-dbus.md) | input-remapper's D-Bus policy lets any local account call its root service and own its name; its root reader-service uses pipes under `/tmp` that another account can make first | A private security report to input-remapper, otherwise an issue | KI-84, KI-110, E-154, D-076, [record](../../evidence/input-devices-2026-12-15/README.md) |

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
  BOCO", now in mainline), does not change the choice of ATPX on this PC, where amdgpu logs no hybrid ATPX.
