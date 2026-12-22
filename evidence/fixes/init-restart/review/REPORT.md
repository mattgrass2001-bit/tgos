# Independent review of E-372 (Sonnet, 2026-12-22)

A reviewer that did not write the change read the diff, the script, its unit, the tests, KI-152, D-115 and D-129, and ran
the tests and mutated copies of the unit in a scratch copy. It found nothing high. Its findings and what was done:

| Id | Severity | Finding | Done |
|---|---|---|---|
| RE372-1 | medium | Every unpinned word measured before the init check (`cmdline`, `rawio`, `rawio-holder`, `no-ostree`, `ostree-path`, `composefs-karg`, `no-deployment`, `deployment-path`, `no-composefs-image`, `not-composefs`) ended the script with `exec` and success, so such a start with a missing init still reached the shell. | Fixed: the init is checked once at the top, and `measure()` measures any word and then exits 1 when the init does not open. New test `test_every_word_sees_the_init_check` (5 reasons, with and without the init); a planted fault puts the first version back. |
| RE372-2 | medium | "After four the previous version starts" left out that ostree versions share objects: the lab's 0.1.8 and `cb3eb86` shared systemd's. | Written in KI-152 and D-115: the previous version restarts too (0.1.8 ends at the shell), where no count runs the protected entry loops, GRUB's menu shows at each restart, and General mode reaches the shell. |
| RE372-3 | medium | The record linked from KI-152 did not exist yet, and DEVELOPMENT.md had no E-372 row. | Both written (this folder's README, the E-372 row). |
| RE372-4 | medium | Nothing tested what makes the restart come before the switch: emptying `Before=`, `ExecStart=-...` or `Type=simple` left all tests passing. | New test `test_the_measuring_unit_ends_before_the_switch_and_its_failure_counts` (oneshot, the exact `ExecStart=`, `Before=` both targets, the `add-wants initrd.target` line); four planted faults for these. |
| RE372-5 | low | The script said the VM waited "until the power button"; the lab record says 15 minutes. | Fixed. |
| RE372-6 | low | D-129's status left out the one `unpinned:rawio-holder` start of the same build. | Added, with E-370 and KI-153. |
| RE372-7 | low | D-129 said "The 0.1.9 release notes say so", but no notes exist yet. | Now: the release thread keeps a line for the 0.1.9 notes. |
| RE372-8 | low | A wrong finding now restarts every protected start instead of only marking it. | Written in KI-152, with the build's `init_link_problems` check and the lab's good starts. |

What the reviewer checked and found right: the ordering (initrd.target waits for the unit; `initrd-cleanup.service`, which
isolates to the switch, comes after initrd.target; `reboot-force` ends PID 1's main loop before queued jobs; from its
knowledge of systemd; afterwards read in v262's source, see the README's "Not shown"); the measurement under `set -u` and `set -f` (`--graceful` kept, one
word, `exit 1` whatever the extension answers); no false restart from the relative links `/sbin -> usr/sbin` and
`init -> ../lib/systemd/systemd`; the new tests fail on the old script; the lab facts in the changed records.
