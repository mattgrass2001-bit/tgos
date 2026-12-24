# A sleep that fails and a shutdown for heat, with the base's own systemd (E-954)

2026-12-24. Two parts:

- **[In namespaces](#in-namespaces-unit), level UNIT:** the report and the notice for each cause, and the shutdown for heat. No PC and no VM was started, no PC slept, and nothing was hot.
- **[With the base's own kernel in a small VM](#a-sleep-that-the-kernel-refused-virtual), level VIRTUAL:** one real sleep that the kernel refused, up to the report.

No real PC took part in any of it.

## In namespaces (UNIT)

What ran is the base system's own systemd 262 (262.2-1.fc45), `systemd-journald`, `journalctl`, `dbus-broker` and Python in namespaces of their own on a build machine, with TGOS's units and programs from this change
on top. Three things were stand-ins, so the kernel's lines here are typed, not measured:

- **`/dev/kmsg`:** a pipe ([relay.py](lab/relay.py)). The journal takes its lines for the kernel's own.
- **`systemd-sleep`, in the first run only ([sleep.txt](sleep.txt)):** a script that prints what the program of systemd 262 prints and then fails or not ([systemd-sleep.sh](lab/systemd-sleep.sh), the cases in
  [sleep-run.sh](lab/sleep-run.sh)). It plays one try. The real program asks the kernel for `mem` and, when that is refused, at once for `standby` and `freeze` (`write_state()` in `sleep.c`), so a real failure has the
  kernel's lines of two tries. A review found that, and that the program read only the last try. In the second run ([sleep-both-tries.txt](sleep-both-tries.txt)) the base's own `systemd-sleep` ran, and only its write to
  `/sys/power/state` was caught ([shim.c](lab/shim.c), [kernel.sh](lab/kernel.sh), the cases in [both-tries.sh](lab/both-tries.sh)).
- **The desktop:** a program that takes notices and writes them down ([server.py](lab/server.py)), and a user's systemd without a login.

### What was seen

| File | What it shows |
|---|---|
| [sleep.txt](sleep.txt) | A failed `systemd-suspend.service` starts `tgos-no-sleep.service`; that saves the report from inside its sandbox, and the user's path unit brings the notice. The same cause again: no second report. A PC that slept: nothing, also where the unit fails after the sleep. A kernel line that reaches the journal three seconds late still counts. A failure while a notice is open is told when that is closed, the newest one only. The notice about a signal to wake up still names keys, a mouse and a controller there; that was wrong and is gone |
| [sleep-both-tries.txt](sleep-both-tries.txt) | The repaired program. Two tries that end for different reasons: the report names the one that has a name, and a signal to wake up only where nothing else stood in the way. `mem` refused and `freeze` working: the PC slept, no report. systemd's last line before all lines of the kernel, and at once a second run: the causes are not mixed. 170 threads that don't stand still, 5440 lines for each try: the cause is found. `pci` as the name of a device without a driver: no driver is named. After 300,000 other lines of the kernel in the same hour: 1.6 s for the unit. A `NOTICE` can belong to the case before: it waits until the one on the screen is closed |
| [heat.txt](heat.txt) | One start in which the graphics driver asks for a shutdown because of heat, and the next start: a report and `yes` for the restart after a crash |
| [heat-300000-kernel-lines.txt](heat-300000-kernel-lines.txt) | The same with 300,000 lines of the kernel in that start: `tgos-crash-report.service` took 0.26 s in all |
| [ordinary-shutdown-810-MB.txt](ordinary-shutdown-810-MB.txt) | An ordinary shutdown after 1,500,000 lines of a program, 810 MB of journal, and a line of the driver about heat that shuts nothing down: no report, 0.20 s in all, 0.05 s for the question to the journal |

The first line of `collect` in these files, "the crash of an earlier start could not be read", is the answer that stands there while the program works. The second is the result.
Before the program ran, the system was asked to drop the journal's files from its memory (`posix_fadvise`); whether it dropped all of them was not checked. The question on its own came after that and found them there.
How long a hard disk takes was not measured. The program stops asking after 1.5 s.

### The scripts

They are kept as they ran, with `$LAB` for the folder of the run and `$BASE` for the unpacked base: `go.sh` starts `boot.sh`, that starts systemd with the units of [units.txt](lab/units.txt), and `two.sh` runs two starts
with a different boot id each. For the second run of the sleep, `boot.sh` also laid a file over `/sys/power/state`, so that `systemd-sleep` could open it, and a drop-in for `systemd-suspend.service` set
`LD_PRELOAD=/lab/shim.so`.

## A sleep that the kernel refused (VIRTUAL)

A virtual PC in QEMU 8.2.2, without KVM, started the base's own kernel (7.3.9-ogc1.1.fc45) and the base's own systemd, journal and `systemd-sleep`, with TGOS's drop-in, unit and program from this change. Nothing was typed into the
kernel's log. The kernel's own test module `test_lockup` (`CONFIG_TEST_LOCKUP=m`) kept the program that loaded it waiting for 130 seconds in a state that no signal ends. The kernel cannot make such a program stand still, and
without that no PC sleeps. [Output](refused-by-the-kernel.txt), scripts in [lab/vm](lab/vm/run.sh).

| Try | What was seen |
|---|---|
| 1 | `systemd-sleep` asked the kernel twice, as read in its source. Each time the kernel gave up after 20 s ("Freezing user space processes failed after 20.003 seconds (1 tasks refusing to freeze"). `systemd-suspend.service` failed, `tgos-no-sleep.service` ran in its sandbox, and the report says that a program didn't stand still in time. It names no program. systemd's last line stands in the journal before the kernel's lines of the second try, as in the typed runs |
| 2 | While the program still waited: refused twice again. No second report: "as a report of the last hours says already" |
| 3 | After the program had ended: the kernel let the PC sleep, and a key woke it. The rest was not seen, because the VM's files came from the build machine over 9p, and that stood still after the sleep |

This VM had no desktop, no SELinux and no logind, and only the light sleep that a VM has (s2idle). `systemd-suspend.service` was started by its name.

## What was not shown

- A failed sleep on a real PC, and any other cause than a program that doesn't stand still outside the typed runs. The wording of the lines comes from the sources of Linux 7.3 and of NVIDIA's open driver 620.85.02;
  `tools/kernel-words.py` found the texts of the kernel and of `amdgpu` in the base's files.
- A real shutdown for heat, and with it that the kernel's lines are in the journal before the PC goes off.
- SELinux: it was not on in any of these runs. The new unit starts the same program from the same folder as `tgos-crash-report.service`.
- Plasma: how the notice looks, and that it stands over a game that fills the screen. Plasma locks the screen before a sleep, also before one that then fails (read in KScreenLocker 6.8.4, `ksldapp.cpp`), and the notice waits
  until the screen is unlocked ([D-408](../../docs/decisions.md#d-408)).

Two cases for a whole virtual PC with the desktop and SELinux are written and have not run yet **[UNTESTED]**: `a-pc-that-cannot-sleep-says-why` and `a-pc-that-keeps-stopping-says-so-once` in [`lab/edge-cases.py`](../../lab/edge-cases.py).
