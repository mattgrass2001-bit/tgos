# greenboot sets no way back when rpm-ostree's service is not running: read, a change written, nothing run (E-334, 2026-12-22)

**Level: THEORETICAL** for the change and for the second fault: both come from reading sources. The first fault itself is
PHYSICAL (the development PC's journal of 2026-12-18, KI-186, and another person's Raspberry Pi 4 in
[greenboot-rs issue 261](https://github.com/fedora-iot/greenboot-rs/issues/261)).

What it is about and what to do with the change: [docs/upstream/greenboot-rollback-trigger.md](../../docs/upstream/greenboot-rollback-trigger.md).

## What was read

| Source | Version | What it shows |
|---|---|---|
| greenboot-rs `src/lib/handler.rs`, `src/main.rs`, `greenboot-set-rollback-trigger.service` | tags v0.16.6 and v0.16.7, `main` at `fa295fb` | `get_rpm_ostree_deployment_id` returns `None` for an error as well as for "nothing loaded"; `detect_os_deployment` chooses by the running version |
| bootc `crates/lib/src/status.rs`, `deploy.rs` | `main` of 2026-12-22 | each deployment has `ostree.checksum`, taken from `deployment.csum()`; `image` is null with layered packages; `bootc rollback` refuses a deployment without an image |
| rpm-ostree `rpmostreed-deployment-utils.cxx`, `rpm-ostreed.conf` manual page | `main` of 2026-12-22 | `checksum` is the deployment's own checksum; the service ends after 60 s without work by default |
| greenboot-rs issue 261 | read on 2026-12-22 | the same fault, reported on 2026-12-18 with steps; the fix it proposes is the direction taken here |
| greenboot-rs pull requests 238 to 260 | their commits, read with git on 2026-12-22 | none changes how the name is found |

## What was not run, and why

`cargo test` in a scratch copy of greenboot, in this cloud container, was refused twice by the safety check on the
assistant's commands, once with the owner's request for this work attached. It was not tried another way. So the patch was
never compiled, and "it builds" and "its tests pass" are the reviewer's reading.

Checked without building: `rustfmt --check` finds nothing, `git apply --check` accepts the patch on `main`, and the changed test
playbook is valid YAML.

## The review

An independent reviewer, who had not written the change, read the first version: [review-REPORT.md](review-REPORT.md). Its line numbers are
those of that version. What was done:

| Finding | Done |
|---|---|
| F1: bootc's own way back refuses a version with layered packages | Not changed; an older limit. Written into the draft and KI-192 |
| F2: an empty answer of bootc still counts as "nothing is loaded" | Changed: without a running deployment in the answer it is an error; a test for it |
| F3: "0.16.7 takes a healthy update back" is not true in the normal case | The claim was dropped; the table in the draft says what happens |
| F4: a name stored by a released version does not match when an image follows layered packages | Not changed; written into the draft |
| F5, F6: bootc's error text was lost, and the same query was there twice | Changed: one function, with the error text |
| F7: a stand-in without effect in one test, and upstream's VM test cannot see the fault | Changed: the stand-in is gone, and the VM test stops rpm-ostree's service before the restart (never run) |
| F8: `After=rpm-ostreed.service` has no purpose any more | Left as it is; harmless |

The version after these changes was not reviewed by anybody else.
