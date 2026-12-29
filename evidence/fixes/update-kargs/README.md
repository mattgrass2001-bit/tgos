# A loaded update gets the kernel parameters of its kargs.d on the rpm-ostree path (2026-12-15, UNIT)

`DEVELOPMENT.md` E-130, decision [D-060](../../../docs/decisions.md#d-060), known issue KI-08. Done in a cloud container without a
VM, a lab or a TPM, on `dev` at `ef3432c` and then `3b825ae`. Everything here is UNIT. bootc, rpm-ostree, ostree and uupd were read
in their source, not run.

**The fault.** A TGOS image carries the kernel parameters of Protected Gaming Mode in `/usr/lib/bootc/kargs.d` (D-003).
`bootc upgrade` compares that folder of the running version with the new version's and applies the difference to the new boot entry.
A PC with local rpm-ostree changes (a package from `rpm-ostree install`, or an initramfs that `ujust setup-luks-tpm-unlock` rebuilt)
cannot use bootc. There the daily update (`uupd` 1.5.9) runs `rpm-ostree upgrade`, which copies the parameters of the next start
as they are. A version that adds, changes or drops a parameter therefore starts without that change, and `tgos status` fails until
the user runs `ujust tgos-restore-parameters` and restarts. The first real PC is on this path (E-069).

**Now.** `image/files/usr/libexec/tgos/tgos-update-kargs`, run by `30-tgos-update-kargs.conf` drop-ins of `uupd.service` and
`uupd-manual.service` (Bazzite's daily update and its updater app), each with its own note (`%N`):

- `before UNIT` (`ExecStartPre=-`) notes which deployment starts next, and which kargs.d its parameters follow. That is its own
  kargs.d if it is the running version, the running version with other parameters, or an update that this program already put right
  in this start. If it is an update loaded by hand with rpm-ostree, which copied the running version's parameters, it is the running
  version's kargs.d. If the running version is not the next start (another one was chosen as the default), it cannot be told, and
  nothing is changed later.
- `apply UNIT` (`ExecStopPost=-`) acts only if this run loaded a new version of the same OS for the next start. It computes what bootc
  1.17.1 computes (`compute_apply_kargs_diff`): the words that the new kargs.d adds to the noted one, and those it no longer has.
  It then runs `rpm-ostree kargs --unchanged-exit-77 --append-if-missing=... --delete-if-present=...`, which changes only the loaded
  update. Where bootc did it already, rpm-ostree says "No changes." and exits 77. A parameter that the user removed and that the new
  version does not change stays removed, as with bootc. A change that the user made to a loaded update before this run stays too.
- If another rpm-ostree command is at work, it tries again every 10 s, six times at most. If it still cannot change the parameters,
  the journal has the exact command to run before the restart. If the loaded update went away in the meantime and rpm-ostree put the
  change on a copy of the running version, that copy is removed (`rpm-ostree cleanup --pending`).
- It does nothing while the PC shuts down, never changes the running version, and never fails the update (`-`, and every error is
  caught and logged). A kargs.d word that is not a plain parameter (a quote, a backslash, a leading `-`) is refused, and nothing changes.
- The drop-ins come after those of `tgos-failed-updates` (D-036), so a version that is removed again is not changed first. They give
  each stop command 600 s instead of 180 s: rewriting a boot entry can take minutes on a slow disk.
- The image build stops if the program cannot read the image's own kargs.d, or if `tgos.mode=protected` is not among its words.

**How it knows.** [upstream-source.txt](upstream-source.txt), made by [upstream-source.py](upstream-source.py) from bootc 1.17.1,
rpm-ostree 2026.3, ostree 2026.4 and uupd 1.5.9 (the versions of the 0.1.8 base, `evidence/M4/0.1.8/base/logs/compare/userspace.txt`),
names the line behind each fact the program relies on. Among them: bootc starts from the merge deployment's parameters, which on a
running PC is the running deployment, and applies the difference of the two kargs.d to them; `rpm-ostree upgrade` and
`rpm-ostree kargs` both start from the first deployment, the loaded one if there is one; `--append-if-missing` runs before
`--delete-if-present`; a changed deployment is staged again and stays the loaded one; uupd runs `rpm-ostree upgrade` on this path and
catches no signal.

An independent review (a second reviewer who did not write the change) asked for eight changes, all made: the noted kargs.d instead of
the running version's (two updates without a restart in between gave the wrong difference), acting only on an update that this run
loaded (it re-applied the difference to a loaded update that the user had changed), no `.pyc` file in the image from the build check,
the race with the other updater and with an update that goes away, an image without kargs.d, a correct message while rpm-ostree is
busy, the differences from bootc written down (D-060), and more upstream facts.

## Results

- `tests/test_update_kargs.py`: 54 tests with a stand-in for `systemctl` and `rpm-ostree` that models what was read in their source.
  A port of bootc's algorithm gives the expected result: in 11 cases (a parameter added, dropped, changed, renamed with `-` and `_`,
  a user's own parameter, a word the user removed, two updates without a restart, ...) the rpm-ostree path ends with the same
  parameters as bootc. Without the program the loaded update misses the parameter (the old behavior). After bootc the program changes
  nothing. Also: an update loaded by hand, a change the user made to a loaded update, each updater's note, nothing at shutdown,
  another OS, an image without kargs.d, six bad kargs.d files, a missing deployment folder, rpm-ostree busy and failing, an update that
  went away, wrong calls, the drop-ins and the build check.
- [mutants.txt](mutants.txt): 28 changes to the program and the drop-in, each noticed by at least one test. On `dev` before this
  change the file fails (the program and the drop-ins are not there). [mutants.py](mutants.py) repeats it.
- The whole suite: see [whole-suite.txt](whole-suite.txt).

## Not shown

- A change of version on this path with the real rpm-ostree, in a VM or on a PC: a version whose kargs.d adds a parameter, loaded by
  `uupd.service` on a VM with a layered package, then the restart and `tgos status` (VIRTUAL). No such version exists yet.
  *Later, 2026-12-16:* E-242 (VIRTUAL, [record](../import-credentials/vm-e242/README.md)) did this with `dev`'s new word
  `systemd.import_credentials=no`: the word reached the new protected entry and the next start, the program logged a false "went
  away" error (KI-165), and `tgos status` was not run after it.
- `sudo rpm-ostree upgrade` typed by hand is not covered; there `tgos status` names a missing parameter after the restart, and
  `ujust tgos-restore-parameters` puts it back, as before. *Later:* up to 0.1.10 this did not hold for every parameter; from 0.9 on PM-1 names each one that is missing
  (KI-552, [D-472](../../../docs/decisions.md#d-472)). A shutdown during the update leaves the loaded update as rpm-ostree
  loaded it, the same way.
- Where it differs from bootc in small ways (D-060): rpm-ostree compares whole words on the boot entry, so a parameter that the user
  wrote with `-` where the kargs.d has `_` is not taken for the same; a doubled word loses one copy, not all; an image without kargs.d
  keeps the parameters as they are (bootc adds the old kargs.d's words again).
