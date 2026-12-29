# Scheduling, power and memory: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base.** This file was read on 2026-12-28 against Bazzite 45.20261221 (Mesa 26.3.2), which was the base of `dev` on that day. Since [E-1105](../fixes/base-45.20261228/README.md) the base of `dev` has been Bazzite 45.20261228. Among the packages read for the graphics path, the two bases differ only in Mesa (26.3.3, twelve packages for x86_64 and i686) and `cardwire` (0.12.5); kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. Nothing in this file was read in Mesa or in `cardwire`, and no file of the base that it cites is in that record's list of files that differ, so what it says about the base holds for both. [docs/graphics-stack.md](../../docs/graphics-stack.md) has the state after the move.

## Summary of the first reading

Scheduling, power and memory are mostly the base's (Bazzite's) defaults, and they are largely sound for games: 1000 Hz tick, no sched_ext scheduler, MGLRU, zram, ntsync, no IRQ pinning. The OGC tag changes nothing in kernel/sched, mm, cpufreq or cpuidle, and the hybrid-CPU and flat-hierarchy fixes of OGC's scheduler branch are already in the base kernel. Four things are worth work. Lazy preemption can delay a wake-up onto a busy core by up to one tick, and `preempt=full` is an allowed parameter to test. `uresourced` very likely overwrites KDE's focus boost once a game plays sound. `vm.min_free_kbytes` is only raised on the first start after an update. The strict IOMMU's cost on real hardware was never measured. TGOS's BPF guards, IMA rule, lockdown, module rules and sysctls hook no per-frame path by code reading, so the strict IOMMU is the only security setting with a plausible frame-time cost. `scx_lavd` 1.1.5 has a bug that ranks CPUs above 4.19 GHz as slow, so it should not be tried on the development PC before a fixed build. Nothing here was measured on a PC or in a VM; the only measurement is the CPU cost of `tgos-game-memory` on simulated files in the cloud container, and it is reported, not recorded (SCHED-13). No effect on frame times is shown for any proposal, so each one starts with a measurement.

## Summary of the second reading

Seven findings are confirmed (02, 06, 08, 10, 11, 13, 14), seven hold only in part (01, 03, 04, 05, 07, 09, 12), and none is refuted as a whole. No result here shows an effect on frame times; everything is by reading, except a rerun of the first reader's timing script for `tgos-game-memory` (reported, not recorded) and one arithmetic check.

The corrections that change priorities:
- SCHED-01: the kernel's high-resolution slice timer is on and interrupts a busy CPU when a second task is queued. The delay of up to 1 ms is therefore mostly limited to long system calls and already crowded CPUs, so `preempt=full` drops in rank.
- SCHED-04: not new. The edge-case round 8 already describes it, and the value 67584 was read on the development PC. The first reader's statement that no document mentions it is wrong.
- SCHED-09 and SCHED-12: four repairs called 7.4 only are already in the base as stable copies.
- SCHED-03: the NVMe revert could help or hurt under the strict IOMMU, so it needs its own comparison in protected mode.
- SCHED-05: background writeback starts at 10 % in the performance profile, as with the kernel's default, and the development PC already used that profile on 2026-12-15.

The most useful work from this layer: reproduce SCHED-02 in a VM; check the missed point that Wine ignores all Windows thread priorities because the base grants no RLIMIT_NICE; and record the compaction counters during a game, because amdgpu's 2 MB system-memory blocks may wait for compaction. General against Protected on real hardware (SCHED-03 and SCHED-11) remains unmeasured. No proposal weakens a protected parameter or a guard.

Not covered: nothing ran on a PC or in a VM, the thread priorities of a real Proton game were not read, and NVIDIA and AMD IOMMU paths were not read.

## Findings

### SCHED-01: Lazy preemption can hold a wake-up on a busy core for up to 1 ms; test preempt=full

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** Kernel 7.3.9-ogc1.1 with PREEMPT_LAZY=y, PREEMPT_DYNAMIC=y and HZ_1000 (usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/config in the base). TGOS sets no preempt= parameter.
- **Sources:**
  - READ v7.3.9-ogc1:kernel/sched/core.c 1204-1282: __resched_curr() sends a reschedule interrupt only for TIF_NEED_RESCHED, not for the lazy flag; an idle CPU is always woken at once (line 1217)
  - READ v7.3.9-ogc1:kernel/sched/fair.c about line 10280: wakeup_preempt_fair() ends in resched_curr_lazy()
  - READ docs/protected-gaming-mode.md:230: ordinary options such as preempt=full pass in protected mode
  - INFERRED from the code: a normal task woken onto a busy core may wait until that core returns to user space or ticks, up to 1 ms at 1000 Hz
- **Upstream:** Nothing newer found that changes this behavior in 7.3.10, 7.3.11 or 7.4.
- **Applies to:** All PCs. It applies to the development PC, but with its many cores mainly while cores are saturated, for example during shader compiling. PCs with 4 to 8 cores should be affected more.
- **Expected effect:** Possibly fewer late frames under CPU load, at a possible small throughput cost. At 240 Hz a frame is 4.17 ms, so 1 ms matters if it occurs. Not shown.
- **Proposed step:** Compare preempt=lazy with preempt=full. Add the parameter to the image only if the 1 % and 0.1 % lows improve without a loss of average frame rate.
- **Measurement:** First a lab VM with KVM, no graphics card needed: schbench or cyclictest as SCHED_OTHER, or bench/guest/latency.py, with CPU hogs. Then bench/gameperf.py on a PC with a monitor, at least 5 runs each, one restart per change (B A A B).
- **Security:** none; preempt= is not a protected parameter. Adding a kernel parameter must keep the expected command line consistent.
- **Correction by the second reader:** The quoted code is right, but the conclusion misses the high-resolution slice timer, which is on in this kernel. When a wake-up makes a second task runnable on a busy CPU, the kernel sends that CPU an interrupt to arm the timer, and on the way back to user mode the lazy flag is honored. INFERRED: a game thread running in user mode is mostly preempted within microseconds. The wait of up to 1 ms remains mainly when the running task is inside a long system call or page fault, or when the slice timer is already armed because several tasks are queued. `preempt=full` helps only there. It does not change which task EEVDF picks. Real-time threads are not covered by this path at all.
- **The second reader on the step:** Safe: `preempt=` is not protected. Lower its rank, because the expected gain is smaller than stated. The VM test must include a case where the running task sits in long system calls and a case with two or more queued tasks, or it will show no difference and prove little. Test in the VM before spending restarts of the PC on it.
- **What the second reader opened:**
  - READ v7.3.9-ogc1 kernel/sched/core.c 1204-1241, 1217, 5821: the interrupt goes only with TIF_NEED_RESCHED; an idle CPU is woken at once; the regular tick turns the lazy flag into the strong one
  - READ kernel/sched/fair.c:10280: resched_curr_lazy() ends wakeup_preempt_fair()
  - READ base kernel config: PREEMPT_LAZY, PREEMPT_DYNAMIC, HZ_1000, SCHED_HRTICK and CONFIG_HRTIMER_REARM_DEFERRED=y; features.h:68 therefore sets HRTICK to true
  - READ fair.c:8057-8069 and 8297, core.c:979-1007: queueing a second task arms the slice timer, and for another CPU that sends an interrupt (smp_call_function_single_async)
  - READ include/linux/irq-entry-common.h:31-35 and kernel/entry/common.c:53: the lazy flag is honored on every return to user mode, also from an interrupt
  - READ docs/protected-gaming-mode.md:230

### SCHED-02: uresourced likely overwrites KDE's focus boost when the game plays sound

- **Kind:** a fault in a configuration. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** The base starts both plasma-foreground-booster-dmemcg 0.2 (plasma-workspace.target) and uresourced 0.5.6 (graphical-session.target.wants) for each KDE user.
- **Sources:**
  - READ kcgroups tag booster-dmemcg-experimental-0.2, foregroundbooster.cpp and boostersettings.kcfg: the focused app gets CPUWeight 10000; the daemon returns early when the focused process is the same
  - READ uresourced 0.5.6 r-pw-monitor.c and r-app-policy.c: when an app's pipewire-pulse node starts running it gets CPUWeight 100 plus the increment, and 100 when it stops
  - READ base /etc/uresourced.conf: BoostCPUWeightInc=200, so the value is 300
  - READ Bazzite build_files 08-install-steam-lutris.sh: uresourced is swapped for uresourced-dmemcg only in the GNOME branch
  - READ evidence/fixes/vram-full/pc-reading-2026-12-22.txt: the foreground booster was active on the development PC
  - INFERRED: the game's 10000 becomes 300 or 100 until the next focus change, and a voice app with sound also gets 300. The sequence was not run
- **Upstream:** Nothing newer found. Bazzite handles the conflict only on GNOME.
- **Applies to:** KDE images on all hardware, including the development PC. It matters only when the processor is saturated, so more on small CPUs.
- **Expected effect:** The focus boost would work as designed during shader compiling and background load. No effect when cores are free.
- **Proposed step:** Reproduce it. If confirmed, stop only the application part of uresourced on KDE and keep its session protection (MemoryMin and the CPUWeight 500 that its configuration file describes for session.slice). Setting the increment to 0 does not help, because it would still write 100. Also draft a report to Bazzite for the maintainer.
- **Measurement:** VM with the KDE image, no graphics card needed: focus a scope in app.slice, play silence through pipewire-pulse, read cpu.weight before, during and after. Then a CPU-saturated frame test with gameperf.py.
- **Security:** none
- **Correction by the second reader:** The mechanism stands by reading; nobody ran it. The order matters, which the title leaves out. The boost is lost only when the game's sound stream changes state after the last change of focus. If sound was running before the game got the focus, the booster writes last and 10000 stays. Each new focus on the game brings 10000 back. The weight counts only against other programs in `app.slice`; KWin is in `session.slice`. uresourced writes IOWeight too.
- **The second reader on the step:** The VM reproduction is sound and needs no graphics card. Test both orders (sound before focus, sound after focus) and a pause of the stream. Keep the system part of uresourced and its session protection. No security invariant is touched. The report to Bazzite is only for the maintainer to file.
- **What the second reader opened:**
  - READ base usr/lib/systemd/user/plasma-workspace.target:11 (Wants=plasma-foreground-booster.service) and usr/lib/systemd/user/graphical-session.target.wants/uresourced.service
  - READ kcgroups booster-dmemcg-experimental-0.2 foregroundbooster.cpp and boostersettings.kcfg: weight 10000, early return on the same process
  - READ uresourced v0.5.6 r-pw-monitor.c, r-app-policy.c, r-app-monitor.c, and strings of the base's binary: the PipeWire and CPUWeight parts are built in
  - READ base etc/uresourced.conf: BoostCPUWeightInc=200
  - READ bazzite 08-install-steam-lutris.sh:15-27: the swap to uresourced-dmemcg is only in the branch that is not KDE

### SCHED-03: Strict IOMMU cost on real hardware is unmeasured; GPU buffer frees and NVMe streaming are the likely places

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** Protected mode sets iommu.strict and Intel translation on. The base has IOMMU_DEFAULT_DMA_LAZY=y and INTEL_IOMMU_DEFAULT_ON not set, so on Intel translation is off in General mode.
- **Sources:**
  - READ v7.3.9-ogc1 drivers/iommu/dma-iommu.c:823-842: strict mode syncs the IOTLB on every unmap
  - READ drivers/iommu/iova.c:20: the fast IOVA cache holds only ranges up to 128 KB
  - READ drivers/gpu/drm/ttm/ttm_pool.c:291-323 and 548: system memory for the GPU is mapped at allocation and unmapped at free, per page block
  - READ drivers/hid/usbhid/hid-core.c:866-1190 and drivers/input/joystick/xpad.c:1425-2172: coherent buffers, so USB mice and controllers cause no mapping per report
  - READ drivers/nvme/host/pci.c:3752: transfers are clamped to the DMA-optimal size
  - READ docs/performance.md sections 4 and 4a: E-040 ran in a VM without a GPU with an emulated IOMMU, n=3
  - INFERRED: freeing hundreds of MB of fragmented GPU system memory could cost milliseconds
- **Upstream:** 2e8e30b3cf (2026-10-15) removes the NVMe clamp; its message names up to 15 % regressions on large transfers. It is in v7.4 and not in 7.3.11.
- **Applies to:** Protected mode on all PCs. It applies to the development PC, where the whole translation cost appears only in protected mode.
- **Expected effect:** Unknown. Steady frames should see little; level loads, streaming and buffer frees may show spikes. The kernel fix could recover part of the NVMe loss.
- **Proposed step:** Keep the strict setting. Measure General against Protected on a PC. If NVMe streaming loses, take 2e8e30b3cf as a patch or with a 7.4 base. If TTM frees show up, report upstream with the trace.
- **Measurement:** PC with a graphics card: gameperf.py General and Protected, at least 5 alternating runs, plus fio on NVMe and a count of iommu:unmap events per frame. perf may be blocked in protected mode, so check that first.
- **Security:** The setting is a protected parameter (requirement EAC-5) and must stay. The proposal does not touch it.
- **Correction by the second reader:** The code reading holds, but the proposed kernel repair is not a safe gain in strict mode. The clamp keeps NVMe requests at 128 KB so that their address ranges fit the fast cache. The revert's own message calls the clamp a workaround for the address allocator and hopes that the allocator gets fixed. Without the clamp, larger requests take the slow allocator path, but there are fewer of them. The clamp acts only where the device has a translated DMA domain. 'Hundreds of MB could cost milliseconds' holds for fragmented memory in 4 KB pages; with 2 MB blocks there are few unmaps. General mode can also have the IOMMU on for untrusted external devices when the firmware asks for it, with other devices in identity mode.
- **The second reader on the step:** Keeping the strict setting is right. Do not carry 2e8e30b3cf because General beats Protected in a test: compare a kernel with and without it, both in protected mode. The comparison of the two modes contains every protected difference, so an IOMMU cost needs the unmap trace or fio beside it. Tracing may be refused in protected mode, as the finding says.
- **What the second reader opened:**
  - READ v7.3.9-ogc1 drivers/iommu/dma-iommu.c __iommu_dma_unmap(), 1783; iova.c:20 and 596-599
  - READ drivers/gpu/drm/ttm/ttm_pool.c ttm_pool_map(), ttm_pool_unmap(), ttm_pool_unmap_and_free()
  - READ drivers/nvme/host/pci.c:3752 and the diff of 2e8e30b3cf: in v7.4, not in 7.3.10 or 7.3.11, and no stable copy in the base
  - READ drivers/iommu/intel/iommu.c:2620-2638 and the base config
  - READ usbhid hid-core.c and xpad.c: coherent buffers
  - READ docs/performance.md sections 4 and 4a

### SCHED-04: vm.min_free_kbytes is raised to 1 % of RAM only on the first start after an update

- **Kind:** a fault in a configuration. **Proposed:** measure before any change. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** usr/libexec/bazzite-hardware-setup (HWS_VER=93) sets it with sysctl -w, which does not persist, after an early exit that applies when the same version already ran.
- **Sources:**
  - READ base usr/libexec/bazzite-hardware-setup lines 30-45 and about 212-219
  - READ v7.3.9-ogc1 mm/khugepaged.c:3108 set_recommended_min_free_kbytes(): the kernel's own value applies otherwise
  - INFERRED (arithmetic, 3 zones): about 67.6 MB on ordinary starts against about 320 MB intended on a 32 GB PC
  - READ: no TGOS document mentions the parameter (search was empty)
- **Upstream:** 397e087605 (2026-10-24), first in v7.4, stops the kernel from recalculating the value once user space has set it.
- **Applies to:** All PCs with the Bazzite base, including the development PC.
- **Expected effect:** A constant, larger reserve could avoid direct reclaim stalls when memory is short, but costs about 250 MB on 32 GB. At least behavior would no longer differ between starts. Benefit not shown.
- **Proposed step:** Compare both values. Then set the better one on every start with a small unit or a sysctl drop-in, and draft a report to Bazzite for the maintainer.
- **Measurement:** VM without a graphics card: start twice on the same image and read the value to confirm; then bench/memshort with both values, reading allocstall and compact_stall in /proc/vmstat. On a PC, gameperf.py during loading with memory nearly full.
- **Security:** none
- **Correction by the second reader:** The claim that no TGOS document mentions the parameter is wrong. The project already found this in the edge-case round 8, ran the script twice in an overlay (second start: skipped), and wrote down the smallest repair and the test. The value 67584 was also read on the development PC on two occasions, so the 67.6 MB is a reading there and not only arithmetic. The behavior itself is as described. It is not a new finding, and its benefit is still not shown.
- **The second reader on the step:** Sound and safe, but it should continue the existing entry of round 8 instead of opening a new one: first let `bench/memshort` write the value into its records, then compare both values. 'Set the better one' only if the difference is outside the spread of the runs.
- **What the second reader opened:**
  - READ base usr/libexec/bazzite-hardware-setup: early exit when the version already ran, sysctl -w later
  - READ v7.3.9-ogc1 mm/khugepaged.c set_recommended_min_free_kbytes()
  - READ evidence/physical/memory-shortage-2026-12-22.md:66 and evidence/physical/ki77-2026-12-16/memory/settings.txt:35: 67584 on the development PC
  - READ evidence/edge-case-rounds/round-8-memory-graphics-sleep.md:248-251
  - READ 397e087605: in v7.4, no stable copy in the base

### SCHED-05: Balanced or performance power profile was never compared, and the performance profile allows 40 % dirty memory

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: right in part.**
- **What TGOS ships:** The image default is balanced-bazzite: EPP balance_performance and kernel dirty limits. throughput-performance-bazzite has governor performance, min_perf_pct=100, dirty_bytes=40%, dirty_background_bytes=10% and swappiness 10.
- **Sources:**
  - READ base usr/lib/tuned/profiles and etc/tuned/ppd.conf
  - READ v7.3.9-ogc1 drivers/cpufreq/intel_pstate.c 3787-3790: Arrow Lake performance=16, balance_performance=64
  - READ evidence/physical/settings-2026-12-15.txt: the development PC used the performance profile, chosen by hand, on TGOS 0.1.7
  - INFERRED: 40 % of 32 GB is about 12 GB of unwritten data, so a large download can end in a long write burst
- **Upstream:** Nothing newer found.
- **Applies to:** All PCs. The default applies to every new installation. The development PC used the performance profile on 2026-12-15; whether it still does is unknown.
- **Expected effect:** Performance may avoid clock ramp delays in CPU-limited games. A lower dirty limit may avoid stutter during downloads. Neither is shown.
- **Proposed step:** Measure both profiles, then the performance profile with a smaller fixed dirty limit. Consider switching profiles only while a game runs if a difference appears.
- **Measurement:** PC with a graphics card: gameperf.py, alternating runs, one CPU-limited title, idle and with a large download. The write burst alone can be shown in a VM with fio and a frame-like periodic task.
- **Security:** none
- **Correction by the second reader:** The profile values are right. The write-burst reasoning is overstated. The 40 % is a share of available memory (free memory and file cache), not of all 32 GB, so with a game loaded it is far less than 12 GB. Background writeback starts at 10 % in this profile, and 10 % is also the kernel's default, so writing starts at about the same point in both profiles. Only the point where writers are held back differs. On the development PC the performance profile was already in use on 2026-12-15, so the profile is unlikely to explain the stutter reported there.
- **The second reader on the step:** Safe to measure. Change one thing at a time: the profile also changes the governor, the minimum clock, swappiness and the platform profile. For the development PC the useful question is whether balanced is worse, not whether performance would repair something. Read the active profile first.
- **What the second reader opened:**
  - READ base tuned profiles balanced, balanced-bazzite, throughput-performance, throughput-performance-bazzite, and etc/tuned/ppd.conf
  - READ v7.3.9-ogc1 intel_pstate.c Arrow Lake entry (179, 64, 16)
  - READ evidence/physical/settings-2026-12-15.txt: performance profile chosen by hand, vm.dirty_ratio=40, swappiness 10
  - READ base tuned plugin_vm.py: a percentage is written to dirty_ratio
  - READ mm/page-writeback.c domain_dirty_limits(): the ratio is of available memory

### SCHED-06: scx_lavd 1.1.5 treats CPUs above 4.19 GHz as slow; keep sched_ext off by default

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** write it down. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** scx schedulers 1.1.5 are in the base but none runs. scx_loader.service is in no .wants folder, and its configuration is all commented out.
- **Sources:**
  - READ Bazzite build_files/bazzite/12-finalize.sh:162: systemctl disable scx_loader.service
  - READ scx 574701d3 (2026-12-03): fixes the policy capacity overflow on CPUs above 4.19 GHz
  - READ scx history: 9f3d197e, which makes the overflow take effect, is in v1.1.5 and not v1.1.4; 574701d3 is not in v1.1.5
  - READ docs.bazzite.gg repository: no text on sched_ext, so there is no Bazzite recommendation to cite
  - INFERRED (arithmetic): a CPU of capacity 1024 at an assumed 5.5 GHz would get 243
- **Upstream:** 574701d3, 3bf88662 (clock stops under overload) and 34c088c2 (long slice boost delays waiting tasks) came after 1.1.5. No released version with them was found. Kernel 7.3.10 also has sched_ext fixes (572d3f00d2, 1835dc395c, ab209f6d04).
- **Applies to:** Only people who start scx_lavd by hand on fast processors. The development PC would be affected if its cores exceed 4.19 GHz; it ran no scheduler on 2026-12-15.
- **Expected effect:** No change for the default. It prevents a misleading test result with lavd.
- **Proposed step:** Keep sched_ext off. If schedulers are compared later, use a build with 574701d3 and also try scx_bpfland, whose README describes preferring faster cores on hybrid CPUs.
- **Measurement:** PC with a graphics card: gameperf.py with the default scheduler against a fixed lavd and bpfland. In a VM only start and overload behavior can be tested.
- **Security:** Loading a sched_ext scheduler needs the bpf() call, which TGOS's memory guard hooks. Whether it is allowed in protected mode must be checked and the guard must not be loosened.
- **Correction by the second reader:** The open question is mostly answered in the repository: `scx_bpfland` ran in a VM on a protected TGOS (E-572, E-576; without the experimental sealing layer nothing stopped it). By reading, the memory guard refuses only programs of the cgroup LSM kind on its own hooks and MODIFY_RETURN programs on security_bpf, not a sched_ext scheduler. Whether those runs already contained the final memory guard was not checked. The base's TuneD script starts a scheduler only when scx_loader is enabled.
- **The second reader on the step:** Sound. Documenting is enough. Do not loosen a guard for a scheduler test.
- **What the second reader opened:**
  - READ scx 574701d3 and 9f3d197e (full diffs) and git tag --contains: 9f3d197e is in v1.1.5, 574701d3, 3bf88662 and 34c088c2 are in no tag
  - READ v1.1.5 scx_lavd power.bpf.c: the 32-bit multiplication is there
  - RAN the arithmetic: 1024 x 5500000 modulo 2^32, divided by 5500000, is 243
  - READ bazzite 12-finalize.sh: systemctl disable scx_loader.service; no scx unit in any wants folder of the base
  - READ evidence/kernel-layer/README.md:81 and 165
  - READ image/build/memory-guard.py stays_alone()

### SCHED-07: Scheduler fixes in 7.3.10 and 7.3.11

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** comes with a newer base. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** Kernel 7.3.9-ogc1.1. The OGC tag adds no change under kernel/sched, mm, kernel/cgroup, cpufreq or cpuidle.
- **Sources:**
  - READ git log v7.3.9..v7.3.9-ogc1 for those folders: empty
  - READ 72dacf188e (double accounting of delayed tasks) and 8aa0e823dc (fixes a counter leak left by it); both are in 7.3.10
  - READ 124e8fe5ad (load tracking on delayed wake-up) and d6ae352eb8 (wider idle-core search on small caches), 7.3.10
  - READ fair.c:9265-9276: hybrid CPUs use select_idle_capacity instead, so d6ae352eb8 hardly touches the development PC
- **Upstream:** In 7.3.10: 72dacf188e, 8aa0e823dc, 124e8fe5ad, d6ae352eb8, 1d09331fc5. In 7.3.11: 6f27caff58. In 7.4: d2e0100827 (short-slice wake-ups), c9ce69fc43 and abe440b377 (idle choice).
- **Applies to:** All PCs. For the development PC the effect is likely small; AMD CPUs with 6 to 16 cores and non-hybrid Intel CPUs gain more from d6ae352eb8.
- **Expected effect:** Small and unproven. None of these messages describes a large frame-pacing bug.
- **Proposed step:** Take them with the next base that has 7.3.10 or later. No separate patch. If one is ever carried, take 72dacf188e and 8aa0e823dc together.
- **Measurement:** VM: schbench or hackbench on both kernels. PC: gameperf.py old against new base.
- **Security:** none beyond the normal kernel update process
- **Correction by the second reader:** 1d09331fc5 is not a scheduler repair; it is mm/rmap (batched TLB flush). 124e8fe5ad matters only for groups with a CPU bandwidth limit that were throttled, and nothing read here sets such a limit for games. 72dacf188e describes a transient wrong value, and 8aa0e823dc repairs a leak that 72dacf188e itself brings, so the base does not have that leak. The first reading also took fcceb7da94 to be in 7.4 only (in its notes, which were not kept; no finding names it), but the base has it as 02ed9a0d65.
- **The second reader on the step:** Taking them with the next base is right. Nothing here justifies a patch of our own, and no stutter on the development PC should be explained with them.
- **What the second reader opened:**
  - READ git log v7.3.9..v7.3.9-ogc1 for the scheduler, memory, cgroup, cpufreq and cpuidle folders: empty
  - CHECKED with git merge-base --is-ancestor: 72dacf188e, 8aa0e823dc, 124e8fe5ad, d6ae352eb8, 1d09331fc5 are in 7.3.10 and not in the base; 6f27caff58 only from 7.3.11; d2e0100827, c9ce69fc43, abe440b377 only in v7.4, and no stable copy of these three was found in the base
  - READ messages of 72dacf188e, 8aa0e823dc, 124e8fe5ad, d6ae352eb8, c9ce69fc43, abe440b377
  - READ fair.c about 9262-9280: select_idle_capacity() for CPUs of different capacity

### SCHED-08: The focus boost gives 100:1 CPU weight and removes it on alt-tab

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** plasma-foreground-booster-dmemcg 0.2 gives the focused app CPUWeight 10000 and full dmem.low, and resets the previous app. dmemcg-booster 0.1.3 only enables dmem protection for system units, user@ and app.slice.
- **Sources:**
  - READ foregroundbooster.cpp and boostersettings.kcfg (kcgroups, booster-dmemcg-experimental-0.2)
  - READ dmemcg-booster 0.1.3 src/main.rs: no focus logic and no cpu.weight
  - READ foregroundbooster.cpp: it returns early when no window is active, so overlays without a task entry do not remove the boost
  - INFERRED: with a saturated CPU, voice chat or a recorder in app.slice can be starved; clicking a second monitor takes the game's boost away
- **Upstream:** Nothing newer found.
- **Applies to:** KDE images on all hardware, including the development PC, but only when the CPU or video memory is full.
- **Expected effect:** A milder weight could protect voice chat; keeping the boost while a game runs could avoid drops after focus changes. Not shown.
- **Proposed step:** After SCHED-02, compare weights 10000, 1000 and 300 with a voice app under full CPU load. Change the daemon's setting only if voice breaks up and frames do not lose.
- **Measurement:** VM without a graphics card: two scopes with CPU hogs and a periodic audio-like task, reading missed deadlines. Then a PC with a game and voice chat.
- **Security:** none
- **Correction by the second reader:** The mechanism is right. Two limits are missing. The weight acts only among programs in `app.slice`, so KWin and the PipeWire service in `session.slice` are not starved by it. Threads with real-time priority are outside these weights, so a voice program is hurt only in its ordinary threads. Starved voice chat is INFERRED and was not seen. The kernel side of a full card is already KI-245.
- **The second reader on the step:** Sound as a later step after SCHED-02, since uresourced may already set other values in practice. `boostedCpuWeight` in `kcgroupsrc` changes it without a patch. No security effect.
- **What the second reader opened:**
  - READ foregroundbooster.cpp: 10000 and the full dmem.low for the focused app, default and 0 for the previous one; return without a change when no active window is found
  - READ dmemcg-booster src/main.rs: enables the controller and writes dmem.low, no focus logic and no cpu.weight
  - READ base etc/uresourced.conf: session slice values follow the active user's 500

### SCHED-09: Transparent huge pages are on request only; test 'always' for games

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: right in part.**
- **What TGOS ships:** TRANSPARENT_HUGEPAGE_MADVISE=y; the development PC read madvise for both enabled and defrag on 2026-12-15.
- **Sources:**
  - READ base kernel config
  - READ evidence/physical/settings-2026-12-15.txt
  - INFERRED: memory of Wine and Proton games gets no huge pages unless the program asks for them
- **Upstream:** 0e05a469c2 (2026-11-02), in v7.4, avoids direct reclaim and compaction for some large allocations.
- **Applies to:** All PCs, including the development PC.
- **Expected effect:** Could help CPU-limited games with large heaps, or cause compaction stalls and higher memory use. The direction is unknown.
- **Proposed step:** Test enabled=always with defrag=madvise. No change without a clear gain in the lows.
- **Measurement:** PC with a graphics card: gameperf.py in one CPU-limited title, with compact_stall and thp_fault_alloc from /proc/vmstat. The setting changes at run time without a restart.
- **Security:** none
- **Correction by the second reader:** The upstream state is wrong: 0e05a469c2 is not missing. Its stable copy 0c36ef49c5 is in the base. The statement about Wine is now supported by the source. With `always`, memory that Wine write-watches through the kernel would still get no huge pages, because Wine asks for that itself.
- **The second reader on the step:** Safe and reversible at run time (needs root). Use defrag=madvise or defer as proposed, start the game after the change, and record thp_fault_alloc to prove that the game got huge pages at all. Also watch memory use, since TGOS keeps games out of the swap. Low priority.
- **What the second reader opened:**
  - READ base config: TRANSPARENT_HUGEPAGE_MADVISE=y; settings-2026-12-15.txt: madvise for both
  - READ ValveSoftware/wine proton_11.0 dlls/ntdll/unix/virtual.c (raw file from GitHub): no MADV_HUGEPAGE, and line 467 marks write-watched memory MADV_NOHUGEPAGE
  - READ v7.3.9-ogc1 mm/page_alloc.c __alloc_pages_slowpath() and git log: the base contains 0c36ef49c5, the stable copy of 0e05a469c2 (in tags from v7.3.5 on)

### SCHED-10: BPF guards, IMA, lockdown and sysctls hook no per-frame path

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** tgos-kernel-guards hooks sb_set_mnt_opts, perf_event_open, socket_create, netlink_send, kernel_module_request and socket_setsockopt. The memory guard (image/build/memory-guard.py) hooks ptrace_access_check, sb_kern_mount, bpf and bpf_prog_load.
- **Sources:**
  - READ both guard sources: no hook on file open, mmap, page fault, futex, ioctl or packets
  - READ the memory guard: ptrace_access_check returns early for read access; only attach access (process_vm_readv/writev, /proc/PID/mem) walks the parents
  - READ ima_efi.c: the base's Secure Boot rules already enable IMA matching; ima_policy=critical_data adds one rule
  - READ evidence/fixes/kernel-settings/README.md: bpf_jit_harden cost +7 ns for a 300-comparison filter
  - READ ValveSoftware/wine proton_11.0 dlls/ntdll/unix/signal_x86_64.c:2114-2150: a filter of about 10 instructions, so the added cost should be a few ns (INFERRED)
  - READ E-481: Wine and Proton do not use io_uring
  - INFERRED: lockdown and modprobe rules cost only at open or load time, and fs-verity only when a page is read from disk
- **Upstream:** Not applicable.
- **Applies to:** All PCs in protected mode, including the development PC.
- **Expected effect:** No visible frame-time cost expected. No nanosecond figures exist for the guards.
- **Proposed step:** No change. Add nanosecond figures to docs/performance.md when the lab next runs.
- **Measurement:** Lab VM without a graphics card: time socket(), process_vm_readv() and module requests with the guards on and off. An attempt in the cloud container failed because loading a BPF LSM program was refused there (EPERM): the first guard it tried, the one on socket_setsockopt, was not loaded, so nothing was timed with a guard (the script and its log were not kept).
- **Security:** none; every guard stays
- **Correction by the second reader:** One piece of evidence is worded too strongly. E-481 saw no request for io_uring from Steam's start and from two Windows programs that copy files under one Proton; no game was started. SDL3 can use io_uring. So 'Wine and Proton do not use io_uring' is shown only for these cases. That no hook lies on a per-frame path is by reading; a game that reads another process's memory often would meet the ptrace hook.
- **The second reader on the step:** Sound: no change, every guard stays. The figures in nanoseconds are optional and can be taken in a lab VM.
- **What the second reader opened:**
  - READ image/files/usr/libexec/tgos/tgos-kernel-guards lines 277-282: the six named hooks
  - READ image/build/memory-guard.py: ptrace_access_check, sb_kern_mount, bpf, bpf_prog_load; it answers at once unless the attach mode is asked for
  - READ evidence/fixes/kernel-settings/README.md: 234.8 against 241.9 ns with 300 comparisons, no difference beyond noise with rules like Flatpak's
  - READ Proton 11's filter in signal_x86_64.c
  - READ E-481 in DEVELOPMENT.md

### SCHED-11: E-040 does not show what protected mode costs in games

- **Kind:** something nobody has measured. **Proposed:** measure before any change. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** docs/performance.md sections 4 and 4a report VM results. The physical protocol in 2.2 and 2.3 has not been run.
- **Sources:**
  - READ docs/performance.md: VM, software rendering, emulated IOMMU, n=3, hybrid host without pinning
  - READ later decisions D-264 and D-345: the guards came after E-040
  - INFERRED: not covered are the physical IOMMU, GPU rendering, real games, frame pacing, NVMe streaming, the guards, ima_policy=critical_data, io_uring off and bpf_jit_harden
- **Upstream:** Not applicable.
- **Applies to:** Claims about protected mode on all PCs, including the development PC.
- **Expected effect:** No direct change. It decides whether any security cost needs work.
- **Proposed step:** Run General against Protected once on real hardware with SCHED-03, and state the gaps in docs/performance.md until then.
- **Measurement:** PC with a graphics card and monitor: gameperf.py, at least 5 runs each, alternating, with one restart per mode change by the maintainer.
- **Security:** none
- **The second reader on the step:** Sound. One pair of modes needs a restart per change, which only the maintainer does. Because a restart lies between the runs, alternate the order and keep the shader cache in the same state. The result gives the total cost of protected mode, not the cost of a single setting.
- **What the second reader opened:**
  - READ docs/performance.md sections 1, 2.2, 2.3, 4 and 4a: lab VMs, emulated Intel IOMMU, no graphics card, n = 3
  - READ docs/decisions.md: D-264 and D-345 are for the version after 0.1.10, so later than E-040

### SCHED-12: Hybrid core placement and clock control are right for the development PC

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** intel_pstate in active mode with asymmetric CPU capacity, the menu idle governor and firmware C-states.
- **Sources:**
  - READ v7.3.9-ogc1 intel_pstate.c 1095-1125: on hybrid CPUs without SMT, capacity scaling is on and ITMT is off, so faster cores are preferred
  - READ git log v7.3 and v7.3.9: 'Fix flat hierarchy', 'Restore SD_PREFER_SIBLING in domains with asymmetric capacity' and 'Allow load balancing between CPUs of identical capacity' are included; the tg_cpus() floor is in fair.c:5152
  - READ evidence/physical/settings-2026-12-15.txt: EPP reads 'default'
  - INFERRED from intel_pstate.c 3787-3790: 'default' there means register value 0, the strongest setting, because 0 matches no named value
  - READ intel_idle.c: no Arrow Lake table, so C-states come from ACPI
- **Upstream:** OGC's features/scheduler branch adds nothing the base lacks among the fixes checked. 7.4 has only small intel_pstate fixes (02e77af824, 0ffc7534a2, 569e1eb36b).
- **Applies to:** Intel hybrid processors without SMT, including the development PC.
- **Expected effect:** None; no change needed.
- **Proposed step:** None. Do not pin games to P-cores without a measurement.
- **Measurement:** Optional on the PC: which cores the game's main threads run on, sampled from /proc during a gameperf.py run.
- **Security:** none
- **Correction by the second reader:** The three intel_pstate repairs named as 7.4 only are already in the base as stable copies: 02e77af824 is 95bf3d9d12, 0ffc7534a2 is bab8c554ad, 569e1eb36b is 61aef14727. The rest holds. 'Right for the development PC' is a reading of the code; where the game's threads really run was never recorded. The EPP reading comes from an older kernel, 7.3.5, and from the performance profile. With the balanced default the EPP is balance_performance (64).
- **The second reader on the step:** Sound: no change, no pinning. Sampling the CPU of the game's main threads during a run is cheap and worth adding to the next measurement.
- **What the second reader opened:**
  - READ v7.3.9-ogc1 intel_pstate.c hybrid_init_cpu_capacity_scaling(), intel_pstate_get_energy_pref_index(), the refusal of EPP above 0 under the performance policy, and the Arrow Lake table
  - READ intel_idle.c: Meteor Lake L is listed, Arrow Lake is not
  - READ the message of merge e2457a664e (in v7.3): it lists 'Fix flat hierarchy', 'Restore SD_PREFER_SIBLING in domains with asymmetric capacity' and 'Allow load balancing between CPUs of identical capacity'
  - CHECKED git log and merge-base for the three intel_pstate repairs

### SCHED-13: tgos-game-memory costs almost nothing

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** image/files/usr/libexec/tgos/tgos-game-memory checks four times a second while a Steam game runs and keeps the game out of swap.
- **Sources:**
  - READ the script and app-steam-.scope.d/50-tgos-memory.conf
  - MEASURED (reported, not recorded; during the first reading, cloud container, 2.1 GHz Xeon, fake files for 31 groups, 16 GB simulated free swap): 0.56 ms CPU every 2 s and 0.06 ms per quarter second, about 0.05 % of one core. The script loaded the program, made the files of one game and 30 other groups in a temporary folder, and took the CPU time of 200 looks and of 200 quarter-second rounds (the script was not kept, and its output was not saved)
  - INFERRED: reading real memory.stat costs more because the kernel must sum its counters; not measured
- **Upstream:** Not applicable.
- **Applies to:** All PCs while a Steam game runs, including the development PC.
- **Expected effect:** No visible frame-time cost.
- **Proposed step:** None.
- **Measurement:** On a VM or PC: the unit's CPU time (systemctl show, CPUUsageNSec) over a 10-minute game.
- **Security:** none
- **Correction by the second reader:** The rerun agrees in size with the first numbers. It uses fake files, so it leaves out the kernel's work for real `memory.stat` files, as the finding says. The work grows when less than a tenth of the swap is free, because the program then looks for the app that fills the memory; that state was not timed.
- **The second reader on the step:** Sound. The unit's CPU time over a real game settles it.
- **What the second reader opened:**
  - READ image/files/usr/libexec/tgos/tgos-game-memory: a look every 2 s, the setting itself 8 times in that time
  - RAN a copy of the first reading's timing script in a cloud container (reported, not recorded; neither the script nor its output was kept): 0.69 ms per look and 0.07 ms per quarter second, about 0.06 % of one core

### SCHED-14: Interrupts and the common gaming sysctls are already right

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** No irqbalance, no threadirqs, no IRQ pinning. vm.max_map_count=2147483642, kernel.split_lock_mitigate=0, ntsync loaded at start, MGLRU on, zstd zram up to 16 GB, oomd at 80 % for 20 s. NVMe uses kyber.
- **Sources:**
  - READ base unit files and binaries: no irqbalance
  - READ base sysctl.d, modules-load.d/ntsync.conf, zram-generator.conf and udev 60-schedulers.rules
  - READ D-280: swappiness 60 and 180 were tested and neither was better
  - READ image/build/sound-profiles.py: tgos-sound-awake only keeps the analog sound codec awake, with no pacing setting
  - READ evidence/physical/journal-scan-2026-12-15.md:66: thermald fails to start its engine on the development PC, so it changes nothing there
- **Upstream:** Nothing newer found that matters here.
- **Applies to:** All PCs, including the development PC.
- **Expected effect:** None expected. NVMe with kyber against none is a low-priority test.
- **Proposed step:** None. When the PC is measured, record /proc/interrupts to see which cores serve amdgpu and USB.
- **Measurement:** PC: /proc/interrupts before and after a gameperf.py run; fio with kyber and none for NVMe (a VM shows only software cost).
- **Security:** none
- **Correction by the second reader:** Two files set vm.max_map_count; 70-gaming.conf comes later and wins, as claimed. /etc/systemd/zram-generator.conf overrides the smaller size in /usr/lib. The interrupt layout of the development PC remains unknown, so 'right' covers the configuration only.
- **The second reader on the step:** Sound. Recording /proc/interrupts before and after a run is cheap.
- **What the second reader opened:**
  - READ base files: no irqbalance program or unit (only TuneD's plugin and an SELinux module), usr/lib/sysctl.d/60-kernel.conf and 70-gaming.conf, usr/lib/modules-load.d/ntsync.conf, etc/systemd/zram-generator.conf (zstd, min(ram / 2, 16384)), oomd drop-ins (80 %, 20 s), udev 60-schedulers.rules (kyber for NVMe)
  - READ base config: LRU_GEN_ENABLED=y
  - READ image/build/sound-profiles.py and evidence/physical/journal-scan-2026-12-15.md
  - READ docs/decisions.md, D-280: swappiness 60 and 180 were no better within the spread

## What the second reader found in addition

### Windows thread priorities of games are ignored, because the base gives Wine no RLIMIT_NICE

- **Sources:**
  - READ ValveSoftware/wine proton_11.0 server/thread.c:242-272: when the hard limit of RLIMIT_NICE is 0, nice_limit is 20 and apply_thread_priority() returns without doing anything, for lower priorities too
  - READ v7.3.9-ogc1 include/asm-generic/resource.h:26: the default is {0, 0}
  - READ base etc/security/limits.d/25-pw-rlimits.conf: nice only for the group `pipewire`; no LimitNICE in user@.service, its drop-ins, system.conf.d or user.conf.d
  - INFERRED: a normal user's game runs all its threads at the same priority. Not run; the wineserver of a real game was not checked
- **Why it matters:** A game that marks its render or audio thread as high and its background workers as low gets equal shares for all of them. With a saturated processor, for example while shaders compile, background workers can delay the frame. With free cores there is no effect, so the gain on the development PC with its many cores is uncertain. PCs with few cores should gain more. The kernel's cgroup weights still separate the game from other programs.
- **Proposed step:** Measure first. In a VM with Proton, read the nice values of a test program's threads with and without a LimitNICE drop-in for user@.service, and the wake-up delay of a high-priority thread beside low-priority hogs. Then run `bench/gameperf.py` on a PC in a processor-limited title. Judge the side effect before shipping: every program of the person could raise its own priority. No protected parameter or guard is touched.

### The graphics driver's 2 MB system-memory blocks are allocated with direct reclaim and compaction

- **Sources:**
  - READ v7.3.9-ogc1 drivers/gpu/drm/ttm/ttm_pool.c:175-189: the driver's preferred block size drops __GFP_NORETRY and takes __GFP_RETRY_MAYFAIL; other large sizes do no reclaim
  - READ drivers/gpu/drm/amd/amdgpu/amdgpu_ttm.c:1932 and 2130: amdgpu names 2 MB as that size
  - READ v7.4 ttm_pool.c: the same code
  - READ mm/page_alloc.c: the repair 0c36ef49c5 in the base covers only __GFP_NORETRY requests, so not this one
  - INFERRED: with fragmented or nearly full memory a buffer allocation can wait for compaction in the calling thread
- **Why it matters:** A game or driver thread that allocates system memory for the card, for example upload buffers or when the card is full, could stall while memory is compacted. It fits stutter during loading and streaming with the memory nearly full, but no measurement shows it. It also gives SCHED-04 a concrete mechanism to test.
- **Proposed step:** Measure only. On the PC, record compact_stall, compact_fail and allocstall_* from /proc/vmstat before and after a `gameperf.py` run and compare them with the hitches. If they rise with hitches, trace the caller and draft a report for the maintainer. No kernel patch before that.

### Several repairs listed as 7.4 only are already in the base as stable copies

- **Sources:**
  - CHECKED with git log --grep and git merge-base --is-ancestor against v7.3.9-ogc1: 0e05a469c2 is 0c36ef49c5; 02e77af824 is 95bf3d9d12; 0ffc7534a2 is bab8c554ad; 569e1eb36b is 61aef14727; fcceb7da94 is 02ed9a0d65
  - CHECKED: c72945693b (slice timer lost after the same task is picked again), which looks missing by its id, is in the base as 122c4b570d
- **Why it matters:** A stable copy has its own commit id, so checking only the upstream id reports repairs as missing that we ship. That would send work after faults the base does not have.
- **Proposed step:** Before any repair is called missing, search the base's history for the commit's subject as well as its id. Apply this to the other layers' lists too.

### System call auditing is already off, so it costs games nothing

- **Sources:**
  - READ base etc/audit/rules.d/audit.rules: `-D` and `-a task,never`, with a comment that this avoids the performance cost
  - READ base etc/systemd/system/multi-user.target.wants: auditd.service and audit-rules.service are enabled
  - INFERRED: the loaded rules on a running system follow this file; not read on a PC
- **Why it matters:** auditd runs in the base, and without this rule every system call of a game would take a slower path. The rule must survive if TGOS ever adds audit rules of its own.
- **Proposed step:** No change. If audit rules are ever proposed for security, measure the cost per system call in a VM first.

## Not covered by the first reading

- No measurement on a PC or in a VM: the container has no /dev/kvm and no QEMU. Every frame-time effect is an estimate from code.
- Cost in nanoseconds of the BPF guards: loading a BPF LSM program was refused in the container (EPERM).
- The uresourced and focus booster sequence was read, not run.
- The development PC's current power profile, IRQ layout, firmware C-states and top clock: its settings were last recorded on 2026-12-15 with TGOS 0.1.7.
- scx release notes were not read (they could not be fetched); the commit history and READMEs were read instead.
- NVIDIA drivers and AMD IOMMU paths (amd_iommu=force_isolation) were not read.
- OGC branches features/dmem-cgroups, features/fixes and features/vram-overcommit were not read here (the fetch did not finish); for features/vram-overcommit see KERNEL-10 in [kernel.md](kernel.md).
- Whether a sched_ext scheduler can be loaded at all under TGOS's bpf() guard in protected mode. (The second reading found this mostly answered in the repository: see the correction under SCHED-06.)
- The cost of reading real memory.stat files in tgos-game-memory.
