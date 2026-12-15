# Draft: lock down and measure the IOMMU domain type of groups (Linux kernel, roadmap task 8)

**Status: draft, not sent.** Two kernel patches and a cover letter, for the owner to send, or not. See
[README.md](README.md). Sending them puts the sender's name and e-mail address on public mailing lists for good, and the
sender must be able to answer the maintainers' questions about the code. Both are the owner's decision.

The patches, as `git format-patch` wrote them against v7.4-rc7: [patches/iommu-2026-12-15/](patches/iommu-2026-12-15/).
They are kernel code, so they are under the kernel's licence, GPL-2.0-only, whatever licence this repository gets
(KI-16). The tests and their logs: [evidence/upstream-iommu-2026-12-15/](../../evidence/upstream-iommu-2026-12-15/README.md)
(DEVELOPMENT.md E-109). Why they are built this way: [D-097](../decisions.md#d-097).

## What the two patches do

1. **[RFC PATCH 1/2] A lockdown gate** ([0001](patches/iommu-2026-12-15/0001-iommu-Refuse-identity-default-domains-through-sysfs-.patch)).
   Today root can switch an IOMMU group whose devices have no driver bound to an identity domain by writing to
   `/sys/kernel/iommu_groups/<n>/type`, and no lockdown check applies (threat-model R2). The patch adds the lockdown
   reason `LOCKDOWN_UNRESTRICTED_DMA` ("unrestricted device DMA") and refuses `identity` and `auto` under
   `lockdown=integrity`. `DMA` and `DMA-FQ` stay allowed. TGOS blocks the same write today by dropping `CAP_SYS_RAWIO`
   early in boot (D-015), which root can undo for a later boot by masking the unit; a kernel check would not depend on a
   unit.
2. **[RFC PATCH 2/2] A measured record of the IOMMU state** ([0002](patches/iommu-2026-12-15/0002-iommu-Measure-the-IOMMU-state-of-PCI-devices-as-IMA-.patch)).
   The kernel records, as IMA critical data with the label `iommu`, one line per PCI device with its group and the
   group's domain type, the global default, strict or lazy invalidation, and how many PCI devices have no group. It is
   recorded once when the initcalls end and again after each accepted write to a type file. With an IMA rule such as
   `measure func=CRITICAL_DATA label=iommu`, the record goes into the IMA log and PCR 10, so a verifier could judge
   whether the IOMMU translates DMA for every device instead of trusting what the attester reports (KI-30). This is the
   "measured event that says the IOMMU is active" of roadmap task 8.

A record looks like this (run E, before the first write; the other three devices are left out here):

```
seq=0 trigger=boot default=translated strict=1
0000:00:00.0 group=0 type=DMA
0000:00:02.0 group=2 type=DMA
pci_devices_without_group=0
```

## Where it would go

Found with the kernel's `scripts/get_maintainer.pl` on 2026-12-15:

- **To:** the IOMMU subsystem's maintainers, and the `iommu` list at lists.linux.dev.
- **Cc:** the security subsystem's maintainers and the `linux-security-module` list at vger.kernel.org (patch 1 adds a
  lockdown reason). Add the lockdown module's maintainers, and the IMA maintainers with the `linux-integrity` list at
  vger.kernel.org for patch 2: `get_maintainer.pl` does not name them, because patch 2 only changes `iommu.c`.

Run `get_maintainer.pl` again on the day of sending; the names change.

## What upstream already has (checked on 2026-12-15, v7.4-rc7)

- `iommu_group_store_type()` in `drivers/iommu/iommu.c` checks `CAP_SYS_ADMIN` and `CAP_SYS_RAWIO` and nothing else.
  The ABI document of the type file calls `identity` "Maximum performance but zero protection".
- **A 2021 patch for the same kind of gap was reviewed, not merged:** "vfio: Lock down no-IOMMU mode when kernel is
  locked down" ([thread](https://lore.kernel.org/kvm/20210506155004.7e214d8f@redhat.com/T/), 2021-05-06 to 2021-05-20).
  The VFIO maintainer called the no-IOMMU mode "clearly an integrity risk" and asked whether a generic reason such as
  "unrestricted userspace DMA" would be better; another reviewer asked for the LSM check before `capable()`; the
  author planned a new version with a more generic name such as `LOCKDOWN_UNRESTRICTED_DMA`. Mainline's
  `drivers/vfio/vfio_main.c` has no lockdown check today. Patch 1 follows both review points, and its cover letter
  links the thread.
- IMA critical data is used today by SELinux (`selinux-state`), device mapper, IMA's own policy and kexec records,
  `kernel_version`, and module loads. Nothing records the IOMMU.
- No other proposal for either change was found (web searches of lore.kernel.org and the LKML archives).

## Before sending: what the owner does

The kernel's rules for patches written with an AI assistant are in `Documentation/process/coding-assistants.rst` and
`generated-content.rst`. An assistant must not add `Signed-off-by` and must never send anything itself, and the cover
letter must say which tools were used. The cover letter already says so, and has a placeholder where the sender says how
they reviewed the patches.

1. Read both patches and the cover letter until you can explain every line. Maintainers may ask, and the rules say not
   to send what you cannot defend.
2. On a current kernel tree: `git am` the two patches. Make yourself the author and add your sign-off. For example,
   run `git rebase -x 'git commit --amend --reset-author --no-edit -s' HEAD~2`.
3. Fill in the placeholder in the cover letter. Then run `scripts/checkpatch.pl` on the series.
4. Repeat the tests on the current tree (the evidence README says how). Change the cover letter if a result differs.
5. Send it as an RFC with `git send-email`, in plain text, to the addresses named under "Where it would go".

## Questions the cover letter asks the maintainers

- Should `auto` be resolved to the type it would select, and refused only if that is `identity`? The patch refuses it
  outright under lockdown, which is simpler and stricter.
- Should `DMA-FQ` (lazy invalidation) also be refused under lockdown? It reduces isolation, but it is the default on
  x86, so the patch allows it.
- Is `iommu.c` the right home for the record, and is the type file's text the right format?

## What would change for TGOS

Nothing until a kernel with the patches reaches Fedora and Bazzite. Then Protected Gaming Mode could rely on lockdown,
which the measured command line already proves, instead of the unit that drops `CAP_SYS_RAWIO`. The verifier could
also judge IO-1 and `TGOS-IO-3` from the measured record instead of the attester's report.
