# E-280: the development PC's first start of 0.1.8 (PHYSICAL, 2026-12-16)

The owner restarted the development PC at about 14:42 UTC into 0.1.8, which had been staged since 2026-12-15 (E-148). This folder is
`tools/first-start-report.py --ek-template` from `dev` at bd89922, run once as root 113 s after the start (14:43 UTC), exactly as the
tool wrote it ([report.md](report.md), [raw/](raw/)). Level: **PHYSICAL**, one start. Before it: the same tool's baseline on 0.1.7
([E-205](../../fixes/first-start-report/baseline-0.1.7/README.md)).

**Exit 0: every row PASS, the TPM row INFO.**
- A new version started: 0.1.8 (`sha256:f02beaea...`) runs, 0.1.7 is the other entry; the previous start ran another deployment.
- The status check during the start: `met` at 13.0 s, after waiting 0.11 s for `plymouthd` (KI-01's fix in 0.1.8).
- No `CryptographyDeprecationWarning` (KI-02); `sudo tgos status`: exit 0, `met`.
- The graphics card: "runtime power management switched off for this boot" (KI-80's rule), `power/control` on, no
  `amdgpu.runpm=0`, the owner's `amdgpu.ppfeaturemask` kept. A graphical session came up (the owner logged in).
- greenboot passed (`boot_success=1`, no count). At this first start greenboot found `/boot` read-write: "Initial /boot mount
  state: rw", "/boot is already rw; no remount needed" ([greenboot.txt](raw/greenboot.txt)); it also says "System detected as
  rpm-ostree" (the PC has local rpm-ostree changes, counted in [versions.txt](raw/versions.txt)).
- Boot entries: the key entry is there and the key file is current.
- The event log: 52,528 bytes against a LAML of 65,536 (13,008 left; 96 bytes more than on 0.1.7).
- **The endorsement key's template (D-123): accepted, template L-1** ([tpm-ek-template.txt](raw/tpm-ek-template.txt)). The file
  holds the template's fields only: type, nameAlg, objectAttributes, authPolicy (L-1's fixed policy digest), symmetric, scheme,
  keyBits, the exponent as written, and the lengths. No modulus, no Name, no other digest of the key, no EK certificate.

**What the run did to the PC.** The report made the agent's transient endorsement key once (after it had read
`endorsementAuthSet 0, ehEnable 1, inLockout 0`), and flushed it. [state-check.sh](state-check.sh) read the TPM's persistent,
transient and loaded-session handles and NV indices, the hierarchy and lockout flags (`inLockout` included), the lockout
counter and its settings, the boot entries, `grubenv`, `grub.cfg` and the EFI boot order before and after: the same
([state-check.txt](state-check.txt)).

**Private data.** The tool's own search: "Ready to commit? Yes". A second search for this PC's own values
([privacy-search.txt](privacy-search.txt), kinds only) found no user name, home folder, serial number, MAC or IP address, disk id,
machine-id or network name. Its "host name" hits are the word TGOS: the PC's host name is now the default `tgos`. Its "model name"
hits are the board's vendor and model in the status files, which the repository already names (KI-80). `tools/redact.py` counted 0
user names.

Not done by this report: the dashboard by eye, the attestation by the real TPM (task 3), the monitor's sleep and wake (KI-80).
