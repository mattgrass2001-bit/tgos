# Sparse memory rebinds on Radeon cards: why games stutter, who has a repair, and why TGOS waits for a base that has it

2026-12-30. **Level: THEORETICAL** for the cause and for who has a repair: read in source code. **UNIT** for the port (compiled, never loaded) and for the test program (run on a
software driver). ([Levels](../../../docs/status.md#verification-levels).) Nothing in this record ran on a Radeon card. It cites two records of the card that belong to another pull
request and are not on `dev` yet: E-1178, a measurement (next section), and E-1200, a hang of the card.

- **What a player sees:** on the development PC, Forza Horizon 6 dropped from about 90 to about 50 pictures a second when the camera turned quickly (E-1178). Players report the same for
  other Radeon cards since May 2026 ([Proton issue 9789](https://github.com/ValveSoftware/Proton/issues/9789)).
- **The cause, as read in the source:** for each piece of sparse memory that the game rebinds, the kernel driver `amdgpu` gives the card's copy engine (SDMA) jobs of their own. The first
  waits for all unfinished work of the game, and the game's next work waits for them. The recording of E-1178 fits this and does not prove it.
- **Who has a repair:** Valve, in SteamOS: patches for the kernel and for RADV, Mesa's Vulkan driver. Mainline Linux, mainline Mesa and Bazzite's released kernels do not have it. We did
  not measure what it does to a game.
- **What TGOS does:** nothing in the image. TGOS takes the base's signed kernel unchanged, so the repair has to arrive with a base, and [a check](#when-a-base-brings-the-repair) says
  when one has it. Until then a kernel parameter is a person's own choice, with [what is known against it](#the-kernel-parameter-and-what-is-known-against-it) ([D-625](../../../docs/decisions.md#d-625),
  [KI-782](../../../docs/known-issues.md)).

How a fact is known: *read* means read in the source at the tag and line given, *run* means a command was run in the cloud, *concluded* is our reading of what the source leads to. Paths
without a folder are in `drivers/gpu/drm/amd/amdgpu/` at `v7.3.9`; files named `radv_*` and `ac_*` are Mesa's.

## What was measured

One recording of 60 seconds on the development PC (a Radeon RX 9070 XT, kernel 7.3.9-ogc1.1, Mesa 26.3.2), experiment E-1178, known issue KI-775. **That record is not on the branch `dev`
yet; it is in the draft pull request 450.** It gives its level as PHYSICAL, for one recording. It says:

| | |
|---|---|
| Jobs of the kernel on the copy engine (`sdma1`) | 430,661 |
| Jobs of the game on the graphics queue | 52,428 |
| A job on the copy engine waited for the game's work on the graphics queue | 2,917 times, together 8,847 ms |
| The game's work on the graphics queue waited for such a job | 2,873 times, together 4,414 ms |
| Long pictures among the 4,132 with fewer than 20 such jobs | 0.9 % |
| Long pictures among the 139 with more than 1,000 such jobs | 97.8 % |
| 4,612 normal pictures: time for one, jobs of the kernel for one, the card without work of the game | 9.4 ms, 15 jobs, 0.1 ms |
| 432 long pictures: the same | 19.7 ms, 653 jobs, 5.0 ms |

Normal means up to 1.3 times the median of 10.1 ms, long means from 1.6 times the median up to 30 ms. The values of the last two rows are averages (read in that record's script). The
record calls these jobs changes of the page tables as a conclusion: the trace does not name their purpose. None of the game's memory was moved off the card. The record has no recording
with `amdgpu.vm_update_mode=3` and says that the setting was not tried yet. E-1184, in the same pull request, names the setting as set during recordings of another fault and records
nothing about this stutter.

## The cause, read in Linux 7.3.9

The path of one rebind. "VM" is the address space that the card uses for one program.

1. **RADV makes one ioctl for each range** (Mesa, tag `mesa-26.3.2`). `radv_queue_submit_bind_sparse_memory` (`src/amd/vulkan/radv_queue.c:188-209`) walks the binds. Each range ends in
   `radv_amdgpu_virtual_bo_map` or `_unmap` (`src/amd/vulkan/winsys/amdgpu/radv_amdgpu_bo.c:206-252`): one `DRM_AMDGPU_GEM_VA` with `AMDGPU_VA_OP_REPLACE`. Buffer ranges that continue each
   other are merged (`radv_queue.c:53-65`), separate binds of an image are not.
2. **The ioctl takes the old mapping away and adds the new one.** `amdgpu_gem_va_ioctl` (`amdgpu_gem.c:842`, `REPLACE` at 990) calls `amdgpu_vm_bo_replace_map` (`amdgpu_vm.c:1941`).
   `amdgpu_vm_bo_clear_mappings` (2054) puts the whole old mapping on the list `vm->freed` (2114-2120). What is left of it before and after the range goes on the list `invalids` of its owner
   (2093, 2104).
3. **The same ioctl starts the update of the page tables,** unless `AMDGPU_VM_DELAY_UPDATE` is set (`amdgpu_gem.c:1004-1009`). `amdgpu_gem_va_update_vm` (773) calls
   `amdgpu_vm_clear_freed` (793) and then `amdgpu_vm_bo_update` (800).
4. **Each mapping is a job.** `amdgpu_vm_clear_freed` (`amdgpu_vm.c:1584-1632`) calls `amdgpu_vm_update_range` once for each old mapping (1611), `amdgpu_vm_bo_update` once for each new one
   (1383-1407). Each call has one `prepare` (1195) and one `commit` (1254), and `commit` hands a job to the scheduler (`amdgpu_vm_sdma.c:123`). So a tile that moves from one memory to another
   costs at least two jobs (concluded).
5. **The clearing job waits for the game.** It takes the fences of the VM's root page table with `AMDGPU_SYNC_EQ_OWNER` (`amdgpu_vm.c:1601-1602`; `amdgpu_sync.c:182-229`, `amdgpu_sync_resv` at
   242). Every submission of the game leaves its fence there (`amdgpu_cs.c:1353-1369`; the root page table is among the locked objects, 942). So the job waits for all unfinished submissions
   of that VM, on every queue, whether they use the tile or not.
6. **The next submission waits for the jobs.** `amdgpu_cs_vm_handling` (`amdgpu_cs.c:1120`) first clears and writes what is still on the lists (1149, 1153), then makes the submission wait for
   `prt_va->last_pt_update` (1157) and `vm->last_update` (1204).
7. **The scheduler lets only two of these jobs onto the ring at a time:** `amdgpu_sched_hw_submission` is 2 (`amdgpu_drv.c:178`), passed on as `num_hw_submission` (`amdgpu_ring.c:255`) and
   `credit_limit` (`amdgpu_device.c:2322`). A place is given back when a job is done (`drivers/gpu/drm/scheduler/sched_main.c:163-177`), and one job is started for each run of the work item
   (1015-1072). The separate page queue with 256 places (`amdgpu_ring.c:247-248`) exists only where `has_page_queue` is set, which only `sdma_v4_0.c` and `sdma_v4_4_2.c` do (run:
   `git grep`). The jobs of E-1178 ran on the ring `sdma1`.

**Which waits exist, and which do not:**

- *Exists:* the clearing job for the game's earlier work (5), the game's next submission for the last page table job (6), and the ring's limit of two (7). Together they leave the graphics queue
  empty while a row of jobs runs (concluded; E-1178 records both waits and time in which the card had no work of the game).
- *Does not exist:* a wait of the writing job for the game's work. A sparse range without memory waits for nothing, and a buffer only for its own moves (`amdgpu_vm.c:1324-1350`). It is held up
  because it stands behind the clearing job in the same queue, `vm->delayed` (`amdgpu_vm_sdma.c:47-48`; concluded).
- *Not the reason:* the flag `DRM_SCHED_FENCE_DONT_PIPELINE` (`amdgpu_vm_sdma.c:141`). It matters only between jobs of the same scheduler (`drivers/gpu/drm/scheduler/sched_entity.c:486-496`). The
  graphics queue and the copy engine have different ones, and there a job always waits until the other is finished.

**What 7.3.9 changed against 7.3.8.** One commit in `amdgpu` and the scheduler (run: `git log v7.3.8..v7.3.9`): `adc929d0ab81` "drm/amdgpu: clear the entire mapping when partially unmapping"
(mainline `8b899b15cb3f`). It deletes the six lines that cut the range to clear down to the replaced part. Up to 7.3.8 only that part of the old mapping was cleared; now the whole old mapping
is. The parts that stay went on `invalids` and were written again before this commit too, so the number of jobs should be the same, and the clearing job has more entries (concluded). New
is that the parts that stay have no entries between the clear and their rewrite. A part whose owner is not the one of the new bind is written only by the next submission (step 6). RADV
maps a sparse resource as one range without memory when it is created (`radv_amdgpu_bo.c:173`), so the first bind inside such a range clears all of it (concluded). The commit is not the
origin of the stutter: the reports are from May 2026 on, and 7.3.9 is of 2026-12-14. But it makes a repair harder: once running work no longer blocks the clear, neighbors of the tile can be
missing for a moment (concluded, not tried).

**What Bazzite's kernel changes here** (read, `OpenGamingCollective/linux`, tags `v7.3.9-ogc1` and `v7.3.9-ogc2`). `amdgpu_gem.c`, `amdgpu_cs.c`, `amdgpu_sync.c` and the scheduler are those of
7.3.9 (run: `git rev-parse TAG:PATH` gives the same ids). The page table files have one backported commit, `f6526c026126` "[FROM-ML] drm/amdgpu: switch vm->tlb_seq to dma_fence_chain
handling v4" (mainline `512bf5c2e57d`, in 7.4). It repairs how the kernel notices that a TLB flush is due. Steps 1 to 7 stay as they are, and so does the clear with `AMDGPU_SYNC_EQ_OWNER`
(`amdgpu_vm.c:1619` there; the lines of the page table files are shifted against mainline). Linux 7.4 keeps the path too: the clear and one job for each mapping
(`amdgpu_vm.c:1621-1633` at `v7.4`), the waits of the submission (`amdgpu_cs.c:1150`, 1158 and 1203 there) and the limit of two (`amdgpu_drv.c:181` there).

**Not known:** how much of a long picture is the number of jobs, how much is the waits, and how much is anything else, such as `adc929d0ab81`, the flush of the TLB, or the processor time of the
ioctls. The time per job was not measured.

## The kernel parameter, and what is known against it

`amdgpu.vm_update_mode=3` makes the processor write the page tables, for graphics and compute. The default leaves graphics to the copy engine (`amdgpu_drv.c:463`, `amdgpu_vm.c:2624-2636`, 2864-2876). There are then no
jobs on the copy engine for these updates, and the next submission has none to wait for (concluded from `amdgpu_vm_cpu.c:119-136`). The wait for the game's earlier work stays:
`amdgpu_vm_cpu_prepare` waits for the same fences, in the thread that made the call (`amdgpu_vm_cpu.c:57`). That it is reported to help although this wait stays suggests that the jobs matter
much; it does not prove it.

A person can set it on their PC: `sudo rpm-ostree kargs --append-if-missing=amdgpu.vm_update_mode=3` and a restart. `sudo rpm-ostree kargs --delete=amdgpu.vm_update_mode=3` and a restart
take it back. **[UNTESTED]** by us against this stutter. The development PC has it set. The checks of the kernel's command line do not count it: `integrity_problems` and
`clean_line_problems` of `tgos.policy.cmdline` find nothing in a line that holds it (run), and the record of E-1178 says the same of the check K-6 (UNIT). It holds for every game, cannot be
changed while the PC runs (mode 0444, `amdgpu_drv.c:464`), and is no default of the image, for three reasons:

1. **The driver's makers do not support it.** One of the driver's two maintainers at AMD proposed a warning in the documentation that updates by the processor should only be used for testing and are not
   validated on almost all hardware (2026-12-04, answer to "[PATCH] drm/amdgpu: fix documentation about amdgpu.vm_update_mode parameter"). Earlier the same maintainer wrote that they are not
   well tested nor supported, and that the feature may be dropped if it keeps making trouble (2026-10-08, answer to "[PATCH] drm/amdgpu: wait for pending page table updates before switching
   a VM to CPU updates"). Both were read in the [archive of the list amd-gfx](https://lists.freedesktop.org/archives/amd-gfx/) and are given here in our words.
2. **A signal during the wait can lose an update.** Before it writes, `amdgpu_vm_cpu_update` waits for moves and clears of the buffers that share the page tables' lock (in RADV the
   game's own memory) and for evictions that are still running. When a signal ends that wait, it returns without writing (`amdgpu_vm_cpu.c:82-85`), and the caller that writes a mapping's
   entries drops the error (`amdgpu_vm_pt.c:675`, 709). A developer at AMD described it on the list on 2026-11-10
   (["[RFC] drm/amdgpu: handling PTE backend update errors"](https://lists.freedesktop.org/archives/amd-gfx/2026-November/157056.html)): "The CPU backend can report an interrupted fence
   wait", and "The PTE walker can then advance past unwritten entries, invoke the backend again, and return success for an incomplete mapping." The maintainer named in reason 1 answered
   that these error codes need to be removed and that such updates generally cannot fail ([answer](https://lists.freedesktop.org/archives/amd-gfx/2026-November/157076.html)). A patch of
   2026-12-11 that passes the error on ([patch](https://lists.freedesktop.org/archives/amd-gfx/2026-December/160144.html)) is in neither `v7.4` nor `amd-staging-drm-next` at
   `e7b61e848adb`, and an automatic review on the list names five possible faults in it. Two earlier proposals that make the waits uninterruptible (2026-11-11 and 2026-11-17) are in
   neither tree.

   A second place: in `amdgpu_vm_clear_freed` an interrupted wait frees the mapping although nothing was cleared (`amdgpu_vm.c:1609-1618`; 1626-1635 in Bazzite's `v7.3.9-ogc1`, where
   the other places named here have the same lines). There the wait is the one for the game's earlier work (`amdgpu_vm_cpu.c:57`), which every unmap meets. The call then also skips the
   write of the new mapping and reports success (`amdgpu_gem.c:793-810`); the next submission makes up for that write. A patch of 2026-12-15 adds a comment there that the clear fails
   only when the device is gone or memory is short ("[PATCH] drm/amdgpu: explain why amdgpu_vm_clear_freed() frees mappings on error"), and the maintainer approved it. An automatic
   review on the list answers that in this mode a pending signal makes it fail too, "while the VM stays usable". Both places are unchanged in `v7.4`.

   What is left behind (concluded): after a lost write the entries are what they were. In a page table that means not valid for a fresh address, so the card faults when it reads there.
   At a directory level the tables below the entry are freed all the same (`amdgpu_vm_pt.c:916-930`, `amdgpu_vm.c:1263`), so the entry then points at a freed page table. After a lost
   clear the entries stay valid and point at the old memory. Where the range gets a new mapping in the same call (a rebind, or an unbind, which maps the range without memory), the next
   submission writes over them. After a plain unmap they stay until the address is mapped again, and they point at freed memory as soon as the program frees the buffer. How often a game
   meets any of this is not known.
3. **It moves the wait into the program.** The thread that binds, frees memory (`amdgpu_gem.c:355`) or submits (`amdgpu_cs.c:1149`) stands still until the card is done, and holds the lock of the
   page tables meanwhile (concluded from the code). Cyberpunk 2077 is reported to stutter more with it, in [Proton issue 9789](https://github.com/ValveSoftware/Proton/issues/9789); the record
   of E-1178 quotes a fall of the 1 percent low from 77 to 53 pictures a second for one player. Reported, not recorded by us. That this wait is the reason is concluded.

A default would also need a measurement first ([D-054](../../../docs/decisions.md#d-054)) and must not make other games worse ([D-553](../../../docs/decisions.md#d-553)).

### A card hang with the parameter set

E-1200 (KI-791) records one hang of the development PC's card in a game with the parameter set: a page fault on a read at the address `0x59710000`, then a timeout of the graphics queue and
a reset that worked. It counts no page fault in 27.2 hours of games without the parameter and one in 1.8 hours with it, names a second change to the card's settings, and gives the cause
as not known. That record belongs to other work and is not on `dev` yet; we took these facts from it and did not read its log. We read whether the lost update of reason 2 can be behind
the hang (E-1190). Read and concluded; nothing was run.

- **Not directly.** A lost update leaves a hole, old entries or a pointer to a freed page table, in each case at an address that a driver asked for. RADV asks for every address with
  `AMDGPU_VA_RANGE_HIGH` (`src/amd/vulkan/winsys/amdgpu/radv_amdgpu_bo.c:473`, 554, 833 and 923 at `mesa-26.3.2`), and libdrm then takes it from one of the two ranges at and above the
  kernel's `high_va_offset` (`amdgpu/amdgpu_vamgr.c:252-259` and 365-383 in libdrm 2.4.133; `amdgpu_kms.c:1003-1006`). The second address of a sparse buffer differs from the first in
  one bit inside that range (`radv_amdgpu_bo.c:140`). All Mesa drivers in one process share this address space (libdrm 2.4.133 `amdgpu/amdgpu_device.c:207-227`); radeonsi asks for the
  high range as well, except for OpenCL (`src/gallium/winsys/amdgpu/drm/amdgpu_bo.c:1960`), and the kernel's own mappings are at the top (`amdgpu_vm.h:169-182`). In a fault's message
  these addresses start at `0x8000 0000 0000` (`gmc_v12_0.c:104-105` keeps 48 bits). So no driver asked for a mapping at `0x59710000`, and the card followed a wrong pointer. The
  fault's status in E-1200 (client TCP, `PERMISSION_FAULTS` 0x3, no error of the page walk) is what the kernel's documentation gives for a shader that reads a page without a valid
  entry (`Documentation/gpu/amdgpu/debugging.rst:67-79`).
- **Indirectly it cannot be excluded.** A lost write at a directory level leaves a pointer to a freed page table, and the card then reads other memory at an address that is in use. A
  lost clear after a plain unmap leaves entries that point at freed memory, which the card reads only if something still uses that address. A pointer taken from such memory can be any
  number. One fault message neither shows that nor excludes it.
- **A wrong pointer has other sources too:** the game, vkd3d-proton, RADV, or a card that does not run stable. None of them needs the parameter.
- **What would tell** **[UNTESTED]**: count, while a game runs, the error returns of `amdgpu_vm_cpu_update` that come through `amdgpu_vm_ptes_update` (each is a lost write of one batch
  of entries, `amdgpu_vm_pt.c:709`) and the error returns of `amdgpu_vm_update_range` inside `amdgpu_vm_clear_freed` (each is a lost clear of one mapping). Other error returns are not
  lost updates: under `amdgpu_vm_bo_update` the mapping stays on `invalids` and the next submission writes it (`amdgpu_cs.c:1153`, 1186, 1196), and under `amdgpu_vm_pde_update`
  (`amdgpu_vm_pt.c:645`) the entry stays on its list. A session in which neither `amdgpu_vm_cpu_update` nor `amdgpu_vm_cpu_prepare` returns an error and which still ends in a hang
  clears reason 2 for that hang. A cheaper first look is the kernel's log of the session: the lines "failed to clear page tables on GEM object close" and "leaking bo va"
  (`amdgpu_gem.c:356-358`, 369-370) show that an error path ran. Their absence shows nothing, because the ioctl logs nothing for an interrupted wait (`amdgpu_gem.c:809`). Such a count
  is not run beside a game with anti-cheat, so it cannot cover the game of E-1200 itself.

## Who has a repair

We call it a repair because it is made against this fault. What it does to a game was not measured by us. The commit that adds the new ioctl says that some games "see significant
reductions in stuttering" and gives no numbers.

**Valve's kernel** (read in [evlaV/linux-integration](https://github.com/evlaV/linux-integration), an unofficial public mirror; the tags are the same commits in Valve's own source package
`linux-neptune-73`, run: `git rev-parse`). All seven tags for 7.3 that we looked at, `7.3.1-valve1` to `7.3.9-valve2`, carry a series of 12 patches, `339a18aca34f` to `ffe7ee5338d5`. The nine tags
for 7.2 in the source package, from `7.2.0-valve1` on, have an earlier form: a flag `AMDGPU_VM_EXPLICIT_SYNC` for the old ioctl, with version 3.65. The 12 patches do two things:

- *Fewer jobs.* `534053ac2834` "[FOR-UPSTREAM] drm/amdgpu: Batch VM update submissions per update context" writes many ranges with one job (`amdgpu_vm.c:2134-2180` at `7.3.9-valve2`). Its
  message names the problem: "each PT update got its own SDMA queue submission".
- *Fewer waits.* `27b3d45f437c` "[FOR-UPSTREAM] drm/amdgpu: Add new AMDGPU_GEM_VA2 ioctl": many ranges in one call, with the fences to wait for named by the caller. The clear then no longer
  waits for all of the game's work, if every old mapping in the call is a range without memory or a buffer that belongs to this VM alone (`amdgpu_vm.c:1858` and 2017-2040 at `7.3.9-valve2`).
  Only the new ioctl asks for that (`amdgpu_gem.c:1207` there). The old ioctl keeps its waits, so the kernel alone takes no wait away for a Mesa that does not call the new one.

**The ioctl's number and the version that announces it are not settled.** Valve's are its own, the series on the list has others, and mainline uses Valve's for something else:

| | Valve, `7.3.9-valve2` | The list, v2 | Mainline |
|---|---|---|---|
| Number of the ioctl | `0x1B` | `0x1C` (patch 9) | In 7.4 `0x1B` is `DRM_AMDGPU_UALINK_HANDLE`, and `0x1C` is free |
| Version that says it is there | 3.66. From `7.3.8-valve1` on the driver says 3.67, for another feature | 3.67 (patch 10) | 7.3.9: 3.64. 7.4: 3.65, for user queues |

Read in `include/uapi/drm/amdgpu_drm.h:62` and `amdgpu_drv.c:128-134` at `7.3.9-valve2`, and in `include/uapi/drm/amdgpu_drm.h:62` and `amdgpu_drv.c:129-133` at `v7.4`. So 3.67 means the
new ioctl on the list and another feature at Valve. AMD's branch for later versions, `amd-staging-drm-next` at `e7b61e848adb`, has 3.66 for JPEG and VCE (`amdgpu_drv.c:132` there) and
does not have the ioctl.

**SteamOS's Mesa** (read, tag `steamos-26.05.24` in Valve's source package). RADV uses the new ioctl when the driver version is at least 3.66 (`src/amd/common/ac_gpu_info.c:1131`) and the drirc
option `radv_vm_explicit_sync` is on (`src/amd/vulkan/radv_physical_device.h:297-301`). The option is off by default (`src/amd/vulkan/radv_instance.c:237`) and on for three programs:
`ForzaHorizon4.exe`, `ForzaHorizon5.exe` and `forzahorizon6.exe` (`src/util/00-radv-defaults.conf:256-283`). This Mesa must not meet a kernel that reaches 3.66 without Valve's patches: in
those three games it would call a wrong ioctl (concluded). We found no measurement by Valve.

**Mainline Linux: not merged** (read in the archives of amd-gfx, May to 2026-12-29, and in the trees `v7.3.9`, `v7.4` and `amd-staging-drm-next` at `e7b61e848adb`; run: `git grep` finds
neither the flag nor the ioctl in the three). The series' author, at Valve, posted it twice:

- *v1, 2026-05-29, 3 patches,* "[PATCH 0/3] drm/amdgpu: Explicit sync for PRT unmaps": a flag `AMDGPU_VM_EXPLICIT_SYNC` for the old ioctl, version 3.65. No reply found.
- *v2, 2026-11-17, 10 patches,* "[PATCH v2 00/10] drm/amdgpu: Rework VM update ops for batching and explicit sync" ([news](https://www.phoronix.com/news/AMDGPU-Sparse-Gaming-Valve)): the
  ioctl `AMDGPU_GEM_VA2` in place of the flag. It does not hold the patch that puts many ranges into one job.
- *What the maintainers ask for:* a maintainer of the graphics subsystem wants it named `VM_BIND` as in Xe and Nouveau, ideally on the shared `gpuvm` code (2026-11-18). AMD's maintainer
  agrees and favors a `VM_BIND` that does not depend on the driver (2026-11-30). So the interface can still change (concluded). We found no approval of a patch and no v3.
- *Findings on v2 without an answer on the list.* All five are named by an automatic review on the list (2026-11-17, its answers to patches 4, 6 and 9). We read the first three and
  the fifth in the source too, at `7.3.9-valve2`, and did not trace the fourth:
  - `UNMAP` passes the flags where the address belongs (`amdgpu_gem.c:1290-1291` at `7.3.9-valve2`), and the ioctl's number is built with the wrong structure
    (`include/uapi/drm/amdgpu_drm.h:85` there);
  - an address is masked inside a loop that can start again (`amdgpu_gem.c:1215-1229` there), so a valid call can fail. A user of SteamOS's kernel reported such failures on 2026-12-16
    and suspects this;
  - the whole old mapping is cleared and what stays of it is mapped anew (`amdgpu_vm.c:1934-1989` there), so work that is running can miss the neighbors of a tile (concluded, see
    `adc929d0ab81` above; the automatic review says the same);
  - memory and references leak, and going back after an error leaves entries in lists that no longer exist;
  - unmapping for ROCm lacks a step. `unmap_bo_from_gpuvm` (`amdgpu_amdkfd_gpuvm.c:1299-1312` there) notes the mapping as pending (`amdgpu_vm.c:2595`) and never calls
    `amdgpu_vm_update_ctx_commit` (`amdgpu_vm.c:1868-1883`), which the mapping path calls (`amdgpu_amdkfd_gpuvm.c:1364`). `amdgpu_vm_clear_freed` then finds an empty list and returns
    (`amdgpu_vm.c:2141-2142`), and the end of the context drops the note (`amdgpu_vm.c:2115`). The mapping stays (concluded; all lines at `7.3.9-valve2`).

**Mainline Mesa: not merged.** [Merge request 41889](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/41889) is for v1's flag (read in its branch at `5345597c7f03`; its page was
not read). `mesa-26.3.2`, `mesa-26.3.3` and `main` at `3fd4d5d5afb3` (2026-12-29) have neither the flag nor the new ioctl
(run: `git grep`).

**Bazzite's kernel: an unmerged branch, nothing released** (read, [OpenGamingCollective/linux](https://github.com/OpenGamingCollective/linux)):

- The branch `features/sparse-binding` has patches 1 to 9 of v2 on Linux 7.3.6, put there on 2026-11-28 (`e5ab92fb54ca` to `1e468270037f`). That is its newest commit.
- It lacks the batching (`amdgpu_vm.c:1919-1932` there still makes a job for each mapping) and the raised version (it says 3.64, `amdgpu_drv.c:131` there), so a program cannot tell that the
  ioctl is there. Its ioctl has the number `0x1C` (`include/uapi/drm/amdgpu_drm.h:62` there), and SteamOS's Mesa calls `0x1B`. The two do not fit together as they are.
- It is in none of the 25 tags that we looked at (`v7.2.15-ogc1`, `v7.3.4-ogc1` to `v7.3.9-ogc2`) and not in `ogc-7.3.y` (run: `git show TAG:include/uapi/drm/amdgpu_drm.h`). We found no
  statement why, and none that it will be merged.
- The released modules agree: `amdgpu.ko` of 7.3.9-ogc1.1, which the base of 0.1.10 has, and of 7.3.9-ogc2.1, which `dev` is built on ([D-619](../../../docs/decisions.md#d-619)), hold `amdgpu_gem_va_ioctl` and no `amdgpu_gem_va2_ioctl` (run: `nm`, [output](nm-check.txt)).

## What user space alone can do

RADV or vkd3d-proton could make the jobs fewer. They cannot take away the wait: in 7.3.9 no flag of the ioctl spares a clear the wait for the game's work (read, `amdgpu_gem.c:845-850`).
All of this section is concluded from the code of Linux 7.3.9 and Mesa 26.3.2. None of it was built or run.

- **The floor.** A tile that really moves costs a clear and a write, so two jobs. Some sparse buffers cost four, because RADV binds them a second time, at a second address that Mesa calls the low one, to get around a fault of the
  hardware (`radv_buffer.c:69-75`, `radv_amdgpu_bo.c:217-225`).
- **Sound, but no gain shown:** leave out binds that change nothing; merge neighboring tiles whose memory continues. Both depend on what the game binds, which nobody has recorded.
  `AMDGPU_VM_DELAY_UPDATE` for unbinds could save a job when a tile is bound again before the next submission; whether Forza does that is not known.
- **Refuted, or no way out:** `AMDGPU_VM_DELAY_UPDATE` as a way around the wait, because the next submission does the same work and waits; waiting on the processor before the ioctl; splitting
  mappings in advance; other queues or another order; leaving out the bind at the second address, which is needed; keeping the old mapping for an unbound tile, which shows wrong memory.

No measurement shows a gain for any of them.

## Why TGOS does not ship its own driver

- **With Secure Boot on, the kernel refuses a module that is not signed by a key it trusts** ([architecture](../../../docs/architecture.md#21-gap-that-tgos-closes)). Bazzite's own `amdgpu.ko` is signed with a key that is made for one build of the kernel and is not published: its signer
  is "Build time autogenerated kernel key" (run: `openssl asn1parse` on the signature of the module of 7.3.9-ogc1.1). Nobody else can sign with it.
- **TGOS enrolls no key of its own.** [INV-17](../../../docs/security-invariants.md#inv-17): TGOS adds no key to the boot chain, and the kernel's modules stay the base's. Check SB-3 passes
  only when every enrolled Machine Owner Key is well-known ([INV-11](../../../docs/security-invariants.md#inv-11)). A key of TGOS's is not, and SB-3 counts for the verdict
  (`src/tgos/policy/checks.py`), so with such a key the verdict would be `not_met`.
- **The decisions say the same.** [D-002](../../../docs/decisions.md#d-002): the base's signed kernel. [D-342](../../../docs/decisions.md#d-342): repairs of the kernel come with a new base
  and in no other way. [D-165](../../../docs/decisions.md#d-165): fixes go to the projects they belong to, and the image keeps the base's Mesa and kernel.
- **A patched RADV in the image would be possible.** No signature stands in its way, only D-165, which leaves the question open until a run on the development PC. Without the kernel's half it does
  nothing: with version 3.64 SteamOS's RADV stays on the old ioctl.

So the repair has to come with a base: in Bazzite's kernel or in mainline Linux, with a RADV that fits it. Bazzite has said nothing about it that we found.

## What was not shown

- Nothing here ran on a Radeon card. We have not seen Valve's kernel or its RADV run, and no measurement of the pair on an RX 9070 XT is known to us.
- That the repair ends the stutter in Forza Horizon 6, how much of it, and that it makes no other game slower. One player writes in Proton issue 9789 (2026-10-23) that a kernel with the
  series and the Mesa branch that goes with it gave about what the setting gives, with some stutter left. Reported, not recorded: we read it in a summary of the page, and which form of the
  series it was is not known to us.
- How the time of a long picture divides into jobs and waits, and how long one job takes.
- That the 430,661 jobs are Forza's sparse binds. The trace does not name them, and the ioctls were not counted. Which queue and which kind of memory the game binds is not known either.
- What `amdgpu.vm_update_mode=3` does to this stutter on the development PC, and whether it had a part in the hang of E-1200.
- Whether `adc929d0ab81` or Bazzite's backport `f6526c026126` adds to the stutter. For the mainline form of the second, a mail to amd-gfx of 2026-12-22 ("[RFC PATCH 0/2] drm/amdgpu: Prune
  VM TLB fences in the background") reports up to 17 ms for the first unmap after a burst, in a synthetic test on an RX 7900 XTX.
- That a running game really meets a missing neighbor tile with v2 of the series. It follows from the source and was not provoked.
- What was said outside the list we read: the pages of Mesa's merge request and of AMD's bug tracker were not read, the Proton issue only in part, and Bazzite's Discord and forum not at
  all.

## What was decided

On 2026-12-30 ([D-625](../../../docs/decisions.md#d-625)): TGOS ships no driver of its own and asks nobody for one. The parameter stays a person's own choice on their own PC, and it is on
the development PC. The image does not set it. The repair is taken when a base brings it, and [a check](#when-a-base-brings-the-repair) says when that is.

## The port

Made before that decision, to see how far Valve's repair is from Bazzite's sources (E-1187). **It is not something to run.** Nothing of it was loaded, on any card, and the kernel half has no second reader.

**The kernel half** ([recipe](port/kernel/recipe.md), [how each conflict was resolved](port/kernel/conflict-resolutions/)):

- Valve's 12 commits on Bazzite's tag `v7.3.9-ogc2`: 6 apply as they are, 6 with conflicts. The result has the tree `a82a9e24348d`. The recipe's way from the public trees and the five diffs kept here
  makes that tree again (run, and run again by two second readers). Its other way needs exported patches that are not kept.
- The conflicts come from Valve's other changes, which the port leaves out, from Bazzite's backport `f6526c026126`, and from two stable commits that Valve resolved in its merges. Only for
  the backport did we write new logic, in one function
  (`amdgpu_vm_commit_update`, [the difference](port/kernel/conflict-resolutions/06-Batch-VM-update-submissions-per-update-context.diff)).
- It compiles: the 21 objects that the series reaches, with `W=1`, at each of the first 11 commits and at the last ([list](port/kernel/objects-built.txt), [each commit](port/kernel/per-commit.txt),
  [log of the last](port/kernel/objects-W1-patched.log)); and all 1,043 files of the driver, which link into `amdgpu.o` ([log](port/kernel/amdgpu-ko-patched.log)). No compiler warning, and 15 warnings
  about comments that Valve's commits leave out of date ([list](port/kernel/warnings-patched.txt)); the unpatched tree gave none, and its log is not kept here. The summaries name more
  logs than are kept.
  `amdgpu.ko` itself was not made: that step needs a whole kernel build, and the last command ends there as expected. The linked object is `amdgpu.o`. The compiler was gcc 13.3, not the gcc 16.2 that Bazzite's kernel is built with ([compiler](port/kernel/compiler.txt),
  [options that the older compiler dropped](port/kernel/options-switched-off.txt)).
- It ends with the ioctl number `0x1B`, as SteamOS has it, and with 3.66, the version that announces the ioctl there. So it has the clash with Linux 7.4 that the table above names.
- **The series carries faults.** Every finding on v2 named above that we traced is in the series as SteamOS ships it, and so in the port (read; none was run). Reading it for the port found more.
  They are not described in this repository.

**The RADV half** ([recipe](port/mesa/recipe.md), [resolutions](port/mesa/conflict-resolutions.diff)):

- The 21 commits of `steamos-26.05.24` on Mesa 26.3.3 with three of the patches of the Mesa package that Bazzite uses: 12 apply as they are, 9 with conflicts. One patch more is ours.
  It is not kept here. The tree that was built and tested, `97ec1a0533cf`, contains it; the 21 commits alone give the tree `c927640e5f22`, which differs in one file and was not built by itself.
- It compiles, with one warning that the unpatched tree has too ([patched](port/mesa/warnings-patched.txt), [unpatched](port/mesa/warnings-unpatched.txt); the full build logs are not kept
  here), and Mesa's own tests pass in both trees, 30 of 30 ([unpatched](port/mesa/test-unpatched.txt), [patched](port/mesa/test-patched.txt),
  [versions](port/mesa/versions.txt)). None of them covers sparse binding.
- Run with Mesa's stand-in for the kernel (`drm-shim`: the driver runs, the kernel's answers are empty), a small Vulkan program ([source](port/mesa/sparse.c), [how it was run](port/mesa/runshim.sh),
  [the lines the stand-in logs](port/mesa/shim-log.patch)): with driver version 3.64, or with a program that the option does not name, the port sends the kernel what the unpatched driver sends
  ([unpatched](port/mesa/shim-logs/base-64-gfx1201-forzahorizon6.exe.log), [port](port/mesa/shim-logs/port-64-gfx1201-forzahorizon6.exe.log),
  [another program at 3.66](port/mesa/shim-logs/port-66-gfx1201-other.exe.log), [unpatched](port/mesa/shim-logs/base-66-gfx1201-other.exe.log)). With 3.66 and `forzahorizon6.exe` one call of the new ioctl carries 12 ranges, one fence to wait for and one to
  signal ([log](port/mesa/shim-logs/port-66-gfx1201-forzahorizon6.exe.log)).
- A second review found nothing that stops it for the three games. Its other points concern SteamOS's code and are not described here, and its text is not kept here. None of it was run on a card.
- The option must never meet a kernel that reaches 3.66 without Valve's series (see the table above).

The commits of other authors are not in this repository. The recipes make them again from the public trees (run for both halves). For the RADV half, 18 of the 21 commits come out of the picks
and the kept resolutions; commits 7, 8 and 19 have to be resolved by hand, and our run took the port's own change there. In the logs and commands the machine's folders are replaced by the
words `WORK`, `OUT`, `MESA`, `SERIES` and `CONFIG`. Nothing else in the logs is changed. Three summaries of the kernel half and the small test program were shortened.

## The test program

[`bench/tgosbench/vksparse.py`](../../../bench/tgosbench/vksparse.py) (E-1188) does without a game what a game with streamed textures does: it rebinds pages of a sparse buffer while the card works,
and measures how long the binds and the pieces of work take. `verify` checks the first and the last word of every page against the memory that was bound to it, also in the neighbors of a
page that is rebound; a wrong mapping of the middle of a page is not seen. It ran on Mesa's software driver only (UNIT), where it finds no wrong page in 300 rounds and in 1,000 bind calls
next to pages that stay ([check](vksparse/check.txt), [verify](vksparse/verify.txt), [neighbors](vksparse/verifyneighbors.txt), [stall](vksparse/stall.txt);
[how to use it](../../../docs/game-performance-measurement.md#10-does-moving-pages-of-sparse-memory-hold-up-the-card)). 997 of those calls came back while a write still ran, but no bind was
seen done while one ran, because that driver does binds in order with the work. So this does not show that binds and work overlapped, and `stall` on a software driver measures nothing; its
output shows the form. **[UNTESTED]** on a Radeon card. It is there for the day a base brings the repair.

## What would change the picture

- **Bazzite's kernel takes the series,** with a RADV that fits it. The parked branch shows that somebody there looked at it. We found no statement about it.
- **Mainline merges a repair.** Linux 7.4 does not have it, and AMD's branch for the next version did not on 2026-12-29 (read). The interface may come out as another one than Valve's
  (`VM_BIND`). Bazzite took 3 to 10 days for the last versions of the 7.3 series ([record](../kernel-in-time/README.md));
  how fast it moves to a new series is not recorded.
- **AMD repairs, validates or removes the processor's way.** That changes what the parameter is worth: read the list again before a new kernel series.
- **A recording on the development PC** that shows the parameter making another game worse. Then it comes off there. What it did for Forza Horizon on that PC was not recorded.

## When a base brings the repair

`python3 -I tools/awaited-repairs.py --root FOLDER` looks into an unpacked base for the names that Valve's form of the repair has: `amdgpu_gem_va2_ioctl` in the driver, `radv_vm_explicit_sync` in
RADV, and the programs it is on for (E-1189, [D-626](../../../docs/decisions.md#d-626), [outputs on real files](awaited/)). For the base that `dev` is built on it says NOT THERE
([output](awaited/dev-desktop-base.txt)). The comparison of every new base runs it
([how](../../../docs/build-and-test.md#changing-the-base)); that step has not run on a real comparison yet, **[UNTESTED]**. Its answers, and what to do:

- **ARRIVED.** Both halves are in the base. Before anything is said to players, on the development PC and with no game running **[UNTESTED]**: take the parameter off
  (`sudo rpm-ostree kargs --delete=amdgpu.vm_update_mode=3`, then a restart, which only the maintainer does), run `vksparse verify --neighbors` twice, with `--queue auto` and with `--queue same`, as
  [section 10](../../../docs/game-performance-measurement.md#10-does-moving-pages-of-sparse-memory-hold-up-the-card) says, through `tools/capped.sh`. `faults` has to be 0 in both. A run counts
  only when binds and work overlapped: with `auto`, `binds_done_while_the_card_wrote_at_least` has to be above 0, and with `same`, `bind_calls_returned_while_the_card_wrote`. Which number counts
  for which queue was read in RADV without the repair, so read it again in the RADV of that base. Then record Forza Horizon as E-1178 did, once with the new base and once before it. Then correct [KI-782](../../../docs/known-issues.md), KI-775 and D-625, and say in the notes of that version that the parameter can go.
- **PARTLY.** One half alone repairs nothing for a game. Write down which half came, and look at the next base. A drirc entry that turns the option on, with neither name in the files, counts as
  PARTLY too. RADV's half must not be turned on for a kernel that reaches driver version 3.66 without Valve's series (see the table above).
- **LOOK AGAIN.** The base has a newer Linux than the last one that was read for this (7.4), and none of the names was found. A repair under other names would be missed: read
  `include/uapi/drm/amdgpu_drm.h` of that Linux and the driver's news for sparse binding and `VM_BIND`, then change the names or the version in the tool.
- **NOT THERE.** Nothing to do.
- **COULD NOT BE FOUND OUT.** The base has two kernel folders or two files of the driver's name, a file is not where the tool looks or cannot be read, or the tool stopped with a fault of its
  own. Its line says which. Look at the base by hand.
