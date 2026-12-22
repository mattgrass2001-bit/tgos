# greenboot sets no way back when rpm-ostree's service is not running: reproduced, and a fix tried (E-334, 2026-12-22)

**Level: UNIT.** greenboot's real program with stand-ins for the programs around it, in a cloud container. No PC, no VM, no GRUB and no
restart. The fault itself is PHYSICAL: the development PC's journal of 2026-12-18 (KI-186), and another person's Raspberry Pi 4 in
[greenboot-rs issue 261](https://github.com/fedora-iot/greenboot-rs/issues/261).

What it is about and what to do with the change: [docs/upstream/greenboot-rollback-trigger.md](../../docs/upstream/greenboot-rollback-trigger.md).
The change: [patch](../../docs/upstream/patches/greenboot-2026-12-22/0001-fix-set-the-rollback-trigger-when-rpm-ostreed-is-not.patch) against
greenboot-rs `main` at `fa295fb`.

## The whole program

[matrix.sh](matrix.sh) runs `greenboot set-rollback-trigger` as at a shutdown with a loaded update, then `greenboot health-check` for three
ways the next start can go: the update is healthy; its check fails and the last try is used up; its kernel does not start and GRUB
started the old version. It writes down the state that a restart would leave; nothing is restarted. GRUB's environment is a real
one, on an ext4 file. bootc, rpm-ostree, systemctl, journalctl and `systemd-detect-virt` are stand-ins. The one for bootc refuses to go back to a
version without an image, as bootc's source does.

Output: [0.16.7](matrix-0.16.7.txt), [main](matrix-main.txt), [main with the patch](matrix-patched.txt).

| Running version, then the update | rpm-ostree's service | 0.16.7 and `main`: name stored | With the patch |
|---|---|---|---|
| added packages, both | runs | the update's checksum | the same |
| added packages, both | has ended | **none** ("No staged deployment found") | the update's checksum; both kinds of bad update are taken back |
| image, then added packages | either | **none** | the checksum; taken back after a failed check. **After GRUB's fallback `bootc rollback` is refused (KI-192)** |
| added packages, then an image | runs | the checksum, while the next start looks for the digest: 0.16.7 takes a healthy start for a fallback, `main` drops the name | the digest; right after GRUB's fallback. **After a failed check `bootc rollback` is refused** |
| added packages, then an image | has ended | **none** | as in the row above |
| image, both | either | the update's digest | the same |
| bootc gives an error | - | none, exit 0, "nothing to do" | none, exit 1, with bootc's error |
| nothing is loaded | - | none, exit 0 | the same |

Without a stored name a failed check ends with "Manual intervention required - no rollback trigger", and GRUB has no fallback for a kernel
that does not start.

To repeat it: build the three versions with `cargo build`, then as root on a throwaway Linux machine
`unshare -m bash matrix.sh target/debug/greenboot "$(command -v grub2-editenv || command -v grub-editenv)"`.

## greenboot's own tests

[unit-tests.txt](unit-tests.txt): 53 pass on `main`, 55 with the patch (two tests removed with their functions, four new), run one at a time as root, as upstream's
own check does. At first 19 failed on both: GRUB's `grub2-editenv` was missing in the container, and the tests disturb each other when
they run at once. `cargo clippy` with upstream's options and `cargo fmt --check` find nothing.

[mutants.py](mutants.py) puts seven mistakes into the changed code, one at a time; the unit tests notice each one ([mutants.txt](mutants.txt)).

## What was not shown

- A real shutdown, a real rpm-ostree or bootc, a real GRUB. That systemd still writes the update when greenboot's unit fails is read in
  systemd's source, not run.
- Upstream's own test on a VM. The patch adds one step to it (stop rpm-ostree's service before the restart); only its YAML was checked.

## What was read

| Source | Version | What it shows |
|---|---|---|
| greenboot-rs | tags v0.16.6 and v0.16.7, `main` at `fa295fb` | the code that chooses the name is the same in v0.16.6 and v0.16.7 |
| bootc `crates/lib/src/status.rs`, `deploy.rs` | `main` of 2026-12-22 | each deployment has `ostree.checksum`, taken from `deployment.csum()`; `image` is null with layered packages; going back to a version without an image is refused |
| rpm-ostree `rpmostreed-deployment-utils.cxx`, `rpm-ostreed.conf` manual page | `main` of 2026-12-22 | `checksum` is the deployment's own checksum; the service ends after 60 s without work by default |
| greenboot-rs issue 261 | read on 2026-12-22 | the same fault, reported on 2026-12-18 with steps; the fix it proposes is the direction taken here |
| greenboot-rs pull requests 238 to 260 | their commits, read with git on 2026-12-22 | none changes how the name is found |

## The review

An independent reviewer, who had not written the change, read the first version before anything could be built: [review-REPORT.md](review-REPORT.md). Its
line numbers are those of that version. The runs above agree with its findings. What was done:

| Finding | Done |
|---|---|
| F1: bootc's own way back refuses a version with layered packages | Not changed; an older limit. Written into the draft and KI-192 |
| F2: an empty answer of bootc still counts as "nothing is loaded" | Changed: without a running deployment in the answer it is an error; a test for it |
| F3: "0.16.7 takes a healthy update back" is not true in the normal case | The claim was dropped; the table above says what happens |
| F4: a name stored by a released version does not match when an image follows layered packages | Not changed; written into the draft |
| F5, F6: bootc's error text was lost, and the same query was there twice | Changed: one function, with the error text |
| F7: a stand-in without effect in one test, and upstream's VM test cannot see the fault | Changed: the stand-in is gone, and the VM test stops rpm-ostree's service before the restart (never run) |
| F8: `After=rpm-ostreed.service` has no purpose any more | Left as it is; harmless |

The version after these changes was tested as above, but not reviewed by anybody else.
