# Forza Horizon 6 stutters when the camera moves (E-1178)

On a real PC with a Radeon RX 9070 XT, Forza Horizon 6 dropped from about 90 to about 50 pictures a second whenever the camera turned quickly, also with the car standing still
([KI-775](../../../docs/known-issues.md)). In short:

- The kernel changes the card's page tables with small jobs on the card's copy engine. These jobs wait for work of the game that is still running, and the game's next work waits for them.
- One recording shows it: of the pictures with fewer than 20 such jobs 0.9 percent are long, of those with more than 1,000 it is 97.8 percent (PHYSICAL).
- Other players know the fault. The kernel parameter `amdgpu.vm_update_mode=3` is reported to stop it, and to make another game worse. **It was not tried here yet.**

## The recording

PHYSICAL, 2026-12-29, 60 seconds, one PC, one recording. 0.9 `dev-g00708f6` (the image of 2026-12-29), Linux 7.3.9-ogc1.1, Mesa 26.3.2, GE-Proton11-20, Radeon RX 9070 XT with the whole memory visible to the
processor (resizable BAR), 4K at 240 Hz, HDR on for the desktop and off in the game. The game: preset Extreme, ray tracing off, FSR on, played with a controller, with quick turns of the camera now and then.
Recorded with `bench/screenpace.py watch`; no event was lost. The recording itself stays on that PC, because it names the programs that ran. [`jobs.py`](jobs.py) made [`before-jobs.txt`](before-jobs.txt) from it.

| Work given to the card in 60 seconds | Pieces |
|---|---|
| By the kernel on the copy engine (`sdma1`) | 430,661 |
| By the game on the graphics queue | 52,428 |
| By KWin | 10,618 |

| Pictures on the screen | How many | Time for one | Jobs of the kernel for one | The card without work of the game |
|---|---|---|---|---|
| Normal, up to 1.3 times the median of 10.1 ms | 4,612 | 9.4 ms | 15 | 0.1 ms |
| Long, 1.6 times the median to 30 ms | 432 | 19.7 ms | 653 | 5.0 ms |

| Jobs of the kernel in one picture | Pictures | Long ones |
|---|---|---|
| fewer than 20 | 4,132 | 0.9 % |
| 20 to 100 | 302 | 6.0 % |
| 100 to 250 | 272 | 28.3 % |
| 250 to 500 | 139 | 60.4 % |
| 500 to 1,000 | 168 | 54.8 % |
| more than 1,000 | 139 | 97.8 % |

The kernel also says what a piece of work waits for (`drm_sched_job_unschedulable`): 2,917 times a job on the copy engine waited for the game's work on the graphics queue, and 2,873 times the game's work waited for such
a job. Pictures of 30 to 40 ms are left out of the last table: the game showed an even 30 pictures a second for some seconds, probably in a menu.

That these jobs are changes of the page tables is a conclusion from the kernel's own client number and the ring they run on, and from what others found. The trace does not name their purpose.

## What it is not

- **The graphics memory.** 0 MiB of the game's memory were moved off the card, at 11.5 of 16 GB in use ([`before-moments.txt`](before-moments.txt)). With the environment textures turned down it stuttered all the same (reported).
- **FSR, or GE-Proton.** It was the same with FSR off, and with Proton Experimental (reported).
- **A program that works once a second.** The stutter was first described as "every second". A fan control program polls once a second and a window of LACT twice. In another reading of
  100 seconds, 19 of 168 long pictures came with the first (13 by chance) and 42 with the second (31 by chance), and the time between long pictures had no beat of a second.
- **The mouse.** It was not in use.

The preset Low was reported to remove the stutter, and Windows not to have it on the same PC. Neither was measured.

## What others found

- [Proton issue 9789](https://github.com/ValveSoftware/Proton/issues/9789): the same drops with fast turns of the camera since May 2026, on RDNA 2 to RDNA 4. `amdgpu.vm_update_mode=3` lets the processor write the page
  tables, and several owners of an RX 9070 XT say that it stops the stutter, one of them on Bazzite.
- The same issue has the price. One owner of an RX 9070 XT measured Cyberpunk 2077 with it: the 1 percent low fell from 77 to 53 pictures a second. A second player reports the same game as unplayable with it. One lost 5 to
  10 pictures a second in Forza Horizon 6. Faults in the picture are reported mainly for RDNA 2.
- `RADV_QUEUE_DISABLE=sparse`, which would work for one game alone, keeps Forza Horizon 6 from starting, says one report there.
- The repair is under way in Mesa ([merge request 41889](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/41889), a draft on 2026-12-29) and needs patches for the kernel. We could not read the state of those.

TGOS's check of the start options (K-6) has no objection to the parameter: `k6_findings()` finds nothing in the PC's own command line with it added, and does name `iommu=off` (UNIT).
