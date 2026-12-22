# E-231 step 8: does a protected start with `systemd.tpm2_measured_os=1` create persistent TPM objects? (VIRTUAL, 2026-12-16)

systemd 262's `systemd-tpm2-setup-early.service` and `systemd-tpm2-setup.service` carry `ConditionSecurity=measured-os`, and the
prototype's protected entry has `systemd.tpm2_measured_os=1`. The project's rule 5 forbids persistent TPM handles on the development
PC, whose TPM Windows shares. This was run on the lab VM's **software TPM only** (`tgos-dev`, swtpm; its state is restored with each
snapshot). [e231-step8.sh](e231-step8.sh), [e231-step8.log](e231-step8.log).

| Start | Entry | Persistent handles | NV indexes | `/var/lib/systemd/tpm2-srk-public-key.*` |
|---|---|---|---|---|
| 1. `e231-migrated`, General (chosen in GRUB's menu, [picture](1-menu-general-selected.png)); [1-general-e231.txt](1-general-e231.txt) | `tgos.mode=general` | `0x81010001`, `0x81010016` | `0x1C00002`, `0x1C00016`, `0x1C08000` | none |
| 2. the restart into e231's protected entry; [2-protected-e231.txt](2-protected-e231.txt) | `tgos.mode=protected systemd.tpm2_measured_os=1` | **`0x81000001`**, `0x81010001`, `0x81010016` | the same three | `.pem` and `.tpm2b_public` (and in `/run/systemd/`) |
| 3. `m6-protected-0.1.8`, 0.1.8's protected entry; [3-protected-0.1.8.txt](3-protected-0.1.8.txt) | `tgos.mode=protected` (no `tpm2_measured_os`) | `0x81010001`, `0x81010016` | the same three | none |

The two handles and three NV indexes of starts 1 and 3 were there before: the lab VM's TPM was set up with them (`0x81010001` is the
usual EK handle, `0x1C00002` the usual RSA EK certificate index); no TGOS or systemd unit made them in these starts.

**In the protected start with the word, `systemd-tpm2-setup-early.service` made a new persistent SRK at `0x81000001`**
([2-protected-units.txt](2-protected-units.txt)), 4.6 s into the start, after the switch of root:

> systemd-tpm2-setup[649]: New SRK generated and stored in the TPM.
> systemd-tpm2-setup[649]: SRK fingerprint is 539e143e5007...

Then `systemd-tpm2-setup.service`: "SRK already stored in the TPM." and the public key saved to `/var/lib/systemd/`. **No NV index
was allocated:** "NvPCR initialization is not authorized in this boot (no PCR public key, no signed PCR policy for NvPCR
initialization, or not running in the initrd) ... Skipped 4 NvPCR(s) ... proceeding anyway", and `systemd-pcrproduct` and
`systemd-pcrlogin@*` said "NvPCR 'hardware' / 'login' is not initialized, skipping gracefully". No EK was created (`0x81010001` was
already there). Both setup units report `ConditionResult=yes`; their unit files are in [2-protected-units.txt](2-protected-units.txt).
0.1.8's protected start, without the word, made none of this.

What it means: a TGOS release whose protected entry carries `systemd.tpm2_measured_os=1` would, on its first protected start, make
systemd store an SRK at `0x81000001` when none is there. The project's rule 5 forbids persistent handles on the development PC; no
invariant or decision yet says whether a release may do this on users' TPMs. Until that is settled, the prototype's protected entry
must not be started on the development PC. TCG's provisioning guidance names `0x81000001` for the SRK, so on a TPM that Windows set up
an object may well be there already (expected, not seen); what systemd does then was not tried **[UNTESTED]**. The fix is a design question for the
real change (for example masking the two setup units on protected entries, or a TGOS-owned measurement that does not need
`ConditionSecurity=measured-os`); not tried here.

An independent review of the step 6 and step 8 records found 9 points, all confirmed and changed ([review](../review-step6-step8.md)).
