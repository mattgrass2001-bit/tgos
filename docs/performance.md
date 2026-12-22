# TGOS compatibility and performance testing

This page is about the M7 bench: TGOS's two modes against each other, in lab VMs, with synthetic loads. For frame times,
shader-compile stalls and boot time of real games on a real PC, and for the rule that no tuning change is made without a
measurement, see [game-performance-measurement.md](game-performance-measurement.md) (`bench/gameperf.py`, E-114).

Status: framework complete. Every result comes from a **VIRTUAL** lab machine, except the time of one start of a real PC
(end of §4) and two games run on that PC without a measurement (§5), and nothing in this document is a
performance claim about physical hardware. Milestone M7. Raw results live in `evidence/M7/`:

- Fedora 45 prototype, 2026-12-02 (lab clock 2026-12-03): a smoke round (`run-20261202-r2`, §4) and a storage/network
  attribution round (`run-20261202-io`, §4). An earlier full round (`run-20261202`) is invalid and kept only as evidence
  of the failure (finding F8).
- TGOS image 0.1.1, 2026-12-03: the full bench (`run-20261203-tgos011`, §4a). It was not repeated on 0.1.6 or 0.1.7,
  which have the same kernel and the same protected parameters.
- TGOS images 0.1.6 (2026-12-09) and 0.1.7 (2026-12-10): the Direct3D test programs under real Proton
  (`proton-tgos-0.1.6`, `proton-tgos-0.1.7`, §5). A functional test, no benchmark.

## 1. What the bench measures and why

The question is what Protected Gaming Mode costs and what it breaks, compared with General (developer) mode on the
same kernel and the same machine. Each area maps to a requirement in the project brief:

| Brief requirement | Bench area | Script (guest side) | Primary metric |
|---|---|---|---|
| Boot reliability | `boot` | `bench/guest/bootinfo.py` + serial-console scan (`bench/tgosbench/scan.py`) | boots that reach SSH in the requested mode, reach `running`, and show no error signature |
| Security enforcement | `security` | `bench/guest/secprobe.py` (+ `tgos status --json`) | what each mode actually enforces, and which tools that affects |
| Graphics driver functionality | `graphics` | `bench/guest/graphics.py` | Vulkan / GLX / EGL driver summaries, vkmark + glmark2 run |
| DirectX-to-Vulkan compatibility | `dx` | `bench/guest/dx.py`, test programs in `bench/dx/*.c` | D3D9/10/11/12 draw + pixel read-back under Wine (DXVK, vkd3d, VKD3D-Proton) |
| CPU and GPU performance | `perf`, `graphics` | `bench/guest/perf_suite.py` | stress-ng, sysbench, 7-Zip, perf bench, fio, TCP throughput |
| Gaming latency | `latency` | `bench/guest/latency.py` | frame-time distribution (MangoHud on vkcube; Wine+DXVK present loop), cyclictest wake-up latency |
| Memory overhead | `boot` (per boot) | `bench/guest/bootinfo.py` | MemAvailable, Slab/SUnreclaim, page tables, IOMMU slab caches after idle settling |
| OS stability | `stability` | `bench/guest/soak.py` | time-boxed stress-ng soak + kernel log / journal scan, same boot before and after |
| Update reliability | `update` | `bench/update_reliability.sh` | bootc upgrade -> rollback -> roll-forward with protected-kargs checks |
| Compatibility with official anti-cheat test environments | documentation | `data/games/anticheat-test-environments.yaml` | see docs/game-compatibility-matrix.md |

Every result records the boot mode it was measured in (from the measured `tgos.mode=` marker on the kernel command
line; the lab prototype's general entry has no marker and counts as general) and the hardware class from
`systemd-detect-virt` (`VIRTUAL` or `PHYSICAL`). The report puts a VIRTUAL banner on every VM report.

## 2. Running it

### 2.1 Lab VM (how the smoke round was produced)

```sh
# in the lab (sudo lab/host-container.sh run bash), as root, from the repo root
bash bench/lab-prepare.sh bench-fc45 --recreate          # Fedora 45 Cloud Generic + cloud-init, SB + vTPM + vIOMMU,
                                                        # bench packages, lab Protected Gaming Mode entry, tgos CLI
lab/vm-ssh.sh bench-fc45 'bash ~/tgos-bench/bench/guest/fetch_upstream.sh vkd3d-proton'   # pinned, SHA-256 checked
# optional, lab only: a DIAGNOSTIC entry = protected minus strict IOTLB invalidation, to attribute I/O cost
lab/vm-ssh.sh bench-fc45 "sudo bash ~/tgos-bench/bench/guest/add-diag-entry.sh protected-lazy 's/ iommu\.strict=1/ iommu.strict=0/'"
python3 bench/run.py --target vm:bench-fc45 --out evidence/M7/run-<id> \
    --boot-cycles 5 --cold-boots --runs 3 --perf-modes protected,general,diag-protected-lazy \
    --soak-seconds 600 --vkd3d-proton '~/.cache/tgos-bench/upstream/vkd3d-proton-3.1/x64'
# storage/network attribution without the shared lab disk in the path (RAM-backed scratch disk behind the vIOMMU;
# warm reboots only, see the script header)
bash bench/lab-scratch-disk.sh bench-fc45 attach --size 1024
python3 bench/run.py --target vm:bench-fc45 --out evidence/M7/run-<id>-io --areas sysinfo,perf --runs 3 \
    --perf-modes protected,general,diag-protected-lazy --perf-tests io,net --settle 10 \
    --io-dir /var/tmp/tgos-bench-scratch --io-size 512M
bash bench/lab-scratch-disk.sh bench-fc45 detach         # also stops the VM
python3 bench/gen_game_matrix.py                         # games.yaml -> docs/game-compatibility-matrix.md
lab/vm-stop.sh bench-fc45
```

`run.py` writes `results.json` (updated after every step, so partial runs keep their data), `report.md` and one
serial-console log per boot (`serial/boot-NNN-<mode>.log`). `python3 -m tgosbench.report results.json` (from
`bench/`) re-renders a report. `--quick` shortens every duration to smoke-test the harness itself.

Mode switching uses a one-shot GRUB selection (`bench/guest/mode.sh next <mode>`): on the classic-Fedora lab
prototype through `grub2-reboot` and the `*-tgos-protected.conf` BLS entry; on TGOS images through
`tgos mode protected|general` (decision D-003).

**Run integrity.** A measurement counts for a mode only if the boot it was taken in carries that mode's measured
`tgos.mode=` marker. `run.py` aborts the run when the selection helper fails (it never reboots into "whatever the
default is"), re-reads the marker after every reboot, retries a wrong-mode boot once and otherwise skips the
sample; the report groups every result by the mode it was *measured* in and lists anything it left out. These
rules exist because the first full round silently measured General mode under the Protected label (finding F8).

### 2.2 Physical machine

Run the orchestrator on a second Linux machine; the machine under test only needs SSH and sudo:

1. On the TGOS machine: create a bench user with an SSH key and, **for the duration of the run only**, passwordless
   sudo (`/etc/sudoers.d/tgos-bench`; delete it afterwards). Disable automatic updates and suspend for the run. Since
   0.1.6 TGOS is made to update itself: a version that Bazzite's updater has loaded would start at one of the bench's
   restarts (end of §4; [install-and-recovery.md](install-and-recovery.md) §6 says how a PC stays on one version).
2. Tools: `bench/guest/provision.sh --check` lists what is missing. On a bootc TGOS image, layer them into a
   dedicated deployment (`sudo rpm-ostree install stress-ng sysbench fio perf realtime-tests 7zip vkmark glmark2
   vulkan-tools mesa-demos mingw64-gcc ...`), reboot, run the bench, then `sudo rpm-ostree rollback` (without `sudo`
   both ask for an administrator's password since 0.1.9, KI-96). Do not use a
   transient `/usr` overlay: the bench reboots and would lose it.
3. Network peer: on the second machine `python3 bench/guest/netperf.py server --bind 0.0.0.0 --port 5201`, wired
   1 GbE or faster, same switch, nothing else on the link.
4. `python3 bench/run.py --target ssh:bench@tgos-box --net-peer <second-machine-ip>:5201 --out results/<id>
   --boot-cycles 10 --cold-boots --runs 5 --soak-seconds 3600`. On physical machines `--cold-boots` is a no-op
   (the bench cannot power-cycle hardware); do 3 manual cold boots per mode and record them separately.
5. Fix the conditions and report them with the results: firmware version and settings (IOMMU, Secure Boot keys,
   power limits), CPU governor (`performance`), GPU driver and Mesa/NVIDIA version, display resolution and refresh,
   ambient temperature; let the machine reach thermal steady state before each run; mains power for laptops.
6. A physical run yields PHYSICAL results only if `systemd-detect-virt` says `none`; anything else is labelled
   VIRTUAL by the report, deliberately.

### 2.3 Gaming latency on physical hardware (protocol)

The VM cannot measure input-to-photon latency (no display, no GPU). On hardware:

- **Frame pacing (PresentMon equivalent):** MangoHud logging (`MANGOHUD_CONFIG=log_interval=0,autostart_log=5,
  log_duration=120,output_folder=...`) for native Vulkan/OpenGL and Proton titles (DXVK and VKD3D-Proton are
  Vulkan, so MangoHud sees them); `gamescope --stats-path` when the game runs under gamescope. 3 runs x 120 s of
  the same scripted scene (built-in benchmark or replay) per mode; report mean, p99, p99.9, 1% low, stutter count.
- **Click-to-photon:** an external sensor - NVIDIA Reflex Latency Analyzer (G-SYNC monitor with the analyzer
  port), NVIDIA LDAT, or an open photodiode rig (e.g. OSRTT-class) - or a >= 1000 fps camera filming a mouse with
  an LED tied to the switch plus the screen. >= 100 clicks per configuration, same scene, fixed resolution and
  refresh, VRR off for the baseline, then on. Report median and p95.
- **Latency reducers:** measure with and without them where the game supports them: NVIDIA Reflex through
  dxvk-nvapi under Proton (`PROTON_ENABLE_NVAPI=1`) on NVIDIA GPUs, LatencyFleX (Vulkan layer) where it applies,
  gamescope frame limiting vs in-game limiter.
- **What could differ between modes:** IOMMU translation with strict IOTLB invalidation (`iommu.strict=1`) adds
  work to every DMA unmap; GPUs map most memory long-term, so the visible cost, if any, is expected on NVMe and NIC
  paths and on drivers that map/unmap per frame. That is what the storage/network tests and the frame-time captures
  are for.

## 3. Method details

- **Interleaving and repetition.** Performance runs alternate modes (P, G, P, G, ...), each run in a fresh boot,
  >= 3 runs per mode; every table shows n, mean, standard deviation and coefficient of variation (CV). Deltas are
  protected relative to general; "cost" is positive when protected is worse. Welch's t-test (two-sided) gives p; a
  delta is called significant only if p < 0.05 and |delta| exceeds the larger run-to-run CV.
- **CPU:** stress-ng `cpu --cpu-method matrixprod` (all threads), sysbench `cpu` (primes), 7-Zip `b` rating.
  **Memory:** sysbench `memory` 1 MiB blocks, 1 thread. **Syscalls/scheduler:** `perf bench syscall basic`,
  `perf bench sched pipe`, stress-ng `switch`, `fork`, `mmap`. **Storage:** fio O_DIRECT, 4k random
  read/write QD32 and 1M sequential read/write QD8 on a 1 GiB file, 15 s each; engine libaio in every mode
  (probed once per run: libaio, else io_uring, else psync - recorded with each result; Fedora packages the libaio
  engine separately as `fio-engine-libaio`). In the lab the virtual disk is a qcow2 file with host write-back
  caching, so guest O_DIRECT still lands in the host page cache: storage numbers there show the cost of the
  guest's DMA/IOMMU path, not of a disk. **Network:** TCP bulk transfer both ways to
  a peer outside the machine (lab: the tgos-lab host via QEMU user networking at 10.0.2.2, so every byte crosses
  virtio-net and therefore the vIOMMU when DMA remapping is on).
- **Memory overhead:** after each boot, `systemctl is-system-running --wait`, then 30 s idle; `/proc/meminfo` and
  the IOMMU-related slab caches. One sample per boot, boots from the boot area.
- **Boot:** wall time from `systemctl reboot` to SSH answering with a new boot id (includes firmware and GRUB),
  `systemd-analyze time` (kernel/initrd/userspace; the lab's VMs report no firmware and loader times, the first real PC did:
  end of §4), failed
  units, journal errors, kernel-log and serial-console signatures (panic, oops, call traces, emergency mode,
  GRUB errors, Secure Boot violations, IOMMU faults, hung tasks).
- **Graphics / DX:** lab results come from Mesa's lavapipe (Vulkan) and llvmpipe (OpenGL) - CPU rendering. They prove
  that the driver stack, WSI paths and translation layers work, nothing about GPU speed.
- **Stability:** stress-ng mix (CPU, VM with verification, HDD through the real disk, switch, futex, fault, mmap,
  sockets, timers) for 10 min per mode plus a TCP stream through the NIC; pass = exit 0, no verification failure,
  same boot id, no crash / IOMMU-fault / hang / OOM / I/O-error signature in the kernel log.

## 4. Smoke-round results (VIRTUAL, 2026-12-02)

Full report: [evidence/M7/run-20261202-r2/report.md](../evidence/M7/run-20261202-r2/report.md) (raw data in
`results.json`, serial logs per boot). Machine: Fedora 45 lab prototype `bench-fc45` (kernel 7.2.11, 4 vCPU,
3.8 GiB), Secure Boot on, vTPM, **emulated** Intel IOMMU (QEMU `intel-iommu`, caching mode), no GPU. Each mode
was measured only in boots whose measured `tgos.mode=` marker matched it.

| Area | Result (protected vs general) | Reading |
|---|---|---|
| Boot reliability | 10/10 boots reached SSH in the requested mode, `running`, no error signature; reboot-to-SSH 16.6 s vs 15.7 s (within noise) | no boot-time cost measurable here |
| Memory after boot | MemAvailable identical (3,311 MiB, p 0.995); IOMMU slab caches +0.44 MiB | negligible memory overhead |
| CPU, memory bandwidth, syscalls, scheduler | stress-ng, sysbench, 7-Zip, `perf bench`: every delta within run-to-run noise (largest: mmap -24 %, p 0.07, CV 13 %) | no measurable cost |
| Graphics (software rendering) | Vulkan, GLX, EGL all functional in both modes; vkmark 1,555 vs 1,651, glmark2 2,222 vs 2,270 (llvmpipe/lavapipe on the CPU, single runs) | driver stack works; scores are not GPU performance |
| Direct3D -> Vulkan | identical in both modes: D3D9/10/11 via DXVK 2.7.1 pass; D3D12 passes on Wine's dxgi (vkd3d 1.19) and on VKD3D-Proton 3.1.0; fails only on the known DXVK-dxgi + Wine-d3d12 mix (F3); Wine cross-process memory passes at `ptrace_scope=1` | Protected Gaming Mode does not break the translation layers |
| Frame pacing | uncapped Vulkan and DXVK D3D11 frame times equal or slightly better in protected (p > 0.08); 60 fps cap holds (p99 17.97 vs 17.99 ms) | no frame-pacing cost measurable here |
| Scheduler wake-up latency (cyclictest) | avg 77 vs 79 us; tails worse in protected (p99.9 1,145 vs 410 us; one 17 ms max) | single runs on a shared host; not attributable without repeats on hardware |
| Stability soak | 600 s stress-ng mix per mode: PASS, no kernel-log findings | stable in both modes |
| **Network (virtio-net)** | TCP send **-88.7 %** (477 vs 4,222 Mbit/s, p < 0.001), receive **-60.7 %** (p 0.001) | **significant, lab-specific**: see below |
| Storage (virtio-blk on a qcow2 file) | large deltas, but run-to-run CV up to 164 %: not significant | inconclusive on the shared lab disk; see the attribution round |

**Attribution.** A diagnostic entry identical to protected except `iommu.strict=0` (`diag-protected-lazy`) showed
no significant difference from protected in any test. Strict IOTLB invalidation is therefore not the cause; DMA
translation itself is. The storage/network round
([evidence/M7/run-20261202-io/report.md](../evidence/M7/run-20261202-io/report.md), RAM-backed scratch disk behind
the vIOMMU) was cut short after one run per mode (n = 1, no significance claim). It points the same way: 4k
random reads 8.8k vs 241k IOPS, 1 MiB sequential reads 605 vs 22,127 MiB/s.

**What this means.** In QEMU's emulated `intel-iommu`, every DMA map and unmap traps to the host (caching
mode), so I/O-heavy virtual devices pay a very large translation cost. Real IOMMUs translate in hardware, so this
lab **cannot quantify the physical cost** of `iommu.passthrough=0`. On hardware, translated DMA usually costs
little for GPUs (long-lived mappings) and some throughput and CPU on high-rate NVMe and NIC paths. Measuring it is
the first item of the physical protocol (§2.2-2.3). Apart from storage, network and the wake-up latency tails in the
table, this round showed no measurable cost of Protected Gaming Mode.

**Not covered by this round:** the TGOS image itself (Bazzite kernel 7.3.5; this round used the Fedora 45
prototype; see §4a for the TGOS image round), GPU rendering, Proton inside the Steam runtime, input-to-photon
latency, and update reliability (the prototype is not a bootc system; the update cycle on the TGOS image was tested
separately, most recently [0.1.6 to 0.1.7](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt), with the lab's own
registry and key). A system installed from a 0.1.6 or 0.1.7 ISO follows GitHub's registry instead
(`ghcr.io/mattgrass2001-bit/tgos:stable`; shown for the lab's unattended installation of each,
[0.1.6](../evidence/M5/0.1.6/iso/tgos-iso-install.txt) and [0.1.7](../evidence/M5/0.1.7/iso/tgos-iso-install.txt), and for
the delivered 0.1.6 ISO installed by hand in a VM, [record](../evidence/M5/0.1.6/by-hand/README.md)). 0.1.6 is signed on GitHub
([record](../evidence/M4/0.1.6/github-publish.txt)). On 2026-12-10 the packages were made public and `stable` was set to
0.1.6 (the record's last section). The first real update from GitHub's registry passed the same day, in a lab VM
(VIRTUAL, commands over ssh as root): 0.1.5, installed from its lab ISO, was switched once to `stable` and loaded 0.1.6
(0.1.5 does not know TGOS's key, so only HTTPS protected this one download). After the restart 0.1.6 followed `stable`
under its signature rule, and a signature that matches no key of the PC was refused (30 checks passed,
[log](../evidence/M5/0.1.6/github-update.txt), DEVELOPMENT.md E-056). Then the hand-installed 0.1.6 was used by hand
again, with the packages public (VIRTUAL, mouse and keyboard only; the operator was the project's AI assistant, not
a human tester; [record](../evidence/M5/0.1.6/by-hand-public/README.md)). In its desktop, `ujust tgos-updates hold`
and its end (`ujust tgos-updates`) worked, each with the desktop's password window. The updater app's "Start update"
asked `stable` on GitHub, found nothing new and ended with exit code 0. Later that day GitHub signed 0.1.7, and since
11:23 CST `stable` is 0.1.7 ([record](../evidence/M4/0.1.7/github-publish.txt)). Then a 0.1.6, installed from its lab
ISO, found 0.1.7 by itself, in a lab VM (VIRTUAL, commands over ssh as root, DEVELOPMENT.md E-059). There was no switch,
no helper and no other command: only its daily update service ran (`uupd.service`, which `uupd.timer` starts every day
at 04:00; the operator started it at once over ssh instead of waiting). It loaded 0.1.7 from GitHub under the signature rule.
After the restart 0.1.7 followed `stable` under its rule, and the verdict was met on a virtual TPM (33 checks passed,
[log](../evidence/M5/0.1.7/github-update.txt)). On that PC, `ujust tgos-updates nvidia` then loaded the NVIDIA image of
0.1.7 from GitHub under the rule, and `ujust tgos-updates desktop` brought the desktop image back (VIRTUAL, over ssh as
root, no NVIDIA card in the VM; 17 checks passed, [log](../evidence/M5/0.1.7/github-nvidia.txt)). On the first real PC
(PHYSICAL, DEVELOPMENT.md E-062 to E-064, [record](../evidence/physical/first-start-2026-12-10.md)) 0.1.7 was installed by hand,
and the updater app's "Start update" asked `stable` on GitHub and found the version that already runs. That PC's first start,
in Protected Gaming Mode, took 38.525 s by `systemd-analyze`: firmware 13.817, boot loader 5.997, kernel 3.540, initrd 3.605,
userspace 11.565 ([log](../evidence/physical/first-start-2026-12-10/system.txt)). It is no comparison of the modes: General
mode was not started there, and the bench was not run. Not shown yet:
an NVIDIA GPU, a version taken back on GitHub, and a change of version on a physical PC. DEVELOPMENT.md section 5a says where the publication stands;
[install-and-recovery.md](install-and-recovery.md) §6 describes the update path, the known issues of 0.1.6 and which of
them 0.1.7 fixes, and [architecture.md](architecture.md) §7 lists the limits that stay.

## 4a. TGOS image round (VIRTUAL, 2026-12-03)

Full report: [evidence/M7/run-20261203-tgos011/report.md](../evidence/M7/run-20261203-tgos011/report.md) (raw data
in `results.json`, serial logs per boot; DEVELOPMENT.md E-040).

- **Machine:** VM `tgos-iso`:
  - installed from the TGOS ISO (E-030) and updated to signed 0.1.1 (E-037);
  - bench tools layered as a separate rpm-ostree deployment, so the kernel is untouched
    ([log](../evidence/M7/setup/tgos-iso-0.1.1-bench-layering.txt));
  - Bazzite kernel 7.3.5-ogc3.1, 4 vCPUs on a hybrid (P- and E-core) Intel Core Ultra 7 270K Plus without vCPU
    pinning, 5.8 GiB;
  - Secure Boot on, vTPM, emulated Intel IOMMU, no GPU.
- **Mode switching:** `tgos mode protected|general`.
- **Runs:** 5 boot cycles per mode (the first one cold), 3 perf runs per mode (interleaved), a 600 s soak per mode.
  The `update` area was only a dry run; the real update cycle was tested separately (end of §4).
- **Rule:** every sample counts only for the mode its boot measured.

| Area | Result (protected vs general) | Reading |
|---|---|---|
| Boot reliability | 10/10 boots reached SSH in the requested mode, `running`, no error signature. Reboot to SSH 22.6 vs 20.8 s. No phase difference is significant (p >= 0.07) | no boot-time cost measurable here |
| Memory after boot | MemAvailable 5,151 vs 5,149 MiB (p 0.24); IOMMU slab caches +0.26 MiB | negligible |
| CPU, memory bandwidth | stress-ng matrixprod, sysbench prime, 7-Zip, sysbench memory write: every delta within 0.6 % (p >= 0.82) | no measurable cost |
| Syscalls, scheduler | `getppid` +56 % (faster in protected, p < 0.001); stress-ng `switch` -31 % (p 0.02); pipe, fork and mmap within noise | **not attributed**: see "Limits" |
| Graphics (software rendering) | Vulkan, GLX and EGL work in both modes; vkmark 1,318 vs 1,628 and glmark2 2,055 vs 2,271 (single runs, rendered on the CPU) | functional check only; not GPU performance |
| Direct3D under Wine | pass in both modes: D3D12 through Wine's vkd3d 1.19 and VKD3D-Proton 3.1.0, and Wine cross-process memory. D3D9/10/11 also pass, but on WineD3D (OpenGL): the DXVK packages were installed, and Wine did not use them | no difference between the modes. DXVK in Protected Gaming Mode was tested on the prototype (§4) and, as part of Proton, on the 0.1.6 and 0.1.7 images (§5) |
| Frame pacing | D3D11 present loop and the 60 fps cap: no significant difference (p >= 0.64). The report labels the loop `d3d11_dxvk`, but its log names no DXVK (empty `impl` in `results.json`; the prototype's names 2.7.1), so it ran on WineD3D like the tests above. Uncapped Vulkan mean frame time +13.7 % (p 0.01), with one 100 ms spike in one run | uncapped software rendering is CPU-bound; see "Limits" |
| Scheduler wake-up latency | general: avg 44.5 us, p99.9 1,399 us. Protected: **not measured**, because cyclictest could not be executed (L5, below) | no comparison for this round; with the fixed bench a short protected-only run gave avg 41.2 us, p99.9 173 us |
| Stability soak | 600 s stress-ng mix per mode: PASS, no kernel-log findings, no journal errors | stable in both modes |
| Storage (virtio-blk) | 4k random read -94 %, 1 MiB sequential read -86 % (p <= 0.05) | the emulated-IOMMU cost, as in §4 |
| Network (virtio-net) | TCP send -88 %, receive -59 % (p <= 0.01) | the emulated-IOMMU cost, as in §4 |

**Limits of this round.** Three things keep the syscall, scheduler and frame-pacing differences from being attributed
to Protected Gaming Mode:

- the hybrid host CPU, with no vCPU pinning;
- only n = 3;
- other lab work running at the same time:
  - the leave-TGOS test, 22:42-22:48, during the boot cycles;
  - code-review jobs throughout (CPU-heavy unit tests and their own VMs);
  - after the interleaved perf area, the remaining areas ran protected first and general afterwards, so differences in
    host load fall on one mode.

These differences need pinned repeats on a quiet host or physical hardware (§2.2). The storage and network results
have the same cause as in the prototype round: QEMU's emulated IOMMU traps every DMA map and unmap. They say
nothing about the cost on real hardware.

**Harness problems found and fixed:**

1. The bench parsed `tgos status --json` only for exit codes 0-2. The protected result (exit 3,
   `met_on_virtual_tpm`) was therefore recorded as "tgos CLI not available" (`bench/run.py`).
2. cyclictest failed in protected mode, see L5. `bench/guest/latency.py` now runs a copy without file capabilities
   in both modes, and the report says so.

A short protected-mode re-run confirmed both fixes: `tgos status` reads `met_on_virtual_tpm`, and cyclictest runs
([report](../evidence/M7/run-20261204-fixcheck/report.md), `--quick`).

**L5: tools with a forced CAP_SYS_RAWIO file capability do not start in Protected Gaming Mode.**

- **Cause:** Protected Gaming Mode removes CAP_SYS_RAWIO from the capability bounding set; this is the IOMMU
  domain-type lock (threat model R2). The kernel refuses to execute a program whose file capabilities force a
  capability the bounding set no longer allows: `execve` fails with EPERM, even for root. Fedora's `realtime-tests`
  ships `cyclictest` with `cap_sys_rawio=ep`, so the bench could not start it.
- **Who is affected:** no program in the TGOS images carries such a capability (`getcap -r /usr` on both 0.1.1
  images). gamescope and KWin carry `cap_sys_nice`, which is unaffected. Only tools a user adds are affected; see
  [protected-gaming-mode.md](protected-gaming-mode.md) §3.

## 5. Direct3D, Proton and the Steam runtime

The DX tests (`bench/dx/*.c`, built with Fedora's mingw-w64 GCC 16.2.1) each render a blue clear plus a red
triangle into a 64x64 target, read the pixels back and pass only if one pixel inside the triangle is red and one
outside is blue - device creation or a process that starts is never a pass. Under Wine they exercise HLSL compilation
(Wine's `d3dcompiler_47`, vkd3d-shader), shader translation (DXBC -> SPIR-V), pipeline creation, draws, copies and
CPU read-back; D3D9 and the D3D11 present loop also exercise the swapchain -> Vulkan WSI path.

Configurations tested in the prototype round (versions recorded in each result): Fedora's Wine 11.21 (Staging) with
Fedora's split DXVK packages 2.7.1 (`wine-dxvk`, `-dxgi`, `-d3d9`, `-d3d10`), Wine's builtin D3D12 on vkd3d 1.19
(`mingw64-vkd3d`), and VKD3D-Proton 3.1.0 from the upstream release (`bench/guest/fetch_upstream.sh`: pinned URL,
SHA-256 verified against the release asset digest, PE DLLs used inside the Wine prefix only; Fedora does not package
VKD3D-Proton). The TGOS image round used Wine 11.22 (Staging) and the same vkd3d and VKD3D-Proton versions; its
Direct3D 9-11 tests ran on WineD3D, not on DXVK (§4a). Upstream DXVK 3.2 can be tested the same way
(`fetch_upstream.sh dxvk`, `run.py --dxvk DIR`); neither round ran it.

The two bench rounds did not run Proton. They tested its translation layers under the distribution's Wine, and the
platform preconditions Proton needs in each boot mode: unprivileged user namespaces (pressure-vessel/bubblewrap),
`/dev/ntsync` (Wine 11 / Proton 11 synchronisation), and wineserver's cross-process memory access (Yama `ptrace_scope`).

**Real Proton on the TGOS 0.1.7 image** (VIRTUAL, 2026-12-10, DEVELOPMENT.md E-057). `lab/proton-test.sh` runs the same
test programs with umu-launcher, which the image contains: GE-Proton 11-17 inside Valve's Steam Linux Runtime 4
container, with Proton's own Wine, DXVK 3.2 and VKD3D-Proton 3.2. Nothing was layered, and no Steam account was needed.
Direct3D 9, 10, 11 and 12 and Wine's cross-process memory access pass in Protected Gaming Mode
([log](../evidence/M7/proton-tgos-0.1.7/protected.txt)) and in General mode
([log](../evidence/M7/proton-tgos-0.1.7/general.txt)), as they did on 0.1.6 the day before (E-054). The VM renders on
the CPU, so this shows that the stack works, not how fast it is.

**The Steam client** was started by hand on 0.1.4 in Protected Gaming Mode (VIRTUAL, E-051). It downloaded its files and
showed its sign-in window ([picture](../evidence/M5/0.1.4/by-hand/22-steam-client-sign-in-window.png)). No account was used.

**On a physical PC** two games ran with their anti-cheat on 0.1.7 in Protected Gaming Mode: one through Steam and Valve's Proton
Experimental (Easy Anti-Cheat), one with its native Linux client (BattlEye) ([record](../evidence/physical/games-2026-12-11.md), E-065). Nothing was
measured there.

**Not run:** BattlEye through Proton (`PROTON_BATTLEYE_RUNTIME`, a Steam tool), Fortnite, and any measurement in a game. For a physical machine, `bench/guest/proton_dx.py` can
run the same tests in the desktop session; that has not been tried.

## 6. Findings from building and running the bench (lab, VIRTUAL)

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| F1 | **Yama `ptrace_scope=2` breaks Wine/Proton cross-process memory.** In one Protected Gaming Mode boot: at scope 2 `WriteProcessMemory` on a child fails with `ERROR_ACCESS_DENIED` (wineserver's `process_vm_writev`/ptrace denied even with Wine's `PR_SET_PTRACER` exception); after `sysctl kernel.yama.ptrace_scope=1` the same test passes; a non-descendant without the exception stays blocked at 1. | `evidence/M7/compat/ptrace-scope-wine-xproc-ab.txt` | Confirms decision D-006 (`ptrace_scope=1` in protected mode) by test. Launchers, overlays and anti-cheat bootstrappers that use Read/WriteProcessMemory would fail at scope 2. |
| F2 | **Fedora's split DXVK packages must be installed as a set.** With only `wine-dxvk` + `wine-dxvk-dxgi`, D3D10 crashes (Wine's d3d10core calls `DXGID3D10CreateDevice`, which DXVK's dxgi does not implement) and D3D9 silently runs on WineD3D/OpenGL. | `evidence/M7/dx/smoke-1-fedora-dxvk-d3d11-dxgi-only.json` | `bench/guest/provision.sh` installs `wine-dxvk{,-dxgi,-d3d9,-d3d10}`. TGOS/Bazzite games use Proton, which bundles its own DXVK. |
| F3 | **`wine-dxvk-dxgi` breaks Wine's builtin D3D12.** Wine's d3d12 (vkd3d 1.19) needs Wine's own dxgi (`D3D12CreateDevice` -> `E_NOINTERFACE` for interface 17399d75-... on DXVK's dxgi); it passes with Wine's dxgi (Fedora `alternatives` switch). VKD3D-Proton 3.1 passes on DXVK's dxgi, which is Proton's combination. | run results `dx.*.summary` | System-Wine users on Fedora-family images who install `wine-dxvk-dxgi` lose D3D12 unless they also use VKD3D-Proton. |
| F4 | **DXVK 2.7.1 divides by zero presenting under Xvfb.** Xvfb exposes a 0 Hz RandR mode; DXVK's dxgi faults (`EXCEPTION_INT_DIVIDE_BY_ZERO` inside dxgi.dll). Disabling Wine's XRandR/XVidMode handlers (winex11 then reports a fixed mode) fixes it. | this document; `bench/guest/winehelp.py` | Headless-lab artifact only; real displays report a refresh rate. The bench applies the workaround only for headless runs. |
| F5 | **Translation layers report substitute adapter names on unknown GPU vendors**: on llvmpipe, WineD3D / Wine's dxgi report "NVIDIA GeForce GTX 470" (also to Wine's own D3D12), DXVK's D3D9 reports "AMD Radeon RX 6700 XT"; DXVK D3D10/11 and VKD3D-Proton report "llvmpipe". | run results `dx` (adapter column) | Existing upstream compatibility behaviour, unchanged by TGOS; the bench records what the API reports, verbatim. TGOS adds no identity spoofing. |
| F6 | **MangoHud writes no frame-time log with `no_display`.** Logging needs the HUD active; the bench uses an fps-only HUD, whose small cost is included. | `bench/guest/latency.py` | Same configuration should be used on physical machines. |
| F7 | Tooling: Fedora's `rt-tests` is Request Tracker's test suite (cyclictest is in `realtime-tests`); `--exclude='kernel*'` in dnf also excludes `kernel-srpm-macros`, which mingw needs; `perf bench` prints thousands separators. All fixed in the bench. | `evidence/M7/setup/lab-prepare*.txt` | - |
| F8 | **The first full round (`run-20261202`) is invalid: every "protected" sample was measured in General mode.** The Windows checkout had saved `bench/guest/mode.sh` and `provision.sh` with CRLF line endings; in the guest bash stopped at `set -o pipefail\r`, the one-shot selection never happened (all 21 selections returned rc 2) and all 12 boots meant to be Protected or diagnostic came up in the default General entry. The old harness logged the failed selection (`select_rc=2`) but kept measuring, and its report grouped results by the *requested* mode. | `evidence/M7/run-20261202/INVALID.txt`; `report.as-generated.md` vs the re-rendered `report.md` | Fixed in the harness, not just the files: the pushed tar stream is LF-normalized, a failed selection aborts the run, the measured marker is verified after every reboot, the report groups by measured mode (unit tests in `bench/tests/test_bench.py`). Replaced by `run-20261202-r2`. |
| F9 | `mode.sh current` printed nothing in General mode: with no `tgos.mode=` marker on the command line, `grep` fails and `set -e -o pipefail` ended the script before it could print `general`. | `bench/tests/test_bench.py::test_mode_sh_current` | Fixed (the failed `grep` is tolerated); the marker is now read like `tgos mode status` (last occurrence wins). |
| F10 | Fedora ships fio's libaio engine as a separate package; without `fio-engine-libaio` all storage tests fail (`engine libaio not loadable`). | `evidence/M7/run-20261202/report.md` (test failures) | `provision.sh` installs it; `perf_suite.py` probes the engine and records it. |
