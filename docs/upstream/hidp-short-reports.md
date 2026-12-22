# Linux kernel: some Bluetooth gamepads connect, but no button works

**Status: a tested patch, not sent.** The kernel accepts patches made with an AI, if a person signs and sends them
([the rules](README.md#what-each-project-says-about-ai)). The patch has no `Signed-off-by`: only the sender may add it.

## The fault, in short

A gamepad describes how long its messages are, and some send messages that are a byte shorter than they said. Linux used
to fill the missing bytes with zeros. A security fix of March 2026 (`0a3fe972a7cb`) made the kernel drop such messages
instead. The gamepad then connects, but nothing it sends arrives. The way back came in three steps:

| Path | Fixed by |
|---|---|
| USB, I2C | `206342541fc8`, 2026-05-04 |
| Bluetooth through BlueZ's own code (`uhid`) | `63a694c51bf1`, 2026-06-06 |
| Bluetooth through the kernel's code (`hidp`) | **nothing yet; this patch** |

The report that led here is [kernel bug 221449](https://bugzilla.kernel.org/show_bug.cgi?id=221449) (gamepads that call
themselves "Xbox Wireless Controller", 045E:02FD; "Event data for report 1 was too short (16 vs 15)"). Which of the two
Bluetooth paths its reporter used is not known.

**Who is affected:** systems where the kernel handles Bluetooth input devices. That is BlueZ's default up to version 5.72
(Ubuntu 24.04 has 5.72), and since 5.73 only with `UserspaceHID=false`. **TGOS is not affected** unless somebody sets
that: its base has a newer BlueZ with the default (read in BlueZ's source; not looked up on a TGOS PC).

## The patch

[0001-Bluetooth-HIDP-Zero-pad-short-reports-with-hid_safe_.patch](patches/bugs-2026-12-21/0001-Bluetooth-HIDP-Zero-pad-short-reports-with-hid_safe_.patch),
against mainline at `acd2544ff` (2026-12-21). It is one call: `hidp` now uses `hid_safe_input_report()` like the other
paths and says how large its buffer really is, so that the kernel can fill in the zeros safely. It has the `Fixes:` tag of
the commit above and asks for the stable kernels.

## What was tested, and what was not

Level: VIRTUAL (QEMU without KVM, in a cloud container). Record:
[evidence](../../evidence/upstream-bugs-2026-12-21/README.md#hidp) (E-332). Two virtual Bluetooth controllers are linked
together; one plays a gamepad that sends 20 messages of each length.

| Kernel | full length | one byte short | two bytes short |
|---|---|---|---|
| mainline | 60 input events | **0** | **0** |
| mainline with the patch | 60 | 60 | 60 |

An independent reviewer read the change, ran the test again, and tried to make old bytes of an earlier message show up in
a short one; they did not. Not shown: a real gamepad, a real Bluetooth adapter, and whether somebody has already sent the
same patch (the mailing list's archive refused the reviewer; patchwork showed none on 2026-12-21).

## If the owner wants to send it

- To: Marcel Holtmann and Luiz Augusto von Dentz, `linux-bluetooth@vger.kernel.org` (from `scripts/get_maintainer.pl`).
- `scripts/checkpatch.pl` has one error, the missing `Signed-off-by`, and warnings about commit ids that its shallow copy
  of the history does not have; the ids were checked in a full list of commits.
- By the kernel's `threat-model.rst` this is an ordinary bug: input is lost, nothing is exposed.
- It is kernel code under GPL-2.0-only. When to send kernel patches at all is decided: only once TGOS is in its final
  release state (owner, 2026-12-15).
