# The graphics card stopped responding in Bodycam (E-1200)

PHYSICAL, 2026-12-29, one PC, once: a Radeon RX 9070 XT stopped responding 77 seconds after the start of the game Bodycam, and the game crashed ([KI-791](../../../docs/known-issues.md)). The driver restarted the part that had
stopped, the desktop went on, and the game started again half a minute later without a new fault in the minutes after it. The kernel parameter `amdgpu.vm_update_mode=3` was set, as a trial against another fault
([KI-775](../../../docs/known-issues.md)). **Whether the parameter is the cause is not known.**

## What was seen

0.9 `dev-g00708f6`, Linux 7.3.9-ogc1.1, Mesa 26.3.2, Unreal Engine 5.7.4 through Proton. The lines of the kernel are in [`kernel.txt`](kernel.txt).

| Time | What |
|---|---|
| 21:13:56 | The game starts |
| 21:15:17 | Page fault on the card: a shader of the game reads at address `0x59710000`, where nothing is mapped (client TCP, `PERMISSION_FAULTS: 0x3`, no error of the page walk) |
| 21:15:19 | `ring gfx_0.0.0 timeout`, then "Ring gfx_0.0.0 reset succeeded" and "device wedged, but no recovery needed". No reset of the whole card, no lost memory |
| 21:15:36 | The game ends; its own report says "GPU Crash" |
| 21:16:13 | The game is started again |

The first line of `kernel.txt` says that 154 messages were held back. We take them for messages of other parts of the kernel, which share that limit, because the journal has no earlier page fault. That was not checked in the source.

`tgos why` named the card as the reason, with the time and the driver's line, and said that the restart of the part had worked. The core dump of the driver is kept on that PC and is not published, because it holds contents of the
card's queues. No recording of ours ran at that time.

## Is it the parameter?

**For it: the time.** The journal of that PC goes back to 2026-12-13. In the 24 starts before the parameter, with 27.2 hours of games, 159 minutes of them this game, there is no page fault and no ring timeout. In the first start
with it there is one, after 1.8 hours of games. If hangs came at any time with the same chance, the only one would fall into those 1.8 hours in about 6 of 100 cases. That is a hint and not a proof.

**Against it: the address.** The parameter has an open fault, [reported on AMD's list](https://lists.freedesktop.org/archives/amd-gfx/2026-November/157056.html): a signal can end a wait, the write of the page table is then left out,
and the kernel reports success all the same. That would leave a hole at an address that the graphics driver asked for. In a small test program on this card the driver asked only for addresses from `0x800100000000` on. `0x59710000` is
far below that, so the shader followed a wrong pointer.

**It is not cleared.** The same fault could also leave an entry that still points at freed memory, and a pointer read from there can be anything. One line of the kernel cannot show that or exclude it.

**What else was different.**

- The card ran with 50 mV less voltage and a limit of 374 W instead of 330 W, both set by hand in LACT. The settings were last saved at 18:35, and the parameter became active at 18:54. An older copy of the
  settings, from 2026-12-19 to at least 2026-12-23, had 75 mV less, and no hang is in the journal of those days.
- Steam had loaded new prepared shaders for the game that afternoon, and this was the first start with them.
- A wrong pointer can also come from the game or from the translation of its graphics calls.

The hang of Forza Horizon 6 at 19:03 on the same evening was another one: the monitor had gone away for a second, and the kernel logged no fault, no timeout and no reset
([E-1184](../game-stutter/README.md#forza-horizon-6-with-ray-tracing-late-pictures-only-while-kwin-draws-e-1184)).

## What would answer it

- A second hang, and the address in it.
- A count of the page table writes that were left out. `amdgpu_vm_cpu_update` and `amdgpu_vm_cpu_prepare` return an error then. **[UNTESTED]**, and never while a game with an anti-cheat runs. Bodycam has one, so it cannot be done in
  the game in which the card hung.
- Days of play without the parameter, or with it and without the lower voltage: one change at a time.
