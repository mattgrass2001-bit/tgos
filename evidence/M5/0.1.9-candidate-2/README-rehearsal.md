# 0.1.9 candidate 2: steps 3 to 5 rehearsed by hand, and the hand-off's checks on its installation (VIRTUAL, 2026-12-22)

Candidate 2's run stopped in step 2 ([README-candidate-2.md](README-candidate-2.md)). Its images (tagged again as `:0.1.9-c2`) were
taken on through release-all.sh's steps 3 to 5, called by hand from candidate 2's worktree ([c2-rehearse.sh](c2-rehearse.sh), log
[rehearsal-steps-3-5.log](rehearsal-steps-3-5.log)), while candidate 4's full run used tgos-dev. `release/tested-images.json` was not
written.

| Step | Result |
|---|---|
| 3. ISOs | built, exit 0: installer 6,958,153,728 bytes, LAB unattended 6,958,010,368 bytes; every RPM checked ([../../M4/0.1.9-candidate-2/iso/](../../M4/0.1.9-candidate-2/iso/)) |
| 4. installation | installed, exit 0 ([iso/](iso/)). The install judge: FAIL only because the lab verifier then ran candidate 4's frozen code, whose list does not hold candidate 2's initramfs (remote K-10 fail, `not_met`); local `met_on_virtual_tpm`, protected, German, updates signed, **the key file on the EFI partition** and **the clock chip as the new system expects it** (both read for the first time). Deployments judge: PASS 5/5 ([deployments.txt](deployments.txt)) |
| 5. Proton and dashboard | Proton PASS in protected and general mode ([../../M7/proton-tgos-0.1.9-candidate-2/](../../M7/proton-tgos-0.1.9-candidate-2/)); 16 dashboard pictures in each mode (74 MB, kept in the lab, not here) |

The hand-off's checks on the installed VM: [checks-iso/](checks-iso/) ([iso-checks.sh](checks-iso/iso-checks.sh)). The first try
([checks-iso-try1/](checks-iso-try1/)) had two faults of the script: it checked the desktop 13 s into the start, before the graphical
session, and `ausearch` read its standard input instead of the audit log (it needs `--input-logs`); its 6.12 records and the attributes
stand. In the second try (17:05–17:11 UTC):

- 6.12: the installation's starts measured `composefs` (unpinned); "every file of e4771e3e3796 has fs-verity: marked" at 280 s into a
  start, `.ostree.cfs` 1644 (`-rw-r--r-T`), the path unit active (waiting); the next protected start measured `composefs-verity`.
- 6.3: after a desktop login, `tgos-desktop-vram` active (exited), its start exit 0.
- 6.6: `~/.cache` and `/var/lib/plasmalogin/.cache` with `C`; `ausearch --input-logs -m avc -ts boot` shows four denials, all
  `{ mac_admin }` for `chcon` (from `tuned_t` and `unconfined_service_t`), none for `chattr`.
- 6.9: `/etc/motd.d/boot-status -> /run/motd.d/boot-status`, holding "Greenboot healthcheck passed - status is GREEN."; no denial names
  `motd` or `boot-status`.
- The modules: none of `tls`, `bonding`, `sctp`, `rds`, `rxrpc`, `af_key` loaded; `modinfo -F depends bonding`: `tls`.
