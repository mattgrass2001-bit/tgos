# Can a layer under the kernel keep the kernel's code when the kernel itself is broken into? (E-570 to E-573, D-285)

2026-12-23. **VIRTUAL**, in throw-away VMs. Nothing of it is in the image, and nothing ran on a PC that somebody uses.

Windows has such a layer: a small hypervisor (VBS) with "memory integrity" (HVCI). TGOS has none, because Linux has none on a normal PC ([architecture.md §8.1](../../docs/architecture.md#81-the-structural-gap-no-hypervisor-enforced-kernel-integrity-on-bare-metal-linux)).
The question was whether a layer made of parts that exist would help, and what it would cost. The answer is in [D-285](../../docs/decisions.md#d-285): wait for upstream.

## What exists (E-570)

[survey.md](survey.md) has the list with sources: four readers, then a second reader for each part who opened the sources again. In short: nothing is ready for a gaming PC. The upstream work protects guests on somebody else's hypervisor, and it is not merged.

The nearest public code is Microsoft's "VBS/VSM on KVM" (August 2026, [github.com/safe-tee](https://github.com/safe-tee)). READING

It was read and not run. The working session's own safety check refused twice to build its QEMU, also with the owner's general permission attached, and it was left at that. So whether that code starts at all was not seen.

## The trial (E-571)

**The layer** is made of the unchanged KVM and the unchanged QEMU of a distribution, and 150 lines of its own ([seal.c](../../lab/kernel-layer/seal.c)). QEMU holds the guest's memory as its own memory. A page that QEMU's process may only read, KVM maps
only readable into the guest, in the second level of page tables that the guest cannot reach. So once the guest has started, `seal.c` makes the pages of its kernel's code and constants read-only from outside, for good.

**The guest** is TGOS's real kernel (`7.3.9-ogc1.1.fc45`, from Bazzite 45.20261221) with a tiny system. **The attacker** is a module ([layer_probe.c](../../lab/kernel-layer/probe/layer_probe.c)) that plays a kernel which is already broken into. It is no way in: whoever
loads it has every right already. It changes one harmless thing that a program can see, so each attack shows by itself whether it worked.

ATTACKS

ORDINARY

## A whole TGOS (E-572)

WHOLE

## What it costs (E-573)

COST

## What this does not show

- **Nothing about a normal PC.** The layer needs Linux to be a guest. All of it ran in VMs, on processors that a cloud gave.
- **Nothing about games**, graphics cards, sleep on a real PC, or Secure Boot of such a layer. For those there are only other people's reports ([survey.md](survey.md)), and no measurement of a game under any such layer on Linux was found.
- **Not the best layer possible.** This one guards places in memory. A layer that also decides what the processor may execute, and that watches the page tables, would stop the moved and the new code too. KVM's maintainers have patches for the first half (no-write
  and no-execute attributes for guest pages), not merged. That they would stop these attacks is THEORETICAL.
- **Not every attack.** Five kinds were chosen, one of each. No attack was made against the layer itself, against KVM or QEMU, or through a device's direct memory access.
- A stopped VM is a crude answer: whoever breaks into the kernel can still switch the PC off that way.

## Files

- [survey.md](survey.md): what exists, with sources.
- `emulated/`: the first runs, in a machine without `/dev/kvm`: a computed PC with an AMD processor (QEMU's TCG) and KVM inside it ([nested.sh](../../lab/kernel-layer/nested.sh)). They show what happens, never how fast.
- `github/`: the runs on GitHub's machines, with a real processor's virtualization.
- The tools: [lab/kernel-layer/](../../lab/kernel-layer/), the words `kernel-layer` and `kernel-layer-whole` in `lab/github/request.txt`, and `tests/test_kernel_layer.py`, which tries the seal on a process's own memory.
