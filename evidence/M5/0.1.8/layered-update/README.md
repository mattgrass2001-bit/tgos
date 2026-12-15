# HANDOFF-0.1.8 step 9: the daily update of a 0.1.7 system with a layered package (E-145, VIRTUAL, 2026-12-15)

The case of E-069 on the development PC, now with a change of version: a TGOS 0.1.7 that has a package added with `rpm-ostree
install`, so that bootc calls it incompatible and the daily updater takes `rpm-ostree upgrade` instead. In the container lab, with
the images of candidate 4 (`ec446e5`), by [lab/layered-update-test.sh](../../../../lab/layered-update-test.sh)
([layered-update.txt](layered-update.txt); every try in [all-tries.log](all-tries.log)).

**The setup.** The lab registry serves a tag `stable`, as GitHub does: first the lab's build of v0.1.7 (`tgos:0.1.7`, digest
`sha256:2393aa9d...`), signed with the lab update key; then `tgos:0.1.8` of candidate 4's release run (digest `sha256:9a5aacfd...`).
VM `tgos-dev` from `m6-protected-0.1.7`; the lab key trusted for the lab registry (`lab/image-update-test.sh guest-trust`);
`bootc switch --enforce-container-sigpolicy registry.tgos.lab:5000/tgos:stable` and a restart, so that the system follows
`ostree-image-signed:docker://registry.tgos.lab:5000/tgos:stable`; then `rpm-ostree install cowsay` (from Fedora's repositories; the
image does not hold it) and a restart.

**The update, as its timer starts it.** A runtime drop-in for `uupd.timer` (`OnActiveSec=30s`, `RandomizedDelaySec=0`, in `/run`,
removed after the run) made the timer start `uupd.service` 30 seconds later instead of at its daily time; the service itself ran
unchanged.

| Acceptance (HANDOFF step 9) | Seen | Where |
|---|---|---|
| bootc calls the system incompatible | `bootc upgrade --check`: "Deployment contains local rpm-ostree modifications; cannot upgrade via bootc" | layered-update.txt |
| the daily update takes `rpm-ostree upgrade` and brings 0.1.8 under the signature rule | uupd: "Using rpm-ostree fallback as system driver", `rpm-ostree upgrade`, "Pulling manifest: ostree-image-signed:docker://registry.tgos.lab:5000/tgos:stable", "Importing ... (digest: sha256:9a5aacfd...)", 103 layers (2.8 GB), "Staging deployment...done"; `uupd.service` inactive, result success | layered-update.txt |
| after the restart 0.1.8 runs with the package still there | `rpm-ostree status`: booted `45.20261207-tgos.0.1.8`, digest `sha256:9a5aacfd...`, `LayeredPackages: cowsay`; `rpm -q cowsay`: `cowsay-3.8.4-6.fc45.noarch`; `IMAGE_VERSION="45.20261207-tgos.0.1.8"` | layered-update.txt |
| `tgos status` and an attestation `met_on_virtual_tpm` | `tgos status` exit 3, `met_on_virtual_tpm`; `tgos attest` against the lab verifier: `met_on_virtual_tpm`, authenticated, measured mode protected | [status.json](status.json), [attest.json](attest.json) |

On the updated system the greenboot hook of 0.1.8 is there and executable (`-rwxr-xr-x ... /usr/lib/greenboot/green.d/50-tgos-failed-updates`),
and greenboot reached its success target.

## When `stable` goes back to 0.1.7 (HANDOFF section 7, risk 3)

Then the lab registry's `stable` was moved back to the 0.1.7 image, and `uupd.timer` started the updater once more on the running 0.1.8
(no restart). `rpm-ostree upgrade` refused the older image ([downgrade-refusal.txt](downgrade-refusal.txt), read from the journal of
that start):

> error: While checking against deployment timestamp: Upgrade target revision 'b9610f6e...' with timestamp 'Wed Nov 25 15:40:35 2026'
> is chronologically older than current revision '6df76e0d...' with timestamp 'Mon Dec  7 04:43:55 2026'; use --allow-downgrade to permit

`uupd` ended with "1 update module(s) failed: System Update" (exit 1). systemd started it again (restart counter 1 at 13:07:39 and 2
at 13:09:02, each with the same error), and at the third restart stopped with `start-limit-hit` (13:10:25). The system stays on 0.1.8 with its package.
[downgrade-refusal.txt](downgrade-refusal.txt) was read in one more start of the same VM afterwards (13:11 UTC): the full refusal
from the journal of the start before, `rpm-ostree status`, and `uupd.timer`'s next time. So the system does **not** go back with `stable`: it stays on the newer version. rpm-ostree compares the images' timestamps, so
its daily update can be expected to fail the same way until `stable` names an image newer than the running one (or someone downgrades
by hand); only the one day's runs above were seen. uupd's notification to the
user failed in the VM ("signal: killed", no desktop session); what a person at a real PC sees then is not shown.

**Not shown:** a system without layered packages (bootc's own way) when `stable` goes back; real hardware; GitHub's registry (the lab
registry stands in for it, with the lab key instead of TGOS's).

**The tries before** ([all-tries.log](all-tries.log)): the first stopped before the VM (the lab registry had stopped with the release
run's unit); the second stopped in the VM after `rpm-ostree install`, because the bootc check above ended the script under `set -e`. The third stopped waiting for uupd after 20 minutes,
13 of them the timer's random delay, and restarted the VM in the middle of the download; the script now waits until `uupd.service` is
inactive and turns the random delay off. The fourth is the run above.
