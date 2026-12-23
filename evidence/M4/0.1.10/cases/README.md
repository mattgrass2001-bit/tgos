# The cases of the 1.0 list on the base of 0.1.10

`lab/edge-cases.py` on GitHub's machines, with a virtual TPM (VIRTUAL). Each file is the output of one case; what a case does stands in its description
(`python3 lab/edge-cases.py list`, and the text above each case). Which requirement it belongs to is in [the 1.0 list](../../../../docs/release-criteria-1.0.md).

## On the developer build of `6294a11e`

This build has the whole base (kernel 7.3.9, GRUB 2.12-84), but it still called itself 0.1.9, and it lacked the repairs that came afterwards
(KI-235 for full disks, TGOS's icon). [Run 51196414541](https://github.com/mattgrass2001-bit/tgos/actions/runs/51196414541), 2026-12-22 and 23. The outputs are in [earlier-build/](earlier-build/): 22 cases. 21 passed. One failed for a reason outside TGOS, `the-worst-possible-tuesday`, below.

Four more answers of this run are not counted, because the run was asked wrongly or a case did not know 0.1.9:

| Case | What it said | Why |
|---|---|---|
| `a-new-grub-with-the-update`, both variants, from 0.1.9 | GRUB 2.12-84 arrived, SB-5 and K-10 passed; then `ujust tgos-updates back` did not go back | Both versions were called 0.1.9, so the command could not tell which one is newer, said so and changed nothing. It runs again on a build that is called 0.1.10 |
| `an-old-version-loads-one-that-hangs`, from 0.1.9 | the update stopped at its four starts, then 0.1.9 started by itself, stayed, and took the next version | The case expected what 0.1.8 does: five starts, and a person who chooses the older version. It knows both now |
| `a-single-version-that-fails-its-check` | "this PC has more than one version" | It needs a PC without an update, and stood in a line with updates |

### Why the worst possible Tuesday failed

Five times the PC was to be sent to sleep in the middle of an update, although the updater holds a lock against sleep, and five times it stayed awake
([output](earlier-build/the-worst-possible-tuesday.txt), 40 checks passed, 5 failed). The power cut, the network that goes and the update that breaks off were
as expected in every round, and so was the next good update.

The case asks for the sleep as root with `systemctl suspend --check-inhibitors=no`. systemd asks polkit whether the caller may ignore the locks, also for root.
Until UPower 1.91.5 (the base of 0.1.9) UPower's own rule said yes for every program of root. Since 1.91.6 (the base of 0.1.10) it says yes to
`upower.service` alone, and nobody can type the password that polkit then asks for. This was read in both bases
(`/usr/share/polkit-1/rules.d/org.freedesktop.upower.rules`); the words of the refusal are not in this output. Nothing was found that this changes for a player: UPower may still
send the PC to sleep at an empty battery, and a sleep that a person asks for never ignored the locks. A script that runs as root and used `--check-inhibitors=no`
is refused now while a program holds a lock. The case now installs systemd's own example of such a rule for the time of the test.
