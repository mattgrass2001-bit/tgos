# Draft: lock down and measure the IOMMU domain type of groups (Linux kernel, roadmap task 8)

**Status: draft, not sent.** Three kernel patches and a cover letter; whether to send them is not decided. See
[README.md](README.md). Sending them puts the sender's name and e-mail address on public mailing lists for good, and the
sender must be able to answer the maintainers' questions about the code. Both count in that decision.

The patches, as `git format-patch` wrote them against v7.4-rc7: [patches/iommu-2026-12-15/](patches/iommu-2026-12-15/).
They are kernel code, so they are under the kernel's license, GPL-2.0-only, not this repository's Apache-2.0
([NOTICE](../../NOTICE), [D-098](../decisions.md#d-098)). The tests and their logs: [evidence/upstream-iommu-2026-12-15/](../../evidence/upstream-iommu-2026-12-15/README.md)
(DEVELOPMENT.md E-109). Why they are built this way: [D-097](../decisions.md#d-097). Every result is VIRTUAL: QEMU
with an emulated Intel IOMMU, in a cloud container.

## What the three patches do

1. **[RFC PATCH 1/3] A fix for a crash in unpatched Linux** ([0001](patches/iommu-2026-12-15/0001-iommu-Check-the-default-domain-under-the-group-mutex.patch)).
   Found while testing the other two. If root writes `DMA-FQ` to a group's type file while the group's last device is
   being removed, the kernel dereferences a NULL pointer: the default domain is freed when the last device leaves the
   group (since Linux 6.5), and the write checks for it before it takes the group's lock. In QEMU on unpatched
   v7.4-rc7 a stress test hit the oops in three of three runs; with the fix, none. The patch checks again under the
   lock and carries a `Fixes:` tag, so that it can be taken on its own, without the RFC prefix, and go to the stable
   kernels. It only matters to root, so
   the kernel's threat model (`Documentation/process/threat-model.rst`) makes it an ordinary bug, not a security one.
2. **[RFC PATCH 2/3] A lockdown gate** ([0002](patches/iommu-2026-12-15/0002-iommu-Refuse-identity-default-domains-through-sysfs-.patch)).
   Today root can switch an IOMMU group whose devices have no driver bound to an identity domain by writing to
   `/sys/kernel/iommu_groups/<n>/type`, and no lockdown check applies (threat-model R2). The patch adds the lockdown
   reason `LOCKDOWN_UNRESTRICTED_DMA` ("unrestricted device DMA") and refuses `identity` under `lockdown=integrity`.
   `DMA`, `DMA-FQ` and `auto` stay allowed: `auto` gives the type the group had at boot, which a remove and rescan of
   the device gives too. Error codes do not change, except that under lockdown `identity` fails with `EPERM` whoever
   writes it.
3. **[RFC PATCH 3/3] A measured record of the IOMMU state** ([0003](patches/iommu-2026-12-15/0003-iommu-Measure-the-IOMMU-state-of-PCI-devices-as-IMA-.patch)).
   The kernel records, as IMA critical data with the label `iommu`: the configured default type, strict or lazy
   invalidation, how many IOMMUs are registered, one line per PCI device with its group and the group's default
   domain type, how many PCI devices have no group, and how many are not known to be translated. With an IMA rule such
   as `measure func=CRITICAL_DATA label=iommu`, the record goes into the IMA log and PCR 10, so a verifier could judge
   the IOMMU from a measurement instead of trusting what the attester reports (KI-30). This is the "measured event that
   says the IOMMU is active" of roadmap task 8.

When the record is taken: in the iommu core's late sync initcall, which waits for it, so it is in the log before user
space starts; then again after each change that the iommu core makes or sees: a write that changes a group's type, a
PCI device added to or removed from the bus or a group (this covers hotplug and VFIO's no-IOMMU mode), and an IOMMU
registered or unregistered. These later records are taken from a work item, a short time after the change, because
taking them inside the type file's write can deadlock (the first version did; see the evidence). A write that does not
change the type adds no record.

A record looks like this (run B, after the write of `identity`; four of the six devices are left out here):

```
seq=1 trigger=group-type default=DMA strict=1 iommus=1
0000:00:00.0 group=0 type=DMA
0000:00:02.0 group=2 type=identity
pci_devices_without_group=0
pci_devices_untranslated=1
```

What the record does not show: a domain that a driver attaches itself (VFIO or iommufd giving a device to user space or
a guest), devices on other buses than PCI, per-IOMMU settings such as interrupt remapping, and anything before the
initcall. If the IMA policy that measures it is loaded from user space, the boot record is not logged; with
`ima_policy=critical_data` on the measured command line, or a built-in rule, it is.

## Where it would go

Found with the kernel's `scripts/get_maintainer.pl` on 2026-12-15:

- **To:** the IOMMU subsystem's maintainers, and the `iommu` list at lists.linux.dev.
- **Cc:** the security subsystem's maintainers and the `linux-security-module` list at vger.kernel.org (patch 2 adds a
  lockdown reason). Add by hand: the lockdown module's maintainers; the IMA maintainers with the `linux-integrity` list
  at vger.kernel.org (patch 3); and the VFIO maintainer, who reviewed the 2021 patch that patch 2 follows.
  `get_maintainer.pl` does not name them, because the patches only change `iommu.c` and the lockdown reason list.
- Patch 1 alone could also go to `stable@vger.kernel.org` once it is accepted; its `Fixes:` tag lets the stable team
  find it.

Run `get_maintainer.pl` again on the day of sending; the names change.

## What upstream already has (checked on 2026-12-15, v7.4-rc7)

- `iommu_group_store_type()` in `drivers/iommu/iommu.c` checks `CAP_SYS_ADMIN` and `CAP_SYS_RAWIO` and nothing else.
  The ABI document of the type file calls `identity` "Maximum performance but zero protection".
- **A 2021 patch for the same kind of gap was reviewed, not merged:** "vfio: Lock down no-IOMMU mode when kernel is
  locked down" ([thread](https://lore.kernel.org/kvm/20210506155004.7e214d8f@redhat.com/T/), 2021-05-06 to 2021-05-20).
  The VFIO maintainer called the no-IOMMU mode "clearly an integrity risk" and asked whether a generic reason such as
  "unrestricted userspace DMA" would be better; another reviewer asked for the LSM check before `capable()`; the
  author planned a new version with a more generic name such as `LOCKDOWN_UNRESTRICTED_DMA`. Mainline's
  `drivers/vfio/vfio_main.c` has no lockdown check today: in run L, VFIO's no-IOMMU mode worked under
  `lockdown=integrity`. Patch 2 follows both review points but does not gate that mode; patch 3 records it (the
  device shows as `type=unknown` and is counted as not translated).
- Lockdown already guards other ways from root to devices: `LOCKDOWN_PCI_ACCESS` refuses PCI config writes and BAR
  access through sysfs and `/proc` (`drivers/pci/pci-sysfs.c`, `proc.c`, `syscall.c`), because a device that can DMA
  can change the kernel. The cover letter names it as the precedent. Separately, AMD's driver refuses to attach a device
  to an identity domain when SEV-SNP is on (`drivers/iommu/amd/iommu.c`), for SNP's own reasons.
- IMA critical data is used today by SELinux (`selinux-state`), device mapper, IMA's own policy and kexec records,
  `kernel_version`, and module loads. Nothing records the IOMMU.
- No other proposal for either change was found (web searches of lore.kernel.org and the LKML archives).

## Before sending: what is done by hand

The kernel's rules for patches written with an AI assistant are in `Documentation/process/coding-assistants.rst` and
`generated-content.rst`. An assistant must not add `Signed-off-by` and must never send anything itself. The sender
should say which tools were used, in the cover letter and the changelogs; each patch and the cover letter already say
so. The `Signed-off-by` line certifies the Developer's Certificate of Origin (`Documentation/process/submitting-patches.rst`):
that the sender has the right to submit the code under the kernel's license. Only a person can certify it.

1. Read the three patches and the cover letter until you can explain every line. Maintainers may ask, and the rules say
   not to send what you cannot defend.
2. On a current kernel tree: `git am` the three patches. Make yourself the author and add your sign-off. For example,
   run `git rebase -x 'git commit --amend --reset-author --no-edit -s' HEAD~3`.
3. Write the cover letter again with `git format-patch --cover-letter --rfc --base=auto -3`, and copy in the text of
   [0000-cover-letter.patch](patches/iommu-2026-12-15/0000-cover-letter.patch). Fill in its placeholder: how you
   reviewed the patches. Then run `scripts/checkpatch.pl` on the series.
4. Repeat the tests on the current tree (the evidence README says how). Change the cover letter if a result differs.
5. Send it as an RFC with `git send-email`, in plain text, to the addresses named under "Where it would go".

## Questions the cover letter asks the maintainers

- Should `DMA-FQ` (lazy invalidation) also be refused under lockdown? It reduces isolation, but it is the default on
  x86, so the patch allows it.
- Should VFIO's no-IOMMU mode be gated by the same reason, in this series or after it?
- Is `iommu.c` the right home for the record, should it have its own Kconfig option, and is the type file's text the
  right format?
- Should the record also follow domains that drivers attach (VFIO, iommufd)?

## What would change for TGOS

Nothing until a kernel with the patches reaches Fedora and Bazzite. Then the type file would be locked by lockdown,
which the measured command line already proves, and no longer only by the unit that drops `CAP_SYS_RAWIO`. The drop
would still be needed for VFIO's no-IOMMU mode, which needs only that capability. The verifier could also judge IO-1
and `TGOS-IO-3` from the measured record instead of the attester's report.
