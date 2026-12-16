# E-282: an attestation of the development PC with the agent and the verifier of `dev` (PHYSICAL, 2026-12-16)

The development PC, started at 14:42 UTC into 0.1.8 in Protected Gaming Mode (E-280), attested by its real TPM with **both the
agent and the verifier run from a checkout of `dev` at d9236014** (after PR 159), on the same PC, over 127.0.0.1 only. New on a physical PC here: K-10 with
D-124's and D-125's rules, K-11, the agent's check of the plain-http loopback listener (KI-97, D-070), and a whole session of the
`dev` verifier, with D-123's EK template rule inside `create_session` and D-107's code path (not taken). Not new: the quote's
qualifiedSigner check in `enforce` mode, which 0.1.6 to 0.1.8 have too and which passed on this PC before (E-064, E-280), and
D-123's template check alone, which E-280's first-start report ran. Level: **PHYSICAL, one start, one attestation.**

How (physical validation step 4, as E-280 did it with the installed 0.1.8):

- The verifier from the checkout, as a normal user: `PYTHONPATH=src python3 -m tgos verifier --host 127.0.0.1 --port 8080
  --state <folder> --require-physical --trust-physical-dir data/tpm-roots/physical --physical-intermediates-dir
  data/tpm-roots/intermediates`. It said `require_physical_tpm: true`, `qualified_signer_check: enforce`.
- The agent from the checkout, as root: `sudo env PYTHONPATH=<checkout>/src python3 -m tgos attest --verifier
  http://127.0.0.1:8080 --verifier-key <its key> --json`.

## Results

1. **The first try was refused before anything was sent** ([first-try-refused.txt](first-try-refused.txt)): `dev`'s agent will not
   send to a plain-http verifier on a loopback port whose socket belongs to another user than root (uid 1000 here): "Any local user
   can listen on a loopback port, and the EK certificate, the event log and the quote would go to that user (audit L-1)". Exit 2.
   This is the agent's own check of the second audit's finding L-1 (KI-97, D-070; UNIT until now), seen working on a real PC. It is
   not D-123 (the EK template L-1), which only shares the name.
2. **The second try**, with `--allow-insecure-http` (the agent's own advice for a verifier one started oneself), at 16:22:00 UTC:
   **`tgos attest` exit 0, verdict `met`, `hardware_trust: physical`**; `tgos verify-result` from the checkout: exit 0,
   "signature valid (pinned verifier key) ... signed verdict: met, hardware_trust: physical" ([verify-result.txt](verify-result.txt)).
   The verdict counted 15 checks, K-10 among them, and every one passed.
3. **K-10 pass:** "The kernel (PCR 4 Authenticode b063c38eeef0b281...) and its initrd (PCR 9, directly after the kernel file #88,
   nothing after them) are those of tgos 7.3.6-ogc4.1.fc45.x86_64 (0.1.8), as published in boot-files.json (4 entries, SHA-256
   dd887a60589ba428...)"; its evidence names the initrd `25cacde12b1d...`, `pins_deployment: false` and no problems. So
   D-124's rule found neither `gfxterm` nor `normal_exit` in the PC's real PCR 8, and D-125's rule accepted its measured command
   line (`root=UUID=...`, `rootflags=subvol=root`, no `rootfstype=`, `initrd=` or `initrdmem=`). The 47 PCR 8 events of this
   start are in [pcr8-commands.txt](pcr8-commands.txt), with UUIDs replaced: they include greenboot's counting lines (`insmod
   increment`, `set boot_success=0`) and the line that GRUB measured with the next file's comment glued on, `save_env
   boot_success### END 08_greenboot.cfg`; K-10 accepted them.
4. **The qualifiedSigner check in `enforce` mode** passed: `matches: true`, `enforced: true` (the names are cut), as with 0.1.7's
   and 0.1.8's verifiers on this PC (E-064, E-280).
5. **D-123 (the verifier takes only an EK of template L-1):** in a whole `dev` session (`create_session` checks the template, and the
   result has `ek_pseudonym_bound: true`) the PC's Intel PTT EK was taken (TPM-1 pass: "EK certificate chains
   to a physical trust anchor; AK proven resident via credential activation; quote verified. TPM: Intel MTP"). Its refusal of
   another template could not be seen here: this TPM's EK is of template L-1 (E-280's report).
6. **D-107 (a firmware log that does not replay):** not exercised. The firmware log replays: MB-1 pass, "event log replay of PCR
   0,1,2,3,4,5,6,7,8,9,14 matches the TPM-signed PCR digest. PCR 10 equals the replay of the first 223 of 223 IMA measurements".
7. **K-11 fail, shown and not counted (D-121), as expected for 0.1.8:** "the published initrd that K-10 matched is not one that a
   lab run showed to measure the deployment ... the measured command line does not switch on systemd.tpm2_measured_os ...
   systemd's measurement log is missing. Shown, not counted".
8. The other checks as in E-280: TPM-1, MB-1, MB-2, SB-1 to SB-4, K-1 to K-6, K-8, IO-1, IO-2, PM-1, PM-2 pass; K-7, K-9, CPU-1,
   VIRT-1 and MB-3 `unknown`, as in every remote result.
9. **Nothing changed on the PC:** the state check ([state-check.txt](state-check.txt), [state-check.sh](state-check.sh)) gave the
   same output before the first try, after it and after the second. The agent made only transient keys. The verifier was stopped
   and its state folder (its key and the evidence, with the EK certificate) deleted, and so was the uncleaned result.

[attest-protected.cleaned.json](attest-protected.cleaned.json) is the second try's result, cleaned as E-280's: the session id, the EK
pseudonym, the AK name, the replayed PCR values and the IMA boot_aggregate, the TPM's reset count, the qualified signer's names, the
boot id and UUIDs are cut, and the signature is left out.

An independent review of these records found 8 points, all confirmed and changed ([review.md](review.md)).

## Not shown

One start and one attestation. A verifier on another machine (the verifier ran on the PC it judged). D-123's refusal and D-107's
handling (neither had anything to act on). A PC whose GRUB uses `gfxterm` or `normal_exit` (E-252 entered GRUB's two paths in a lab VM, VIRTUAL, [record](../../fixes/audit4/lab/README.md); not on a PC).
