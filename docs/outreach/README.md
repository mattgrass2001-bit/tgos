# Briefs for anti-cheat vendors and publishers (drafts)

**Status: drafts. Nothing in this folder has been sent to anyone.** Whether to send them, and when, is the project
lead's decision ([D-018](../decisions.md#d-018), [KI-17](../known-issues.md#open-decisions)). The licence they waited
for is chosen: Apache-2.0, since 2026-12-15 ([D-098](../decisions.md#d-098)). No vendor or publisher has reviewed or
accepted TGOS.

| Brief | For | What it asks |
|---|---|---|
| [epic-eac.md](epic-eac.md) | Epic Games, the Easy Anti-Cheat Linux v2 team | Key coverage for a derived image, a self-test, what the service needs, a way to see the server's view of a test PC |
| [battleye.md](battleye.md) | BattlEye, and the publishers of BattlEye titles that are not open on Linux | Whether platform evidence could help a publisher decide; a deny-list of vulnerable signed kernels; Proton BattlEye Runtime on TGOS |
| [generic.md](generic.md) | Any other anti-cheat vendor or publisher (Riot, Activision, EA, FACEIT and others) | What evidence would matter to them, and which gaps they consider final |

Each brief is short on purpose. [vendor-submission.md](../vendor-submission.md) is the long technical annex for Epic
(dated 2026-12-11; its sections 2 to 6 and 10 still describe 0.1.7). Why it is split this way: [D-049](../decisions.md#d-049).
Before they were committed, an independent checker compared every claim with the records
([claim check](../../evidence/outreach/claim-check-2026-12-15.md)); check them again before sending (below).

## Rules for these drafts

- **Every claim links to its evidence** and gives its level (PHYSICAL, VIRTUAL, UNIT, THEORETICAL), as defined in
  [status.md](../status.md#verification-levels). A brief repeats a fact only to make it readable; the fact's home stays
  where [CONTRIBUTING.md](../../CONTRIBUTING.md#where-things-are) says.
- **The limits come with the results.** Each brief names what is not shown and the known faults of the released version,
  KI-47 among them.
- **No request to weaken, skip or trust anything on our word.** TGOS asks vendors for information and for decisions that
  are theirs. It never asks for an exception, and it never presents its own verifier's result as a vendor's verdict.
- **No personal data.** The sender's name and contact address are left as `[to fill in]` for the project lead.

## Before sending: check again

The facts below change. Before a brief is sent, check each one against its home and correct the brief.

| Fact in the briefs | Home | As of 2026-12-15 |
|---|---|---|
| Released version | [status.md](../status.md#versions) | 0.1.8 released on 2026-12-15 (release run: E-144, VIRTUAL); 0.1.7 before it. The briefs say so since 2026-12-15 evening; 0.1.8 has not yet started on the development PC (E-148). *Later:* it first started there on 2026-12-16 (E-280, KI-01). *Later:* 0.1.9 was released on 2026-12-22 (release run: E-286 ([judged results](../../evidence/M5/0.1.9/judged-stages.txt))); the briefs still describe 0.1.7 and 0.1.8 |
| Fortnite's status and its record | [game-compatibility-matrix.md](../game-compatibility-matrix.md#summary), E-122 | `fully_verified`, one PC, TGOS 0.1.7 |
| Games and their status counts | [game-compatibility-matrix.md](../game-compatibility-matrix.md#summary) | 124 titles: 1, 71, 22, 21, 9 (since E-300, 2026-12-22) |
| The PHYSICAL attestation | E-064, [record](../../evidence/physical/first-start-2026-12-10.md) | one PC, Intel PTT, verifier on the same PC |
| Faults in released versions | [known-issues.md](../known-issues.md) KI-01, KI-47, KI-60 to KI-69, KI-96, KI-97, KI-116, KI-146 | KI-01, KI-47 and KI-60 to KI-69: fixed in 0.1.8 (residuals KI-62, KI-68). *Later:* faults found after its release, such as KI-96, KI-97, KI-116 and KI-146, are fixed in 0.1.9 (2026-12-22) |
| Hardware never tested | [known-issues.md](../known-issues.md) KI-36 | AMD fTPM, discrete TPMs, NVIDIA, a second PC |
| 0.1.8's stricter EK rules on a real TPM | [known-issues.md](../known-issues.md) KI-90, E-140, E-141, E-146 | a 0.1.8 candidate refused Intel PTT's EK chain on the real PC (PHYSICAL); fixed before the release; the released code gave `met`, `hardware_trust: physical` on that TPM (E-146, PHYSICAL). The Epic brief names it |
| Epic's requirements and beta | [requirements-matrix.md](../requirements-matrix.md#a-eac-linux-v2-requirements-epic-2026-10-14) | read 2026-12-03 |
| BattlEye's Linux statements | [anti-cheat-trust-gap.md](../anti-cheat-trust-gap.md#battleye) | searched 2026-12-15, nothing new |
| What a vendor sees when it opens the repository | `main`, GitHub's default branch | `main` has 0.1.8 since 2026-12-15 (pull request 81), with `docs/outreach/` and the records the briefs cite. Records up to 0.1.9's release came to `main` with it (2026-12-22); a brief that cites a later one that is only on `dev` must wait for the next release or link to `dev` |
| Licence | [D-098](../decisions.md#d-098), [LICENSE](../../LICENSE), [NOTICE](../../NOTICE) | Apache-2.0 since 2026-12-15; the briefs say "public, Apache-2.0" |
| Sender and contact address | each brief's first lines | `[to fill in]` in the repository. The address goes only into the e-mail itself, never into this public repository |
