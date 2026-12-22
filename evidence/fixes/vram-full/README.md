# When a game fills the graphics card's memory: who is pushed out, and why the picture is refused (KI-82, KI-245)

2026-12-22, E-440 to E-442, decision [D-205](../../../docs/decisions.md#d-205). **Nothing here ran on a full graphics card.** The two failures on the development PC are in
[the first](../../physical/ki-82-screen-failure-2026-12-14.md) and [the second case](../../physical/ki-82-second-case-2026-12-21.md).

## 1. What the PC's settings say (E-440, PHYSICAL)

[pc-reading-2026-12-22.txt](pc-reading-2026-12-22.txt), read on an idle desktop. Bazzite's base brings two programs that give the program with the focus a right to the
card's memory: `dmemcg-booster` and `plasma-foreground-booster-dmemcg`. The kernel knows this right as `dmem.low`.

- `app.slice` (games and programs) and the program with the focus: the whole card.
- `session.slice` with **KWin and Xwayland, which draw the picture: 0**. KWin's group used 408 MB (389 MiB), at most 743 MB since the start.

`dmemcg-booster` 0.1.3 does this on purpose ("At the user level, the only cgroups that should receive protection are app.slice ... and the user@<id>.service unit", `src/main.rs`).

## 2. What follows from the kernel's rules (E-441, THEORETICAL)

[protection.py](protection.py) holds the kernel's arithmetic (Linux 7.3.6-ogc4, copied by hand) and applies it to the PC's numbers, with a made-up game that fills the card
to 98 % ([output](protection.txt)). When a buffer of the game needs room, the kernel first looks for memory without protection, then, if it must, for protected memory:

| `session.slice` | KWin's pictures against the game | The game's memory against KWin |
|---|---|---|
| 0, as today | may be pushed out in the **first** round | only in the last round |
| the whole card, or 1 GiB | only in the last round | only in the last round |

So on a full card the game may push the desktop's pictures into system memory, and before the next picture can be shown it has to come back into the card.

## 3. Why it then does not come back (E-441, THEORETICAL, read in Linux 7.3.6-ogc4 and mainline of 2026-12-21)

- **The kernel does not wait.** `amdgpu_dm_plane_helper_prepare_fb()` reserves the picture without a "ticket". TTM, the kernel's manager of graphics memory, then only *tries*
  the locks of other buffers and skips each one that is held (`ttm_bo_evict_alloc()`: `if (lret || !ticket) goto out;`). If it finds nothing, the pin fails with `-ENOMEM`.
- **A busy game holds the locks of all its memory.** Mesa's RADV names all of it in every submission (26.3.1, `radv_amdgpu_cs.c`), and `amdgpu_cs_ioctl()` keeps those locks until
  the submission is taken in. That includes a wait for the card: `amdgpu_ctx_wait_prev_fence()` waits for the submission 32 places back.
- **5.3 to 5.18 had the ticket, for this reason.** It came with "add ticket for display bo, so that it can preempt busy bo"
  ([2019](https://mail-archive.com/amd-gfx@lists.freedesktop.org/msg33242.html)) and went with `f06e2167055f`, "remove pointless ttm_eu usage from DM"
  ([5.19, 2022](https://lists.freedesktop.org/archives/amd-gfx/2022-April/077939.html)). The function was read at the tags 5.0, 5.2 to 5.4, 5.10, 5.12 to 5.19, 6.0, 6.1, 6.6, 6.12,
  6.16 to 6.19 and 7.0.
- **The picture needs one large free piece.** It is pinned with `TTM_PL_FLAG_CONTIGUOUS`. On the RX 9000 series a compressed picture (DCC) is asked for as one block of the next power of two
  above its size (`amdgpu_vram_mgr_new()`): 64 MiB for a 4K picture of 32 MiB. Whether KWin's pictures were compressed on the PC is not known.

**Somebody else's measurement fits.** In [ROCm/TheRock 9289](https://github.com/ROCm/TheRock/issues/9289) (RX 9070 XT, GNOME, another kernel) the search for memory to push out found nothing at
each of 9 failed pins, and filling the memory alone did not cause the fault: the card had to be busy. That fits "all locks held". It does not prove it. GNOME has the fault without KDE's booster
([Bazzite 6487](https://github.com/ublue-os/bazzite/issues/6487)), so section 2 is not the only cause.

**What is not known:** which of these made the picture stand still for 26 seconds; whether KWin's pictures had been pushed out (nothing logged it); why KWin's commits first failed with
"Invalid argument".

## 4. The test for a real card (E-442)

[`bench/vramfull.py`](../../../bench/vramfull.py) fills the card with a Vulkan program that is favoured as a game with the focus is, and asks the compositor when it showed each picture of a small
window. It compares `session.slice` with `dmem.low` 0 and with the whole card, five turns each, about five minutes. It counts the failed pins and records what KWin's group keeps.

- **UNIT:** `bench/tests/test_vramfull.py`, with stand-ins.
- **In a cloud container, software-rendered:** [container-run/](container-run/) is a whole run with Weston, a software Vulkan driver and made-up `/sys` files. Weston was stopped for 1.2 s in each turn A; the test
  measured 1.221 and 1.226 s there and at most 0.036 s in turns B. That shows that the clock and the report work, and nothing about a card.
- **On a card: [UNTESTED].** It can end Xwayland, and Steam with it, so it waits for the owner's yes.

A test kernel that would show section 3 without a card was not built: the session's safety check refused it, and the owner has been asked.
