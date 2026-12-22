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
  `amdgpu.runpm=0`, the owner's `amdgpu.ppfeaturemask` kept. The owner was logged in to a graphical session when the report ran (seen with `loginctl`, not stored in this folder).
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

## The attestation by the real TPM ([attest/](attest/))

Physical validation step 4, as E-064 did it on 0.1.7 ([record](../first-start-2026-12-10.md)): at 14:46:50 UTC the installed 0.1.8 `tgos
verifier` ran on this PC as a normal user (`--host 127.0.0.1 --require-physical`, the installed `/usr/lib/tgos/data/tpm-roots`), and
`sudo tgos attest --verifier http://127.0.0.1:8080 --verifier-key <its key> --json` ran against it.

- **`tgos attest`: exit 0. Verdict `met`, `hardware_trust: physical`, the result authenticated** (`agent_check: authenticated`).
- **`tgos verify-result`: exit 0**, "signature valid (pinned verifier key) ... signed verdict: met, hardware_trust: physical"
  ([verify-result.txt](attest/verify-result.txt)), within the result's 10 minutes.
- The TPM: Intel, model MTP, `tpm_trust: physical`; its certificate chain leads through Intel's ODCA 2 CSME authorities
  (`platform.ek_chain`). The quote is good (`quote.ok: true`), with the qualified signer matching and enforced.
- The checks: TPM-1 pass, MB-1 pass, MB-2 pass, SB-1 pass, SB-2 pass, SB-3 pass, SB-4 pass, K-1 pass, K-2 pass, K-3 pass, K-4 pass, K-5 pass, IO-1 pass, IO-2 pass, K-6 pass, K-7 unknown, K-8 pass, K-9 unknown, CPU-1 unknown, PM-1 pass, PM-2 pass, VIRT-1 unknown, MB-3 unknown. The `unknown` ones (SELinux, the sysctls, the CPU's protections, "not a virtual machine", MB-3) are so in
  every remote result by design: no TPM vouches for them. 0.1.8's result names no release; its boot path is the allowlisted shim and GRUB.
- [attest-protected.cleaned.json](attest/attest-protected.cleaned.json) is the result with these cut, because they name this TPM or
  this start: the session id, the EK pseudonym, the AK name, the replayed PCR values, the IMA boot_aggregate, the TPM's reset count,
  the qualified signer's names, the boot id, and the UUID in the measured command line. Its signature was checked on the original
  and is left out.
- The agent made only transient keys: before and after, the TPM's persistent, transient and session handles, its NV indices,
  `inLockout`, the lockout counter, the boot entries and the EFI boot order were the same (the check of [state-check.sh](state-check.sh)).
  No attack suite ran. The verifier was stopped and its state folder (its key and the evidence, with the EK certificate) deleted.

With this, roadmap task 3's "met three ways" holds on the development PC for 0.1.8: the status check during the start, `sudo tgos
status` after the login, and an attestation by its real TPM (PHYSICAL, one start).

Not done: the dashboard by eye, and the monitor's sleep and wake (KI-80).
