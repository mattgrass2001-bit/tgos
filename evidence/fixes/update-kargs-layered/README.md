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
version's commit and stays, so the error needs a layered package, as the development PC has. E-242 kept no `rpm-ostree status --json`
from before and after the call, so its run neither confirms nor refutes this reading; its record names both cases the old check
fails on (no staged deployment, or a staged one with another commit). The fix covers both.

**Effect.** A false error line in the journal at every update that changes TGOS's kernel parameters, on PCs with layered packages.
Nothing is lost: the parameters are changed and the update starts. In the same branch, by the same reading: had the loaded update
really gone away, the copy of the running version that rpm-ostree then makes has a layered commit of its own, so the program did not
remove it, and its message said "nothing is loaded from this run".

**Fix** (`image/files/usr/libexec/tgos/tgos-update-kargs`):
- `image(d)`: a deployment's version is its `base-checksum` where packages are layered on it, else its `checksum`.
- After `rpm-ostree kargs`, the program takes the next start (`deployments[0]`, staged or not, never the running one) and checks
  that it is the same OS and the same version as the update it changed. If not, the same error as before.
- It removes that next start with `rpm-ostree cleanup --pending` under the same condition as before: only when its commit is the
  running version's, which is the copy rpm-ostree makes on a PC without layered packages. On a PC with them, such a copy cannot be told
  from a change the user made meanwhile with `rpm-ostree install` (both have a commit of their own and the running version's base).
  The first version of this fix removed it there too; the independent review found that this would remove the user's change. Now
  nothing is removed in that case, and the error says that the next start is the running version with other parameters or packages,
  and how to remove it if the user did not make it.
- Everything else is unchanged. Which update this run loaded is still read from the staged deployment. The early check "the running
  version with other parameters" still compares `checksum`: on a PC with layered packages a staged deployment of the running version
  passes it, but its kargs.d is the running version's, so the program finds nothing to change and runs no `rpm-ostree kargs`.

**Tests** ([tests/test_update_kargs.py](../../../tests/test_update_kargs.py)).
- The stand-in for rpm-ostree now models layering: a deployment has `checksum` (the layered commit) and `base-checksum` (the version's
  commit), and `rpm-ostree kargs` makes a new layered commit. `rpm-ostree cleanup --pending` removes every deployment before the
  running one, staged or not.
- Every test runs twice, "layered" and "plain" (without local changes, as before).
- Six new tests:
  - the KI-165 case;
  - a changed update that is pending rather than staged (rpm-ostree's source stages it; this guards the other case);
  - another version as the next start after the change: an error, and nothing removed;
  - the running version as the next start after the change: an error, and no cleanup;
  - the same commit under another OS name;
  - a change the user made on the running version meanwhile: not removed, and the error says how to remove it (the review's case).
- The test of an update that went away now expects, on a layered PC, no cleanup and the advice; on a plain PC, the cleanup as before.
- **On the old program 20 of 130 fail** ([old-code.txt](old-code.txt)): the layered runs of 13 existing cases and 7 runs of the new
  tests. On the new one all 130 pass.
- **Planted faults: 8 of 8 caught** ([mutants.py](mutants.py), [mutants.txt](mutants.txt)), among them removing by version (the
  first version of this fix).
- An independent review (Sonnet) found no false success or false error in the new check. It found one medium regression in the first
  version (the user's change removed; fixed as above), one medium inconsistency (the early check; explained above, unchanged), and
  low points on the stand-in (a doubled staged entry, fixed) and on the records (changed).

**Not shown:**
- the fix in a VM or on a PC. The next update on the rpm-ostree path that changes a kernel parameter shows it: E-242's case run again
  from a build with this fix.
- that the new layered commit always differs (rpm-ostree could in principle give the same one). The fix does not depend on it.
