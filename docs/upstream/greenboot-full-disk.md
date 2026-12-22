# greenboot: on a full disk the health check ends before the checks, and a good version is left

**Status: notes and a change of two lines, not built and not sent.** A web search on 2026-12-22 found no report of it. The repository's own list
of issues was not searched.

## The fault, in short

`greenboot health-check` writes its line for the login into `/etc/motd.d/boot-status` before it runs the checks. In `src/main.rs`, the same in
0.16.6 and on `main` (0.16.7, read on 2026-12-22):

```rust
handle_motd(&generate_motd_message("Greenboot healthcheck is in progress", previous_rollback)?)?;
match run_diagnostics(config.disabled_healthchecks) {
```

The last `?` ends the program when the line cannot be written, for example with "No space left on device" when the disk has no free block. No check has
run, no `red.d` script runs, and greenboot does not restart the PC. `boot_success` stays 0. The next start takes one more off `boot_counter`, and at its end GRUB
starts the previous deployment. The later two calls, for "passed" and "failed", only log an error.

**Who is affected:** systems with a full disk while `boot_counter` is set: the first starts after an update. TGOS counts every start (D-176), so it met
this without an update too.

**Until it is fixed:** a link from `/etc/motd.d/boot-status` to `/run/motd.d/boot-status`, made by systemd-tmpfiles ([D-212](../decisions.md#d-212)).

## The change

Treat the first line as the other two: an error in the journal, and the checks run.

```rust
handle_motd(&generate_motd_message("Greenboot healthcheck is in progress", previous_rollback)?)
    .unwrap_or_else(|e| log::error!("cannot set motd: {e}"));
```

A test for upstream: the health check with a folder in the place of `boot-status` passes when its checks pass.

## What was seen

- VIRTUAL (E-453): a PC in a VM with 0 bytes free on btrfs. `greenboot-healthcheck.service` failed at the start, `boot_counter` went from 4 to 3.
- UNIT (E-454): the image's greenboot 0.16.6 under the image's systemd in a container, with a `boot-status` that refuses every change
  ([record](../../evidence/update-recovery-edges/README.md)).

**Never write:** that anybody lost data by this.
