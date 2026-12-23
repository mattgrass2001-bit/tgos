# TGOS security validation suite (milestone M6)

Results: one folder per tested system in [`evidence/M6`](../../evidence/M6). For a TGOS version it is `evidence/M6/tgos-dev-<version>`, with
`security-report.md` for people and `security-report.json` for programs. The files directly in `evidence/M6` are from the Fedora prototype (E-021).

Automated positive and negative security tests. The suite boots one lab VM in many configurations and shows, for every
violated requirement, **which check rejects it**: local status (the same policy engine the dashboard uses), remote
attestation through the development verifier, the TPM itself, or the running kernel.

Every result comes from **VIRTUAL hardware** (QEMU/KVM + OVMF Secure Boot + swtpm vTPM whose EK certificate is issued
by the lab CA + emulated Intel VT-d). It validates the software path. It does not establish physical platform trust.
Verifier verdicts come from the TGOS development verifier and are never anti-cheat vendor decisions.

## Layout

| Path | Role |
|---|---|
| `lab/suite/run-suite.sh` | Entry point. Run it as root inside the `tgos-lab` WSL distro. |
| `tests/system/securitysuite/` | Host-side orchestrator: `lab.py` (VM control through `lab/*.sh`), `targets.py` (target adapters), `cases.py` (phases, tests, expectations), `report.py` (JSON and Markdown reports) |
| `lab/suite/guest/enforce_probe.py` | Guest side: runtime-enforcement probes (modules, /dev/mem, MSR, iopl, kexec, ptrace, BPF) and kexec staging |
| `lab/suite/guest/tamper_agent.py` | Guest side: a malicious attester. It speaks the real protocol with the real TPM and tampers with the evidence. |
| `lab/suite/guest/build-test-modules.sh` | Guest side: builds an unsigned test module and one signed by the suite's "rogue MOK", for the running kernel |
| `tests/system/test_suite_regressions.py` | Fast offline unit tests for the src/tgos fixes the suite led to (collected by `pytest tests/`) |
| `evidence/M6/` | Output: `security-report.{json,md}`, `results/<ID>.json`, per-test evidence `<ID>/`, per-phase boot evidence `phases/<phase>/`, the console log `suite-run.log` |

## Running against any target

```sh
# from Git Bash on the Windows host
export WSL_UTF8=1 MSYS_NO_PATHCONV=1
R=/mnt/c/.../scratch-2026-12-01-ca6569          # the repo as seen from WSL
# 1. whole-machine snapshot first (disk + both UEFI variable stores + vTPM), so you can always roll back
wsl.exe -d tgos-lab -u root --exec bash -c "$R/lab/vm-stop.sh VM && $R/lab/vm-snapshot.sh VM create pre-m6 && $R/lab/vm-start.sh VM --wait-ssh 240"
# 2. the suite (run it in the background and follow the log)
wsl.exe -d tgos-lab -u root --exec bash -c "$R/lab/suite/run-suite.sh --target TARGET --vm VM --revert-to pre-m6 2>&1 | tee $R/evidence/M6/suite-run.log"
```

- Classic Fedora prototype: `--target fedora-grubby --vm fc45-generic`.
- TGOS image: `--target tgos-bootc --vm tgos-dev`.

A full run boots the VM 13 times (6 in-guest reboots, 4 power cycles with a different firmware configuration, the
restore, the revert) plus one kexec. On fc45-generic it took about 10 minutes of lab time once the guest was
prepared. The first setup of a fresh guest adds about 8 minutes: dnf installs `kernel-devel`, `gcc` and the probe
tools, and the two test modules are built. Modules are built once per kernel and reused.

| Option | Meaning |
|---|---|
| `--target fedora-grubby\|tgos-bootc` | Target adapter (see below) |
| `--vm NAME` | Lab VM (`/srv/tgos-lab/vms/NAME`). The suite reboots it and edits its UEFI variable store, so use a VM nobody else needs. |
| `--phases protected,general,...\|none` | Run only these boot configurations (ids below). `none` runs no tests and only restores or reverts the VM. |
| `--only N-07,N-10` | Run only these tests, inside the selected phases |
| `--deploy auto\|yes\|no` | Copy the repo's `src/tgos` into the guest. `auto` means yes for fedora-grubby and no for tgos-bootc, which then tests the image's own `/usr/lib/tgos`. |
| `--skip-setup` | Do not redeploy scripts, packages or modules |
| `--no-restore` | Leave the VM in the last tested configuration. The default returns it to its default boot with Secure Boot, vTPM and vIOMMU on, and with the original variable store. |
| `--revert-to TAG` | At the end, roll the VM back to a `lab/vm-snapshot.sh` snapshot and boot its default entry. This removes everything the suite put into the guest: test users, test modules, rogue key material. |
| `--report-only` | Rebuild the reports from `evidence/M6/results/*.json`. Results of partial runs are merged by test id. |
| `--out DIR` | Output directory (default `evidence/M6`) |
| `--guest-verifier URL`, `--host-verifier URL` | Verifier under test, as seen from the guest (default `http://10.0.2.2:8080`) and from the lab (default `http://127.0.0.1:8080`). Used to run tests against another verifier build, e.g. the before-fix demonstration in `evidence/M6/before-fix/` (port 8082, see its `ABOUT.txt`). |

Preconditions:

- The lab verifier answers on `127.0.0.1:8080`. If it does not, the suite starts it with `lab/verifier-start.sh`.
- The VM has a Protected Gaming Mode boot entry.
- `virt-fw-vars`, `swtpm`, `qemu` and `socat` are installed in the lab.

Guest packages the probes need are installed with dnf when the target is package-based: `msr-tools`, `keyutils`,
`mokutil`, `tpm2-tools`, PyYAML, cryptography, `gcc`/`make` and `kernel-devel-$(uname -r)`. On an image-based target
they must already be present. When `kernel-devel` is missing, the module probes are reported as skipped ("NOT
EXECUTED" in N-08a's notes) and the other probes still run. A release run refuses such a result. To cover them anyway, build the two modules for that kernel
elsewhere and copy them to `/var/tmp/tgos-suite/modules/<uname -r>/`.

Time-based checks (P-04 session expiry) wait on the **lab clock**, which is also the verifier's clock. The nested guest
does not keep the same rate as the WSL2 lab clock, so a guest-side `sleep` is not a reliable measure of verifier time.
P-04 records the measured guest/lab clock rate on every run.

The suite reaches the guest only through the lab scripts (SSH and the serial console). It never hides virtualization
and never changes the Windows host. Firmware edits (rogue MOK) are made on the VM's own variable-store file while the
VM is stopped, after a backup (`vars-sb.qcow2.m6-orig`). They are restored when the phase ends, and also at the start of
the next run if a run was interrupted.

## Target adapters

The suite is target-agnostic. `targets.py` holds everything distro-specific:

| Adapter | Protected / General selection (in-guest, as a user does it) | Default boot | Weakened one-shot entries |
|---|---|---|---|
| `fedora-grubby` (classic Fedora, lab prototype) | `grub2-reboot '<entry title>'` + `systemctl reboot`. The protected entry is the `*-tgos-protected.conf` BLS clone made by `lab/guest/add-protected-entry-grubby.sh`; the general entry is the stock default entry. | general (stock) | BLS clone of the protected entry plus extra parameters, `grub2-reboot <id>` |
| `tgos-bootc` (TGOS image, D-003) | `tgos mode protected\|general --reboot` (one-shot selection through GRUB's `next_entry`, `src/tgos/mode.py`) | protected (`/usr/lib/bootc/kargs.d`) | BLS clone of the ostree protected entry plus extra parameters |

How the suite moves between boot configurations:

- **Same VM firmware configuration** (protected, general, the weakened-command-line phases): the adapter's in-guest
  mode switch is used. It is run detached through `systemd-run` so the SSH session ends cleanly.
- **Different VM firmware configuration** (Secure Boot variable store, vTPM, vIOMMU, MokList): the selection is made
  without a reboot (`grub2-reboot` / `tgos mode X`) and the suite power-cycles the VM with the new configuration.

Every phase checks its precondition after booting: mode marker or entry, extra parameters, SecureBoot/SetupMode
efivars, TPM device, DMAR table, enrolled MOKs, and a changed `boot_id`. If the precondition fails, the phase's tests
become ERROR instead of producing a misleading verdict.

To add a new target, subclass `Target` and implement `select_next_boot()` (returning a `reboot_cmd`), `mode_of()`,
`protected_cmdline()`, and optionally `prepare()` and `boot_state()`.

The `tgos-bootc` adapter follows the D-003 interface (`tgos mode`, `/usr/lib/tgos/src`, `tgos.mode=` markers). `lab/release-test.sh` runs the
whole suite with it on the image of every release (E-035, E-038, E-045 and later rows of DEVELOPMENT.md).

## Phases (boot configurations) and tests

| Phase id | Configuration | Tests |
|---|---|---|
| `protected` | Protected entry, SB on, vTPM, vIOMMU | P-01 local MET + dashboard · P-02 remote MET_ON_VIRTUAL_TPM + pinned signature · N-09h forged result · P-03 credential-activation binding · P-04 freshness / session expiry · N-08a runtime enforcement · N-09d AK swap · N-09e EK swap · N-09f reduced PCR quote · N-12 physical-TPM policy · S-01 suite self-check (captures evidence for N-09a and N-10) · N-11 runtime IOMMU downgrade |
| `general` | Target's general entry | N-05 general entry + dashboard · N-08b enforcement contrast · N-09a replay · N-09b event data edit · N-09c event data+digest edit · N-09g forged runtime state · N-06 kexec transition (runs last, because it replaces the kernel) |
| `iommu-pt` | Protected entry + `iommu=pt` | N-03b |
| `iommu-passthrough` | Protected entry + `iommu.passthrough=1` | N-03c · N-09j handheld spoofing (attester claims a tablet chassis to get the IOMMU exemption) |
| `lockdown-none` | Protected entry + `lockdown=none` | N-04 |
| `no-intel-iommu` | Protected entry without `intel_iommu=on` (VT-d left off by the kernel default) | N-03d · N-09i CPU-vendor spoofing (attester claims an AMD CPU) |
| `sb-off` | Protected entry, blank variable store (Setup Mode, SB off) | N-01 (also records whether shim still boots) |
| `no-tpm` | Protected entry, no vTPM | N-02 (local status, dashboard view, attestation) |
| `no-viommu` | Protected entry, no emulated VT-d | N-03a |
| `rogue-mok` | Protected entry, self-made CA in MokList (`virt-fw-vars --add-mok`) | N-07 rogue MOK · N-10 MokListRT substitution / omission |

N-09a and N-10 need data captured in the `protected` phase (S-01), so run `protected` before them.

Not executable in a VM lab (reported as `NOT_EXECUTABLE` with the reason):

- X-01 physical DMA attack.
- X-02 TPM bus interposer or reset.
- X-03 physical TPM provenance.
- X-04 non-measuring or non-enforcing vendor firmware.
- X-05 live relay of a challenge to another compliant machine, a known limit of TPM attestation. `lab/edge-cases.py` shows it with two
  VMs (`a-clean-pc-answers-for-another`, E-681), and what a game server can do about it ([one-pc-one-player.md](../../docs/one-pc-one-player.md)).

Per-phase boot evidence in `phases/<phase>/`:

| File | Contents |
|---|---|
| `precondition.txt` | Declared configuration, how the boot was selected, the transition (in-guest reboot or power cycle), and what the guest reported |
| `serial-console.txt` | Firmware/GRUB/kernel console of that boot |
| `eventlog.bin` | The TCG event log of that boot |
| `measured-boot.json` | Parsed summary: measured kernel command line, PCR 7 authorities, PCR 14 MOK digests, PCR 4 boot applications, replay-vs-TPM PCR check, full event list |
| `verifier-journal.txt` | Verifier log during the phase |

## Result format

Each `results/<ID>.json` is merged into `security-report.json` with these fields:

| Field | Meaning |
|---|---|
| `id`, `title`, `category`, `requirement`, `phase` | What the test is. `category` is positive, negative or not_executable. |
| `precondition` | The declared configuration |
| `precondition_observed` | What the guest reported after booting: cmdline, measured kernel_cmdline, SecureBoot/SetupMode efivars, TPM/DMAR presence, IOMMU groups, lockdown, enrolled MOKs, boot transition |
| `action`, `expected` | What the test did and what should happen |
| `outcome` | PASS, FAIL, NOT_EXECUTABLE or ERROR |
| `observed`, `caught_by`, `evidence[]`, `notes[]` | What happened, which check caught it, the evidence files, and remarks |

**PASS** means the security property held. For a negative test, that means the manipulation was rejected or refused, for the
reason that the test is about. **ERROR** means that nothing was shown: the attack was not made, or something else stopped it (a
verifier that was restarted in between refuses every session). Such a note begins with "not tested:"
([D-370](../../docs/decisions.md#d-370)). The cases that only ask for a verdict (N-01 to N-05, N-07, N-12) are a FAIL when none comes.
P-04 needs the verifier as `lab/verifier-start.sh` starts it, because it asks systemd whether it is still the same process. N-08b is an ERROR too when the general boot refuses what N-08a claims for Protected Gaming Mode.

The report also has a coverage table that lists which check or component caught which manipulation.

`tests/system/test_suite_regressions.py` pins the src/tgos fixes the suite led to (FIX-1..6, listed in the report).
N-09i and N-09j found real bypasses (a lying attester obtained a signed `met_on_virtual_tpm`). `evidence/M6/before-fix/`
shows them against a verifier built without the fix; the main report shows the same tests after it.

A negative test can PASS and still document an impact the kernel did not stop. Two examples:

- N-07: a rogue MOK lets a self-signed module load even in Protected Gaming Mode. Only SB-3 rejects the boot.
- N-11: root can switch an IOMMU group to identity at runtime. Only the attester-reported runtime part of IO-1 sees it.

Such impacts are listed under "Findings and observations" in the report and in each test's `caught_by` and `notes`.
