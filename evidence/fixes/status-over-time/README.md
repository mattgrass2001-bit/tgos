# A status that is never older than it says, and a password that is for one change (E-726 to E-728, D-373 to D-375, KI-414, KI-415)

**Level: UNIT.** TGOS's own programs and units ran; the sleep is two seconds of a script in the place of the kernel's. No VM and no PC slept, and nobody typed a password into Plasma's window. 2026-12-23, on `dev` at
`3ee4245a` and on the change; `tests/test_status_over_time.py` also on `a49f9f27`, where `attest()` had been split in two.

## What runs on GitHub too

`tests/test_status_over_time.py` (the real helper, agent and verifier against a software TPM), and new tests in `tests/test_dashboard_model.py`, `test_dashboard_window.py`, `test_dashboard_packaging.py`,
`test_polkit_check.py` and `test_image_runtime.py`.

## By hand

GitHub's container has no polkitd and no systemd that runs, so these are here:

`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/fixes/status-over-time/by-hand` (as root, with `CAP_SYS_ADMIN` and a cgroup2 mount; about two minutes; everything happens in namespaces of its own)

| Test | What is real | `dev` at `3ee4245a` | The change |
|---|---|---|---|
| `test_every_sleep_is_followed_by_a_check`, no check before | systemd 255, the units, the trigger; the check is a script that writes down when it runs | a check after the sleep | the same |
| the same, a check is over 0.6 s before the sleep | | **none**: the running check had taken the start for after the sleep with it | a check after the sleep |
| the same, the sleep cuts a check in two | | **none** of its own; the one from before ends after it | a check after the sleep; who asked for the first one gets the exit code 0 |
| the same, twelve checks before | | **none**, `start-limit-hit`, the unit stays failed | a check after the sleep |
| `test_an_attestation_that_nobody_waits_for_any_more_is_not_sent_when_the_network_comes` | the same | sent when the network comes, after the program that asked was killed | tried at once, never later |
| `test_a_unit_can_write_nothing_below_run_but_its_own_folders` (7 units) | systemd's sandbox; the units' own programs, but for the attestation and `tgos-protected-sysctl`, which would change this machine's settings | writes the loaded update's file, a new unit in `/run/systemd/system`, a planned restart | writes its own folder only; its program works; `After=`, `Requires=`, `Wants=`, `BindsTo=` and `RequiresMountsFor=` are the same with and without the line |
| `test_one_password_is_for_one_change_of_the_mode` (4: at once, another person at the screen, no administrator any more, logged out) | polkitd 124, `tgos-mode` with a made-up `/boot` | a second change without a password, each time | asked again, each time |
| `test_the_question_says_which_mode` | the same | "change the mode this computer starts in" | "...: /usr/libexec/tgos/tgos-mode general" |
| `test_whose_programs_may_have_the_pc_measured_without_a_password` | the same, with TGOS's action for the trigger | yes for the programs of the person at the screen, also while it is locked; no for another desktop in the background and for a login over SSH; yes for what the person at the screen starts over SSH below their own systemd | the same |

`private_systemd.py` runs the machine's systemd as PID 1 of namespaces of its own, `polkit_pc.py` a polkitd with three made-up accounts; both say at their top what is made up.

## Not shown

- A real sleep. The image has systemd 262 and polkit 127, and here it was 255 and 124.
- How the longer question looks in Plasma's password window.
- The four units of the start and of the shutdown in a start of their own: they were started by hand here, with their conditions taken away.
