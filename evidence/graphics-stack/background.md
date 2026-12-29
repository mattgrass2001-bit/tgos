# Work in the background: timers, updates, the security chip, logging: what was read (E-1106)

Part of the [record of the graphics path](README.md), which says how this was read and checked. Nothing here was measured on a graphics card unless a line says so.

**The base.** This was read on 2026-12-28 against Bazzite 45.20261221 (with Mesa 26.3.2), the base of `dev` on that day; "the base" below means that one. Since [E-1105](../fixes/base-45.20261228/README.md) `dev` stands on Bazzite 45.20261228. Among the packages that the eight files of this record read, the two bases differ only in Mesa (26.3.3, twelve packages: six for x86_64 and the same six for i686) and in `cardwire` (0.12.5); kernel 7.3.9-ogc1.1, KWin 6.8.4-3, Xwayland 26.0.99.903, gamescope 3.17.2 and `linux-firmware` 20261124 are the same. Of the two, this file names only `cardwire`. [docs/graphics-stack.md](../../docs/graphics-stack.md) has the state after the move.

## Summary of the first reading

No timer of TGOS and none of its programs talks to the security chip during a game, and TGOS's steady background load is small: about 0.05 % of one core for `tgos-game-memory` and 0.01 % for `tgos-game-watch` (measured in the container with made-up files; reported, not recorded). One TGOS program is the exception: `tgos-controller-activity` wakes once for every report of a controller, 250 to 1000 times a second (1.2 % and 3.8 % of one core in the container, reported, not recorded), and does not need to. The kernel does read the TPM during games: the base builds the TPM's random number source in, and a kernel thread reads it about once a minute on Intel PTT, while the same source is switched off for AMD processors because of the known stutter. Whether that read stalls an Intel PC is not known; it can be tested in minutes without a restart. Nothing holds an update back while a game runs: `uupd` compares the load average, not a percentage, with 50, checks once before it starts, and its unit has no lower priority. The fs-verity walk that follows a loaded update is niced, but its idle I/O class has no effect under kyber, the scheduler the base gives to NVMe disks. On the development PC such a walk took 35.4 s with 65 syncs (recorded for 0.1.9), and another one ran 782 s after a start. These jobs run at most about once a day or once a week, so they can explain single bad minutes but not stutter in nearly every game. Of the periodic work found, only the TPM read (each minute) and the disk health reads (every 10 and 30 minutes) are regular enough to be suspects, and neither is shown to be a cause. Logging, the journal's flush, the dashboard and the game watchers need no change.

## Summary of the second reading

Of the 13 findings, 7 are confirmed (BG-01, 05, 07, 08, 09, 11, 13), 6 hold only in part (BG-02, 03, 04, 06, 10, 12) and none is refuted. Nothing was measured on the development PC.

**Most important correction (BG-03):** the proposed `CPUWeight=` and `Nice=` on `uupd.service` would not help a game. The updater is in system.slice and the game in user.slice, and the two share a full processor half and half. In a small test in the container (reported, not recorded) the updater kept 50 % with nice 19 and with a low weight, and fell to 2 % only in a top-level group of its own. The same holds for TGOS's own units with `Nice=19`.

**Other corrections:**
- **BG-02:** the settings 50 and 700000 are uupd's built-in values, not in the file that was named. The sentence quoted from D-163 is about the network check and is right.
- **BG-04:** the 35.4 s were the one-time walk over all files. After an ordinary update it is 7 to 32 s in VMs, and 2 to 3 s in the two later walks recorded on the PC.
- **BG-06:** a frame recorder (`bench/screenpace.py`, not in `dev` yet) exists already, so the finding should become a list of what it saves.

**BG-01** stays the only regular suspect with an open question. Reading `/dev/hwrng` once a second during a scene would settle it in about two minutes, without a restart or a changed setting.

**New suspects, none shown to be a cause:** Steam's background shader processing with up to 16 threads, btrfs discarding all free space again after each start, and cardwired's hooks on file access.

**Not reached:** what systemd does with `OnSuccess=` after a skipped unit, Steam's client, and uupd's list of issues.

## Findings

### BG-01: The kernel reads random numbers from the TPM about once a minute, also during a game, on Intel PTT and on separate TPM chips

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** Kernel 7.3.9-ogc1.1 with `CONFIG_HW_RANDOM_TPM=y`, `CONFIG_TCG_CRB=y`, `CONFIG_TCG_TPM2_HMAC=y` (base, `usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/config`). Nothing in the base's udev rules or tmpfiles changes the source.
- **Sources:**
  - READ v7.3.9-ogc1 `drivers/char/hw_random/core.c`, `hwrng_fillfn()`: a kernel thread loops: read the current source, then `add_hwgenerator_randomness(..., true)`.
  - READ v7.3.9-ogc1 `drivers/char/random.c`: `add_hwgenerator_randomness()` sleeps for `crng_reseed_interval()`; `CRNG_RESEED_INTERVAL = 60 * HZ` (line 197) once the PC has run for two minutes.
  - READ v7.3.9-ogc1 `drivers/char/tpm/tpm_crb.c` lines 895 to 899: the source is switched off only for AMD processors without Pluton, with a link to AMD's PA-410 (the fTPM stutter).
  - READ v7.3.9-ogc1 `drivers/char/tpm/tpm2-cmd.c`, `tpm2_get_random()`: opens an HMAC session if none is open (`tpm2_start_auth_session`: load the null key, StartAuthSession, flush), then sends TPM2_GetRandom until it has the 64 bytes.
  - READ same file `core.c`, `rng_current_store()`: writing `none` to `/sys/class/misc/hw_random/rng_current` stops the reading.
  - INFERRED: on the development PC (Intel PTT) the current source is `tpm-rng-0`. This was not read on the PC.
  - INFERRED: whether the firmware behind PTT holds up other cores meanwhile cannot be read from the kernel; no source that says so for Intel was found.
- **Upstream:** v7.4 has the same rule for AMD only (`tpm_crb.c` lines 895 to 903). Nothing newer found.
- **Applies to:** The development PC: yes, by its processor and TPM type, still to be confirmed there. Other Intel PCs with PTT, and any PC with a separate TPM chip (`tpm_tis`). Not AMD fTPM.
- **Expected effect:** If PTT stalls the PC, one spike about every 60 s would go away in all games, with and without Adaptive Sync. If it does not, nothing changes. No evidence either way.
- **Proposed step:** Test first. If spikes follow the reads, write `none` to `rng_current` once per start, after the kernel's random generator is ready (a tmpfiles line or a udev rule), with a decision record. No kernel parameter is needed.
- **Measurement:** On a PC with a graphics card, no restart: read `rng_current`, note the times of reads with a kernel trace of `tpm_get_random`, and compare them with the frame times of one capped scene; then runs of 5 minutes with `tpm-rng-0` and with `none`, in the order A B B A, through `bench/gameperf.py`. Existing MangoHud logs can be checked for a 60 s rhythm first. The container has no TPM; a VM with a software TPM can show only that the reads stop.
- **Security:** No numbered invariant or protected kernel parameter names this source, as far as the invariants were searched. It would remove one of the kernel's refills of randomness after the start (the processor's own source and interrupts stay), so it needs a decision record. TGOS's attestation uses its own TPM commands and is not touched.
- **Correction by the second reader:** The kernel part holds. That the development PC uses `tpm-rng-0`, and that such a read stalls an Intel PC, stay unproven, as the finding says. The finding missed that lockdown does not stand in the way of its trace: `lockdown=integrity` leaves tracefs open (LOCKDOWN_TRACEFS lies above LOCKDOWN_INTEGRITY_MAX; docs/protected-gaming-mode.md line 144 says the same). That was read, not tried.
- **The second reader on the step:** Measure-first is right, but there is a faster and stronger test than looking for a 60 s rhythm. Each 64 bytes read from `/dev/hwrng` cause one read of the same source (rng_dev_read()). As root, one such read a second during a capped scene (`dd if=/dev/hwrng of=/dev/null bs=64 count=1`) makes the suspect 60 times as frequent, and the time of each read shows how long the chip takes. If frame times do not move, the finding is closed in two minutes without changing a setting. By the source it is a plain GetRandom: no persistent handle and no authorization that could cause a lockout, so it fits rule 5. The maintainer should still approve it. Writing `none` needs a decision record, as stated.
- **What the second reader opened:**
  - Kernel tag v7.3.9-ogc1, drivers/char/hw_random/core.c: hwrng_fillfn() loops over rng_get_data() and add_hwgenerator_randomness(..., true); RNG_BUFFER_SIZE is MAX(32, SMP_CACHE_BYTES); rng_current_store() accepts "none".
  - Same tag, drivers/char/random.c: CRNG_RESEED_INTERVAL = 60 * HZ (line 197), used once the uptime is two intervals.
  - Same tag, drivers/char/tpm/tpm_crb.c lines 893 to 900, and v7.4: the source is switched off only for AMD processors without Pluton (link to PA-410).
  - Same tag, tpm2-cmd.c tpm2_get_random(), tpm2-sessions.c tpm2_start_auth_session(), tpm-dev-common.c: the session handling is as described.
  - Base kernel config: CONFIG_HW_RANDOM_TPM=y, CONFIG_TCG_CRB=y, CONFIG_TCG_TPM2_HMAC=y. No rng-tools in the package list of the base (read from its package database); no udev rule or tmpfiles line in the base names hw_random.
  - Logs of the TPM and hwrng code from v7.3 to v7.4: subjects only; none changes the Intel rule.

### BG-02: Nothing holds the daily update back while a game runs: uupd's processor check compares the load average with 50

- **Kind:** a fault in a configuration. **Proposed:** a change in TGOS. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** `uupd` 1.5.10 with `cpu-max-percent: 50`, `net-max-bytes: 700000` (base, `usr/lib/uupd/config.json`). `uupd.timer`: 04:00, `Persistent=true`, `RandomizedDelaySec=15m`, so a PC that was off gets its update in the first quarter of an hour of use.
- **Sources:**
  - READ ublue-os/uupd tag v1.5.10 (63f97b0), `checks/hardware.go`, `cpu()`: `if avg.Load5 > float64(max)`; `Load5` is the load average, not a share of the processor.
  - READ same tag, `cmd/update.go`: the checks run once, before the update; nothing looks again while it downloads and writes.
  - READ same file: the network check refuses only above 700,000 received bytes a second, measured over 5 s. The other checks are battery, metered network, connectivity and memory above 90 %.
  - READ TGOS `docs/decisions.md`, D-163, rejected alternative 2: "The check protects games that run at that moment". For the processor check this does not hold.
  - READ TGOS `uupd.service.d/10-` to `60-*.conf` and `tgos-update-retry.service`: no condition about a game.
  - READ TGOS `tgos-failed-updates` (`in_use_now`): `tgos-in-use.timer` can also start `uupd.service` 15 minutes into a start.
  - INFERRED: a normal game does not reach a load average of 50 on a PC with this many cores, so the check always passes.
- **Upstream:** Not fixed: `origin/HEAD` (a130133) line 255 has the same comparison. Newer there is only eba68e9 (2026-12-22), which counts physical network interfaces only; it is after v1.5.10.
- **Applies to:** All PCs, the development PC included. At most one round a day, and only when a system or Flatpak update is there.
- **Expected effect:** Removes the bad minutes in which an update is downloaded, unpacked and written during a game. It does not explain stutter in nearly every game.
- **Proposed step:** Add a condition to `uupd.service` that puts the update off while a Steam game is played (the test that `tgos-game-memory` has: a populated `app-steam-app*.scope` that uses the processor), and a timer that tries again about 30 minutes later. End the waiting after a fixed time, for example 8 hours, and then update anyway. Not for `uupd-manual.service`. Not a long `ExecStartPre=`: D-163 rejected a unit that stays "activating". Correct the sentence in D-163.
- **Measurement:** In the cloud container: `evidence/fixes/real-systemd/boot.sh` with a script like its `retry.sh`, and a scope named as in `evidence/fixes/memory-shortage/service/cases.sh`. Check that `ExecStopPost=` and `OnSuccess=tgos-homebrew-update.service` behave when the condition skips the unit (the base's `systemd.service(5)` says that `ExecStopPost=` runs then too). The effect on frame times: BG-03's run on a PC.
- **Security:** Touches INV-16's subject: security updates can come some hours later, and a program can pretend to be a game. The fixed end of the waiting is therefore necessary. INV-16 already says that any program can make uupd's own checks fail. Signature checks are not changed.
- **Correction by the second reader:** The main claim is right: nothing holds an update back for a game, and the processor check compares the load average with 50. Two details are wrong. First, the file quoted for the settings does not contain them: the values in force are uupd's built-in defaults. Second, the sentence quoted from D-163 belongs to the rejected alternative "Raising the limit for a busy network". It speaks of the network check, for which it is true, so it needs no correction. Only D-163's context line, that uupd refuses while "the PC is under load", is misleading.
- **The second reader on the step:** The direction is sound, and the fixed end of the waiting is necessary for INV-16. The mechanism needs care. After an ExecCondition= skip the manual says that ExecStopPost= still runs, so `tgos-failed-updates after` and `tgos-update-kargs apply` would run without their `before` step. The manual also says that the skip counts as a normal end for SuccessAction=, so OnSuccess=tgos-homebrew-update.service may start Homebrew's update during the game (not tried). Safer: put the question into a small unit that the timer starts and that then starts uupd.service, or prove these cases with evidence/fixes/real-systemd/boot.sh. The Steam scope test misses games from other launchers; say so.
- **What the second reader opened:**
  - ublue-os/uupd v1.5.10 (63f97b0), checks/hardware.go line 241: `if avg.Load5 > float64(max)`. network_once() averages the received bytes over 5 s against the limit.
  - Same tag, cmd/update.go: RunHwChecks() is called once, before the modules run.
  - Base usr/lib/uupd/config.json: it holds only `modules.distrobox.disable: true`. The keys with 50 and 700000 are in config.json.rpmnew.
  - Same tag, pkg/config/config.go lines 87 to 90: 50 and 700000 are built-in defaults. It reads /usr/lib/uupd/config.json and /etc/uupd/config.json.
  - Base uupd.service and uupd.timer, and TGOS's six drop-ins: no condition about a game.
  - docs/decisions.md line 5320 (D-163) and docs/security-invariants.md INV-16.
  - Base systemd.service(5), ExecCondition=.

### BG-03: The updater runs with normal priority, and on PCs with added packages another service does the work

- **Kind:** a default worth a second look. **Proposed:** a change in TGOS. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** `uupd.service` without `Nice=`, `CPUWeight=` or any I/O limit (base); TGOS's six drop-ins add none. `rpm-ostreed.service` has none either. `tgos-homebrew-update.service` and `tgos-verity-migrate.service` have `Nice=19` and `IOSchedulingClass=idle`.
- **Sources:**
  - READ base `usr/lib/systemd/system/uupd.service`, `rpm-ostreed.service`; TGOS `image/files/usr/lib/systemd/system/uupd.service.d/*`.
  - READ uupd v1.5.10: no Go file outside `vendor/` sets a priority or an I/O class for the programs it starts.
  - READ TGOS `30-tgos-update-kargs.conf`: a PC with local rpm-ostree changes is updated with `rpm-ostree upgrade`, whose work is done by `rpm-ostreed.service`. Whether the development PC is such a PC: see E-492.
  - READ uresourced `src/r-manager.c` lines 137 to 164: the weight 500 goes to `user-UID.slice`; `user.slice` itself gets only a memory setting. INFERRED: `system.slice` with the updater and `user.slice` with the game have equal shares when the processor is full.
  - READ base kernel config: `CONFIG_BLK_DEV_THROTTLING=y`, so `IOWriteBandwidthMax=` works with any I/O scheduler.
- **Upstream:** Nothing newer found in uupd up to a130133 or in ublue-os/bazzite up to 8fc60394.
- **Applies to:** All PCs, the development PC included; most on PCs with few cores.
- **Expected effect:** Less competition for the processor and the disk when an update and a game do meet: a manual update, or after BG-02's waiting has ended. Size not known.
- **Proposed step:** Drop-ins with `CPUWeight=` of about 20 and `Nice=10` for `uupd.service`, and the weight for `rpm-ostreed.service` and `flatpak-system-helper.service`. Try a write limit (`IOWriteBandwidthMax=`) as a second, separate change. Leave `uupd-manual.service` as it is, because a person waits for it.
- **Measurement:** In a VM: update from a local registry while a load with a fixed work interval records its latest wake-ups and `fsync` times, with and without the drop-ins. On a PC with a graphics card: `bench/gameperf.py` with an update loaded during the scene, A B B A; no restart needed until the end.
- **Security:** None for signatures or measurements. A slower update makes the time longer in which a restart interrupts it; that case is covered already (KI-284, KI-285).
- **Correction by the second reader:** The state is described correctly, but the proposed repair would not work. `CPUWeight=20` and `Nice=10` on uupd.service count only against other services inside system.slice. The game is in user.slice, and the two slices still share a full processor half and half. The finding states this equal share itself and then proposes a setting that does not change it. For the same reason the `Nice=19` of TGOS's own background units does not protect a game. Whether the development PC is such a PC (E-492) was not checked again.
- **The second reader on the step:** Change it: put uupd.service, rpm-ostreed.service, flatpak-system-helper.service and TGOS's heavy units into one slice at the top level (for example `Slice=tgos-background.slice`) with a very low CPUWeight= or `CPUWeight=idle`. Check what systemd-oomd's defaults for system.slice mean for services that leave it. An I/O weight does nothing under kyber; IOWriteBandwidthMax= is the right separate trial. Show the share of processor time with cgroup v2 under the image's own systemd before any run on a PC. No security invariant is touched.
- **What the second reader opened:**
  - Base uupd.service and rpm-ostreed.service, and TGOS's drop-ins: no Nice=, CPUWeight= or I/O setting. flatpak-system-helper.service has only IOSchedulingClass=idle.
  - uresourced v0.5.6, src/r-manager.c: set_user_slice_resources() ignores the CPU and I/O weights for user.slice; etc/uresourced.conf gives 500 to the active user's own slice.
  - Base systemd.resource-control(5), Example 1: without a setting for system.slice and user.slice, "CPU resources will be split equally between them".
  - MEASURED here (cgroup v1 cpu controller, kernel 6.18, one processor, two endless loops, 5 s each). Share of the "updater" against the "game": 50 % without a setting, 50 % with weight 20/100 and nice 10 inside its "system" group, 50 % with nice 19, 2 % in its own top-level group with weight 2/100. Reported, not recorded: the script and its output were not kept.
  - Base kernel config: CONFIG_BLK_DEV_THROTTLING=y and CONFIG_FAIR_GROUP_SCHED=y.

### BG-04: After an update is loaded, the fs-verity walk starts at once, also during a game, and its idle I/O class does nothing under kyber

- **Kind:** a cost that TGOS itself adds. **Proposed:** a change in TGOS. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** `tgos-verity-migrate.path` starts `tgos-verity-migrate.service` when `/run/ostree/staged-deployment` changes; `Nice=19`, `IOSchedulingClass=idle`, `MemoryHigh=512M`; `syncfs` after portions of 8 to 64 MiB, with a rest as long as each sync.
- **Sources:**
  - READ TGOS `evidence/M5/0.1.9/real-pc/start-1/walk-journal.txt` (PHYSICAL, made earlier by the project): 174,408 files, 15.148 s of processor time in 35.4 s, 65 syncs that took 7.1 s.
  - READ TGOS `evidence/M5/0.1.10/real-pc/start-1/walk-journal-previous-start.txt`: a walk began 782 s after the start and took 3.0 s; nothing was left to switch on in that one.
  - READ base `usr/lib/udev/rules.d/60-schedulers.rules`: NVMe disks and SATA SSDs get `kyber`.
  - READ v7.3.9-ogc1 `block/kyber-iosched.c`: requests are sorted by read, write, discard and other; there is no code for an I/O priority. KI-270 says this only of the scheduler `none`.
  - READ KI-270: its advice is to let the work finish before a game. In a slow VM a login waited up to 45.8 s behind the syncs.
- **Upstream:** Not an upstream matter.
- **Applies to:** All PCs with btrfs or ext4 with fs-verity, the development PC included. Once for each new system version. At an ordinary start with everything marked, the timer's run takes 0.1 to 0.2 s.
- **Expected effect:** Removes up to some 35 s of disk commits from a running game, once per system update on a fast SSD, more on a slow disk.
- **Proposed step:** Let the walk rest between two files while a game is played, and go on when it has ended (the program already stops only between files). Put an end to the waiting. If BG-02 is done, most walks no longer fall into a game anyway. Name kyber in KI-270 and in the program's comment.
- **Measurement:** In the cloud container: the stand-in of `evidence/fixes/verity-pacing/tools/pace_standin.py` with a made-up game scope that comes and goes: count the syncs while it is there. In a VM: the time of `fsync` in another program during the walk.
- **Security:** Yes: the walk is what lets the next protected start pin the deployment (D-115, D-214, K-11). A restart before it has finished gives one start that is measured as not pinned. The change makes that more likely after a long game, so it needs a decision record and a test. The check itself does not change.
- **Correction by the second reader:** The start of the walk and the missing effect of the idle class under kyber are confirmed. The size is overstated. The 35.4 s were the first walk of all over every file of the PC, started by the timer after the update to 0.1.9, with a program that did not yet rest after its syncs. It is not the cost of "once per system update". KI-270 gives the later cost, for new files only: 7 to 9 s for an update with few new files and 32 s for 23,051 files, both in VMs. The walks that followed a loaded update on the PC took 2 to 3 s.
- **The second reader on the step:** Low priority. With BG-02 done, most walks no longer meet a game. If it is built, the pause must hold only between two files and must end after a fixed time, because a restart before the end gives one start that is not pinned (K-11). The finding says so correctly and asks for a decision record. `Nice=19` does not help here either (see BG-03). Naming kyber in KI-270 and in the program's comment is right and costs nothing.
- **What the second reader opened:**
  - evidence/M5/0.1.9/real-pc/start-1/walk-journal.txt: 174,408 objects, 65 syncs in 7.1 s, 15.148 s of processor time over 35.442 s. It began 126 s after the start.
  - evidence/M5/0.1.10/real-pc/start-1/walk-journal-previous-start.txt: a walk at 782 s took 3.0 s with 0 objects switched on.
  - tgos-verity-migrate, its service, timer and path unit.
  - Kernel v7.3.9-ogc1, block/kyber-iosched.c: a search finds no I/O priority. Base 60-schedulers.rules: kyber for NVMe and SATA SSDs.
  - docs/known-issues.md, KI-270, with its reference to E-620.

### BG-05: `tgos-controller-activity` wakes for every report of a controller, although it needs one answer every 5 seconds

- **Kind:** a cost that TGOS itself adds. **Proposed:** a change in TGOS. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `image/files/usr/libexec/tgos/tgos-controller-activity`: `select` on the controllers' event devices, every event decoded in Python; `POKE_SECONDS = 5.0`; the unit has `CPUQuota=20%` and no `Nice=`.
- **Sources:**
  - READ the program: `step()` returns at each readable device, `read()` unpacks each event, `activity()` reports to the desktop at most every 5 s.
  - MEASURED in the cloud container (the image's program, a pipe with three events a report instead of a controller): 250 reports a second gave 250 wake-ups a second and 1.2 % of one core; 1000 gave 979 and 3.8 %. Reported, not recorded: the script and its output were not kept.
  - MEASURED the same way with a pause of 5 s after each look: no measurable processor time. Not included: the kernel's own work for the device. Reported, not recorded, as the line above.
- **Upstream:** Not an upstream matter.
- **Applies to:** Every PC on which a game is played with a controller. On the development PC only then, whatever the screen's settings.
- **Expected effect:** Hundreds of wake-ups a second less during a game with a controller. An effect on frame times is likely too small to see on a PC with many cores; it can matter on small ones.
- **Proposed step:** After a call, do not listen to the devices for the rest of the 5 s; then read what waits and call again if it was activity. The kernel drops the oldest events when the queue is full, which does not matter here. Keep the scan for new controllers. Add `Nice=10`, as `tgos-game-watch` has.
- **Measurement:** In the cloud container: the same pipe test, as a unit test that counts the looks, plus `tests/test_controller_activity.py`. In a VM: the made-up controller of `evidence/fixes/controller-activity/virtual-pad.py`, to show that the screen still does not lock.
- **Security:** none
- **The second reader on the step:** Sound. After the 5 s the program must listen until it sees activity, not only take one look, because an overfull kernel queue keeps only the newest events and could have lost a single button press. The existing extra call at the end of the 5 s must stay. `Nice=10` is of little use here; the pause does the work. An effect on frame times on a PC with many cores is not to be expected, and the finding says so.
- **What the second reader opened:**
  - image/files/usr/libexec/tgos/tgos-controller-activity: step(), read(), activity(), POKE_SECONDS = 5.0, SCAN_SECONDS = 3.0.
  - tgos-controller-activity.service: CPUQuota=20%, no Nice=.
  - MEASURED here with the image's program and a pipe: 250 reports a second gave 250 looks a second and 1.03 % of a core; 1000 gave 960 looks and 3.51 %. Reported, not recorded: the script and its output were not kept.

### BG-06: No measurement ties a frame spike to what ran in the background at that moment

- **Kind:** something nobody has measured. **Proposed:** a change in TGOS. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** `bench/gameperf.py` records frame times and the setup of a run. It does not record which units started, which processes used the processor, or when the TPM was read.
- **Sources:**
  - READ `bench/gameperf.py` (its options) and `docs/game-performance-measurement.md`: a search for stall, wake-up, `osnoise` and `hwlat` finds only shader stalls.
  - READ base kernel config: `CONFIG_OSNOISE_TRACER=y`, `CONFIG_HWLAT_TRACER=y`: the kernel can tell interruptions by the firmware from those by other programs.
  - READ this layer's list of periodic work: 60 s (BG-01), about 4 to 5 min (`tgos-disk-watch`), 10 min (udisks, `tgos-disk-errors`), 30 min (smartd).
- **Upstream:** Not an upstream matter.
- **Applies to:** The harness, on every PC; useful first on the development PC.
- **Expected effect:** None by itself. It would confirm or rule out all of this layer in one sitting of about 30 minutes.
- **Proposed step:** Add an option to the harness that saves, beside the frame log, the starts of units from the journal, the processor time of each control group and `/proc/pressure/*` once a second, and a report that lists the slowest frames with what ran then, and tests for a rhythm of 60 s and 10 min.
- **Measurement:** In the cloud container: a made-up frame log with spikes at known times has to be matched. On a PC: one capped scene of 30 minutes, no restart. Whether the tracers may be used in Protected Gaming Mode was not tried.
- **Security:** none; it only reads. No guard has to be opened for the parts named here.
- **Correction by the second reader:** The gap in the harness exists. But the frame recorder, which reads the kernel's trace of frames, has already been written, and a second one would be double work. The finding should become a list of what the frame recorder should save.
- **The second reader on the step:** Give the list to the frame recorder: starts of units from the journal, cpu.stat of each control group, /proc/pressure/*, the reads by the kernel thread `hwrng`, and a test for rhythms of 60 s, 10 min and 30 min. The hwlat tracer switches interrupts off while it samples and so disturbs frames itself; use it in a run of its own, never in a run that is judged by frame times.
- **What the second reader opened:**
  - bench/gameperf.py, all its options: none records units, processor time by group or pressure; it records the load average before a run (docs/game-performance-measurement.md line 212).
  - Base kernel config: CONFIG_OSNOISE_TRACER=y and CONFIG_HWLAT_TRACER=y.
  - Kernel include/linux/security.h and the GUARDS table of tgos-kernel-guards: neither lockdown=integrity nor a TGOS guard names tracefs.

### BG-07: The weekly trim of all disks can fall into a game

- **Kind:** a default worth a second look. **Proposed:** a change in TGOS. **Certainty of the first reader:** low. **Second reading: confirmed.**
- **What TGOS ships:** `fstrim.timer` is linked in the base: weekly, `Persistent=true`, `RandomizedDelaySec=100min`, `AccuracySec=1h`. `fstrim.service` has no `Nice=` and no condition about load.
- **Sources:**
  - READ base `etc/systemd/system/timers.target.wants/fstrim.timer`, `usr/lib/systemd/system/fstrim.timer`, `fstrim.service`.
  - READ v7.3.9-ogc1 `block/kyber-iosched.c`: discards have a queue of their own with a latency target of 5 s, against 2 ms for reads. This holds discards back only in part.
  - INFERRED: a PC that was off at the planned time trims within about the first two hours of the next use. How long the trim takes on the PC's disks is not known.
- **Upstream:** Not looked up in util-linux. Nothing about it in ublue-os/bazzite's history was read.
- **Applies to:** All PCs with an SSD, the development PC included. Once a week.
- **Expected effect:** Avoids one possible stretch of slow disk answers a week.
- **Proposed step:** Use BG-02's condition for `fstrim.service` too, with the same fixed end. Do not switch the timer off.
- **Measurement:** The skip: in the cloud container as for BG-02. The cost: on a PC, the time of `fstrim --verbose` on its disks from past journal lines, before anything is changed.
- **Security:** none
- **Correction by the second reader:** The open question of the finding can be answered from the source: a btrfs on an SSD already discards by itself, unless a mount option forbids it. The weekly fstrim ignores that record and trims the free space in its lists again. So on btrfs the weekly run is mostly repeated work, and larger than needed. Whether an installed TGOS sets another discard option was not found in the repository.
- **The second reader on the step:** Putting it off with the same fixed end is safe. Reading the durations of past runs in the journal first, as proposed, is right. Do not switch the timer off for all PCs: ext4 drives still need it. Skipping btrfs would be a second option to measure.
- **What the second reader opened:**
  - Base etc/systemd/system/timers.target.wants/fstrim.timer, fstrim.timer (weekly, Persistent=true, RandomizedDelaySec=100min, AccuracySec=1h) and fstrim.service (no Nice=, no condition about load).
  - Kernel v7.3.9-ogc1, block/kyber-iosched.c lines 69 to 72: 2 ms for reads, 10 ms for writes, 5 s for discards.
  - Kernel fs/btrfs/super.c lines 774 to 790: discard=async is switched on by itself where the disk can discard, unless another option is set.
  - Kernel fs/btrfs/free-space-cache.c, trim_no_bitmap(): free space that was trimmed already is passed over only when `async` is true.

### BG-08: The disks' health is asked every 10 minutes by udisks and every 30 minutes by smartd

- **Kind:** a default worth a second look. **Proposed:** measure before any change. **Certainty of the first reader:** low. **Second reading: confirmed.**
- **What TGOS ships:** udisks2 2.12.0 and smartmontools 7.5 (`smartd.service` linked; `DEVICESCAN ... -n standby,10,q`; no interval set).
- **Sources:**
  - READ storaged-project/udisks tag udisks-2.12.0, `src/udiskslinuxprovider.c`, and the drive object's housekeeping: every 10 x 60 s the health log of each live NVMe controller and the SMART data of each SATA disk are read.
  - READ base `usr/share/man/man8/smartd.8.gz`: the default interval is 1800 s.
  - READ TGOS D-384: in Protected Gaming Mode udisks no longer asks SATA disks. NVMe disks are still asked.
  - INFERRED: these are short commands to the disk. A stall is possible only with a disk whose firmware answers them slowly; none is known here.
- **Upstream:** No newer change was looked for beyond the tag.
- **Applies to:** All PCs, the development PC included. In Protected Gaming Mode only NVMe disks are still asked.
- **Expected effect:** Most likely none. It is listed because it is one of the few things with a steady rhythm.
- **Proposed step:** Nothing now. If BG-06 shows spikes every 10 or 30 minutes, let only one of the two programs ask.
- **Measurement:** On a PC, no restart: `smartctl -a` on the NVMe disk several times by hand during a capped scene, and look at the frame log.
- **Security:** none for the invariants. The warning about a failing disk (KI-34, D-056) must stay.
- **Correction by the second reader:** The project already has a record of this rhythm on the development PC, which the finding did not use. In Protected Gaming Mode only NVMe disks are left as a possible cause.
- **The second reader on the step:** Sound: nothing now. `smartctl -a` by hand on the NVMe disk during a capped scene is a cheap test and changes nothing.
- **What the second reader opened:**
  - udisks tag udisks-2.12.0, src/udiskslinuxprovider.c line 818 (10*60 s), and the housekeeping function in udiskslinuxdriveobject.c: it reads the health of ATA disks and of live NVMe controllers.
  - Base etc/smartmontools/smartd.conf (`DEVICESCAN ... -n standby,10,q`), etc/sysconfig/smartmontools, and smartd(8): the default is 1800 s.
  - docs/decisions.md, D-384.
  - evidence/physical/journal-scan-2026-12-15.md: on the development PC with 0.1.7 smartd watched no SATA disk, only NVMe; udisks' request to a SATA disk was refused every 10 minutes.

### BG-09: A notice that waits behind a full-screen game asks the desktop every 2 seconds

- **Kind:** a cost that TGOS itself adds. **Proposed:** a change in TGOS. **Certainty of the first reader:** medium. **Second reading: confirmed.**
- **What TGOS ships:** `src/tgos/dashboard/notice.py`: `LOOK = 2`, `HELD = 6 * 60 * 60`; used by `tgos-game-check@.service` and other notices.
- **Sources:**
  - READ `notice.py`, `wait_for_the_desktop()` and `held()`: each look asks the screen lock, logind and, for a notice that isn't urgent, plasmashell (`Inhibited`).
  - READ `src/tgos/dashboard/covered.py`: KWin is asked only when Plasma does not hold notices back; its text gives 2 ms for KWin's answers, in pieces of half a millisecond at most, and after a yes the next question comes 15 s later.
  - INFERRED: without a full screen the wait ends after two looks, so the long wait falls into exactly the time of a game.
- **Upstream:** Not an upstream matter.
- **Applies to:** Any PC, only while a notice waits: for example about the game that closed before this one. With two screens KWin is asked too.
- **Expected effect:** Very small. About 90 short questions a minute less.
- **Proposed step:** After the first minute, look every 10 s instead of every 2 s, or listen for the change of Plasma's `Inhibited` property. The notice then comes up to about 20 s after the game.
- **Measurement:** In the cloud container: a unit test with a made-up clock that counts the looks in an hour.
- **Security:** none
- **Correction by the second reader:** The number of about 90 questions a minute was not counted again.
- **The second reader on the step:** Safe, but hardly worth a change. Listening for Plasma's `Inhibited` property would be cleaner than a slower look. No effect on frame times is to be expected.
- **What the second reader opened:**
  - src/tgos/dashboard/notice.py lines 54 and 55 (HELD = 6 h, LOOK = 2) and wait_for_the_desktop().
  - src/tgos/dashboard/covered.py: AGAIN = 15.
  - tgos-game-check@.service: Nice=10, CPUQuota=50%, RuntimeMaxSec=420min.

### BG-10: Programs that watch while a game runs are cheap and read only new lines

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: right in part.**
- **What TGOS ships:** `tgos-game-memory`, `tgos-game-watch`, `tgos-game-check@`, `tgos-disk-watch`, `tgos-disk-errors`, `tgos-restart-keys`, the dashboard.
- **Sources:**
  - MEASURED in the cloud container with made-up control groups and logs: `tgos-game-memory` 0.62 ms every 2 s plus 0.054 ms every 0.25 s; `tgos-game-watch` 0.19 ms every 3 s. The kernel's part for real control groups is not in it. Reported, not recorded: the script and its output were not kept.
  - READ `gamelogs.Follow` and `graphics.NewLines`: the watcher keeps its place in the launchers' logs and waits for two `journalctl --follow`. The explanation of why a game closed is worked out only afterward, in `tgos-game-check@` (`Nice=10`, `CPUQuota=50%`).
  - READ units: `tgos-disk-watch` about every 4 to 5 minutes and `tgos-disk-errors` every 10, both `Nice=19`, both read lists of the kernel and exit. `tgos-restart-keys` runs once at the start.
  - READ `dashboard/app.py`: nothing runs when it is closed; an open window looks every 10 s and starts `tgos-status.service` only for a missing or stale snapshot.
- **Upstream:** nothing newer found
- **Applies to:** All PCs, the development PC included.
- **Expected effect:** none
- **Proposed step:** None. `tgos-game-memory` does more work when less than a quarter of the swap is free; that was not measured here.
- **Measurement:** The container runs named above; BG-06 would show it on a PC.
- **Security:** none
- **Correction by the second reader:** The rates and the reading of new lines only are confirmed. The processor times of tgos-game-memory and tgos-game-watch were not measured again, and they leave out the kernel's cost for a real game's control group, as the finding says.
- **The second reader on the step:** No action is right. The behavior of tgos-game-memory when the swap is nearly full stays the one part worth measuring.
- **What the second reader opened:**
  - tgos-game-memory: EVERY = 2, TIMES = 8. Its unit has no Nice=.
  - tgos-game-watch.service: Nice=10, CPUQuota=20%, TimerSlackNSec=500ms.
  - src/tgos/gamelogs.py class Follow and src/tgos/graphics.py class NewLines: both read only what is new; journalctl waits with --follow.
  - tgos-disk-watch.service and tgos-disk-errors.service: Nice=19, and their timers.
  - src/tgos/dashboard/app.py: WATCH_SECONDS = 10; watch() does nothing for a window that is not mapped.

### BG-11: No TGOS program talks to the TPM on a timer

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `tgos-status.service` (at the start, after a sleep, and when the dashboard asks), `tgos-attest.service` (when somebody starts it).
- **Sources:**
  - READ `packaging/dashboard/*.service`, `dashboard/helper.py` (`tpm2_readclock`), `agent/agent.py`, `status/tpminfo.py`: the only places with TPM commands that a search of `src/tgos` and `image/files` shows.
  - READ `tgos-in-use.service` and `tgos-count-*.service`: boot menu, notes and updates only.
  - READ v7.3.9-ogc1 `security/integrity/ima` and `security/selinux/ima.c`: with `ima_policy=critical_data` the kernel measures when a module is loaded or SELinux's state changes, not on a timer.
- **Upstream:** nothing newer found
- **Applies to:** All PCs. The kernel's own reads are BG-01.
- **Expected effect:** none
- **Proposed step:** None. A check that somebody starts from the dashboard during a game does use the TPM; that is what the person asked for.
- **Measurement:** In a VM with a software TPM: count the commands that arrive in an hour without use; only BG-01's should be left.
- **Security:** none; no check is moved
- **Correction by the second reader:** The kernel's statement about IMA and SELinux was not read again.
- **The second reader on the step:** No action is right. The count in a VM with a software TPM is a good test.
- **What the second reader opened:**
  - A search for tpm2_, /dev/tpm and tpmrm0 in src/tgos, image/files and packaging: apart from parsers and checks only agent/agent.py, status/tpminfo.py, dashboard/helper.py and the units systemd-pcrphase, tgos-status and tgos-attest.
  - packaging/dashboard: tgos-status.service at the start, tgos-status-after-sleep.service after a sleep, tgos-attest.service by hand. There is no timer.
  - tgos-in-use.service and tgos-in-use.timer.

### BG-12: The base's logging and most of its timers are quiet during a game

- **Kind:** already right. **Proposed:** nothing to do. **Certainty of the first reader:** medium. **Second reading: right in part.**
- **What TGOS ships:** journald with `Storage=persistent` and otherwise systemd's defaults; TGOS's only drop-in for it runs at the start (`20-tgos-room.conf`). Audit rules `-D` and `-a task,never`.
- **Sources:**
  - READ base `etc/audit/rules.d/audit.rules` and `auditd.conf` (`flush = INCREMENTAL_ASYNC`): no records of system calls; refusals by SELinux and starts of units are still recorded.
  - READ base `etc/systemd/system/timers.target.wants` and `usr/lib/systemd/system/timers.target.wants`: `fwupd-refresh`, `brew-update`, `brew-upgrade`, `podman-auto-update`, `btrfs-scrub`, `btrfs-balance`, `snapper-*`, `beesd@`, `rpm-ostreed-automatic` and `bootc-fetch-apply-updates` are not linked. `dnf-makecache` has the condition `!/run/ostree-booted`. No plocate timer was found.
  - READ base units: `logrotate`, the app catalog's refresh and `mandb` have `Nice=19`; tuned has `dynamic_tuning = 0`; KDE's file indexer has `CPUWeight=1` and covers only a few folders.
- **Upstream:** nothing newer found
- **Applies to:** All PCs, the development PC included.
- **Expected effect:** none
- **Proposed step:** None. How much KWin, Xwayland or a game writes to the journal on the PC could not be read here; BG-06 would count it.
- **Measurement:** On a PC, no restart: the number of journal lines a minute during a game.
- **Security:** none
- **Correction by the second reader:** The files say what the finding claims. But the statement that nothing can be known about the PC's journal overlooks the record of 2026-12-15: 14 to 98 PipeWire errors in a whole start, 32 failures of input-remapper at each start, and one line every 10 minutes from udisks. It counts warnings and errors only, for 0.1.7. It supports "quiet" but does not give the number of all lines during a game. The `Nice=19` of the named jobs does not protect a game in another slice (see BG-03).
- **The second reader on the step:** No action on logging is right.
- **What the second reader opened:**
  - Base etc/systemd/system/timers.target.wants and the one under usr/lib: the lists are as the finding says; the named updaters and btrfs jobs are not linked.
  - Base etc/audit/rules.d: `-D` and `-a task,never`. journald: one drop-in, 10-persistent.conf.
  - Base tuned-main.conf: dynamic_tuning = 0. logrotate, the app catalog's refresh and mandb have Nice=19.
  - evidence/physical/journal-scan-2026-12-15.md, a count of the development PC's journal.

### BG-13: uupd's processor check is a fault worth telling its project

- **Kind:** a repair that upstream has and the base lacks. **Proposed:** a report for another project (draft only). **Certainty of the first reader:** high. **Second reading: confirmed.**
- **What TGOS ships:** `uupd` 1.5.10: the setting is called `cpu-max-percent` and the message says "CPU load above %d percent", but the number compared is the load average.
- **Sources:**
  - READ ublue-os/uupd v1.5.10 `checks/hardware.go`, `cpu()`, and its README: "maxmium cpu load percentage before checks fail".
  - READ `origin/HEAD` (a130133), `checks/hardware.go` line 255: unchanged.
  - INFERRED: a correct check would divide by the number of processor threads. On PCs with many threads a game could still stay below 50 %, so this does not replace BG-02.
- **Upstream:** Not fixed up to a130133. Whether an issue exists was not looked up.
- **Applies to:** Every system with uupd, the development PC included.
- **Expected effect:** Small alone; it makes the check mean what it says.
- **Proposed step:** Draft a report under `docs/upstream/`, after a look at the project's issues and its rule about text by AI tools. Only the maintainer files it.
- **Measurement:** In the cloud container: uupd's own `hw-check` command under a made-up load of all cores: it passes today.
- **Security:** none here. A stricter check delays updates more often; TGOS's hourly retry (D-163) covers refusals.
- **Correction by the second reader:** The project's list of issues was not looked at in this check either.
- **The second reader on the step:** Sound as a draft; only the maintainer files it, after a look at that project's rule about text by AI tools (rule 6). `uupd hw-check` under a made-up load shows the fault.
- **What the second reader opened:**
  - uupd v1.5.10 and origin/HEAD a130133, checks/hardware.go, cpu(): the same comparison with Load5; the comment beside it says "greater than 50%".
  - uupd README, line 113: "maxmium cpu load percentage before checks fail".

## What the second reader found in addition

### `Nice=19` and `CPUWeight=` inside system.slice do not protect a game: the background work needs a slice of its own at the top level

- **Sources:**
  - READ base systemd.resource-control(5), Example 1: system.slice and user.slice get equal shares when neither has a setting.
  - READ uresourced v0.5.6, src/r-manager.c, set_user_slice_resources(): no CPU weight for user.slice. No file of the base or of TGOS that was searched sets a CPU weight for system.slice.
  - READ base kernel config: CONFIG_FAIR_GROUP_SCHED=y.
  - MEASURED in the container (cgroup v1, kernel 6.18, one processor): a job in the "system" group took 50 % of the contended processor from the "game" with nice 0, with nice 19 and with weight 20; in its own top-level group with weight 2 against 100 it took 2 %. Reported, not recorded: the script and its output were not kept.
- **Why it matters:** TGOS's units for fs-verity, Homebrew, the disk checks and the updater rely on Nice=, which has no effect against a game in user.slice when the processor is full. It matters most on PCs with few cores and during shader compilation. On the development PC it matters only when all threads are busy.
- **Proposed step:** Create one top-level slice with a very low CPUWeight= (or `idle`) and place uupd, rpm-ostreed, flatpak-system-helper and TGOS's heavy units there. Test the shares with cgroup v2 under the image's own systemd (evidence/fixes/real-systemd/boot.sh) or in a VM, then an update during a scene with bench/gameperf.py. Check systemd-oomd's settings for the new slice.

### btrfs starts discarding all free space again after every mount, beginning about two minutes into the start

- **Sources:**
  - READ kernel v7.3.9-ogc1, fs/btrfs/super.c lines 774 to 790: discard=async is switched on by itself on disks that can discard.
  - READ fs/btrfs/discard.c, comment at its head: "there is no persistence. We opt to load all the block groups in as not discarded". BTRFS_DISCARD_DELAY is 120 s, BTRFS_DISCARD_MAX_IOPS is 1000.
  - INFERRED: with much free space this gives a stretch of up to 1000 discards a second in the first minutes of use, and again after a large deletion, such as a game or an old system version. How long it lasts on the PC is not known.
- **Why it matters:** This is disk work at every start, not once a week, and it can fall into the first game. Some SSDs answer reads more slowly while they discard. It explains nothing that lasts for hours.
- **Proposed step:** Measure first, without a restart: record the discard counters in /sys/block/DEVICE/stat once a second in the frame recorder, and compare them with slow frames. Only then try a lower limit (btrfs has iops_limit and kbps_limit in its discard settings) in an A B B A run.

### Steam is set to process shaders in the background with up to 16 threads

- **Sources:**
  - READ base usr/bin/bazzite-steam: it writes `unShaderBackgroundProcessingThreads` = nproc - 2, at most 16, into steam_dev.cfg when the setting is missing.
  - Not read here; see LAYER-03 in [layers.md](layers.md): Fossilize's limiter looks at dirty pages and /proc/pressure/io, not at the processor.
  - Not known: whether Steam pauses this work while a game runs. The client's code is not public and was not read.
- **Why it matters:** It is the largest load on the processor that the base itself makes larger, and it runs in the same user's slices as the game. If it runs during play, it competes for cores and for the shared cache in many games, which fits "nearly every game" better than the timers do.
- **Proposed step:** On the PC, look during a game whether `fossilize_replay` runs and how much processor time it takes. Then compare one scene with background processing on and off in Steam's settings. Change the number of threads only after that.

### `cardwired` hooks every file access of every program and reads each graphics card's power state twice a second

- **Sources:**
  - READ usr/bin/cardwired of the base that was read (0.12.4): it contains the BPF programs lsm/file_open, lsm/inode_permission and lsm/inode_getattr.
  - READ OpenGamingCollective/cardwire v0.12.4, crates/cardwire-ebpf/src/main.rs: in the mode `hybrid` each program ends after a lookup of the program's name, the daemon check and the mode. crates/cardwire-daemon/src/file/state.rs: `hybrid` is the default.
  - READ crates/cardwire-daemon/src/tasks/watch_power_state.rs: one task for each card reads `power_state` in sysfs every 500 ms.
  - INFERRED: one call is short, and the read of `power_state` does not reach the card. The cost was not measured.
  - Added after the second reading, for the move of the base: `dev`'s base has cardwire 0.12.5 since E-1105. READ the same repository, tags `v0.12.4` and `v0.12.5`: besides the commit that sets the version, one commit lies between them (`cccd821`). It changes in crates/cardwire-ebpf/src/main.rs how the `inode_permission` program takes its argument. The three hooks are still there, and the daemon's code is the same. The program file of 0.12.5 was not opened. By [E-1105](../fixes/base-45.20261228/README.md) the unit and its rules are unchanged.
- **Why it matters:** It is enabled on every PC, and a game that opens or looks up many files while it streams data passes these hooks each time. The first reader lists the service as not read. A large effect is unlikely, but it is the only thing in this layer that runs inside the game's own system calls.
- **Proposed step:** Measure in a VM with the base's kernel: a loop of stat() and open() calls with cardwired running and stopped. If it is more than a few percent, tell its project that the hooks could be attached only when a card is hidden. Do not remove it without checking what Bazzite's start of Steam needs from it.

### The repository already holds records of the development PC that answer some of the layer's open points

- **Sources:**
  - READ evidence/physical/journal-scan-2026-12-15.md: it names the processor (an Intel Core Ultra); thermald ends at every start with "THD engine init failed"; the kernel's lockdown names `lact`, so that tool ran there.
  - A search of the base's package list for `lact` found nothing, so it was added on that PC.
  - READ evidence/physical/first-start-2026-12-10.md, line 3: the same processor, with Intel PTT.
- **Why it matters:** thermald can be crossed off for this PC. LACT is a control tool for graphics cards that none of the eight parts of this record read. Whether it runs now, and whether it reads the card's sensors during a game, is not known.
- **Proposed step:** Look on the development PC whether LACT's service still runs, and stop it for one comparison run if the maintainer agrees.

### Already right: KDE's brightness service does not poll the monitor

- **Sources:**
  - READ powerdevil v6.8.4, daemon/controllers/ddcutildetector.cpp: it calls ddca_start_watch_displays().
  - READ ddcutil v3.0.2, src/dw/dw_main.c and dw_udev.c: the default resolves to the udev mode, which by its own comments waits in poll() on an event without a timeout. The 500 ms loop is not used then.
  - READ ddcutildisplay.cpp: the monitor is asked when it is set up and when the brightness changes.
- **Why it matters:** Steady traffic to the monitor over the DisplayPort side channel would be a plausible cause of regular hitches on any card, so it is worth ruling out by the source.
- **Proposed step:** None. The frame recorder can confirm it by counting i2c transfers during a scene.

## Not covered by the first reading

- Nothing was read or measured on the development PC. Whether `tpm-rng-0` is its current random source, how long a PTT command takes there, and what its journal says during a game are open.
- No source was found that says whether a command to Intel PTT stalls other cores; no web search was made for it.
- How much KWin, Xwayland, Proton or games write to the journal: only a running PC shows that.
- The size and duration of a real system or Flatpak update (download, unpacking): only the numbers of the project's earlier records of the fs-verity walk were read. The source of bootc and rpm-ostree was not read.
- Not read closely: `cardwired` (the second reader read 0.12.4: see above), `thermald`, `intel_lpmd` (its model files are mostly off; the first reading did not have the development PC's processor model, which the second reader found in the repository's records: see above), `input-remapper`, `ds-inhibit`, `dmemcg-booster`, ModemManager, `kunifiedpush`, KDE Connect, Akonadi, KDE's disk module `smart.so` and Valve's Steam itself (shader processing and downloads in the background).
- `tgos-game-memory` under a memory shortage, and the kernel's cost of reading the counters of a large game's control group, were not measured.
- The effect of the proposed update condition on `OnSuccess=`, `ExecStopPost=` and `ujust tgos-updates` was read in the manual only, not tried.
- fstrim: whether btrfs already discards by itself on an installed TGOS was not settled, so whether the weekly trim is needed at all is open. The second reader answered a part of it: see the correction under BG-07.
