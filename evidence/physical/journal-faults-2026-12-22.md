# Sound errors and a game that ended at a wake-up, from the development PC's journal (2026-12-22)

**Level: PHYSICAL for what the journal says, one PC; the causes are inferences.** E-390, KI-216 and KI-217. The journal
was read, nothing on the PC was changed, and the lines are not kept here, because the journal holds private data. TGOS
0.1.8, kernel 7.3.6-ogc4.1, Radeon RX 9070 XT, one monitor on DisplayPort. Times are UTC.

## The monitor's sound (KI-216)

| What | Value |
|---|---|
| Message | `snd_hda_intel 0000:03:00.1: stream N dma error: 0x28` |
| When | only in the start of 2026-12-16 14:41 to 2026-12-17 05:00; none in the other starts since 2026-12-16 |
| How many | 4,249 printed, and with those that the kernel only counted (it limits how many it prints) 15,434; at most 1,089 in a minute |
| Beside them | no error of the IOMMU, of PCIe or of amdgpu; none while the monitor was disconnected |
| Read on 2026-12-22 | the card's sound function was suspended (`power/control` `auto`, `power_save` 1 s) |

**What the number means** (`include/sound/hda_register.h`): 0x08 is a FIFO error, 0x20 says that the FIFO is ready again. The
sound function ran out of data for a moment and went on. No line
with 0x10, a broken descriptor, was seen.

**The message is new, the fault may not be.** Kernel 7.3 is the first that prints it (`dc9edf587828`, "ALSA: hda/core: Log
stream DMA errors on interrupt"). Older kernels cleared the error silently. The commit's text says that it was "observed on
some AMD GPU HDMI audio controllers under specific low power circumstances".

**The same fault elsewhere:** [drm/amd #5949](https://gitlab.freedesktop.org/drm/amd/-/work_items/5949), open since
2026-10-08, another card of the same chip family (Navi 48), the same `0x28`. Its author hears pops and clicks and has ruled
out, among others, `position_fix`, `bdl_pos_adj`, `snoop`, `power_save=0`, a larger buffer, runtime power management and the
cable. Its description was read, its comments were not.

**Not known:** whether the sound crackled on this PC, and why only one start had the errors. What would settle the
low-power idea: a silent stream with the card's clock level at `auto` and then at `high`. That changes a setting of the PC
and was not done.

## The game that ended at a wake-up (KI-217)

The PC slept on 2026-12-21 from 00:16:10 to 01:06:34 with a Proton game open. 1.2 ms after the wake-up a native library in the
game's process, which the core dump does not name, ran into an illegal instruction (`SIGILL`). A `SIGSEGV` in Wine's
`ntdll.so` followed, and the game was gone. amdgpu reported no reset and no timeout. It is the only one of five sleeps since
2026-12-16 during which a game was open.

**A lead, THEORETICAL.** At all five wake-ups the kernel logged `TSC ADJUST differs ... Restoring`. The line says that
Linux put a processor register back to its value from before the sleep (`arch/x86/kernel/tsc_sync.c`). Inferred from it: the
processor's time counter (TSC) starts again near zero after this kind of sleep, the firmware sets it forward, and Linux takes
that correction back. Linux's own clocks allow for that. A program that reads the counter directly would have seen time go
back by almost four hours. Nobody has shown that this library reads the counter, or that this ended it.

**What would settle it:** the same sleep again with a game open, once with the game that ended and once with another.
Nothing in TGOS touches the game or its anti-cheat, and nothing should.

## Looked at and explained

- The journal shows the monitor gone from DisplayPort for about a second (once 4.4 s) eleven times between 2026-12-18 and
  2026-12-22. By a first-hand report without a log (2026-12-22), this was the monitor being switched to another input. Not a
  fault.
- At all five wake-ups the firmware's method `\RPTS` misses an object (`DTFS`), and the memory's temperature sensors
  (`spd5118`) fail to resume with error -6. No effect was seen.
