# Round 4 lead brief (2026-12-03, written by the project lead before the round-4 fix workflow)

Input: the round-3 adversarial review, [review-summary.md](../round3/review-summary.md) and
[review-summary.json](../round3/review-summary.json) (findings with the reviewers' repro paths and the skeptics'
verdicts), and the lead's own findings L1-L5 below. Round 4 closes every confirmed finding. TGOS 0.1.2 will be built
from the result.

**Restart note (2026-12-04).** The first round-4 run (started 2026-12-03 23:19) was stopped at 23:45 for a host
shutdown, before any engineer had finished. Its partial edits are kept as
`evidence/fixes/round4/partial-at-shutdown-{src,tests,image}.patch`, for reference only. The tree was restored to the
pre-round-4 snapshot, so this run starts from that state. You may read the patches for ideas, but re-derive and
re-test everything you take from them.

## Decision D-009: what gates the verdict (drafted as "D-008"; renumbered on 2026-12-04 because DEVELOPMENT.md already uses D-008)

`eac_linux_v2_platform_requirements` (`policy/checks.py` `eac_v2_verdict`) is met only if all of these hold:

1. The 12 checks for Epic's published requirements, unchanged: TPM-1, MB-1, MB-2, SB-1..SB-3, K-1..K-5, IO-1.
2. **K-6** (measured): no integrity-weakening or boot-control parameter on the measured kernel command line. Round 3
   computed K-6 but did not count it. As a result, `init=/bin/sh`, `rdinit=`, `kgdboc`, `efi=no_disable_early_pci_dma`
   or `systemd.mask=tgos-protected-hardening.service` on a genuine protected entry still gave `met_on_virtual_tpm`
   (bypass F1, image IMG-1). Epic's requirements presuppose that the measured boot is the one whose properties are
   reported. A measured parameter that replaces PID 1, enables a kernel debugger, re-opens early DMA or masks the
   enforcement units defeats the intent of EAC-1/5/6/7/8, even though each literal check passes.
3. **PM-2, new** ("Protected Gaming Mode runtime enforcement"): this applies only to TGOS protected boots, i.e. the
   measured `tgos.mode=protected`. On other systems it is `n/a`, so a non-TGOS distribution that meets Epic's list
   is judged by the same rules as TGOS.
   - **Locally** (basis `runtime`, `tgos status` runs as root on the machine), PM-2 FAILs unless all of these hold:
     - the IOMMU domain-type lock of this boot is in force: the result file is from this boot (`boot_id`), its
       result is ok, the lock is active, PID 1's bounding set and `usermodehelper/bset` lack CAP_SYS_RAWIO, and no
       live process still holds CAP_SYS_RAWIO from before the drop;
     - the hardening and sysctl units are neither masked nor failed;
     - every measured `sysctl.*` value is still in force. If a value drifted after boot, name the key, the measured
       value and the running value.
   - **Remotely**, the same facts are attester-reported. They can only ADD a failure:
     - reported failing: FAIL;
     - reported OK: PASS, basis `attester-reported`;
     - not reported (an older or non-TGOS agent): `n/a`, with the detail "not reported; cannot be proven remotely".

   A remote verifier can never see an `/etc` mask. That limit is documented, not hidden.
4. PM-1, K-7, K-8, K-9, IO-2, CPU-1 and VIRT-1 stay informational: they are shown but do not gate. K-9 additionally
   reports drift of the measured sysctls (WARN, with the reason).
5. One definition: the verdict's check list lives in `tgos.policy.checks`. The dashboard imports it and keeps no copy
   (today `dashboard/model.py` has its own `EAC_V2_CHECKS`). The result's verdict note must say that it covers
   Epic's published list plus the measured command-line integrity (K-6) and, on TGOS protected boots, the runtime
   enforcement (PM-2).

The existing rule stays: UNKNOWN or missing in a gating check means `not_met`.

## Ownership (disjoint files)

| Engineer | Owns |
|---|---|
| verdict | `src/tgos/policy/checks.py`, `src/tgos/policy/cmdline.py`, `src/tgos/status/collectors.py`, tests for these |
| bootpath | `src/tgos/policy/measured.py`, `src/tgos/policy/wellknown.py`, `src/tgos/eventlog/*`, `data/reference/*`, `tools/refvalues.py`, tests for these |
| protocol | `src/tgos/verifier/service.py`, `src/tgos/agent/agent.py`, `src/tgos/evidence.py`, `src/tgos/cli.py`, `src/tgos/tpm/*`, `src/tgos/dashboard/*`, `packaging/dashboard/*`, `data/tpm-roots/*` (only if unavoidable), `lab/verifier-start.sh`, `lab/deploy-tgos.sh`, tests for these |
| image | `image/**`, `src/tgos/bootentries.py`, `src/tgos/mode.py`, `lab/image-*.sh` (new: `lab/image-runtime-checks.sh`), `tests/test_bootentries.py`, `tests/test_mode.py`, new tests for these |

Cross-file interface for remediation texts (FF3-9, FF3-6, FF3-4, FF3-3, FF3-1). The bootpath engineer adds this to
`policy/measured.py`:

```python
def boot_problem_remediation(problem: str) -> str | None:
    """Specific remediation for an MB-2/K-1 problem string that measured.py produced, else None."""
```

The verdict engineer builds the MB-2 and K-1 remediation from the first non-None answer for the failing problems, and
falls back to a generic text that no longer mentions systemd-boot. During the parallel work, use
`getattr(measured, "boot_problem_remediation", None)` so that either side can land first.

## Findings and owners

| ID | Sev. (skeptic) | Owner(s) | What |
|---|---|---|---|
| F1 (bypass) | high | verdict | K-6 is not counted in the verdict (D-009 item 2). Review every DANGEROUS entry; justify any entry you make non-gating |
| F2 (bypass) | low | none (docs) | BYOVK: the kernel PCR 4 digest is not pinned. Already [OPEN] in the threat model; no code this round |
| IMG-1 (image) | medium | verdict, image, protocol | A mask silently removes the IOMMU type lock. verdict: unit-control and debug words on a protected line count in K-6, and PM-2. image: result file with `boot_id` and RAWIO holders, unit comment. protocol: the dashboard shows PM-2 |
| IMG-2 (image) | low | image, verdict | sysctl drift. image: `/run/sysctl.d` drop-in, `PartOf=`, docstring. verdict: `dmesg_restrict` and `ldisc_autoload`, drift in K-9 and PM-2 |
| IMG-3 (image) | nit | verdict, image | sysctl path confinement (`sysctl_path` and the clean-line rule; `resolve()` check in the script) |
| PROTO-1 | medium | protocol | JSON parsed before routing: about 45x memory amplification |
| PROTO-2 | low | protocol | `verify-result` accepts results without `expires_at` |
| PROTO-3 | low | protocol | the dashboard trusts `$TGOS_RUN_DIR/status.json` |
| FF3-1 (falsefail) | high | bootpath | Rollback across a grub2 update fails MB-2/K-1, because bootupd never downgrades the ESP. Fix with a union of the allowlists across deployments plus an `/etc/tgos/grub-allowlist.d/` drop-in (local), and a specific remediation |
| FF3-2 (falsefail) | high | protocol (chain), verdict (TPM-1 remediation) | Intel first-generation On-Die CA chains (Tiger Lake PTT) fail TPM-1, because the non-strict-DER CSME intermediate is dropped. Accept it only after verifying its signature over the original TBS with its pinned issuer. When the AK and quote verified but the EK chain is incomplete, say "trust-store gap", not "enable the TPM" |
| FF3-3 (falsefail) | medium | bootpath | harmless `initcall_blacklist=` values and `ima_hash=SHA256` (a no-op) fail MB-2 |
| FF3-4 (falsefail) | low | bootpath | MokManager between shim and GRUB (a pending MOK request) fails MB-2/K-1 |
| FF3-5 (falsefail) | low | verdict | The IO-1 remediation is wrong for the firmware's "DMA Protection Disabled" event |
| FF3-6 (falsefail) | low | bootpath | Firmware setup or boot-menu applications before shim are worded as post-boot tampering |
| FF3-7 (falsefail) | low | verdict | `amd_iommu=on` (a no-op) on a protected line fails IO-1 with a useless remediation |
| FF3-8 (falsefail) | low | bootpath | A PFP 1.06 SPDM device-policy event in PCR 7 fails MB-2/SB-2/K-1 |
| FF3-9 (falsefail) | low | verdict (+ bootpath interface) | `REMEDIATION["measured"]` recommends systemd-boot, which K-1 rejects |
| L1 (lead) | medium | protocol (+ verdict: comment in checks.py) | the dashboard labels every result with a VIRT-1 row VIRTUAL |
| L2 (lead) | low | protocol | the dashboard has no labels for the `attester-reported` and `measured+attester-reported` bases |
| L3 (lead) | medium | image | the General block is left behind after leaving TGOS |
| L4 (lead) | low | image, verdict | pre-existing CAP_SYS_RAWIO holders (plymouthd) while the lock is reported active |
| L5 (lead) | low | image (comment only); the lead does the docs and the bench | In Protected Gaming Mode, binaries with a forced `cap_sys_rawio` file capability cannot be executed at all (DEVELOPMENT.md E-040) |

The skeptic verdicts for FF3-* are in review-summary.json. If the skeptic refuted one, the owner checks it and
fixes it only if it is real, saying why either way.

### L1: the dashboard calls every result with a VIRT-1 row VIRTUAL

`dashboard/model.py` `build_platform()` returns a virtual platform whenever a VIRT-1 row exists. Since round 3 the
verifier always emits VIRT-1 in remote results: WARN for a virtual TPM or an attester-reported hypervisor, UNKNOWN
when the attester claims none. A physical machine's attested result would therefore be shown as "VIRTUAL MACHINE (a
hypervisor)", and a met verdict would get " (VIRTUAL MACHINE)" appended. Fix: virtual only for VIRT-1 WARN or FAIL. For
UNKNOWN show "virtualization: the attester reports none (not TPM-bound, not proof of bare metal)". The comment near
`checks.py` VIRT-1 ("the dashboard treats any VIRT-1 row as a virtual platform") must be updated by the verdict
engineer (comment only).

### L2: basis labels

`basis_info()` shows "Basis not documented by this dashboard version" for `measured+attester-reported` (IO-1, K-5)
and `attester-reported` (VIRT-1, K-9, MB-3, PM-2). Add both, with honest explanations: attester-reported means sent
by the attesting machine's software, not bound to the TPM quote, and able only to add failures. Include them in the
legend.

### L3: General-mode entries survive leaving TGOS ([evidence](../../M5/leave-test-0.1.1.txt), DEVELOPMENT.md E-039)

After `bootc switch` to stock Bazzite and a reboot, three things go wrong:

- `/boot/grub2/custom.cfg` still holds the TGOS block;
- TGOS's own shutdown unit (`tgos-bootentries-finalize`) wrote an entry "Bazzite (ostree:0) - General (developer)
  mode" for the stock Bazzite deployment;
- nothing on Bazzite maintains the block afterwards.

The entries go stale as Bazzite updates and old deployments are pruned (`/boot/ostree/<bootcsum>/` removed). Fix:

- generate General entries only for TGOS deployments, i.e. those whose deployment root has
  `usr/lib/bootc/kargs.d/10-tgos-protected.toml`;
- when no deployment is TGOS, remove the block entirely;
- keep the ids tied to the deployment index (`tgos-general-<n>`, n = BLS/ostree order) so the one-shot
  `tgos mode general` stays correct;
- guard each `menuentry` with a GRUB file test on its kernel (`if [ -f <kernel path> ]; then menuentry ... fi`), so
  entries whose kernel was pruned disappear. GRUB measures every executed command into PCR 8 as `grub_cmd: ...`. The
  genuine TGOS protected log (`tests/vectors/tgos-dev-protected`) already contains many `grub_cmd: [ -f ... ]` events
  from bootupd's static `grub.cfg` and the `menuentry` definitions from `custom.cfg`. Check with the policy code that
  extra `[` events and the new block layout change nothing for a genuine protected boot. GRUB's `test -f` reads the
  directory, it does not open the file, so the kernel is not measured into PCR 9; confirm this against the GRUB 2.12
  source;
- add `tgos bootentries remove`, which removes the block and leaves everything else byte for byte.

The lead re-runs `lab/image-leave-test.sh` on 0.1.2.

### L4: pre-existing CAP_SYS_RAWIO holders

`evidence/M5/tgos-dev-protected.txt` (0.1.0) shows the hardening logging plymouthd as a process started before the
capability drop that still holds CAP_SYS_RAWIO. Yet the result was ok and the lock was reported active. Record holders
in the result file. The verdict engineer's PM-2 checks for live holders at status time, so a holder that has since
exited does not fail the check but one that is still running does.

### L5: binaries with forced CAP_SYS_RAWIO file capabilities

Fedora's `realtime-tests` installs `/usr/bin/cyclictest` with `cap_sys_rawio=ep`. Protected Gaming Mode removes
CAP_SYS_RAWIO from the bounding set. The kernel then refuses to execute a binary whose forced (effective) file
capabilities include a capability outside the bounding set: `bprm_caps_from_vfs_caps()` returns EPERM, even for root.
The bench observed exactly that (E-040). Neither 0.1.1 image contains such a binary: `getcap -r /usr` finds only
`cap_sys_nice`, `cap_net_raw`, `cap_setuid`/`cap_setgid`, `cap_perfmon` and `cap_dac_read_search`. Only tools a user
adds are affected. Image engineer: add this cost to the cost paragraph in the header comment of
`tgos-protected-hardening`. No code change. The lead documents it and makes the bench run cyclictest from a copy
without file capabilities.

## Interfaces (match these exactly)

- `/run/tgos/protected-hardening.json` (writer: image): keep every existing field and add
  - `"boot_id"`: the content of `/proc/sys/kernel/random/boot_id`;
  - `"rawio_holders"`: `[{"pid": int, "comm": str}]` for processes that held CAP_SYS_RAWIO when the drop ran.

  Reader: verdict engineer, tolerant of missing fields (a missing `boot_id` means the file is from an older tgos, so PM-2
  fails with that reason).
- `/run/tgos/protected-sysctl.json` (writer: image): add `"boot_id"`; keep `applied: [{sysctl, measured, before,
  after}]`.
- RuntimeState (verdict engineer, `status/collectors.py` and `policy/checks.py`): new fields flow to the verifier
  automatically. The agent sends `asdict(collect_runtime())` and the verifier keeps the fields RuntimeState knows.
  Every new field must default to `None`, meaning "not reported", so older agents keep working.
- `tgos bootentries remove` (image): exit 0 whether or not a block was present; print what was removed.

## Rules for everyone

- Do not touch the lead's VMs (`tgos-dev`, `tgos-iso`, `bench-fc45`, `dash-fc45`, `fc45-generic`, `fc45-uki`), the podman
  image storage, the registry or `tgos-verifier.service`.
- Genuine vectors must keep their verdicts:
  - `tgos-dev-protected`: `met_on_virtual_tpm`;
  - `tgos-dev-general`, `fc45-generic`, `fc45-uki`: `not_met`.
- No false-fail on honest configurations:
  - Bazzite's own hardware kernel parameters;
  - the NVIDIA variant's parameters;
  - `console=`, `quiet`, `rhgb`, `splash`;
  - `root=`, `rootflags=`, `rw`, `boot=`, `ostree=`, `BOOT_IMAGE`;
  - layered packages;
  - a slow boot where the hardening runs late.

  Where you deliberately make an honest-but-weakening configuration fail (e.g. `mitigations=off` now gating through
  K-6), say so in `false_fail_risks`.
