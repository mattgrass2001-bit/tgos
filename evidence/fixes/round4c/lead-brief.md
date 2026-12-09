# Round 4c lead brief (2026-12-07): the last fixes before TGOS 0.1.2

Round 4b closed all of its 18 items: 1,221 unit tests pass, and its prover confirmed every item. Its two reviewers found the
gaps below. Their full texts, repro paths and the skeptics' verdicts are in
[../round4b/review-summary.md](../round4b/review-summary.md). The tree before this round is frozen at
`/srv/tgos-lab/snap/pre-r4c-20261207`.

**Stop rule (lead).** This round closes exactly the list below, with one engineer and one prover. After it, the code is
frozen for 0.1.2. New findings are written down with a severity; only a critical one (`met` or `met_on_virtual_tpm`
obtainable with protection weakened by one measured word, or a common honest machine rejected) stops the release.

## Work list (one engineer, all files)

| ID | Sev. | Files | What to do |
|---|---|---|---|
| D4BP-1 | critical (reviewer) | `policy/cmdline.py` | Count `microcode.amd_sha_check=off` on every line: prefix match, every occurrence, x86 word view, so that quoting and `--` do not hide it. It switches off the kernel's check of AMD microcode taken from the unverified initrd |
| D4BP-5 | medium | `policy/cmdline.py` | Count `dis_ucode_ldr`, and `microcode=` with `dis_ucode_ldr` as one of its comma elements, on every line. Not `microcode=force_minrev` |
| D4BP-6 | medium | `policy/cmdline.py` | Add `systemd.pull`, `systemd.pull.success_action`, `systemd.pull.failure_action` and their `rd.` forms to the protected-line list. Take the list of systemd and dracut command-line keys from the binaries and generators in the image (`podman run`), not only from the man pages, and say which other keys you found and why they are or are not counted |
| D4BP-7 | low | `policy/cmdline.py` | Count `noapic`, `nosmp` and `maxcpus=0` next to `nointremap` (same loss of interrupt remapping). For `page_poison=1` decide from the kernel source and write the reason into the K-6 review |
| D4BP-4 | medium | `policy/cmdline.py` | False fail: `kvm.nx_huge_pages=force` means "always on". Read the value in the kernel's order. Check every other value rule that round 4b added for the same mistake (a keyword tested with `kstrtobool` before the kernel's own keywords) |
| S4B-1 and the prover's regression | medium | `policy/cmdline.py`, `policy/checks.py` | `as_written()` is quadratic: 16,000 repeated words cost 17 s (0.05 s before round 4b). Build the map once per line |
| D4BP-3 | medium | `policy/cmdline.py` | An over-long measured line (11 MiB) costs 2.5 GiB, and the verifier is killed at its 2 GiB limit. Tokenise only a bounded prefix of a line that is longer than the kernel keeps, cap what goes into the signed result, and build the per-word list once. Such a line is already malformed and must stay `not_met` |
| D4BP-2 | high (reviewer) | `image/files/usr/libexec/tgos/tgos-protected-hardening`, its tests | On Linux 7.4 and later the kernel itself gives an AMD APU's graphics an identity domain. The hardening script turns that into a problem, so PM-2 fails on an honest machine. Keep recording `identity_groups`, but do not turn them into a problem: IO-1 judges identity groups, with the documented exemption |
| COVER | - | `tests/`, a fixture | Make the x86 early words complete for the TGOS kernel. The reviewer's `x86_words_in_vmlinux.py` lists every word the kernel's early x86 parser looks for. Store its output for the TGOS kernel as a fixture. Add a test that fails when one of these words is neither counted by K-6, nor judged by another check, nor listed as reviewed and harmless with a reason |

Not in this round, documented as known limits by the lead:

- The development verifier keeps every appraised evidence body (disk space).
- It has no CPU rate limit per address.
- Two client addresses together can occupy all connection slots.
- `usrhash=`, `roothash=` and `systemd.verity_*` are not judged, like `ostree=`.

## Rules

Same as round 4b: evidence under `evidence/fixes/round4c/`, the lead's VMs, the podman image storage, the registry and port
8080 are off-limits, the whole lab has 8 GB (see `/srv/tgos-lab/NOTICE`), and prefer offline tests. The genuine vectors keep
their verdicts. No honest configuration may start failing except where the list says so. The full unit suite stays green.
