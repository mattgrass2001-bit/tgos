# TGOS runs on a real PC and meets the requirements there (PHYSICAL, 2026-12-10 and 11)

The project lead's PC (Gigabyte Z890 EAGLE WIFI7, Core Ultra 7 270K Plus, Radeon RX 9070 XT and Intel graphics, Intel PTT, Secure Boot on) started the 0.1.7 that was installed next to Windows
([E-062 and E-063](first-install-2026-12-10.md)) at 23:30 CST, after the lead had confirmed the kernel key at the blue screen. Source: the PC itself. The project's AI assistant, running on the
installed TGOS, read its journal, its state files and the installer's log, and ran the checks below. Everything here is from that one start.

## The result

| When | What | Verdict |
|---|---|---|
| 23:30:15, during the start | TGOS's own status check ([result](first-start-2026-12-10/status-at-boot.json)) | `not_met`: 13 of the 14 counted checks pass, PM-2 fails (a race with the boot splash, below) |
| 00:18 | the same check again, same start ([result](first-start-2026-12-10/status-after-login.json)) | **`met`**, exit code 0: all 14 counted checks pass, and the 7 others too |
| 00:24 | `sudo tgos attest`, the real TPM against the development verifier with `--require-physical` ([result](first-start-2026-12-10/attest-protected.cleaned.json), [signature check](first-start-2026-12-10/verify-result.txt)) | **`met`**, exit code 0, `hardware_trust: physical` |
| 00:26 | `sudo tgos status` in a terminal ([output](first-start-2026-12-10/tgos-status.txt)) | **`met`**, exit code 0 |

These are the project's first `met` and the first attestation signed by a physical TPM. Before, every `met` was `met_on_virtual_tpm`.

**What the attestation adds.** The verifier trusts only the TPM makers' roots ([data/tpm-roots](../../data/tpm-roots)). The TPM's certificate leads through Intel's on-die authorities to
Intel's *ODCA CA2 CSME Intermediate CA*, the TPM proved that it holds the attestation key, and its quote covers PCR 0 to 15. The event log replays 0 to 9 and 14 exactly, and the kernel's IMA list replays PCR 10. The verifier ran on the
same PC, as a normal user: this shows the path from the chip to the verdict, not a judgement by a separate machine. SELinux, the sysctls, the CPU's protections, "not a virtual machine" and "the running kernel matches the measured boot" (MB-3) stay
`unknown` in a remote result by design, because no TPM can vouch for them.

## What worked

- **The image:** 45.20261125-tgos.0.1.7 with the digest that passed the release test and that GitHub signed (`sha256:2f3b5121...`), following `tgos:stable` under the signature rule.
- **The key from E-063:** shim's list holds Fedora's certificate and Universal Blue's key, and nothing else.
- **The start:** Protected Gaming Mode with Secure Boot and lockdown, 38.5 s until the system was up (systemd's count; 13.8 s of it the firmware), no failed service, no automatic restart
  ([system](first-start-2026-12-10/system.txt)). All 30 IOMMU groups are translated, and the kernel logged no DMA fault.
- **The hardware:** every essential device has its driver and its firmware ([check](first-start-2026-12-10/hw-support.txt)): graphics, both network cards, Bluetooth, sound, NVMe, SATA, USB and
  the TPM. The Radeon draws the desktop with acceleration (OpenGL 4.6, Vulkan 1.4). A bound driver is not a test of every function.
- **The update path:** the updater app's "Start update" asked GitHub's registry, accepted the signed image and found the version that already runs
  ([journal, part 4](first-start-2026-12-10/journal.txt)).

## Three faults that only a real PC showed

**1. The status check of the start says `not_met` although nothing is wrong.** PM-2 wants no process left that can still change an IOMMU group. The boot splash (`plymouthd`) is such a process
until it ends. TGOS's check waits for `plymouth-quit-wait.service`, but that service ended at 11.887 s, the check began at 11.898 s, and `plymouthd` ended at 12.078 s: 181 ms too late
([journal, part 1](first-start-2026-12-10/journal.txt)). In a lab VM the gap was 0 to 1 ms in six starts and 33 ms in one ([log](../fixes/round4b/protocol/dvr07_live.txt)), and with today's unit it never showed
([honest-machines.md](../fixes/hands-on/honest-machines.md) had named it as an open point). The dashboard shows this result until the next check: it starts one by itself only if the result is older than 15 minutes or the clock
was set back, otherwise it takes "Refresh". Nothing is less protected meanwhile: the splash is gone a moment later, and the same check then passes.
*Added on 2026-12-15:* repaired in 0.1.8, which waits for the processes recorded at the capability drop, 15 s at most; shown in a VM so far
([record](../fixes/real-pc/status/README.md), E-073).

**2. The clock was six hours ahead, in Windows and at the first start of TGOS.** The installer found Windows and treated the PC's clock chip as Windows does, as local time: it wrote `LOCAL` into `/etc/adjtime` and, as one of
its last steps, the local time into the chip (`hwclock --systohc --local`). But its time service was still running, and with chrony's `rtcsync` the kernel writes the time into the chip
again and again, in UTC, because the installer's own system had taken the chip for UTC when it started. At its first start TGOS found UTC in the chip, took it for local time and was six hours ahead for 12 seconds (7.6 to 19.8 s after the kernel's start), until the
network time corrected it ([journal, parts 2 and 3](first-start-2026-12-10/journal.txt)). The first status check lies in those 12 seconds: its time stamp says 05:30. Read afterwards, the chip holds
local time, as Windows expects. That the kernel did the overwriting follows from the log, the chip's content and the kernel's source; it was not watched happening.
*Added on 2026-12-15:* the cause was found later in a lab VM: Anaconda's own `hwclock --systohc --local` writes UTC too, because the installer's system has no time zone. Repaired in 0.1.8
(`image/installer/clock.ks`), shown in a VM so far ([record](../fixes/real-pc/installer/README.md#1-the-clock-chip), E-075).

**3. A warning of the cryptography library at every check** (*added on 2026-12-15*). `CryptographyDeprecationWarning: Parsed a serial number which wasn't positive` came from
`measured.py` at both checks of this start, because a certificate that the firmware trusts (`db`) has a serial number that is not positive ([lines](../fixes/real-pc/status/real-pc.txt)). It
changed no verdict. It is missing from [journal.txt](first-start-2026-12-10/journal.txt), which keeps only the lines above. Repaired in 0.1.8, shown in a VM so far
([record](../fixes/real-pc/status/README.md), E-073).

## What this does not show

- A second start, General mode, or the tests that need a restart ([physical-validation.md](../../docs/physical-validation.md), step 6).
- A change of version on real hardware. (The daily update that its timer starts by itself ran in the night after, at 04:11 on 11 December: it asked GitHub under the signature rule and found no newer
  version, [log](first-start-2026-12-10/update-by-timer.txt), E-069.)
- Another PC: AMD, a separate TPM chip, an NVIDIA card.
- What Easy Anti-Cheat or any other anti-cheat decides. `met` is TGOS's own check of Epic's published list.

## About the files

The TPM's certificate, its key names, the registers' values and the ids of the disk are left out: they identify this PC. The [attestation result](first-start-2026-12-10/attest-protected.cleaned.json) says where
something was cut. The other files are [protected-hardening.json](first-start-2026-12-10/protected-hardening.json), [protected-selftest.txt](first-start-2026-12-10/protected-selftest.txt),
[protected-sysctl.json](first-start-2026-12-10/protected-sysctl.json) (what TGOS's services did during the start) and [mok-check.json](first-start-2026-12-10/mok-check.json) (the enrolled keys).
