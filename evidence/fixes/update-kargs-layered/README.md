# E-281: after `rpm-ostree kargs` the loaded update is found by its version, not by its layered commit (KI-165, UNIT)

**Found:** E-242 (VIRTUAL, 2026-12-16), the lab case of KI-146. In the lab VM `tgos-dev`, with `cowsay` layered, 0.1.8's daily update
(uupd, rpm-ostree's path) loaded a `dev` build whose kargs.d adds `systemd.import_credentials=no`. 0.1.8's `tgos-update-kargs` added the
word to the loaded update's boot entry, and the update started with it after the restart. But the program logged, at error level:
"the loaded update 45.20261207-tgos.0.1.8 went away while its kernel parameters were changed; nothing is loaded from this run". That
line is false. `dev` had the same code (`apply()`, the check after `rpm-ostree kargs`).

**Cause (THEORETICAL, read in rpm-ostree's source, [upstream-source.txt](upstream-source.txt)).** `rpm-ostree kargs` deploys through
rpm-ostree's upgrader (`kernel_arg_apply`, `rpmostree_sysroot_upgrader_deploy`). On a PC with local rpm-ostree changes the upgrader
assembles the layered commit again (`perform_local_assembly`) and stages the result. So the loaded update's `checksum` in
`rpm-ostree status --json` is a new layered commit after the change, while its `base-checksum`, the version's own commit, stays.
The program compared `checksum` and took the changed update for another one. On a PC without local changes `checksum` is the
version's commit and stays, so the error needs a layered package, as the development PC has. Whether the deployment also stopped
being staged, as E-242's reading of the printed status said, is left to E-242's record; the fix covers both.

**Effect.** A false error line in the journal at every update that changes TGOS's kernel parameters, on PCs with layered packages.
Nothing is lost: the parameters are changed and the update starts. A second, hidden effect in the same branch: had the loaded update
really gone away, the program would not have removed the copy of the running version that rpm-ostree then makes, since that copy has a
new layered commit too.

**Fix** (`image/files/usr/libexec/tgos/tgos-update-kargs`):
- `image(d)`: a deployment's version is its `base-checksum` where packages are layered on it, else its `checksum`.
- After `rpm-ostree kargs`, the program takes the next start (`deployments[0]`, staged or not, never the running one) and checks
  that it is the same OS and the same version as the update it changed. If not, the same error as before. It removes that next start
  with `rpm-ostree cleanup --pending` only if it is a copy of the running version (same OS, same version).
- Everything else is unchanged: which update this run loaded is still read from the staged deployment, and the early check "the
  running version with other parameters" still compares `checksum`.

**Tests** ([tests/test_update_kargs.py](../../../tests/test_update_kargs.py)).
- The stand-in for rpm-ostree now models layering: a deployment has `checksum` (the layered commit) and `base-checksum` (the version's
  commit), and `rpm-ostree kargs` makes a new layered commit. `rpm-ostree cleanup --pending` removes every deployment before the
  running one, staged or not.
- Every test runs twice, "layered" and "plain" (without local changes, as before).
- Five new tests:
  - the KI-165 case;
  - a changed update that is pending rather than staged;
  - another version as the next start after the change: an error, and nothing removed;
  - the running version as the next start after the change: an error, and no cleanup;
  - the same commit under another OS name.
- **On the old program 18 of 128 fail** ([old-code.txt](old-code.txt)): the layered runs of eight existing tests (among them the copy
  of the running version that was not removed) and all ten runs of the new tests. On the new one all 128 pass.
- **Planted faults: 7 of 7 caught** ([mutants.py](mutants.py), [mutants.txt](mutants.txt)).

**Not shown:**
- the fix in a VM or on a PC. The next update on the rpm-ostree path that changes a kernel parameter shows it: E-242's case run again
  from a build with this fix.
- that the new layered commit always differs (rpm-ostree could in principle give the same one). The fix does not depend on it.
